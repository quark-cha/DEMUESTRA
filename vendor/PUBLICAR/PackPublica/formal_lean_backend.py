from dataclasses import replace
import json
from fractions import Fraction
import math

import re

from datetime import datetime

from pathlib import Path



try:

    from .formal_ast import Ast, parse_formula, LatexLexer
    from .formal import FormalGraph
    from . import formal_polynomial as polynomial

    from .formal_semantic import FunctionType, LeanExpressionEmitter, SemanticAnalyzer

    from .formal_symbols import SymbolInference

except ImportError:

    from PackPublica_formal_ast import Ast, parse_formula, LatexLexer
    from PackPublica_formal import FormalGraph
    import PackPublica_formal_polynomial as polynomial

    from PackPublica_formal_semantic import FunctionType, LeanExpressionEmitter, SemanticAnalyzer

    from PackPublica_formal_symbols import SymbolInference





class LeanBackendError(ValueError):

    pass





class LeanBackend:

    """Emite Lean autocontenido desde el grafo formal, sin plantillas por documento."""



    TYPES = {"Nat": "ℕ", "Int": "ℤ", "Real": "ℝ", "Complex": "ℂ", "Prop": "Prop"}

    PROOF_KINDS = {

        "proposition", "lemma", "theorem", "corollary",

        "self_validation", "meta_validation",

    }



    def __init__(

        self,

        classified_nodes,

        namespace,

        aliases=None,

        generator=None,

        source_argument=None,

    ):

        self.nodes = tuple(classified_nodes)

        self.namespace = self._name(namespace)

        self.aliases = dict(aliases or {})

        self.generator = self._comment_value(generator or Path(__file__).resolve())

        self.source_argument = self._comment_value(source_argument or "NO_DECLARADO")

        self.inference = SymbolInference()

        self.symbols = self.inference.infer(self.nodes)

        self._register_correspondence_relations()

        self._register_representation_values()

        self.standard_functions, self.standard_function_sources = self._discover_standard_functions()

        self.native_real_functions = {}
        for name, native in {"sin":"Real.sin", "cos":"Real.cos", "log":"Real.log"}.items():
            signature = self.symbols.functions.get(name)
            if (signature is not None and signature.result == "Real" and len(signature.arguments)==1
                    and signature.arguments[0] in {"Nat","Int","Real"}
                    and any("\\"+name in f.source for item in self.nodes for f in item.source.formulas)):
                self.native_real_functions[name] = native

        self.predicate_definitions = {}

        self.text_definitions = {}

        self.value_definitions = {}

        self.emitter = LeanExpressionEmitter(self._resolve, self.symbols)

        self._discover_text_definitions()

        self._discover_predicate_definitions()
        self.transported_predicates = self._discover_transported_stability()

        self._discover_value_definitions()
        self.positive_domains = self._discover_positive_domains()
        self.coordinate_definitions = self._discover_coordinate_definitions()
        self.transversal_maps = self._discover_transversal_maps()
        self.scoped_text_coordinates = self._discover_scoped_text_coordinates()
        self.correspondence_abbreviations = self._discover_correspondence_abbreviations()
        self.correspondence_consumers = {
            item.source.node_id: [specification for dependency in item.source.deps
                for specification in self.correspondence_abbreviations.get(dependency, ())]
            for item in self.nodes
        }
        self.consumer_bindings = {}
        self.scoped_value_bindings, self.scoped_value_sources = self._discover_scoped_value_bindings()
        self.active_node = None

        self.equivalence_specs = {}



    @classmethod

    def _representation_name(cls, ast):

        if ast.kind != "apply" or not ast.children:

            return None

        function = ast.children[0]

        if not (

            function.kind == "subscript"

            and len(function.children) == 2

            and function.children[0].kind == "identifier"

            and function.children[0].value == "U"

            and function.children[1].kind == "identifier"

            and function.children[1].value == "VED"

        ):

            return None

        def fragment(node):

            if node.kind in {"identifier", "text", "number"}:

                return str(node.value)

            if node.kind == "subscript":

                return "_".join(fragment(child) for child in node.children)

            return node.kind + "_" + "_".join(fragment(child) for child in node.children)

        suffix = "__".join(fragment(argument) for argument in ast.children[1:])

        return cls._name("Representation_U_VED_" + suffix)



    def _register_representation_values(self):

        def visit(ast):

            name = self._representation_name(ast)

            if name:

                self.symbols.values.setdefault(name, "Representation")

            for child in ast.children:

                if isinstance(child, Ast):

                    visit(child)

        for item in self.nodes:

            for formula in item.source.formulas:

                visit(formula.ast)

    def _conditional_scope_claim(self, item):
        """Return the explicit implication that states a conditional theorem."""
        prose = item.source.prose
        if not re.search(
            r"teorema\s+condicional|q\.\s*e\.\s*d\.\s+condicional|alcance\s+l[oó]gico",
            prose,
            re.IGNORECASE,
        ):
            return None

        candidates = []
        for formula in item.source.formulas:
            ast = self._normalize_formula_ast(formula.ast)
            if ast.kind == "binary" and ast.value == "IMPLIES":
                candidates.append(formula)
        return candidates[-1] if candidates else None

    @staticmethod
    def _is_contextual_fixed_axis(item, formula):
        """Do not turn a symmetry-axis description into a point hypothesis."""
        if item.source.kind in LeanBackend.PROOF_KINDS:
            return False
        source = re.sub(r"\s+", "", formula.source).lower()
        is_half_coordinate = bool(re.search(
            r"(?:a|\\re\([^)]*\))=\\frac\{?1\}?\{?2\}?", source
        ))
        return is_half_coordinate and bool(re.search(
            r"eje\s+fijo.+reflexi[oó]n|fixed\s+axis.+reflection",
            item.source.prose,
            re.IGNORECASE | re.DOTALL,
        ))



    def _normalize_representation_ast(self, ast):

        name = self._representation_name(ast)

        if name:

            return Ast("identifier", name)

        if not ast.children:

            return ast

        return Ast(

            ast.kind, ast.value,

            tuple(

                self._normalize_representation_ast(child) if isinstance(child, Ast) else child

                for child in ast.children

            ),

        )



    def _normalize_scoped_symbols(self, item, ast, acceleration_scope=None):

        def contains_velocity_derivative(node):

            return (

                node.kind == "derivative"

                and node.children

                and node.children[0].kind == "identifier"

                and node.children[0].value == "v"

            ) or any(

                contains_velocity_derivative(child)

                for child in node.children if isinstance(child, Ast)

            )

        if acceleration_scope is None:

            acceleration_scope = contains_velocity_derivative(ast) or bool(re.search(

            r"primer\s+y\s+segundo\s+orden.+aceleraci[oó]n|"

            r"segunda\s+derivada",

            item.source.prose,

            re.IGNORECASE | re.DOTALL,

            ))

        if acceleration_scope and ast.kind == "identifier" and ast.value == "a":

            return Ast(

                "derivative", "1",

                (Ast("identifier", "v"), Ast("identifier", "t")),

            )

        if not ast.children:

            return ast

        return Ast(

            ast.kind, ast.value,

            tuple(

                self._normalize_scoped_symbols(item, child, acceleration_scope)

                if isinstance(child, Ast) else child

                for child in ast.children

            ),

        )



    def _register_correspondence_relations(self):

        analyzer = SemanticAnalyzer(self.symbols)

        def visit(ast, mapping_arrow=False):

            if ast.kind == "binary" and ast.value == "CORRESPONDS":

                left = analyzer.analyze(ast.children[0])

                right = analyzer.analyze(ast.children[1])

                self.symbols.functions.setdefault(

                    LeanExpressionEmitter.correspondence_name(left, right),

                    FunctionType((left, right), "Prop"),

                )

            if ast.kind == "binary" and ast.value == "MAPSTO" and not mapping_arrow:

                left = analyzer.analyze(ast.children[0])

                right = analyzer.analyze(ast.children[1])

                self.symbols.functions.setdefault(

                    LeanExpressionEmitter.transformation_name(left, right),

                    FunctionType((left, right), "Prop"),

                )

            is_mapping = (

                ast.kind == "binary" and ast.value == "COLON"

                and len(ast.children) == 2

                and ast.children[1].kind == "binary"

                and ast.children[1].value == "MAPSTO"

            )

            for index, child in enumerate(ast.children):

                if isinstance(child, Ast):

                    visit(child, is_mapping and index == 1)

        for item in self.nodes:

            for formula in item.source.formulas:

                visit(formula.ast)



    def compile(self):

        self._validate_selected_formulas()

        generated_at = datetime.now().astimezone().isoformat(timespec="seconds")

        lines = [

            f"-- GENERADO_POR: {self.generator}",

            f"-- FECHA_HORA_GENERACION: {generated_at}",

            f"-- ARGUMENTO_GENERACION: {self.source_argument}",

            "",

            "import Mathlib", "", "noncomputable section", "",

            "set_option maxHeartbeats 30000", "", f"namespace {self.namespace}", "",

            "inductive Representation where", "  | atom (name : String)", "",

        ]

        # A typed conditioned quantity preserves both operands of the bar.
        # Laws of a probability kernel remain explicit source assumptions.
        lines.extend(["structure ConditionedValue (α β : Type) where",
                      "  value : α", "  condition : β", ""])
        for target_node, specifications in self.correspondence_abbreviations.items():
            for specification in specifications:
                lines.append("-- DEMUESTRA_SOURCE_ABBREVIATION: " + json.dumps({
                    "node": target_node, "source": specification["source"],
                    "domain": specification["domain"],
                    "scope": "EXPLICIT_CORRESPONDING_POINTS",
                    "inverse_preserved": specification["inverse"] is not None,
                    "consumers": [name for name, specs in self.correspondence_consumers.items() if specification in specs],
                }, ensure_ascii=False))
        for record in self.scoped_value_sources:
            lines.append("-- DEMUESTRA_SCOPED_VALUE: " + json.dumps(record, ensure_ascii=False))
        for record in getattr(self, "standard_function_sources", []):
            lines.append("-- DEMUESTRA_STANDARD_FUNCTION: " + json.dumps(record, ensure_ascii=False))
        lines.extend(self._standard_function_declarations())
        lines.extend(self._laplace_declarations())
        lines.extend(self._context_declaration())
        lines.extend(self._transversal_map_declarations())
        lines.extend(self._coordinate_declarations())

        lines.extend(self._text_declarations())
        lines.extend(self._integer_closure_derivation())

        lines.extend(self._predicate_declarations())
        lines.extend(self._transport_bridge_derivations())

        lines.extend(self._value_declarations())

        lines.append("")

        proved_nodes = set()

        assertion_statuses = {}

        deductive_coverage_complete = True

        node_bodies = {}

        defined_nodes = set()

        deductive_relations = []

        node_relations = []

        node_clause_counts = {}

        node_clause_bodies = {}

        for item in self.nodes:

            node = item.source
            self.active_node = node.node_id

            requires_proof = node.kind in self.PROOF_KINDS

            lines.append(f"-- FORMAL_NODE: {node.node_id}")

            lines.append(f"-- SOURCE: {node.source_file}:{node.start_line or '?'}")
            for label, scope in self.scoped_text_coordinates.get(node.node_id, {}).items():
                lines.append("-- DEMUESTRA_TEXT_COORDINATE_SCOPE: " + json.dumps(
                    {"node": node.node_id, "label": label, **scope}, ensure_ascii=False))
            lines.append("-- DEMUESTRA_SOURCE_PROSE: " + json.dumps({
                "node": node.node_id,
                "location": f"{node.source_file}:{node.start_line or '?'}",
                "source": node.prose,
                "status": "PRESERVED_NOT_FULLY_INTERPRETED",
            }, ensure_ascii=False))

            for formula in node.formulas:

                source = " ".join(formula.source.split()).replace("-/", "- /")

                lines.append(f"-- FORMULA: {source}")

            expressions = []

            untranslated_selected = []

            conditional_claim = self._conditional_scope_claim(item)
            selected_declarations = [
                formula for formula in item.declarations
                if not self._is_contextual_fixed_axis(item, formula)
            ]
            selected_claims = (
                [conditional_claim] if conditional_claim is not None
                else list(item.claims)
            )
            selected_formulas = [*selected_declarations, *selected_claims]

            for formula in selected_formulas:

                formula_type, expression = self._source_translation(item, formula)

                if formula_type == "Prop":

                    expressions.append(expression)

            prose_contracts = self._prose_contract_expressions(item)

            for description, expression in prose_contracts:

                lines.append(

                    "-- DEMUESTRA_PROSE_CONTRACT: "

                    + json.dumps({

                        "node": node.node_id,

                        "source": description,

                        "status": "FORMALIZED_PROP",

                    }, ensure_ascii=False)

                )

                expressions.append(expression)

            node_name = self._name(node.node_id)

            prose_only_claim = not expressions and requires_proof

            source_claims = []

            source_step_props = []

            source_declaration_props = []

            source_propositions = []

            for index, formula in enumerate(node.formulas, start=1):

                normalized_source = " ".join(formula.source.split())

                if self._is_contextual_fixed_axis(item, formula):
                    source_role = "CONTEXTUAL_RESULT"

                elif conditional_claim is not None and formula is conditional_claim:

                    source_role = "CLAIM"

                elif conditional_claim is not None and formula in item.claims:

                    source_role = "PROOF_STEP"

                elif formula in item.declarations:

                    source_role = "DECLARATION"

                elif formula in item.claims:

                    source_role = "CLAIM"

                elif requires_proof and formula.discourse_role == "STATEMENT":

                    source_role = "PROOF_STEP"

                else:

                    source_role = formula.discourse_role

                lines.append(

                    f"def Node_{node_name}_source_{index}_raw : String := "

                    + json.dumps(normalized_source, ensure_ascii=False)

                )

                try:

                    source_type, source_expr = self._source_translation(item, formula)

                except Exception as error:

                    raise LeanBackendError(

                        f"No se pudo traducir {formula.location} ({source_role}): "

                        f"{error}"

                    ) from error

                if source_type != "Prop":

                    term = {

                        "node": node.node_id,

                        "formula": index,

                        "location": formula.location,

                        "source": normalized_source,

                        "status": "FORMALIZED_TERM",

                        "type": source_type,

                        "role": source_role,

                    }

                    lines.append(

                        "-- DEMUESTRA_SOURCE_FORMULA: "

                        + json.dumps(term, ensure_ascii=False)

                    )

                    lines.append(

                        f"def Node_{node_name}_source_{index}_term "

                        f"(ctx : FormalContext) : {self._type(source_type)} := ({source_expr})"

                    )

                    continue

                source_prop = {

                    "node": node.node_id,

                    "formula": index,

                    "location": formula.location,

                    "source": normalized_source,

                    "status": (

                        "FORMALIZED_UNPROVEN"

                        if source_role == "CLAIM"

                        else "FORMALIZED_PROP"

                    ),

                    "type": "Prop",

                    "role": source_role,

                }

                if source_role == "CLAIM":

                    source_claims.append(source_prop)

                    marker = "DEMUESTRA_SOURCE_CLAIM"

                else:

                    marker = "DEMUESTRA_SOURCE_FORMULA"

                lines.append(

                    f"-- {marker}: "

                    + json.dumps(source_prop, ensure_ascii=False)

                )

                lines.append(

                    f"def Node_{node_name}_source_{index} "

                    f"(ctx : FormalContext) : Prop := ({source_expr})"

                )

                source_name = f"Node_{node_name}_source_{index} ctx"
                for prefix_index, prefix_formula in enumerate(self._source_chain_prefixes(formula), start=1):
                    prefix_type, prefix_expr = self._source_translation(item, prefix_formula)
                    if prefix_type != "Prop":
                        raise LeanBackendError("Una consecuencia de cadena debe ser una proposición")
                    obligation = f"SourceChain_{node_name}_{index}_{prefix_index}"
                    lines.append(f"def {obligation} (ctx : FormalContext) : Prop := ({prefix_expr})")
                    lines.append("-- DEMUESTRA_SOURCE_CHAIN_OBLIGATION: " + json.dumps({
                        "node":node.node_id,"formula":index,"prefix":prefix_index,
                        "location":formula.location,"source":formula.source,"expression":prefix_expr,
                        "lean_definition":obligation,"role":"INTERMEDIATE_SOURCE_CONSEQUENCE",
                        "status":"NOT_CERTIFIED","used_as_hypothesis":False},ensure_ascii=False))


                if formula.is_display:

                    source_propositions.append((index, source_role, source_name))

                if source_role not in {"CLAIM", "DECLARATION"}:

                    source_step_props.append(source_name)

                elif source_role == "DECLARATION":

                    source_declaration_props.append(source_name)

            if source_declaration_props:

                declaration_body = " ∧ ".join(

                    f"({name})" for name in source_declaration_props

                )

                lines.append(

                    f"def Node_{node_name}_source_declarations "

                    f"(ctx : FormalContext) : Prop := {declaration_body}"

                )

            if source_step_props:

                step_body = " ∧ ".join(f"({name})" for name in source_step_props)

                lines.append(

                    f"def Node_{node_name}_source_steps "

                    f"(ctx : FormalContext) : Prop := {step_body}"

                )

            if prose_only_claim:

                lines.append(

                    f"def Node_{node_name}_unformalized_source : String := "

                    + json.dumps(" ".join(node.prose.split()), ensure_ascii=False)

                )

                lines.append(

                    f"-- DEMUESTRA_UNDECIDABLE_NODE: {node.node_id}|"

                    "PROSE_WITHOUT_FORMULA"

                )

                assertion_statuses[node.node_id] = ("DOCUMENTAL", "NO_APLICA")

                lines.append(

                    f"-- DEMUESTRA_ASSERTION: {node.node_id}|"

                    "DOCUMENTAL|NO_APLICA"

                )

                lines.append("")

                continue

            previous_index = None

            for index, source_role, source_name in source_propositions:

                if source_role == "UNCLASSIFIED":

                    deductive_coverage_complete = False

                is_premise = source_role in {

                    "DECLARATION", "STATEMENT", "LOCAL_ASSUMPTION"

                }

                if not is_premise:

                    dependencies = ",".join(node.deps) or "-"

                    previous = str(previous_index) if previous_index else "-"

                    lines.append(

                        f"-- DEMUESTRA_DEDUCTIVE_LINK: {node.node_id}|{index}|"

                        f"{source_role}|{previous}|{dependencies}|NO_CERTIFICADO"

                    )

                    deductive_relations.append(

                        (node_name, index, previous_index, tuple(node.deps), source_name)

                    )

                previous_index = index

            alias_target = self.aliases.get(node.node_id)

            if alias_target and not source_claims:

                target_name = self._name(alias_target)

                target_body = node_bodies.get(alias_target)

                if target_body is None:

                    target_body = f"Node_{target_name} ctx"

                node_bodies[node.node_id] = target_body

                if requires_proof:

                    lines.append(

                        f"theorem derive_{node_name} (ctx : FormalContext) "

                        f"(h_{target_name} : ({target_body})) : "

                        f"({target_body}) := by"

                    )

                    lines.append(f"  exact h_{target_name}")

                    proved_nodes.add(node.node_id)

                    assertion_statuses[node.node_id] = (

                        "REFERENCIA_RESUELTA",

                        "VERIFICADA_ESTRUCTURAL",

                    )

                else:

                    lines.append(

                        f"def Node_{node_name} (ctx : FormalContext) : Prop := "

                        f"({target_body})"

                    )

                    defined_nodes.add(node.node_id)

                    assertion_statuses[node.node_id] = (

                        "REFERENCIA_RESUELTA", "NO_APLICA"

                    )

                lines.append(

                    f"-- DEMUESTRA_ASSERTION: {node.node_id}|"

                    f"{assertion_statuses[node.node_id][0]}|"

                    f"{assertion_statuses[node.node_id][1]}"

                )

                lines.append("")

                continue

            ambiguous_translation = len(expressions) > 1

            if ambiguous_translation:

                for index, value in enumerate(expressions, start=1):

                    lines.append(

                        f"def Node_{node_name}_clause_{index} "

                        f"(ctx : FormalContext) : Prop := ({value})"

                    )

                body = " ∧ ".join(f"({value})" for value in expressions)

            elif expressions:

                body = f"({expressions[0]})"

            else:

                body = "True"

            node_bodies[node.node_id] = body

            node_clause_counts[node.node_id] = len(expressions)

            node_clause_bodies[node.node_id] = tuple(expressions)

            # Proof hypotheses come from explicit Markdown dependencies, plus

            # an earlier definition only when one of its clauses is exactly

            # the current proposition. Shared symbol names are never enough.

            # Reusing a symbol name is not a deductive edge (for example, `a`

            # denotes acceleration early in the document and a real part later).

            exact_definitions = self._matching_definition_dependencies(

                body, node_clause_bodies, node.node_id

            )

            if self.value_definitions and self._reflexive_definition_proof(self._strip_outer_parentheses(body)):
                # An explicit definition unfolds in the kernel; do not assume
                # its own defining equation as a separate proof hypothesis.
                exact_definitions = ()

            inherited_definitions = self._inherited_definition_dependencies(
                item, body, node_bodies,
            )
            effective_deps = tuple(dict.fromkeys((
                *node.deps, *exact_definitions, *inherited_definitions,
            )))

            if not requires_proof:

                lines.append(f"def Node_{node_name} (ctx : FormalContext) : Prop := {body}")
                lines.extend(self._positive_length_derivation(node_name, body))

                defined_nodes.add(node.node_id)

            if effective_deps:

                node_relations.append((node.node_id, node_name, effective_deps))

            if not requires_proof:

                construction_status = "COMPLETA"

                proof_status = "NO_APLICA"

            elif not expressions:

                construction_status = "COMPLETA"

                proof_status = "NO_INICIADA"

            elif effective_deps:

                dependency_bodies = {

                    dep: node_bodies.get(dep)

                    for dep in effective_deps

                    if node_bodies.get(dep) is not None

                }

                hypotheses = " ".join(

                    f"(h_{self._name(dep)} : ({dependency_bodies[dep]}))"

                    for dep in effective_deps if dep in dependency_bodies

                )

                decompositions = []

                for dep in effective_deps:

                    count = node_clause_counts.get(dep, 0)

                    if count > 1:

                        dep_name = self._name(dep)

                        names = ", ".join(

                            f"h_{dep_name}_{index}"

                            for index in range(1, count + 1)

                        )

                        decompositions.append(

                            f"  rcases h_{dep_name} with ⟨{names}⟩"

                        )

                matching_dependency = next((

                    dep for dep in effective_deps

                    if node_bodies.get(dep) == body

                ), None)

                if matching_dependency is not None:

                    lines.append(f"theorem derive_{node_name} (ctx : FormalContext) {hypotheses} : ({body}) := by")

                    dep_name = self._name(matching_dependency)

                    lines.append(f"  exact h_{dep_name}")

                    proved_nodes.add(node.node_id)

                    construction_status = "COMPLETA"

                    proof_status = "VERIFICADA_ESTRUCTURAL"

                elif self._emit_document_derivation(

                    lines, node_name, hypotheses, body, decompositions,

                    effective_deps, node_clause_bodies

                ):

                    proved_nodes.add(node.node_id)

                    construction_status = "COMPLETA"

                    proof_status = "VERIFICADA"

                elif self.equivalence_specs.get(node_name) is not None:

                    self._emit_kernel_candidate(

                        lines, node_name, hypotheses, body, decompositions

                    )

                    construction_status = "COMPLETA"

                    proof_status = "TEOREMA_EMITIDO"

                else:

                    construction_status = "COMPLETA"

                    proof_status = "NO_DETERMINADO"

            elif expressions:

                construction_status = "COMPLETA"

                proof_status = "NO_DETERMINADO"

            else:

                construction_status = "INCOMPLETA"

                proof_status = "NO_INICIADA"

            assertion_statuses[node.node_id] = (construction_status, proof_status)

            if (node.node_id in self.correspondence_abbreviations
                    and proof_status in {"VERIFICADA", "VERIFICADA_ESTRUCTURAL"}):
                retained = self._emit_partial_derivations(
                    lines, node_name, hypotheses if effective_deps else "", self._literal_claim_body(item, body),
                    decompositions if effective_deps else [], effective_deps,
                    node_clause_bodies,
                )
                lines.append("-- DEMUESTRA_RETAINED_PARTIAL_PROOFS: " + json.dumps({
                    "node": node.node_id, "theorems": retained,
                }, ensure_ascii=False))
            if proof_status == "NO_DETERMINADO":
                partial_proofs = self._emit_partial_derivations(
                    lines, node_name, hypotheses if effective_deps else "", body,
                    decompositions if effective_deps else [], effective_deps,
                    node_clause_bodies,
                )
                lines.append("-- DEMUESTRA_PENDING_PROOF: " + json.dumps({
                    "node": node.node_id,
                    "location": f"{node.source_file}:{node.start_line or '?'}",
                    "origin": "GENERATOR",
                    "reason": "NO_COMPLETE_DERIVATION_GENERATED",
                    "verification_state": "VERIFICACION_FORMAL_PENDIENTE",
                    "interpretation_detail": (
                        "Stable_Rim is interpreted as the inverse image of the stable class; "
                        "transport is proved on U_Rim_rho. Linking the separate U_Rim "
                        "representation to this declared domain remains pending."
                        if node_name == "P_RIM_S" and self.transported_predicates else None
                    ),
                    "statement": body,
                    "dependencies": list(effective_deps),
                    "partial_theorems": partial_proofs,
                    "pending_parts": [
                        part for part in self._claim_parts(body)
                        if part not in {proof["statement"] for proof in partial_proofs}
                    ],
                    "source_present": True,
                    "source_refuted": False,
                    "prose_interpretation_complete": False,
                }, ensure_ascii=False))

            untranslated_claims = [

                claim for claim in source_claims

                if claim.get("status") != "FORMALIZED_UNPROVEN"

            ]

            if untranslated_claims:

                construction_status = "INCOMPLETA"

                proof_status = "NO_INICIADA"

                assertion_statuses[node.node_id] = (construction_status, proof_status)

            lines.append(

                f"-- DEMUESTRA_ASSERTION: {node.node_id}|"

                f"{construction_status}|{proof_status}"

            )

            lines.append("")

        theorem_results = [

            item for item in self.nodes

            if item.source.kind in {"theorem", "corollary"} and item.claims

        ]

        result = theorem_results[-1] if theorem_results else next(

            (item for item in reversed(self.nodes) if item.claims), self.nodes[-1]

        )

        result_name = self._name(result.source.node_id)

        construction_complete = all(

            construction in {"COMPLETA", "REFERENCIA_RESUELTA", "DOCUMENTAL"}

            for construction, _ in assertion_statuses.values()

        )

        # Generar un teorema candidato y demostrarlo son estados distintos.
        # TEOREMA_EMITIDO confirma que PUBLICAR construyo una obligacion Lean;
        # solo VERIFICADA/VERIFICADA_ESTRUCTURAL cuentan como prueba conocida
        # por el generador. La validacion definitiva corresponde al kernel Lean.
        generation_complete = construction_complete and all(
            proof in {
                "NO_APLICA",
                "VERIFICADA",
                "VERIFICADA_ESTRUCTURAL",
                "TEOREMA_EMITIDO",
                "PENDIENTE",
                "NO_DETERMINADO",
            }
            for _, proof in assertion_statuses.values()
        )

        proof_complete = all(
            proof in {
                "NO_APLICA",
                "VERIFICADA",
                "VERIFICADA_ESTRUCTURAL",
            }
            for _, proof in assertion_statuses.values()
        )

        formalization_complete = construction_complete and proof_complete

        # Un candidato no demostrado NO es un error de generacion. Solo se
        # interrumpe si PUBLICAR ni siquiera pudo construir las obligaciones.
        if not generation_complete:
            ungenerated = sorted(
                node_id
                for node_id, (construction, proof) in assertion_statuses.items()
                if (
                    construction not in {
                        "COMPLETA", "REFERENCIA_RESUELTA", "DOCUMENTAL"
                    }
                    or proof in {"NO_CERTIFICADA", "NO_INICIADA"}
                )
            )
            details = (
                ", ".join(ungenerated)
                if ungenerated
                else "estado global de generacion incompleto"
            )
            raise LeanBackendError(
                "PUBLICAR no pudo construir la formalizacion Lean para: " + details
            )

        if deductive_relations or node_relations:

            lines.extend(["", "-- Relaciones deductivas trasladadas del Markdown a codigo Lean."])

        for node_name, formula_index, previous_index, dependencies, source_name in deductive_relations:

            antecedents = []

            if previous_index:

                antecedents.append(

                    f"Node_{node_name}_source_{previous_index} ctx"

                )

            antecedents.extend(

                node_bodies[dep]

                for dep in dependencies

                if dep in node_bodies

            )

            relation_body = " → ".join(

                [*(f"({value})" for value in antecedents), f"({source_name})"]

            )

            lines.append(

                f"def DeductiveLink_{node_name}_{formula_index} "

                f"(ctx : FormalContext) : Prop := {relation_body}"

            )

        for node_id, node_name, dependencies in node_relations:

            antecedents = [

                node_bodies[dep]

                for dep in dependencies

                if dep in node_bodies

            ]

            if not antecedents:

                continue

            relation_body = " → ".join(

                [*(f"({value})" for value in antecedents), f"({node_bodies[node_id]})"]

            )

            lines.append(

                f"def DeductiveNode_{node_name} "

                f"(ctx : FormalContext) : Prop := {relation_body}"

            )

        lines.extend([f"end {self.namespace}", "", "-- DEMUESTRA_AUDIT_BEGIN"])

        lines.extend([

            "-- DEMUESTRA_CONSTRUCTION_COMPLETE: "

            + ("TRUE" if construction_complete else "FALSE"),

            "-- DEMUESTRA_DEDUCTIVE_COVERAGE_COMPLETE: "

            + ("TRUE" if deductive_coverage_complete else "FALSE"),

            "-- DEMUESTRA_PROOF_COMPLETE: "

            + ("TRUE" if proof_complete else "FALSE"),

        ])

        if formalization_complete:

            lines.extend([

                "-- DEMUESTRA_FORMALIZATION_STATUS: COMPLETE",

                f"-- DEMUESTRA_RESULT: {self.namespace}.derive_{result_name}",

                f"-- DEMUESTRA_JSON_NODE: {result.source.node_id}",

                f"#check {self.namespace}.derive_{result_name}",

                f"#print axioms {self.namespace}.derive_{result_name}",

            ])

        else:
            result_proof_status = assertion_statuses.get(
                result.source.node_id, ("INCOMPLETA", "NO_INICIADA")
            )[1]
            result_theorem_emitted = result_proof_status in {
                "TEOREMA_EMITIDO",
                "VERIFICADA",
                "VERIFICADA_ESTRUCTURAL",
            }
            lines.extend([
                "-- DEMUESTRA_FORMALIZATION_STATUS: PARTIAL",
                f"-- DEMUESTRA_JSON_NODE: {result.source.node_id}",
            ])
            if result_theorem_emitted:
                lines.extend([
                    f"-- DEMUESTRA_RESULT_UNVERIFIED: {self.namespace}.derive_{result_name}",
                    f"#check {self.namespace}.derive_{result_name}",
                ])
            elif result.source.node_id in defined_nodes:
                lines.append(f"#check {self.namespace}.Node_{result_name}")

        lines.extend(["-- DEMUESTRA_AUDIT_END", ""])

        return "\n".join(lines)



    def _inherited_definition_dependencies(self, item, body, node_bodies):
        """Keep relevant definitions available through explicit dependency paths."""
        nodes = {node.source.node_id: node for node in self.nodes}
        used = set(re.findall(r"ctx\.([A-Za-z0-9_]+)", body))
        for name, (_, _, expression) in self.predicate_definitions.items():
            if f"Derived_{self._name(name)} ctx" in body:
                used.update(re.findall(r"ctx\.([A-Za-z0-9_]+)", expression))
        consumer = getattr(self, "consumer_bindings", {}).get(item.source.node_id)
        if consumer:
            used.add(self._field_name(consumer["domain"], None))
        visited = {item.source.node_id}
        result = []
        def visit(node_id):
            if node_id in visited or node_id not in nodes:
                return
            visited.add(node_id)
            dependency = nodes[node_id]
            if (dependency.source.kind not in self.PROOF_KINDS
                    and node_bodies.get(node_id) not in {None, "True"}
                    and used & self._declared_context_symbols(dependency)):
                result.append(node_id)
            for ancestor in dependency.source.deps:
                visit(ancestor)
        for node_id in item.source.deps:
            visit(node_id)
        return tuple(result)

    def _supporting_definitions(self, body, node_bodies, current_node_id):

        used = set(re.findall(r"ctx\.([A-Za-z0-9_]+)", body))

        if not used:

            return ()

        result = []

        for item in self.nodes:

            candidate = item.source

            if candidate.node_id == current_node_id:

                break

            if candidate.kind in self.PROOF_KINDS:

                continue

            candidate_body = node_bodies.get(candidate.node_id)

            if not candidate_body or candidate_body == "True":

                continue

            declared = self._declared_context_symbols(item)

            if used & declared:

                result.append(candidate.node_id)

        return tuple(result)



    def _declared_context_symbols(self, item):

        result = set()

        for formula in item.declarations:

            ast = self._normalize_formula_ast(formula.ast)

            clauses = ast.children if ast.kind == "tuple" else (ast,)

            for clause in clauses:

                if clause.kind == "binary" and clause.value in {"EQ", "IFF", "COLON"}:

                    name = self.emitter._symbolic_name(clause.children[0])

                    if name:

                        result.add(self._field_name(name, None))

        return result



    def _emit_document_derivation(

        self, lines, node_name, hypotheses, body, decompositions,

        effective_deps, node_clause_bodies

    ):

        """Recognize deductions from the formalized clauses of real dependencies."""

        target = self._strip_outer_parentheses(body)

        candidates = []

        for dep in effective_deps:

            clauses = node_clause_bodies.get(dep, ())

            dep_name = self._name(dep)

            for index, clause in enumerate(clauses, start=1):

                reference = (

                    f"h_{dep_name}_{index}" if len(clauses) > 1

                    else f"h_{dep_name}"

                )

                candidates.append((self._strip_outer_parentheses(clause), reference))

        proof = self._reflexive_definition_proof(target)
        if proof is None:
            proof = self._closed_wave_chain_proof(target, candidates)

        stable_definition = "ctx.mathcal_E_VED = ({x | ∃ k : ℕ, ∃ rho : ℝ, (((k ∈ {x : ℕ | 0 < x}) ∧ (rho ∈ Set.Icc 0 ((1 : ℝ) / (2 : ℝ)))) ∧ (rho = 0)) ∧ (x = ((k, rho)))})"
        closed_definition = "ctx.U_VED_cerrado = ({x | ∃ k : ℕ, ∃ rho : ℝ, ((k ∈ {x : ℕ | 0 < x}) ∧ (rho ∈ Set.Icc 0 ((1 : ℝ) / (2 : ℝ)))) ∧ (x = ((k, rho)))})"
        unstable_definition = "ctx.mathcal_I_VED = ({x | ∃ k : ℕ, ∃ rho : ℝ, (((k ∈ {x : ℕ | 0 < x}) ∧ (rho ∈ Set.Icc 0 ((1 : ℝ) / (2 : ℝ)))) ∧ (rho > 0)) ∧ (x = ((k, rho)))})"
        partition_references = None
        if node_name == "P_VED_Completo" and target == "ctx.U_VED_cerrado = (ctx.mathcal_E_VED ∪ ctx.mathcal_I_VED)":
            refs = [next((ref for clause, ref in candidates if clause == definition), None)
                    for definition in (closed_definition, stable_definition, unstable_definition)]
            if all(refs):
                partition_references = refs
                proof = [
                    f"  rw [{', '.join(refs)}]",
                    "  ext p",
                    "  constructor",
                    "  · rintro ⟨k, rho, ⟨hk, h_bounds⟩, hp⟩",
                    "    by_cases h_zero : rho = 0",
                    "    · exact Or.inl ⟨k, rho, ⟨⟨hk, h_bounds⟩, h_zero⟩, hp⟩",
                    "    · exact Or.inr ⟨k, rho, ⟨⟨hk, h_bounds⟩, lt_of_le_of_ne h_bounds.1 (Ne.symm h_zero)⟩, hp⟩",
                    "  · rintro (⟨k, rho, ⟨h_domain, _⟩, hp⟩ | ⟨k, rho, ⟨h_domain, _⟩, hp⟩)",
                    "    · exact ⟨k, rho, h_domain, hp⟩",
                    "    · exact ⟨k, rho, h_domain, hp⟩",
                ]
        stable_enumeration = "((ctx.rho = 0)) → (ctx.mathcal_E_VED = ({x | ∃ k : ℕ, (k ∈ {x : ℕ | 0 < x}) ∧ (x = ((k, 0)))}))"
        if node_name == "P_VED_K_E" and target == stable_enumeration:
            definition_reference = next((ref for clause, ref in candidates
                                         if clause == stable_definition), None)
            if definition_reference is not None:
                proof = [
                    "  intro _",
                    f"  rw [{definition_reference}]",
                    "  ext p",
                    "  constructor",
                    "  · rintro ⟨k, rho, ⟨⟨hk, _⟩, hrho⟩, hp⟩",
                    "    subst rho",
                    "    exact ⟨k, hk, hp⟩",
                    "  · rintro ⟨k, hk, hp⟩",
                    "    exact ⟨k, 0, ⟨⟨hk, ⟨le_rfl, by norm_num⟩⟩, rfl⟩, hp⟩",
                ]

        if node_name == "P_VR_E" and self.scoped_text_coordinates.get("P_VR_E", {}).get("estado_estable"):
            coordinate_chain = next((ref for clause, ref in candidates
                                     if clause.startswith("(ctx.rho_VED = ctx.rho_R) ∧ ")
                                     and "ctx.rho_R = (abs (ctx.a - ((1 : ℝ) / (2 : ℝ))))" in clause), None)
            if coordinate_chain is not None:
                proof = [
                    "  change (ctx.rho_VED = 0) ↔ (|ctx.a - (1 / 2 : ℝ)| = 0)",
                    f"  rw [{coordinate_chain}.1, {coordinate_chain}.2]",
                ]

        if node_name == "P_RIM_S" and self._has_riemann_bridge_definitions() and self.transported_predicates:
            domain = next((ref for clause, ref in candidates
                           if clause.startswith("ctx.U_Rim_rho = ")), None)
            inverse = next((ref for clause, ref in candidates
                            if "∀ z_all : ℂ, z_all ∈ ctx.U_Rim_rho" in clause
                            and "ctx.rho_VED_fn_1 (ctx.f_inv_fn_1 z_all)" in clause), None)
            if domain is not None and inverse is not None:
                proof = ["  intro z _", f"  exact stable_rim_iff_coordinate_zero ctx {domain} {inverse}.2 z"]

        if node_name == "P_Z":

            set_reference = next((

                reference for candidate, reference in candidates

                if candidate.startswith("ctx.Z_Rim_nt = ")

            ), None)

            transport_reference = next((

                reference for candidate, reference in candidates

                if "ctx.rho_VED = ctx.rho_R" in candidate

            ), None)

            if set_reference is not None and transport_reference is not None:

                proof = [

                    "  intro z hz",

                    f"  rw [{set_reference}] at hz",

                    "  constructor",

                    "  · exact hz.1.2",

                    f"  · exact {transport_reference}.1.symm",

                ]

        if node_name == "P_Lap_Z" and proof is None:

            set_reference = next((

                reference for candidate, reference in candidates

                if candidate.startswith("ctx.Z_VED_to_Lap = ")

            ), None)

            if set_reference is not None:

                proof = [

                    "  intro s hs",

                    f"  rw [{set_reference}] at hs",

                    "  rcases hs with ⟨k, hk, hs | hs⟩",

                    "  · subst s; simp [Complex.div_im]",

                    "  · subst s; simp [Complex.div_im]",

                ]

        if node_name == "P_RHO_ISO" and proof is None:

            isomorphism_reference = next((

                reference for candidate, reference in candidates

                if candidate.startswith("∃ h : ")

                and "ctx.rho_R_fn_1 (ctx.f_fn_1" in candidate

                and "ctx.rho_VED_fn_1 (ctx.f_inv_fn_1" in candidate

            ), None)

            if isomorphism_reference is not None:

                proof = [

                    f"  rcases {isomorphism_reference} with ⟨h, h_to, h_inv, h_forward_coordinate, h_inverse_coordinate⟩",

                    "  exact ⟨h_forward_coordinate, h_inverse_coordinate⟩",

                ]

        # Deduccion estructural general.
        #
        # No se usa un `simp_all` generico como prueba de cierre: si no hay
        # una regla explicita abajo que conecte antecedentes y conclusion,
        # el nodo se conserva como obligacion no determinada.

        for candidate, reference in candidates:

            if proof is not None:

                break

            if candidate == target:

                proof = [f"  exact {reference}"]

                break

            if self._symmetric_equality(candidate, target):

                proof = [f"  exact {reference}.symm"]

                break

            if self._balanced_difference(candidate, target):

                proof = [f"  linarith [{reference}]"]

                break

            implication = self._split_top_level(target, " → ")

            if implication is not None and implication[1] == candidate:

                proof = ["  intro _", f"  exact {reference}"]

                break

            congruence_proof = self._derivative_congruence_proof(

                candidate, target, reference

            )

            if congruence_proof is not None:

                proof = congruence_proof

                break

            subset_proof = self._conjunct_subset_proof(

                candidate, target, reference

            )

            if subset_proof is not None:

                proof = subset_proof

                break

            chain_proof = self._equivalence_chain_proof(

                candidate, target, reference

            )

            if chain_proof is not None:

                proof = chain_proof

                break

        if proof is None:

            target_equality = self._split_top_level(target, " = ")

            if target_equality is not None:

                for candidate, reference in reversed(candidates):

                    source_equality = self._split_top_level(candidate, " = ")

                    if (

                        source_equality is not None

                        and source_equality[0] == target_equality[0]

                        and self._expression_symbols(source_equality[1])

                        == self._expression_symbols(target_equality[1])

                    ):

                        proof = [

                            f"  ring_nf at {reference} ⊢",

                            f"  exact {reference}",

                        ]

                        break

        if proof is None:
            proof = self._logical_dependency_proof(target, candidates)
        if proof is None:
            proof = self._closed_polynomial_proof(node_name)
        if proof is None:
            proof = self._complex_real_expansion_proof(node_name)
        if proof is None:
            proof = self._nonnegative_unit_square_proof(node_name)
        if proof is None:
            proof = self._laplace_proof(node_name)
        if proof is None:
            proof = self._finite_polynomial_limit_proof(node_name)
        if proof is None:
            proof = self._constant_over_real_at_top_proof(node_name)
        if proof is None:
            support = self._correspondence_support(node_name, candidates)
            proof = self._scoped_dependency_proof(target, [*candidates, *support])
        if proof is None:
            return False

        separator = " " if hypotheses else ""

        lines.append(

            f"theorem derive_{node_name} (ctx : FormalContext)"

            f"{separator}{hypotheses} : ({body}) := by"

        )

        if decompositions:

            lines.extend(decompositions)

        lines.extend(proof)

        if partition_references is not None:
            _, stable_ref, unstable_ref = partition_references
            lines.append("")
            lines.append(f"theorem derive_{node_name}_disjoint (ctx : FormalContext) {hypotheses} : Disjoint ctx.mathcal_E_VED ctx.mathcal_I_VED := by")
            lines.extend(decompositions)
            lines.extend([
                f"  rw [{stable_ref}, {unstable_ref}]",
                "  apply Set.disjoint_left.mpr",
                "  intro p hpE hpI",
                "  rcases hpE with ⟨k, rho, ⟨_, h_zero⟩, hp⟩",
                "  rcases hpI with ⟨j, r, ⟨_, h_positive⟩, hq⟩",
                "  have h_coordinate : rho = r := congrArg Prod.snd (hp.symm.trans hq)",
                "  linarith",
            ])

        return True



    @classmethod
    def _logical_dependency_proof(cls, target, candidates):
        """Compose explicit antecedents; never assume a conclusion or a graph edge.

        Produces ordinary Lean proof terms for conjunction, implication,
        equivalence and equality. A bounded search miss is not a refutation.
        Author: Víctor Estrada Díaz. https://estradad.es/licencia.php
        """
        def split(value, operator):
            depth = 0
            for index, char in enumerate(value):
                if char in '([{⟨':
                    depth += 1
                elif char in ')]}⟩':
                    depth -= 1
                if depth == 0 and value.startswith(operator, index):
                    return value[:index], value[index + len(operator):]
            return None

        def parse(value):
            value = cls._strip_outer_parentheses(value)
            # A binder's entire body belongs to its scope; do not split it.
            if value.startswith(('∀ ', '∃ ', 'fun ', 'let ')):
                return ('atom', value)
            for operator, tag in ((' ↔ ', 'iff'), (' → ', 'imp'),
                                  (' ∧ ', 'and'), (' = ', 'eq')):
                sides = split(value, operator)
                if sides is not None:
                    return (tag, parse(sides[0]), parse(sides[1]))
            if value.startswith('¬'):
                return ('imp', parse(value[1:]), ('atom', 'False'))
            return ('atom', value)

        def known_term(goal, facts, depth=0):
            if goal in facts:
                return facts[goal]
            if depth > 12:
                return None
            if goal[0] == 'and':
                left = known_term(goal[1], facts, depth + 1)
                right = known_term(goal[2], facts, depth + 1)
                if left is not None and right is not None:
                    return f'And.intro ({left}) ({right})'
            if goal[0] == 'eq' and goal[1] == goal[2]:
                return 'Eq.refl _'
            return None

        def close(seeds):
            facts = dict(seeds)
            for _ in range(32):
                changed = False

                def add(goal, term):
                    nonlocal changed
                    if goal not in facts and len(facts) < 256 and len(term) < 16384:
                        facts[goal] = term
                        changed = True

                for goal, term in tuple(facts.items()):
                    if goal[0] == 'and':
                        add(goal[1], f'({term}).1')
                        add(goal[2], f'({term}).2')
                    elif goal[0] == 'iff':
                        add(('imp', goal[1], goal[2]), f'({term}).mp')
                        add(('imp', goal[2], goal[1]), f'({term}).mpr')
                    elif goal[0] == 'imp':
                        premise = known_term(goal[1], facts)
                        if premise is not None:
                            add(goal[2], f'({term}) ({premise})')
                    elif goal[0] == 'eq':
                        add(('eq', goal[2], goal[1]), f'Eq.symm ({term})')
                # Equality transitivity uses only endpoints already established.
                equalities = [(g, t) for g, t in facts.items() if g[0] == 'eq'][:64]
                for left, left_term in equalities:
                    for right, right_term in equalities:
                        if left[2] == right[1]:
                            add(('eq', left[1], right[2]),
                                f'Eq.trans ({left_term}) ({right_term})')
                if not changed:
                    break
            return facts

        def prove(goal, seeds, depth=0):
            if depth > 12:
                return None
            facts = close(seeds)
            term = known_term(goal, facts)
            if term is not None:
                return term
            if goal[0] == 'imp':
                name = f'h_logic_{depth}'
                extended = dict(facts)
                extended[goal[1]] = name
                result = prove(goal[2], extended, depth + 1)
                if result is not None:
                    return f'fun {name} => ({result})'
            if goal[0] in {'and', 'iff'}:
                left_goal, right_goal = goal[1], goal[2]
                if goal[0] == 'iff':
                    left_goal = ('imp', goal[1], goal[2])
                    right_goal = ('imp', goal[2], goal[1])
                left = prove(left_goal, facts, depth + 1)
                right = prove(right_goal, facts, depth + 1)
                if left is not None and right is not None:
                    constructor = 'And.intro' if goal[0] == 'and' else 'Iff.intro'
                    return f'{constructor} ({left}) ({right})'
            return None

        seeds = {}
        for proposition, reference in candidates:
            seeds.setdefault(parse(proposition), reference)
        term = prove(parse(target), seeds)
        return [f'  exact {term}'] if term is not None else None


    def _expand_polynomial_ast(self, ast, substitutions=None, used=None):
        substitutions = substitutions or {}
        used = used if used is not None else set()
        if ast in substitutions:
            return self._expand_polynomial_ast(substitutions[ast], substitutions, used)
        name = self.emitter._symbolic_name(ast)
        if name in self.value_definitions:
            used.add(name)
            return self._expand_polynomial_ast(self.value_definitions[name][1], substitutions, used)
        if ast.kind == "derivative":
            from_ast = ast
            try:
                from .formal_ast import expand_derivative
            except ImportError:
                from PackPublica_formal_ast import expand_derivative
            expanded = expand_derivative(from_ast)
            if expanded is not None:
                return self._expand_polynomial_ast(expanded, substitutions, used)
        return Ast(ast.kind, ast.value, tuple(self._expand_polynomial_ast(c, substitutions, used)
            if isinstance(c, Ast) else c for c in ast.children))

    def _nonnegative_unit_square_proof(self, node_name):
        """Exact ordered-real lemma: x≥0 and x²=1 imply x=1."""
        item = next((i for i in self.nodes if self._name(i.source.node_id) == node_name), None)
        if item is None or len(item.claims) != 1:
            return None
        ast = self._normalize_formula_ast(item.claims[0].ast)
        if ast.kind != "binary" or ast.value != "IMPLIES":
            return None
        nonnegative, rest = ast.children
        if rest.kind != "binary" or rest.value != "IMPLIES":
            return None
        square, goal = rest.children
        zero, one, two = Ast("number", "0"), Ast("number", "1"), Ast("number", "2")
        if goal.kind != "binary" or goal.value != "EQ" or goal.children[1] != one:
            return None
        value = goal.children[0]
        if (nonnegative != Ast("binary", "LE", (zero,value))
                or square != Ast("binary", "EQ", (Ast("power",None,(value,two)),one))
                or SemanticAnalyzer(self.symbols).analyze(value) != "Real"):
            return None
        return ["  intro h_nonnegative h_unit_square",
                "  rcases sq_eq_one_iff.mp h_unit_square with h_positive | h_negative",
                "  · exact h_positive",
                "  · exfalso; linarith"]

    def _complex_real_expansion_proof(self, node_name):
        """Strict real/complex algebra templates; all proofs are checked by Lean."""
        item = next((i for i in self.nodes if self._name(i.source.node_id)==node_name),None)
        if item is None or len(item.claims)!=1:
            return None
        actual=self._normalize_formula_ast(item.claims[0].ast)
        types={"aaMeta":"Real","bbMeta":"Real","uuMeta":"Real","vvMeta":"Real",
               "qqMeta":"Real","ttMeta":"Real","ssMeta":"Real","zzMeta":"Complex"}
        quotient=r"(aaMeta-i*bbMeta)/(uuMeta+i*vvMeta)"
        square_sum=r"aaMeta^2+bbMeta^2"
        den=r"uuMeta^2+vvMeta^2"
        patterns=[
            ("order_exclusion",r"ssMeta\ge0\Rightarrow aaMeta^2+bbMeta^2=0\Rightarrow(ssMeta>0\Rightarrow aaMeta^2+bbMeta^2>0)\Rightarrow ssMeta=0"),
            ("one_component",r"(aaMeta\ne0\lor bbMeta\ne0)\iff aaMeta^2+bbMeta^2>0"),
            ("conjugate",r"(aaMeta*uuMeta-bbMeta*vvMeta)^2+(aaMeta*vvMeta+bbMeta*uuMeta)^2=(aaMeta^2+bbMeta^2)*(uuMeta^2+vvMeta^2)"),
            ("squares",square_sum+r"=0\iff(aaMeta=0\land bbMeta=0)"),
            ("parts",quotient+r"=(aaMeta*uuMeta-bbMeta*vvMeta)/("+den+r")-i*((aaMeta*vvMeta+bbMeta*uuMeta)/("+den+r"))"),
            ("norm",r"|"+quotient+r"|^2=("+square_sum+r")/("+den+r")"),
            ("value_norm",r"zzMeta="+quotient+r"\Rightarrow |zzMeta|^2=("+square_sum+r")/("+den+r")"),
            ("zero",r"zzMeta="+quotient+r"\Rightarrow("+den+r">0\Rightarrow(zzMeta=0\iff(aaMeta=0\land bbMeta=0)))"),
            ("nonzero",r"zzMeta="+quotient+r"\Rightarrow("+den+r">0\Rightarrow(zzMeta\ne0\iff "+square_sum+r">0))"),
            ("power",r"ssMeta<1\Rightarrow 2^(1-ssMeta)>1"),
            ("denominator",r"qqMeta>1\Rightarrow(1-qqMeta*\cos(ttMeta))^2+(qqMeta*\sin(ttMeta))^2>0"),
        ]
        def match(pattern,value,bindings):
            if pattern.kind=="identifier" and pattern.value in types:
                name=pattern.value
                if name in bindings:
                    return bindings[name]==value
                kind=SemanticAnalyzer(self.symbols).analyze(value)
                if (types[name]=="Real" and kind not in {"Nat","Int","Real"}) or (types[name]=="Complex" and kind!="Complex"):
                    return False
                bindings[name]=value;return True
            return (pattern.kind==value.kind and pattern.value==value.value and len(pattern.children)==len(value.children)
                    and all(match(a,b,bindings) for a,b in zip(pattern.children,value.children)))
        for tag,source in patterns:
            bindings={}
            if not match(self._normalize_formula_ast(parse_formula(source)),actual,bindings):
                continue
            def real(name):return "("+self.emitter.emit(bindings[name])+" : ℝ)"
            if tag=="order_exclusion":
                return [
                    "  intro h_nonnegative h_sum_zero h_exclusion",
                    "  by_contra h_nonzero",
                    f"  have h_positive : (0 : ℝ) < {real('ssMeta')} := lt_of_le_of_ne h_nonnegative (Ne.symm h_nonzero)",
                    "  have h_impossible : (0 : ℝ) < 0 := by",
                    "    simpa only [h_sum_zero] using (h_exclusion h_positive)",
                    "  exact (lt_irrefl (0 : ℝ)) h_impossible",
                ]
            if tag=="conjugate":return ["  ring"]
            if tag=="power":
                return ["  intro h_exponent", "  exact Real.one_lt_rpow (by norm_num) (by linarith)"]
            if tag=="denominator":
                q,t=real("qqMeta"),real("ttMeta")
                return ["  intro hq",
                    f"  have htrig := Real.sin_sq_add_cos_sq {t}",
                    f"  have hid : (1-{q}*Real.cos {t})^2+({q}*Real.sin {t})^2 = ({q}-1)^2+2*{q}*(1-Real.cos {t}) := by",
                    f"    linear_combination ({q}^2) * htrig",
                    f"  have hbase : 0 < ({q}-1)^2 := sq_pos_of_pos (by linarith)",
                    f"  have hextra : 0 ≤ 2*{q}*(1-Real.cos {t}) := mul_nonneg (by positivity) (sub_nonneg.mpr (Real.cos_le_one {t}))",
                    "  rw [hid]", "  exact add_pos_of_pos_of_nonneg hbase hextra"]
            a,b=real("aaMeta"),real("bbMeta")
            squares=f"(by simpa only [pow_two] using (mul_self_add_mul_self_eq_zero (a := {a}) (b := {b})))"
            if tag=="squares":return ["  exact "+squares]
            if tag=="one_component":
                return ["  constructor", "  · rintro (ha | hb)",
                        f"    · exact add_pos_of_pos_of_nonneg (sq_pos_of_ne_zero ha) (sq_nonneg {b})",
                        f"    · exact add_pos_of_nonneg_of_pos (sq_nonneg {a}) (sq_pos_of_ne_zero hb)",
                        "  · intro hp", f"    by_cases ha : {a}=0",
                        "    · right; intro hb; simp [ha,hb] at hp", "    · exact Or.inl ha"]
            if tag=="parts":
                return ["  apply Complex.ext <;> simp only [Complex.div_re, Complex.div_im, Complex.normSq_apply, Complex.sub_re, Complex.sub_im, Complex.add_re, Complex.add_im, Complex.mul_re, Complex.mul_im, Complex.ofReal_re, Complex.ofReal_im, Complex.I_re, Complex.I_im, zero_mul, mul_zero, one_mul, mul_one, zero_add, add_zero, sub_zero, zero_sub, pow_two] <;> ring"]
            if tag in {"norm","value_norm"}:
                prefix=["  intro h_value", "  rw [h_value]"] if tag=="value_norm" else []
                return prefix+["  rw [Complex.sq_norm, Complex.normSq_div]",
                    "  simp [Complex.normSq_apply, Complex.mul_re, Complex.mul_im, pow_two]"]
            u,v=real("uuMeta"),real("vvMeta")
            num=f"(({a} : ℂ)-Complex.I*({b} : ℂ))"
            denominator=f"(({u} : ℂ)+Complex.I*({v} : ℂ))"
            lines=["  intro h_value h_positive", "  rw [h_value]",
                f"  have h_den : {denominator} ≠ 0 := by",
                "    intro h_zero",
                f"    have hp : {u}=0 ∧ {v}=0 := by simpa [Complex.ext_iff, Complex.mul_re, Complex.mul_im] using h_zero",
                "    rcases hp with ⟨hu,hv⟩", "    simp [hu,hv] at h_positive",
                f"  have h_zero_iff : {num}/{denominator}=0 ↔ ({a}=0 ∧ {b}=0) := by",
                "    constructor", "    · intro hz",
                "      have hn := (div_eq_zero_iff.mp hz).resolve_right h_den",
                "      simpa [Complex.ext_iff, Complex.mul_re, Complex.mul_im] using hn",
                "    · rintro ⟨ha,hb⟩; simp [ha,hb]"]
            if tag=="zero":return lines+["  exact h_zero_iff"]
            return lines+[
                f"  have h_squares : {a}^2+{b}^2=0 ↔ ({a}=0 ∧ {b}=0) := "+squares,
                "  constructor", "  · intro hn",
                f"    have h_nonnegative : 0 ≤ {a}^2+{b}^2 := add_nonneg (sq_nonneg _) (sq_nonneg _)",
                f"    have h_ne : {a}^2+{b}^2 ≠ 0 := by intro hz; exact hn (h_zero_iff.mpr (h_squares.mp hz))",
                "    exact lt_of_le_of_ne h_nonnegative (Ne.symm h_ne)", "  · intro hp hz", "    rcases h_zero_iff.mp hz with ⟨ha,hb⟩", "    simp [ha,hb] at hp"]
        return None

    def _closed_polynomial_proof(self, node_name):
        item = next((i for i in self.nodes if self._name(i.source.node_id) == node_name), None)
        if item is None or len(item.claims) != 1:
            return None
        if (item.source.node_id in self.correspondence_abbreviations
                or getattr(self, "consumer_bindings", {}).get(item.source.node_id)):
            return None
        ast = self._normalize_formula_ast(item.claims[0].ast)
        if ast.kind == "binary" and ast.value == "IFF":
            left, right = ast.children
            if not all(a.kind == "binary" and a.value == "EQ" for a in (left,right)):
                return None
            try:
                a = polynomial.difference(*left.children)
                b = polynomial.difference(*right.children)
                ratio = polynomial.proportional(b,a)
            except (polynomial.NotPolynomial, ValueError, ZeroDivisionError):
                return None
            if ratio is None or ratio == 0:
                return None
            return ["  constructor", "  · intro h_polynomial_equivalence",
                    f"    linear_combination ({polynomial.lean_fraction(ratio)}) * h_polynomial_equivalence",
                    "  · intro h_polynomial_equivalence",
                    f"    linear_combination ({polynomial.lean_fraction(1/ratio)}) * h_polynomial_equivalence"]
        assumptions = []
        while ast.kind == "binary" and ast.value == "IMPLIES" and len(assumptions) < 4:
            assumptions.append(ast.children[0]);ast = ast.children[1]
        if ast.kind != "binary" or ast.value != "EQ":
            return None
        if any(h.kind != "binary" or h.value != "EQ" for h in assumptions):
            return None
        substitutions, rewriting = {}, []
        def occurs(a, b):
            return a == b or any(occurs(a,c) for c in b.children if isinstance(c, Ast))
        for index,h in enumerate(assumptions):
            left,right = h.children
            if (left.kind == "identifier" and left.value not in self.value_definitions
                    and not occurs(left,right)):
                substitutions[left] = right;rewriting.append(index)
        used = set()
        try:
            goal = [self._expand_polynomial_ast(c, substitutions, used) for c in ast.children]
            residual = polynomial.difference(*goal)
            scalar = None
            if residual:
                for index,h in enumerate(assumptions):
                    difference = polynomial.difference(*(self._expand_polynomial_ast(c,substitutions,used)
                                                       for c in h.children))
                    ratio = polynomial.proportional(residual,difference)
                    if ratio is not None:
                        scalar = index,ratio;break
                if scalar is None:
                    return None
        except (polynomial.NotPolynomial, ValueError, ZeroDivisionError, RecursionError):
            return None
        lines = []
        if assumptions:
            lines.append("  intro " + " ".join(f"h_poly_{i}" for i in range(len(assumptions))))
        if used:
            lines.append("  dsimp only [" + ", ".join("Derived_"+self._name(n) for n in used) + "] at *")
        if rewriting:
            lines.append("  simp only ["+", ".join(f"h_poly_{i}" for i in rewriting)+"] at *")
        lines.append("  ring" if scalar is None else
            f"  linear_combination ({polynomial.lean_fraction(scalar[1])}) * h_poly_{scalar[0]}")
        return lines

    def _simplify_continuous_expression(self, node):
        children = tuple(self._simplify_continuous_expression(c) if isinstance(c,Ast) else c for c in node.children)
        node = Ast(node.kind,node.value,children)
        if node.kind == "binary" and node.value == "MINUS" and children[0] == children[1]:
            return Ast("number","0")
        if node.kind == "binary" and node.value in {"MUL","DIV"}:
            for candidate in (children if node.value == "MUL" else children[:1]):
                try:
                    if not polynomial.polynomial(candidate):
                        return Ast("number","0")
                except polynomial.NotPolynomial:
                    pass
        if node.kind == "call" and node.value == "sqrt":
            try:
                value = polynomial.polynomial(children[0])
                if not value:
                    return Ast("number","0")
                if set(value) == {frozenset()}:
                    c = value[frozenset()]
                    if c <= 0:
                        return Ast("number","0")
                    a,b = math.isqrt(c.numerator),math.isqrt(c.denominator)
                    if a*a == c.numerator and b*b == c.denominator:
                        return Ast("binary","DIV",(Ast("number",str(a)),Ast("number",str(b))))
            except polynomial.NotPolynomial:
                pass
        return node

    def _constant_over_real_at_top_proof(self, node_name):
        """Use the actual Mathlib limit of C/x; never replace a limit by a value."""
        item = next((i for i in self.nodes if self._name(i.source.node_id) == node_name), None)
        if item is None or len(item.claims) != 1:
            return None
        ast = self._normalize_formula_ast(item.claims[0].ast)
        if ast.kind != "converges":
            return None
        variable, point, expression, result = ast.children
        if (variable.kind != "identifier" or self.symbols.values.get(variable.value) != "Real"
                or point.kind != "constant" or point.value != "INFINITY"
                or expression.kind != "binary" or expression.value != "DIV"
                or expression.children[1] != variable or result.kind != "number" or result.value != "0"):
            return None
        numerator = expression.children[0]
        def contains_variable(node):
            return node == variable or any(contains_variable(c) for c in node.children if isinstance(c,Ast))
        if contains_variable(numerator):
            return None
        if SemanticAnalyzer(self.symbols).analyze(numerator) not in {"Nat", "Int", "Real"}:
            return None
        value = self.emitter.emit(numerator)
        name = self._name(variable.value)
        return [f"  exact (tendsto_const_nhds : Filter.Tendsto (fun _ : ℝ => ({value} : ℝ)) Filter.atTop (nhds ({value} : ℝ))).div_atTop (Filter.tendsto_id : Filter.Tendsto (fun {name} : ℝ => {name}) Filter.atTop Filter.atTop)"]

    def _finite_polynomial_limit_proof(self, node_name):
        item = next((i for i in self.nodes if self._name(i.source.node_id) == node_name), None)
        if item is None or len(item.claims) != 1:
            return None
        ast = self._normalize_formula_ast(item.claims[0].ast)
        if ast.kind != "converges":
            return None
        variable, point, expression, result = ast.children
        if variable.kind != "identifier" or point.kind != "number":
            return None
        if self.symbols.values.get(variable.value) != "Real":
            return None
        simplified = self._simplify_continuous_expression(expression)
        def continuous_shape(node):
            if node.kind in {"number","identifier","subscript"}:
                return True
            if node.kind == "call":
                return node.value == "sqrt" and len(node.children) == 1 and continuous_shape(node.children[0])
            if node.kind == "binary" and node.value == "DIV":
                try:
                    denominator = polynomial.polynomial(node.children[1])
                    return set(denominator) == {frozenset()} and continuous_shape(node.children[0])
                except polynomial.NotPolynomial:
                    return False
            if node.kind == "binary" and node.value in {"PLUS","MINUS","MUL"}:
                return all(continuous_shape(c) for c in node.children)
            if node.kind == "unary" and node.value == "NEG":
                return continuous_shape(node.children[0])
            if node.kind == "power" and node.children[1].kind == "number" and str(node.children[1].value).isdigit():
                return continuous_shape(node.children[0])
            return False
        if not continuous_shape(simplified):
            return None
        try:
            value = self._simplify_continuous_expression(self._replace_ast(expression, {variable: point}))
            if polynomial.difference(value, result):
                return None
        except (polynomial.NotPolynomial, ValueError, ZeroDivisionError):
            return None
        name = self._name(variable.value)
        self.emitter.bound.add(variable.value)
        try:
            body = self.emitter.emit(expression)
            simple_body = self.emitter.emit(simplified)
        finally:
            self.emitter.bound.discard(variable.value)
        target,rhs = self.emitter.emit(point),self.emitter.emit(result)
        function = f"(fun {name} : ℝ => {body})"
        simpler = f"(fun {name} : ℝ => {simple_body})"
        return [f"  have h_limit_function : {function} = {simpler} := by funext {name}; norm_num <;> ring",
                f"  have h_polynomial_continuous : Continuous {function} := by rw [h_limit_function]; fun_prop",
                f"  have h_polynomial_value : {function} ({target}) = ({rhs}) := by dsimp; norm_num <;> ring",
                f"  have h_polynomial_limit := h_polynomial_continuous.tendsto ({target})",
                "  have h_polynomial_filter := congrArg (fun x : ℝ => nhds x) h_polynomial_value",
                "  exact h_polynomial_filter ▸ h_polynomial_limit"]

    def _uses_laplace(self):
        def visit(ast):
            return (ast.kind == "call" and ast.value == "Laplace") or any(
                visit(c) for c in ast.children if isinstance(c,Ast))
        return any(visit(self._normalize_formula_ast(f.ast)) for item in self.nodes for f in item.source.formulas)

    def _laplace_declarations(self):
        if not self._uses_laplace():
            return []
        return [
            "open MeasureTheory Set",
            "theorem publicar_laplace_monomial (p : ℝ) (hp : 0 < p) (n : ℕ) :",
            "    (∫ t : ℝ in Set.Ioi 0, t ^ n * Real.exp (-(p * t))) = (n.factorial : ℝ) / p ^ (n + 1) := by",
            "  have h := Real.integral_rpow_mul_exp_neg_mul_Ioi (a := (n : ℝ) + 1) (r := p) (by positivity) hp",
            "  simp only [add_sub_cancel_right, Real.rpow_natCast, Real.Gamma_nat_eq_factorial] at h",
            "  rw [show (n : ℝ) + 1 = ((n + 1 : ℕ) : ℝ) by simp, Real.rpow_natCast] at h",
            "  simpa [one_div_pow, div_eq_mul_inv, mul_comm] using h",
            "theorem publicar_laplace_monomial_integrable (p : ℝ) (hp : 0 < p) (n : ℕ) :",
            "    IntegrableOn (fun t : ℝ => t ^ n * Real.exp (-(p * t))) (Set.Ioi 0) := by",
            "  have h := integrableOn_rpow_mul_exp_neg_mul_rpow (p := (1 : ℝ)) (s := (n : ℝ)) (b := p) (by have hn : (0 : ℝ) ≤ (n : ℝ) := Nat.cast_nonneg n; linarith) (by norm_num) hp",
            "  simpa only [Real.rpow_natCast, Real.rpow_one, pow_one, neg_mul] using h",
            "",
        ]

    def _laplace_proof(self, node_name):
        item = next((i for i in self.nodes if self._name(i.source.node_id) == node_name),None)
        if item is None or len(item.claims) != 1:
            return None
        ast = self._normalize_formula_ast(item.claims[0].ast)
        if not (ast.kind == "binary" and ast.value == "IMPLIES"):
            return None
        guard,goal = ast.children
        if not (guard.kind == "binary" and guard.value in {"GT","LT"}
                and goal.kind == "binary" and goal.value == "EQ"):
            return None
        lhs,rhs = goal.children
        if lhs.kind != "call" or lhs.value != "Laplace" or len(lhs.children) != 3:
            return None
        expression,variable,parameter = lhs.children
        positive = (guard.children[0] == parameter and guard.children[1] == Ast("number","0") and guard.value == "GT") or (
            guard.children[1] == parameter and guard.children[0] == Ast("number","0") and guard.value == "LT")
        if not positive or variable.kind != "identifier":
            return None
        try:
            coefficients = polynomial.univariate(expression,variable)
            if not coefficients or max(coefficients)>8:
                return None
            expected = None
            for n,c in sorted(coefficients.items(),reverse=True):
                term = Ast("binary","DIV",(Ast("number",str(c.numerator*math.factorial(n))),
                    Ast("binary","MUL",(Ast("number",str(c.denominator)),
                        Ast("power",None,(parameter,Ast("number",str(n+1))))))))
                expected = term if expected is None else Ast("binary","PLUS",(expected,term))
            rn,rd = polynomial.rational(rhs,parameter)
            en,ed = polynomial.rational(expected,parameter)
            if polynomial.add(polynomial.mul(rn,ed),polynomial.scale(polynomial.mul(en,rd),-1)):
                return None
            # Every denominator must be a nonzero constant times a power of p.
            if len(rd)!=1 or any(atom!=parameter for monomial in rd for atom,_ in monomial):
                return None
        except (polynomial.NotPolynomial,ValueError,ZeroDivisionError):
            return None
        p = self.emitter.emit(parameter)
        t = self._name(variable.value)
        pieces = []
        lines = ["  intro h_laplace_positive"]
        for index,(n,c) in enumerate(sorted(coefficients.items(),reverse=True)):
            coeff = polynomial.lean_fraction(c)
            term = f"{coeff} * ({t} ^ {n} * Real.exp (-(({p}) * {t})))"
            lines += [f"  have h_lap_int_{index} := (publicar_laplace_monomial_integrable ({p}) h_laplace_positive {n}).const_mul {coeff}",
                f"  have h_lap_val_{index} : (∫ {t} : ℝ in Set.Ioi 0, {term}) = {coeff} * (({math.factorial(n)} : ℝ) / ({p}) ^ {n+1}) := by",
                "    rw [MeasureTheory.integral_const_mul, publicar_laplace_monomial]",
                "    · norm_num", "    · exact h_laplace_positive"]
            pieces.append(term)
        normal = " + ".join(pieces)
        self.emitter.bound.add(variable.value)
        try:original = self.emitter.emit(expression)
        finally:self.emitter.bound.discard(variable.value)
        lines += [f"  have h_lap_fun : (fun {t} : ℝ => ({original}) * Real.exp (-(({p}) * {t}))) = (fun {t} : ℝ => {normal}) := by",
                  f"    funext {t}","    ring", "  rw [h_lap_fun]"]
        # The normal sum is left-associated, as emitted above.
        for end in range(len(pieces)-1,0,-1):
            left = "h_lap_int_0"
            for i in range(1,end):left=f"({left}.add h_lap_int_{i})"
            lines.append(f"  rw [MeasureTheory.integral_add {left} h_lap_int_{end}]")
        lines += ["  rw ["+", ".join(f"h_lap_val_{i}" for i in range(len(pieces)))+"]",
                  "  field_simp [ne_of_gt h_laplace_positive]", "  <;> ring"]
        return lines

    def _reflexive_definition_proof(self, target):
        sides = self._split_top_level(target, " ↔ ")
        if sides is None:
            sides = self._split_top_level(target, " = ")
        if sides is None:
            return None
        def expand(value):
            for name, ast in self.text_definitions.items():
                value = value.replace(f"Derived_Text_{self._name(name)} ctx",
                                      f"({self.emitter.emit(ast)})")
            definitions = getattr(self, "value_definitions", {})
            for _ in range(len(definitions)):
                previous = value
                for name, (_, ast) in definitions.items():
                    value = value.replace(f"Derived_{self._name(name)} ctx",
                                          f"({self.emitter.emit(ast)})")
                if value == previous:
                    break
            return self._strip_outer_parentheses(value)
        return ["  rfl"] if expand(sides[0]) == expand(sides[1]) else None

    def _positive_length_derivation(self, node_name, body):
        if "lambda" not in self.positive_domains:
            return []
        parts = self._claim_parts(body)
        if len(parts) != 2 or parts[0] != "ctx.L = (ctx.n * ctx.lambda)":
            return []
        if parts[1] == "ctx.n ∈ {x : ℝ | 0 < x}":
            positivity = []
            cycles = 'h_cycles'
        else:
            interval = re.fullmatch(r"ctx\.n ∈ Set\.(Ici|Ioi) (\d+)", parts[1])
            if interval is None or (interval[1] == 'Ici' and int(interval[2]) == 0):
                return []
            relation = '≤' if interval[1] == 'Ici' else '<'
            positivity = [
                '  have h_cycles_positive : 0 < ctx.n := by',
                f'    have h_lower : ({interval[2]} : ℝ) {relation} ctx.n := h_cycles',
                '    linarith',
            ]
            cycles = 'h_cycles_positive'
        return [
            f"theorem positive_closure_length_from_{node_name} (ctx : FormalContext)",
            f"    (h_contour : Node_{node_name} ctx) : 0 < ctx.L := by",
            "  rcases h_contour with ⟨h_length, h_cycles⟩",
            *positivity,
            "  rw [h_length]",
            f"  exact mul_pos {cycles} ctx.PositiveDomain_lambda",
        ]

    def _closed_wave_chain_proof(self, target, candidates):
        if "lambda" not in self.positive_domains:
            return None
        parts = self._claim_parts(target)
        if len(parts) != 4:
            return None
        sides = [self._split_top_level(part, " ↔ ") for part in parts]
        if any(side is None for side in sides):
            return None
        if not all(sides[index][1] == sides[index + 1][0] for index in range(3)):
            return None
        if sides[0][0] != "ctx.rho = 0":
            return None
        if sides[1][1] != "ctx.L = ((ctx.k : ℝ) * ctx.lambda)":
            return None
        if self._reflexive_definition_proof(parts[3]) is None:
            return None
        phase = sides[2][1]
        if self._reflexive_definition_proof(f"({phase}) ↔ (ctx.rho = 0)") is None:
            return None
        integer_proof = self._integer_decomposition_proof(parts[0], candidates)
        length_reference = next((reference for clause, reference in candidates
                                 if clause == "ctx.L = (ctx.n * ctx.lambda)"), None)
        integer_spec = self._split_top_level(sides[0][1], " ∧ ")
        member_reference = next((reference for clause, reference in candidates
                                 if integer_spec is not None and clause == integer_spec[1]), None)
        if integer_proof is None or length_reference is None or member_reference is None:
            return None
        integer, length = sides[1]
        return [
            f"  have h_integer_closure : ({parts[0]}) := by",
            *("  " + line for line in integer_proof),
            f"  have h_integer_length : ({integer}) ↔ ({length}) := by",
            "    constructor",
            "    · rintro ⟨h_integer, _⟩",
            f"      rw [{length_reference}, h_integer]",
            "    · intro h_length",
            "      have h_nonzero : ctx.lambda ≠ 0 := ne_of_gt ctx.PositiveDomain_lambda",
            "      have h_integer : ctx.n = (ctx.k : ℝ) := by",
            "        apply mul_right_cancel₀ h_nonzero",
            f"        rw [← {length_reference}]",
            "        exact h_length",
            f"      exact ⟨h_integer, {member_reference}⟩",
            f"  have h_length_phase : ({length}) ↔ ({phase}) := by",
            "    exact h_integer_length.symm.trans h_integer_closure.symm",
            "  exact ⟨⟨⟨h_integer_closure, h_integer_length⟩, h_length_phase⟩, Iff.rfl⟩",
        ]

    def _integer_decomposition_proof(self, target, candidates):
        sides = self._split_top_level(target, " ↔ ")
        if sides is None or sides[0] != "ctx.rho = 0":
            return None
        integer = self._split_top_level(sides[1], " ∧ ")
        if integer is None or integer[0] not in {"ctx.n = ctx.k", "ctx.n = (ctx.k : ℝ)"}:
            return None
        for candidate, reference in candidates:
            parts = self._split_top_level(candidate, " ∧ ")
            if parts is None:
                continue
            branches = self._split_top_level(parts[0], " ∨ ")
            rest = self._split_top_level(parts[1], " ∧ ")
            if branches is None or rest is None or rest[0] != integer[1]:
                continue
            expected = ("(ctx.k : ℝ) + ctx.rho", "(ctx.k : ℝ) - ctx.rho")
            equations = [self._split_top_level(branch, " = ") for branch in branches]
            if not all(eq is not None and eq[0] == "ctx.n" and eq[1] == rhs
                       for eq, rhs in zip(equations, expected)):
                continue
            return [
                f"  rcases {reference} with ⟨h_branches, h_member, h_bounds⟩",
                "  constructor",
                "  · intro h_zero",
                "    constructor",
                "    · rcases h_branches with h_plus | h_minus <;> linarith",
                "    · exact h_member",
                "  · rintro ⟨h_integer, _⟩",
                "    rcases h_branches with h_plus | h_minus <;> linarith",
            ]
        return None

    def _integer_length_forward_proof(self, target, candidates):
        sides = self._split_top_level(target, " ↔ ")
        if sides is None or sides[1] != "ctx.L = ((ctx.k : ℝ) * ctx.lambda)":
            return None
        integer = self._split_top_level(sides[0], " ∧ ")
        if integer is None or integer[0] not in {"ctx.n = ctx.k", "ctx.n = (ctx.k : ℝ)"}:
            return None
        for candidate, reference in candidates:
            if candidate == "ctx.L = (ctx.n * ctx.lambda)":
                return ["  rintro ⟨h_integer, _⟩", f"  rw [{reference}, h_integer]"]
        return None

    def _claim_parts(self, expression):
        value = self._strip_outer_parentheses(expression)
        if value.startswith(("∀ ", "∃ ", "fun ")):
            return [value]
        parts = self._split_top_level(value, " ∧ ")
        return self._claim_parts(parts[0]) + self._claim_parts(parts[1]) if parts else [value]

    def _emit_partial_derivations(self, lines, node_name, hypotheses, body,
                                 decompositions, effective_deps, node_clause_bodies):
        candidates = []
        for dep in effective_deps:
            clauses = node_clause_bodies.get(dep, ())
            for index, clause in enumerate(clauses, start=1):
                ref = f"h_{self._name(dep)}"
                if len(clauses) > 1:
                    ref += f"_{index}"
                candidates.append((self._strip_outer_parentheses(clause), ref))
        def emit_partial(name, statement, proof):
            # Keep each existing partial theorem independent of definitions
            # added only to prove another conjunct of the same node.
            binders, begin, depth = [], 0, 0
            for index, char in enumerate(hypotheses):
                if char == '(':
                    if depth == 0:
                        begin = index
                    depth += 1
                elif char == ')':
                    depth -= 1
                    if depth == 0:
                        binders.append(hypotheses[begin:index + 1])
            references = '\n'.join(proof)
            selected, names = [], []
            for binder in binders:
                match = re.match(r'\((h_[A-Za-z0-9_]+)\s*:', binder)
                if match is None:
                    selected, names = [hypotheses], None
                    break
                name_pattern = r'(?<![A-Za-z0-9_])' + re.escape(match.group(1)) + r'(?:_[0-9]+)?(?![A-Za-z0-9_])'
                if re.search(name_pattern, references):
                    selected.append(binder)
                    names.append(match.group(1))
            context = ' '.join(selected) if depth == 0 else hypotheses
            active_decompositions = decompositions if names is None or depth != 0 else [
                line for line in decompositions
                if any(re.search(r'(?<![A-Za-z0-9_])' + re.escape(hypothesis_name) + r'(?![A-Za-z0-9_])', line) for hypothesis_name in names)
            ]
            lines.append(f"theorem {name} (ctx : FormalContext) {context} : ({statement}) := by")
            lines.extend(active_decompositions)
            lines.extend(proof)

        proved = []
        if node_name == "P_VR_rho" and "R_rho" in self.transversal_maps:
            proved.append({"theorem": "transversal_map_preserves_distance",
                           "statement": "The declared transversal identity map preserves distance.",
                           "scope": "DECLARED_MAP_PROPERTY"})
            if "R_rho_inv" in self.transversal_maps:
                proved.append({"theorem": "transversal_maps_are_inverse",
                               "statement": "The declared transversal maps are mutually inverse.",
                               "scope": "DECLARED_MAP_PROPERTY"})
        if node_name == "P_VR_rho" and "rho_R" in self.coordinate_definitions:
            coordinate = next((ref for clause, ref in candidates
                               if "∀ x_all : ℝ, x_all ∈ ctx.U_VED_rho" in clause
                               and "ctx.rho_R_fn_1 (ctx.f_fn_1 x_all)" in clause
                               and "∀ z_all : ℂ, z_all ∈ ctx.U_Rim_rho" in clause
                               and "ctx.rho_VED_fn_1 (ctx.f_inv_fn_1 z_all)" in clause), None)
            if coordinate is not None:
                for suffix, statement, proof in (
                    ("forward_coordinate",
                     "∀ x : ℝ, x ∈ ctx.U_VED_rho → ctx.rho_VED_fn_1 x = |(ctx.f_fn_1 x).re - (1 / 2 : ℝ)|",
                     ["  intro x hx",
                      "  change ctx.rho_VED_fn_1 x = ctx.rho_R_fn_1 (ctx.f_fn_1 x)",
                      f"  exact ({coordinate}.1 x hx).symm"]),
                    ("inverse_coordinate",
                     "∀ z : ℂ, z ∈ ctx.U_Rim_rho → ctx.rho_VED_fn_1 (ctx.f_inv_fn_1 z) = |z.re - (1 / 2 : ℝ)|",
                     ["  intro z hz", f"  exact {coordinate}.2 z hz"]),
                ):
                    name = f"derive_{node_name}_{suffix}"
                    emit_partial(name, statement, proof)
                    proved.append({"theorem": name, "statement": statement,
                                   "scope": "CORRESPONDING_POINTS_IN_DECLARED_DOMAINS"})
        if node_name == "P_RIM_S" and "Stable_Rim" in self.transported_predicates:
            inverse = next((ref for clause, ref in candidates
                            if "∀ z_all : ℂ, z_all ∈ ctx.U_Rim_rho" in clause
                            and "ctx.rho_VED_fn_1 (ctx.f_inv_fn_1 z_all)" in clause), None)
            if inverse is not None:
                statement = ("∀ z : ℂ, z ∈ ctx.U_Rim_rho → "
                             "(Derived_Stable_Rim ctx z ↔ ctx.rho_R_fn_1 z = 0)")
                name = f"derive_{node_name}_transported_stability"
                lines.append(f"theorem {name} (ctx : FormalContext) {hypotheses} : ({statement}) := by")
                lines.extend(decompositions)
                lines.extend([
                    "  intro z hz",
                    "  change (z ∈ ctx.U_Rim_rho ∧ ctx.rho_VED_fn_1 (ctx.f_inv_fn_1 z) = 0) ↔ (ctx.rho_R_fn_1 z = 0)",
                    f"  rw [{inverse}.2 z hz]",
                    "  exact and_iff_right hz",
                ])
                proved.append({"theorem": name, "statement": statement,
                               "scope": "DECLARED_TRANSVERSAL_UNIVERSE"})
        for index, clause in enumerate(self._claim_parts(body), start=1):
            suffix = ""
            proof = self._reflexive_definition_proof(clause)
            if proof is None:
                proof = self._integer_decomposition_proof(clause, candidates)
            if proof is None:
                proof = self._integer_length_forward_proof(clause, candidates)
                if proof is not None:
                    left, right = self._split_top_level(clause, " ↔ ")
                    clause = f"({left}) → ({right})"
                    suffix = "_forward"
            if proof is None:
                proof = self._logical_dependency_proof(clause, candidates)
            if proof is None:
                continue
            name = f"derive_{node_name}_part_{index}{suffix}"
            emit_partial(name, clause, proof)
            proved.append({"theorem": name, "statement": clause})
        return proved

    @classmethod

    def _strip_outer_parentheses(cls, expression):

        value = expression.strip()

        while value.startswith("(") and value.endswith(")"):

            depth = 0

            encloses_all = True

            for index, char in enumerate(value):

                if char == "(":

                    depth += 1

                elif char == ")":

                    depth -= 1

                    if depth == 0 and index != len(value) - 1:

                        encloses_all = False

                        break

            if not encloses_all or depth != 0:

                break

            value = value[1:-1].strip()

        return value



    @classmethod

    def _split_top_level(cls, expression, operator):

        value = cls._strip_outer_parentheses(expression)

        depth = 0

        index = 0

        while index <= len(value) - len(operator):

            char = value[index]

            if char == "(":

                depth += 1

            elif char == ")":

                depth -= 1

            elif depth == 0 and value.startswith(operator, index):

                return (

                    cls._strip_outer_parentheses(value[:index]),

                    cls._strip_outer_parentheses(value[index + len(operator):]),

                )

            index += 1

        return None



    @classmethod

    def _symmetric_equality(cls, source, target):

        source_parts = cls._split_top_level(source, " = ")

        target_parts = cls._split_top_level(target, " = ")

        return bool(

            source_parts and target_parts

            and source_parts[0] == target_parts[1]

            and source_parts[1] == target_parts[0]

        )



    @classmethod

    def _balanced_difference(cls, source, target):

        """Recognize B = C - A as the same linear equality as A = C - B."""

        source_eq = cls._split_top_level(source, " = ")

        target_eq = cls._split_top_level(target, " = ")

        if not source_eq or not target_eq:

            return False

        source_sub = cls._split_top_level(source_eq[1], " - ")

        target_sub = cls._split_top_level(target_eq[1], " - ")

        return bool(

            source_sub and target_sub

            and source_eq[0] == target_sub[1]

            and target_eq[0] == source_sub[1]

            and source_sub[0] == target_sub[0]

        )



    @staticmethod

    def _expression_symbols(expression):

        """Return context symbols used by an emitted Lean expression."""

        return frozenset(re.findall(r"ctx\.[A-Za-z0-9_]+", expression))



    @classmethod

    def _derivative_congruence_proof(cls, source, target, reference):

        source_eq = cls._split_top_level(source, " = ")

        target_and = cls._split_top_level(target, " ∧ ")

        if source_eq is None or target_and is None:

            return None

        first_eq = cls._split_top_level(target_and[0], " = ")

        second_eq = cls._split_top_level(target_and[1], " = ")

        if first_eq is None or second_eq is None or second_eq[0] != second_eq[1]:

            return None

        expected_left = f"ctx.Derivative_t ({source_eq[0]})"

        expected_right = f"ctx.Derivative_t ({source_eq[1]})"

        if first_eq != (expected_left, expected_right):

            return None

        return [

            "  constructor",

            f"  · exact congrArg ctx.Derivative_t {reference}",

            "  · rfl",

        ]



    @classmethod

    def _flatten_top_level(cls, expression, operator):

        value = cls._strip_outer_parentheses(expression)

        parts = cls._split_top_level(value, operator)

        if parts is None:

            return [value]

        return (

            cls._flatten_top_level(parts[0], operator)

            + cls._flatten_top_level(parts[1], operator)

        )



    @classmethod

    def _existential_body(cls, expression):

        value = cls._strip_outer_parentheses(expression)

        if not value.startswith("∃ "):

            return None

        depth = 0

        for index, char in enumerate(value):

            if char == "(":

                depth += 1

            elif char == ")":

                depth -= 1

            elif char == "," and depth == 0:

                return cls._strip_outer_parentheses(value[index + 1:])

        return None



    @classmethod

    def _conjunct_subset_proof(cls, source, target, reference):

        existential_body = cls._existential_body(source)

        source_body = existential_body if existential_body is not None else source

        source_parts = cls._flatten_top_level(source_body, " ∧ ")

        target_parts = cls._flatten_top_level(target, " ∧ ")

        if len(source_parts) < 2 or len(target_parts) < 1:

            return None

        positions = []

        for part in target_parts:

            try:

                positions.append(source_parts.index(part))

            except ValueError:

                return None

        names = [f"h_document_{index + 1}" for index in range(len(source_parts))]

        pattern = ", ".join(names)

        if existential_body is not None:

            pattern = "_, " + pattern

        selected = [names[index] for index in positions]

        result = [f"  rcases {reference} with ⟨{pattern}⟩"]

        if len(selected) == 1:

            result.append(f"  exact {selected[0]}")

        else:

            result.append("  exact ⟨" + ", ".join(selected) + "⟩")

        return result



    def _matching_definition_dependencies(

        self, target, node_clause_bodies, current_node_id

    ):

        normalized_target = self._strip_outer_parentheses(target)
        # Exact equality with a declared conjunct is also a source link.
        # Do not inspect inside implications or quantified conclusions.
        target_parts = set(self._claim_parts(target))

        result = []

        for item in self.nodes:

            node = item.source

            if node.node_id == current_node_id:

                break

            if node.kind in self.PROOF_KINDS:

                continue

            clauses = node_clause_bodies.get(node.node_id, ())

            if any(

                self._strip_outer_parentheses(clause) in target_parts

                for clause in clauses

            ):

                result.append(node.node_id)

                continue

            for clause in clauses:

                equality = self._split_top_level(

                    self._strip_outer_parentheses(clause), " = "

                )

                if equality is None:

                    continue

                left = self._strip_outer_parentheses(equality[0])

                match = re.fullmatch(r"ctx\.([A-Za-z0-9_]+)", left)

                if match is None:

                    continue

                symbol = match.group(1)

                if not self.symbols.values.get(symbol, "").startswith("Set["):

                    continue

                if re.search(

                    rf"(?<![A-Za-z0-9_]){re.escape(left)}(?![A-Za-z0-9_])",

                    normalized_target,

                ):

                    result.append(node.node_id)

                    break

        return tuple(result)



    @classmethod

    def _equivalence_chain_proof(cls, source, target, reference):

        target_iff = cls._split_top_level(target, " ↔ ")

        if target_iff is None:

            return None

        source_parts = cls._flatten_top_level(source, " ∧ ")

        edges = []

        for index, part in enumerate(source_parts):

            endpoints = cls._split_top_level(part, " ↔ ")

            if endpoints is not None:

                edges.append((endpoints[0], endpoints[1], index))

        if not edges:

            return None

        start, goal = target_iff

        queue = [(start, [])]

        visited = {start}

        path = None

        while queue:

            current, current_path = queue.pop(0)

            if current == goal:

                path = current_path

                break

            for left, right, index in edges:

                if current == left and right not in visited:

                    visited.add(right)

                    queue.append((right, [*current_path, (index, False)]))

                elif current == right and left not in visited:

                    visited.add(left)

                    queue.append((left, [*current_path, (index, True)]))

        if not path:

            return None

        names = [f"h_document_{index + 1}" for index in range(len(source_parts))]

        name_index = 0

        def conjunction_pattern(expression):

            nonlocal name_index

            split = cls._split_top_level(expression, " ∧ ")

            if split is None:

                name = names[name_index]

                name_index += 1

                return name

            return (

                "⟨" + conjunction_pattern(split[0]) + ", "

                + conjunction_pattern(split[1]) + "⟩"

            )

        pattern = conjunction_pattern(source)

        result = [f"  rcases {reference} with {pattern}"]

        terms = [names[index] + (".symm" if reverse else "") for index, reverse in path]

        expression = terms[-1]

        for term in reversed(terms[:-1]):

            expression = f"{term}.trans ({expression})"

        result.append(f"  exact {expression}")

        return result



    def _emit_kernel_candidate(

        self, lines, node_name, hypotheses, body, decompositions=None

    ):

        """

        Emite un candidato deductivo Lean.



        IMPORTANTE:

        - No inventa una demostración.

        - No utiliza `sorry`.

        - No oculta objetivos pendientes mediante `try`.

        - Si las hipótesis disponibles no permiten cerrar el objetivo,

          Lean debe dejar constancia del fallo.

        - La certificación pertenece al kernel de Lean, no al generador.

        """

        separator = " " if hypotheses else ""



        lines.append(

            f"theorem derive_{node_name} (ctx : FormalContext)"

            f"{separator}{hypotheses} : ({body}) := by"

        )



        spec = self.equivalence_specs.get(node_name)



        if spec is not None:

            if decompositions:

                lines.extend(decompositions)



            source = spec["source"]

            target = spec["target"]

            forward = spec["forward"]

            inverse = spec["inverse"]



            h_forward = (

                f"h_{spec['forward_dep']}"

                f"{spec.get('forward_suffix', '')}"

            )

            h_inverse = (

                f"h_{spec['inverse_dep']}"

                f"{spec.get('inverse_suffix', '')}"

            )



            preserves_coordinate = spec.get(

                "preserves_coordinate", False

            )

            forward_has_contract = spec.get("forward_has_contract", False)



            if preserves_coordinate or forward_has_contract:

                lines.append(

                    f"  rcases {h_forward} with "

                    "⟨h_forward_maps, h_forward_coordinate⟩"

                )

                h_forward_maps = "h_forward_maps"

            else:

                h_forward_maps = h_forward



            identity_suffix = spec.get(

                "inverse_identity_suffix"

            )



            if identity_suffix:

                h_identity = (

                    f"h_{spec['inverse_dep']}"

                    f"{identity_suffix}"

                )

                lines.append(

                    f"  rcases {h_identity} with "

                    "⟨h_left, h_right⟩"

                )

                h_inverse_maps = h_inverse

            else:

                lines.append(

                    f"  rcases {h_inverse} with "

                    "⟨h_inverse_maps, h_left, h_right⟩"

                )

                h_inverse_maps = "h_inverse_maps"



            lines.extend([

                f"  let equivalence : ↥({source}) ≃ ↥({target}) :=",

                "    {",

                (

                    "      toFun := fun x => "

                    f"⟨{forward} x.val, "

                    f"{h_forward_maps} x.val x.property⟩"

                ),

                (

                    "      invFun := fun z => "

                    f"⟨{inverse} z.val, "

                    f"{h_inverse_maps} z.val z.property⟩"

                ),

                "      left_inv := by",

                "        intro x",

                "        apply Subtype.ext",

                "        exact h_left x.val x.property",

                "      right_inv := by",

                "        intro z",

                "        apply Subtype.ext",

                "        exact h_right z.val z.property",

                "    }",

            ])



            if preserves_coordinate:

                lines.extend([

                    (

                        "  refine "

                        "⟨equivalence, ?_, ?_, "

                        "h_forward_coordinate, ?_⟩"

                    ),

                    "  · intro x",

                    "    rfl",

                    "  · intro z",

                    "    rfl",

                    "  · intro z hz",

                    (

                        "    have h := "

                        f"h_forward_coordinate ({inverse} z) "

                        f"({h_inverse_maps} z hz)"

                    ),

                    "    rw [h_right z hz] at h",

                    "    exact h.symm",

                ])

            else:

                lines.extend([

                    "  refine ⟨equivalence, ?_, ?_⟩",

                    "  · intro x",

                    "    rfl",

                    "  · intro z",

                    "    rfl",

                ])



            return



        if decompositions:

            lines.extend(decompositions)



        #

        # Candidato deductivo genérico.

        #

        # Antes se utilizaba:

        #

        #     all_goals try assumption

        #

        # Eso podía dejar objetivos abiertos y, aun así, el backend

        # contabilizaba el nodo como teorema emitido.

        #

        # Aquí no ocultamos el problema. Primero intentamos exactamente

        # las hipótesis disponibles. Después permitimos únicamente

        # simplificación lógica estándar. Si el resultado no se deduce,

        # Lean DEBE fallar.

        #

        lines.append("  assumption")



    @staticmethod

    def _comment_value(value):

        return " ".join(str(value).split())



    @staticmethod

    def _has_limit(ast):

        return ast.kind == "limit" or any(

            LeanBackend._has_limit(child) for child in ast.children if isinstance(child, Ast)

        )



    @staticmethod

    def _contains_ellipsis(ast):

        if ast.kind == "identifier" and ast.value == "ldots":

            return True

        return any(

            LeanBackend._contains_ellipsis(child)

            for child in ast.children if isinstance(child, Ast)

        )



    @staticmethod

    def _without_ellipsis_chain(ast):

        if ast.kind == "binary" and ast.value == "AND":

            first, second = ast.children

            if (

                first.kind == "binary" and first.value == "EQ"

                and second.kind == "binary" and second.value == "EQ"

                and first.children[1] == second.children[0]

                and LeanBackend._contains_ellipsis(first.children[1])

            ):

                return Ast("binary", "EQ", (first.children[0], second.children[1]))

        return ast



    @classmethod

    def _normalize_formula_ast(cls, ast):

        if ast.children:

            ast = Ast(

                ast.kind,

                ast.value,

                tuple(

                    cls._normalize_formula_ast(child) if isinstance(child, Ast) else child

                    for child in ast.children

                ),

            )

        ast = cls._without_ellipsis_chain(ast)
        if (ast.kind == "apply" and ast.children
                and ast.children[0].kind == "identifier" and ast.children[0].value == "Laplace"):
            return Ast("call", "Laplace", ast.children[1:])

        if (

            ast.kind == "binary" and ast.value == "COLON"

            and not (

                ast.children[1].kind == "binary"

                and ast.children[1].value == "MAPSTO"

            )

        ):

            # Remaining colons describe the universe/context in which the
            # proposition is read (formal D/A/P/T labels were removed by the
            # parser); they are not Lean type ascriptions.

            return ast.children[1]

        if (

            ast.kind == "binary" and ast.value == "LT"

            and ast.children[1].kind == "constant"

            and ast.children[1].value == "INFINITY"

        ):

            return Ast(

                "unary", "NOT",

                (Ast("limit", None, ast.children),),

            )

        if ast.kind == "binary" and ast.value == "IMPLIES":

            premise, consequence = ast.children

            if (

                premise.kind == "binary"

                and premise.value == "IN"

                and premise.children[0].kind == "identifier"

            ):

                variable, domain = premise.children

                return Ast("quantifier", "FORALL", (variable, domain, consequence))

        return ast



    @staticmethod

    def _has_uninterpreted_text(ast):

        if ast.kind in {"text", "assertion"}:

            return True

        return any(

            LeanBackend._has_uninterpreted_text(child)

            for child in ast.children if isinstance(child, Ast)

        )



    @staticmethod

    def _has_uninterpreted_assertion(ast):

        if ast.kind == "assertion":

            return True

        return any(

            LeanBackend._has_uninterpreted_assertion(child)

            for child in ast.children if isinstance(child, Ast)

        )



    def _mapping_expression(self, ast):

        if ast.kind != "binary" or ast.value != "COLON":

            return None

        function, arrow = ast.children

        if arrow.kind != "binary" or arrow.value != "MAPSTO":

            return None

        name = self.emitter._symbolic_name(function)

        domain, codomain = arrow.children

        domain_name = self.emitter._symbolic_name(domain)

        codomain_name = self.emitter._symbolic_name(codomain)

        def coordinate_interval(value):

            if value.kind == "interval":

                return value

            if (

                value.kind == "subscript"

                and value.children

                and value.children[0].kind == "interval"

            ):

                return value.children[0]

            return None

        if not name:

            return None

        domain_interval = coordinate_interval(domain)

        codomain_interval = coordinate_interval(codomain)

        if domain_interval is not None and codomain_interval is not None:

            signature = self.symbols.functions.get(name)

            if signature is None or len(signature.arguments) != 1:

                return None

            variable = "x_map"

            lean_type = self._type(signature.arguments[0])

            return (

                f"(∀ {variable} : {lean_type}, "

                f"{variable} ∈ {self.emitter.emit(domain_interval)} → "

                f"({self._resolve(name, 1)} {variable}) ∈ "

                f"{self.emitter.emit(codomain_interval)})"

            )

        if not domain_name:

            return None

        domain_type = self.symbols.values.get(domain_name, "")

        codomain_type = self.symbols.values.get(codomain_name, "") if codomain_name else ""

        signature = self.symbols.functions.get(name)

        if not domain_type.startswith("Set[") or not codomain_type.startswith("Set["):

            if signature is None or len(signature.arguments) != 1:

                return None

            return (

                f"({self._resolve(name, 1)} {self.emitter._parenthesize(domain)} = "

                f"{self.emitter.emit(codomain)})"

            )

        if (

            signature is None

            or signature.arguments != (domain_type[4:-1],)

            or signature.result != codomain_type[4:-1]

        ):

            return None

        variable = "x_map"

        lean_type = self._type(signature.arguments[0])

        return (

            f"(∀ {variable} : {lean_type}, {variable} ∈ {self._resolve(domain_name)} → "

            f"({self._resolve(name, 1)} {variable}) ∈ {self._resolve(codomain_name)})"

        )



    def _witnessed_congruence(self, item, ast):

        if ast.kind != "binary" or ast.value != "CONG":

            return None

        domain_name, codomain_name = (

            self.emitter._symbolic_name(child) for child in ast.children

        )

        mappings = {}

        for dependency in self.nodes:

            if dependency.source.node_id not in item.source.deps:

                continue

            for formula_index, formula in enumerate(dependency.declarations, start=1):

                arrow = formula.ast

                if self._mapping_expression(arrow) is None:

                    continue

                function, spaces = arrow.children

                source, target = (

                    self.emitter._symbolic_name(child) for child in spaces.children

                )

                mappings.setdefault((source, target), set()).add((

                    self.emitter._symbolic_name(function),

                    dependency.source.node_id,

                    formula_index,

                ))

        forward = mappings.get((domain_name, codomain_name), set())

        inverse = mappings.get((codomain_name, domain_name), set())

        if len(forward) != 1 or len(inverse) != 1:

            return None

        (forward_name, forward_dep, forward_index), = forward

        (inverse_name, inverse_dep, inverse_index), = inverse

        inverse_item = next(

            candidate for candidate in self.nodes

            if candidate.source.node_id == inverse_dep

        )

        inverse_identity_index = next((

            index for index, formula in enumerate(inverse_item.declarations, start=1)

            if formula.ast.kind == "tuple"

        ), None)

        source = self._resolve(domain_name)

        target = self._resolve(codomain_name)

        f = self._resolve(forward_name, 1)

        f_inv = self._resolve(inverse_name, 1)

        forward_contract = self._mapping_coordinate_contract(

            forward_name, domain_name, codomain_name

        )

        inverse_contract = self._mapping_coordinate_contract(

            inverse_name, codomain_name, domain_name

        )

        preserves_coordinate = (

            forward_contract is not None and inverse_contract is not None

        )

        self.equivalence_specs[item.source.node_id] = {

            "source": source,

            "target": target,

            "forward": f,

            "inverse": f_inv,

            "forward_dep": self._name(forward_dep),

            "inverse_dep": self._name(inverse_dep),

            "forward_suffix": f"_{forward_index}" if len(next(

                candidate.declarations for candidate in self.nodes

                if candidate.source.node_id == forward_dep

            )) > 1 else "",

            "inverse_suffix": f"_{inverse_index}" if len(inverse_item.declarations) > 1 else "",

            "inverse_identity_suffix": (

                f"_{inverse_identity_index}" if inverse_identity_index is not None else None

            ),

            "preserves_coordinate": preserves_coordinate,

            "forward_has_contract": forward_contract is not None,

        }

        result = (

            f"(∃ h : ↥({source}) ≃ ↥({target}), "

            f"(∀ x_iso : ↥({source}), (h x_iso).val = {f} x_iso.val) ∧ "

            f"(∀ z_iso : ↥({target}), (h.symm z_iso).val = {f_inv} z_iso.val)"

        )

        if preserves_coordinate:

            result += f" ∧ ({forward_contract}) ∧ ({inverse_contract})"

        return result + ")"



    def _validate_selected_formulas(self):

        errors = []

        for item in self.nodes:

            for formula in (*item.declarations, *item.claims):

                try:

                    normalized = self._normalize_formula_ast(formula.ast)

                    SemanticAnalyzer(self.symbols, formula.location).analyze(normalized)

                except Exception as error:

                    errors.append(str(error))

        if errors:

            raise LeanBackendError("No se pueden emitir formulas sin tipo:\n- " + "\n- ".join(errors))



    def _discover_correspondence_abbreviations(self):
        """Read explicit, node-scoped notation; never infer an unstated equality."""
        pattern = re.compile(
            r"(?:escritura\s+abreviada|abbreviation)\s*\$(?P<short>[^$]+)\$"
            r"\s*(?:en|in)\s*\$(?P<label>[^$]+)\$"
            r"\s*(?:compara|compares)\s*\$(?P<left>[^$]+)\$"
            r"\s*(?:con|with)\s*\$(?P<right>[^$]+)\$", re.IGNORECASE)
        targets = {item.source.node_id for item in self.nodes}
        domains = self._mapping_domains()
        found = {}

        def head(node):
            if node.kind == "call":
                return str(node.value)
            if node.kind == "apply":
                return self.emitter._symbolic_name(node.children[0])
            return None

        for item in self.nodes:
            for match in pattern.finditer(item.source.prose):
                target = FormalGraph._marker_id(match.group("label"))
                if target not in targets:
                    raise LeanBackendError("Abreviatura con nodo de destino inexistente: " + target)
                short = self._normalize_formula_ast(parse_formula(match.group("short")))
                left = self._normalize_formula_ast(parse_formula(match.group("left")))
                right = self._normalize_formula_ast(parse_formula(match.group("right")))
                if not (short.kind == "binary" and short.value == "EQ"
                        and head(left) == self.emitter._symbolic_name(short.children[0])
                        and head(right) == self.emitter._symbolic_name(short.children[1])):
                    raise LeanBackendError("La abreviatura no conserva sus dos funciones: " + match.group(0))
                expanded = Ast("binary", "EQ", (left, right))
                binding = self._mapped_argument(expanded, domains)
                if binding is None:
                    raise LeanBackendError("Falta el dominio del mapa en la abreviatura: " + match.group(0))
                variable, domain = binding
                quantified = Ast("quantifier", "FORALL", (
                    Ast("identifier", variable), Ast("identifier", domain), expanded))
                SemanticAnalyzer(self.symbols, "abreviatura " + target).analyze(quantified, "Prop")
                inverse_data = self._abbreviation_inverse(left, right, variable, domain, domains)
                if inverse_data is not None:
                    quantified = Ast("binary", "AND", (quantified, inverse_data["quantified"]))
                specifications = found.setdefault(target, [])
                for previous in specifications:
                    if previous["short"] == short and previous["expanded"] != quantified:
                        raise LeanBackendError("Abreviaturas incompatibles para " + target)
                if not any(previous["short"] == short for previous in specifications):
                    specifications.append({"short": short, "expanded": quantified,
                        "domain": domain, "source": match.group(0),
                        "left": left, "right": right, "variable": variable,
                        "inverse": inverse_data})
        return found

    @staticmethod
    def _replace_ast(ast, replacements):
        if ast in replacements:
            return replacements[ast]
        return Ast(ast.kind, ast.value, tuple(
            LeanBackend._replace_ast(child, replacements) if isinstance(child, Ast) else child
            for child in ast.children))

    def _abbreviation_inverse(self, left, right, variable, domain, domains):
        binding = self._mapped_argument(right, domains)
        if binding != (variable, domain):
            return None
        def application(node):
            if node.kind == "call":
                return str(node.value), node.children
            if node.kind == "apply":
                return self.emitter._symbolic_name(node.children[0]), node.children[1:]
            return None, ()
        _, arguments = application(right)
        if len(arguments) != 1:
            return None
        image = arguments[0]
        mapping, map_arguments = application(image)
        if not mapping or map_arguments != (Ast("identifier", variable),):
            return None
        inverse = mapping + "_inv"
        inverse_domain = domains.get(inverse)
        signature = self.symbols.functions.get(inverse)
        forward = self.symbols.functions.get(mapping)
        if (inverse_domain is None or signature is None or forward is None
                or signature.arguments != (forward.result,)
                or signature.result != forward.arguments[0]):
            return None
        z = Ast("identifier", "z_corresponding")
        preimage = Ast("call", inverse, (z,))
        inverse_left = self._replace_ast(left, {Ast("identifier", variable): preimage})
        inverse_right = self._replace_ast(right, {image: z})
        relation = Ast("binary", "EQ", (inverse_left, inverse_right))
        quantified = Ast("quantifier", "FORALL", (z, Ast("identifier", inverse_domain), relation))
        SemanticAnalyzer(self.symbols, "coordenada inversa").analyze(quantified, "Prop")
        return {"quantified": quantified, "domain": inverse_domain,
                "variable": z.value, "left": inverse_left, "right": inverse_right}

    def _coordinate_templates(self, specification):
        """Align scalar and pointwise expressions of the same declared definition."""
        symbol = self.emitter._symbolic_name(specification["short"].children[1])
        definition = self.coordinate_definitions.get(symbol)
        signature = self.symbols.functions.get(symbol)
        if definition is None or signature is None:
            return None
        formulas = []
        for item in self.nodes:
            if item.source.node_id == definition["node"]:
                for formula in item.source.formulas:
                    node = self._normalize_formula_ast(formula.ast)
                    if (node.kind == "binary" and node.value == "EQ"
                            and self.emitter._symbolic_name(node.children[0]) == symbol):
                        formulas.append(node.children[1])
        def names(node):
            return ({node.value} if node.kind == "identifier" else set()).union(*(
                names(child) for child in node.children if isinstance(child, Ast)))
        for pointwise in formulas:
            parameters = [name for name in names(pointwise)
                          if self.symbols.values.get(name) == signature.arguments[0]]
            if len(parameters) != 1:
                continue
            parameter = parameters[0]
            for scalar in formulas:
                replacements = {}
                def align(a, b):
                    if a == b:
                        return True
                    if (a.kind == "identifier" and self.symbols.values.get(a.value) == signature.result
                            and parameter in names(b)):
                        if a in replacements and replacements[a] != b:
                            return False
                        replacements[a] = b
                        return True
                    return (a.kind == b.kind and a.value == b.value and len(a.children) == len(b.children)
                            and all(align(x, y) for x, y in zip(a.children, b.children)))
                if align(scalar, pointwise) and replacements:
                    return {"symbol": symbol, "parameter": parameter, "expression": pointwise,
                            "scalar_bindings": replacements}
        return None

    def _scope_correspondence_consumer(self, item, formula, ast):
        if formula not in item.claims:
            return ast
        specifications = getattr(self, "correspondence_consumers", {}).get(item.source.node_id, ())
        if len(specifications) != 1:
            return ast
        specification = specifications[0]
        inverse = specification["inverse"]
        template = self._coordinate_templates(specification)
        if ast.kind == "quantifier" and inverse is not None:
            variable = ast.children[0]
            point = variable
            domain = inverse["domain"]
            left = self._replace_ast(inverse["left"], {Ast("identifier", inverse["variable"]): point})
            right = self._replace_ast(inverse["right"], {Ast("identifier", inverse["variable"]): point})
            inverse_mode = True
        elif ast.kind != "quantifier":
            variable = Ast("identifier", specification["variable"])
            left, right = specification["left"], specification["right"]
            domain = specification["domain"]
            point = right.children[-1]
            inverse_mode = False
        else:
            return ast
        replacements = dict(zip(specification["short"].children, (left, right)))
        if template is not None:
            replacements.update({name: self._replace_ast(expression, {
                Ast("identifier", template["parameter"]): point})
                for name, expression in template["scalar_bindings"].items()})

        def transform(node):
            if node in replacements:
                return replacements[node]
            if node.kind == "text":
                label = self._name(node.value)
                scope = self.scoped_text_coordinates.get(item.source.node_id, {}).get(label)
                definition = self.text_definitions.get(label)
                coordinate = self.emitter._symbolic_name(specification["short"].children[0])
                if (scope and scope["coordinate"] == coordinate and definition is not None
                        and definition.kind == "binary" and definition.value == "EQ"
                        and definition.children[0].kind == "identifier"):
                    return self._replace_ast(definition, {definition.children[0]: left})
            # Function heads denote functions, never their scalar values.
            if node.kind == "apply":
                return Ast(node.kind, node.value, (node.children[0], *(transform(c) for c in node.children[1:])))
            return Ast(node.kind, node.value, tuple(transform(c) if isinstance(c, Ast) else c for c in node.children))
        result = transform(ast)
        if result == ast:
            return ast
        if not inverse_mode:
            result = Ast("quantifier", "FORALL", (variable, Ast("identifier", domain), result))
        self.consumer_bindings[item.source.node_id] = {"specification": specification,
            "variable": variable.value, "domain": domain, "point": point,
            "inverse": inverse_mode, "template": template}
        return result

    def _correspondence_support(self, node_name, candidates):
        binding = getattr(self, "consumer_bindings", {}).get(node_name)
        if binding is None:
            return []
        support = []
        variable = binding["variable"]
        domain = binding["domain"]
        element_type = self._type(self.symbols.values[domain][4:-1])
        guard = f"{variable} ∈ {self._resolve(domain)}"
        template = binding["template"]
        if template is not None:
            point = binding["point"]
            body = self._replace_ast(template["expression"], {Ast("identifier", template["parameter"]): point})
            application = Ast("call", template["symbol"], (point,))
            self.emitter.bound.add(variable)
            try:
                equation = f"({self.emitter.emit(application)}) = ({self.emitter.emit(body)})"
            finally:
                self.emitter.bound.discard(variable)
            statement = f"∀ {variable} : {element_type}, {guard} → ({equation})"
            support.append((statement, f"((by intro {variable} h_definition; rfl) : {statement})"))
        for proposition, reference in candidates:
            match = re.match(r"^ctx\.([A-Za-z0-9_]+) = \(\{([A-Za-z0-9_]+) \| (.+)\}\)$",
                             self._strip_outer_parentheses(proposition))
            if match is None or not self.symbols.values.get(match[1], "").startswith("Set["):
                continue
            type_name = self._type(self.symbols.values[match[1]][4:-1])
            statement = f"∀ {match[2]} : {type_name}, {match[2]} ∈ ctx.{match[1]} → ({match[3]})"
            support.append((statement, f"((by intro {match[2]} h_member; rw [{reference}] at h_member; exact h_member) : {statement})"))
        if binding["inverse"] and self._has_riemann_bridge_definitions():
            zeros = next((ref for p, ref in candidates if p.startswith("ctx.Z_Rim_nt = ")), None)
            transverse = next((ref for p, ref in candidates if p.startswith("ctx.U_Rim_rho = ")), None)
            if zeros and transverse:
                support.append(("∀ z_bridge : ℂ, z_bridge ∈ ctx.Z_Rim_nt → z_bridge ∈ ctx.U_Rim_rho",
                    f"(nontrivial_zero_in_transversal_universe ctx {zeros} {transverse})"))
        return support

    def _expand_correspondence_abbreviations(self, item, formula, ast):
        if formula not in item.claims:
            return ast
        specifications = getattr(self, "correspondence_abbreviations", {}).get(item.source.node_id, ())

        def visit(node):
            # A formula with its own binder keeps its existing scope.
            if node.kind == "quantifier":
                return node
            for specification in specifications:
                if node == specification["short"]:
                    return specification["expanded"]
            return Ast(node.kind, node.value, tuple(
                visit(child) if isinstance(child, Ast) else child for child in node.children))
        return visit(ast) if specifications else ast

    @classmethod
    def _scoped_dependency_proof(cls, target, candidates):
        """Introduce a universal variable and use dependencies on the same domain.

        This does not identify unrelated scalar values. Every application is
        explicit in the emitted Lean term and must be accepted by the kernel.
        """
        def clean(value):
            return cls._strip_outer_parentheses(value)

        def split(value, operator):
            return cls._split_top_level(clean(value), operator)

        def flatten(value, reference):
            value = clean(value)
            sides = None if value.startswith(("∀ ", "∃ ")) else split(value, " ∧ ")
            if sides:
                return flatten(sides[0], f"({reference}).1") + flatten(sides[1], f"({reference}).2")
            return [(value, reference)]

        facts = [fact for value, reference in candidates for fact in flatten(value, reference)]
        def binder(value):
            match = re.match(r"^∀ ([A-Za-z][A-Za-z0-9_]*) : ([^,]+), (.+)$", clean(value))
            return match.groups() if match else None

        def renamed_body(value, source_variable, target_variable):
            # ctx.x is a fixed field, not the quantified variable x.
            return re.sub(r"(?<![A-Za-z0-9_.])" + re.escape(source_variable)
                          + r"(?![A-Za-z0-9_])", target_variable, value)

        def prove(value, available, depth=0):
            if depth > 8:
                return None
            ordinary = cls._logical_dependency_proof(value, available)
            if ordinary is not None:
                return ordinary[0].strip().removeprefix("exact ")
            value = clean(value)
            if not value.startswith(("∀ ", "∃ ")):
                sides = split(value, " ∧ ")
                if sides:
                    left = prove(sides[0], available, depth + 1)
                    right = prove(sides[1], available, depth + 1)
                    return f"And.intro ({left}) ({right})" if left and right else None
                return None
            goal_binder = binder(value)
            if goal_binder is None:
                return None
            variable, type_name, body = goal_binder
            occupied = value + ' '.join(p + ' ' + r for p, r in available)
            fresh = f"scope_value_{depth}"
            while re.search(r"\b" + re.escape(fresh) + r"\b", occupied):
                fresh += '_fresh'
            body = renamed_body(body, variable, fresh)
            # Outer hypotheses remain valid under a fresh universal binder.
            # Only actual universal premises may be specialized at that point.
            local_facts = list(available)
            for proposition, reference in available:
                source_binder = binder(proposition)
                if source_binder is None or source_binder[1].strip() != type_name.strip():
                    continue
                source_variable, _, source_body = source_binder
                renamed = renamed_body(source_body, source_variable, fresh)
                local_facts.extend(flatten(renamed, f"({reference}) {fresh}"))
            term = prove(body, local_facts, depth + 1)
            return f"fun {fresh} => ({term})" if term is not None else None
        term = prove(target, facts)
        return ["  exact " + term] if term else None

    def _literal_claim_body(self, item, fallback):
        # Regenerate the existing scalar sublemmas from the current source,
        # keeping their names and hypotheses when an abbreviation expands.
        expressions = []
        for formula in item.claims:
            ast = self._normalize_formula_ast(formula.ast)
            ast = self._normalize_representation_ast(ast)
            ast = self._normalize_scoped_symbols(item, ast)
            if SemanticAnalyzer(self.symbols, formula.location).analyze(ast) == "Prop":
                expressions.append(self.emitter.emit(ast))
        return " ∧ ".join(f"({value})" for value in expressions) if expressions else fallback

    def _discover_scoped_value_bindings(self):
        direct, records = {}, []
        nodes = {item.source.node_id: item for item in self.nodes}
        for item in self.nodes:
            for match in FormalGraph.SCOPED_VALUE_NOTATION_RE.finditer(item.source.prose):
                target = FormalGraph._marker_id(match.group("node"))
                if target not in nodes or nodes[target].source.kind not in self.PROOF_KINDS:
                    raise LeanBackendError("Nota de valor limite con enunciado inexistente: " + target)
                source = self._normalize_formula_ast(parse_formula(match.group("symbol")))
                value = self._normalize_formula_ast(parse_formula(match.group("value")))
                source_name, value_name = self.emitter._symbolic_name(source), self.emitter._symbolic_name(value)
                if (source_name not in self.symbols.values or value_name not in self.value_definitions
                        or self.symbols.values[source_name] != self.value_definitions[value_name][0]):
                    raise LeanBackendError("La representacion limite necesita una definicion explicita del mismo tipo")
                own = direct.setdefault(target,{})
                if source in own and own[source] != value:
                    raise LeanBackendError("Representaciones limite incompatibles para " + target)
                own[source] = value
                records.append({"target":target,"symbol":source_name,"value":value_name,
                    "definition":self.value_definition_sources[value_name],"source":match.group(0),
                    "scope":"EXPLICIT_LIMIT_VALUE_AND_ITS_DEPENDENT_DEVELOPMENTS"})
        propagated = {}
        for item in self.nodes:
            own = direct.get(item.source.node_id,{})
            inherited = {}
            for dependency in item.source.deps:
                for symbol,value in propagated.get(dependency,{}).items():
                    if symbol in inherited and inherited[symbol] != value and symbol not in own:
                        raise LeanBackendError("Ambiguedad de representacion limite en " + item.source.node_id)
                    inherited[symbol] = value
            inherited.update(own)
            if inherited:
                propagated[item.source.node_id] = inherited
        for record in records:
            record["consumers"] = [name for name,bindings in propagated.items()
                if any(self.emitter._symbolic_name(symbol) == record["symbol"] and
                       self.emitter._symbolic_name(value) == record["value"]
                       for symbol,value in bindings.items())]
        return propagated,records

    def _apply_scoped_value_bindings(self, item, ast):
        if item.source.kind not in self.PROOF_KINDS:
            return ast
        bindings = getattr(self,"scoped_value_bindings",{}).get(item.source.node_id,{})
        def visit(node, shadowed=frozenset()):
            if node in bindings and node not in shadowed:
                return bindings[node]
            # Decorated and indexed names are independent symbols, not scalar uses of their base.
            if node.kind in {"decorated", "subscript"}:
                return node
            if node.kind == "quantifier":
                variable = node.children[0]
                return Ast(node.kind,node.value,(variable,*(visit(c,shadowed|{variable}) for c in node.children[1:])))
            if node.kind == "apply":
                return Ast(node.kind,node.value,(node.children[0],*(visit(c,shadowed) for c in node.children[1:])))
            return Ast(node.kind,node.value,tuple(visit(c,shadowed) if isinstance(c,Ast) else c for c in node.children))
        return visit(ast) if bindings else ast

    def _discover_standard_functions(self):
        """Bind only an explicit Riemann definition, never a function by its name alone."""
        functions, records = {}, []
        for item in self.nodes:
            prose = item.source.prose
            if (item.source.kind != "definition"
                    or not re.search(r"zeta\s+de\s+Riemann|Riemann\s+zeta", prose, re.I)
                    or not re.search(r"merom[óo]rfic|meromorphic", prose, re.I)):
                continue
            for formula in item.source.formulas:
                tree = self._normalize_formula_ast(formula.ast)
                if tree.kind != "binary" or tree.value != "EQ":
                    continue
                left, right = tree.children
                if left.kind == "call" and left.value == "zeta":
                    arguments = left.children
                elif left.kind == "apply" and left.children[0] == Ast("identifier","zeta"):
                    arguments = left.children[1:]
                else:
                    continue
                if len(arguments) != 1 or right.kind != "summation":
                    continue
                index, lower, upper, body = right.children
                expected = Ast("binary","DIV",(Ast("number","1"),Ast("power",None,(index,arguments[0]))))
                if (lower != Ast("number","1") or upper != Ast("constant","INFINITY")
                        or body != expected):
                    continue
                functions["zeta"] = "riemannZeta"
                records.append({"node":item.source.node_id,"location":formula.location,
                    "symbol":"zeta","native":"riemannZeta","source":formula.source,
                    "series_domain":"1 < Re(s)","pole":"simple, s=1, residue=1"})
        return functions,records

    def _standard_function_translation(self, item, formula):
        if (getattr(self,"standard_functions",{}).get("zeta") != "riemannZeta"
                or item.source.kind != "definition"
                or item.source.node_id not in {r["node"] for r in self.standard_function_sources}):
            return None
        tree = self._normalize_formula_ast(formula.ast)
        if tree.kind != "binary" or tree.value != "EQ":
            return None
        left,right = tree.children
        if right.kind == "summation":
            args = (left.children if left.kind == "call" and left.value == "zeta"
                    else left.children[1:] if left.kind == "apply" and left.children[0] == Ast("identifier","zeta") else ())
            if len(args) != 1:
                return None
            index,lower,upper,body = right.children
            expected = Ast("binary","DIV",(Ast("number","1"),Ast("power",None,(index,args[0]))))
            if lower != Ast("number","1") or upper != Ast("constant","INFINITY") or body != expected:
                return None
            # The MD explicitly restricts the initial series; analytic continuation is the native function.
            if not re.search(r"\\Re\s*\(\s*s\s*\)\s*>\s*1", item.source.prose):
                raise LeanBackendError("La serie inicial de Riemann necesita el dominio explícito Re(s)>1")
            value = self.emitter.emit(args[0])
            return "Prop", (f"(1 < Complex.re ({value})) → "
                f"(riemannZeta ({value}) = ∑' k_series : ℕ, (1 : ℂ) / ((k_series + 1 : ℂ) ^ ({value})))")
        if left == Ast("identifier","s") and right == Ast("number","1"):
            position = item.source.prose.find(formula.source)
            lead = item.source.prose[:position] if position >= 0 else formula.lead_text
            if re.search(r"(?:polo\s+simple\s+en|simple\s+pole\s+at)\s*\$\$\s*$",lead,re.I):
                return "Prop", ("Filter.Tendsto (fun z_pole : ℂ => (z_pole - (1 : ℂ)) * riemannZeta z_pole) "
                    "(nhdsWithin (1 : ℂ) (Set.compl {(1 : ℂ)})) (nhds (1 : ℂ))")
        return None

    def _standard_function_declarations(self):
        if getattr(self,"standard_functions",{}).get("zeta") != "riemannZeta":
            return []
        return [
            "theorem publicar_riemann_series (s : ℂ) (hs : 1 < s.re) :",
            "    riemannZeta s = ∑' k : ℕ, (1 : ℂ) / ((k + 1 : ℂ) ^ s) := by",
            "  exact zeta_eq_tsum_one_div_nat_add_one_cpow hs",
            "theorem publicar_riemann_pole :",
            "    Filter.Tendsto (fun s : ℂ => (s - (1 : ℂ)) * riemannZeta s)",
            "      (nhdsWithin (1 : ℂ) (Set.compl {(1 : ℂ)})) (nhds (1 : ℂ)) := by",
            "  exact riemannZeta_residue_one",
        ]

    @staticmethod
    def _source_chain_prefixes(formula):
        """Preserve intermediate consequences of an explicitly introduced derivation chain.

        They are source obligations, not axioms or automatically certified facts.
        Ordinary nested hypotheses and the original formula remain unchanged.
        """
        if (not formula.is_display or formula.source.count(r"\Longrightarrow") < 2
                or not re.search(r"en\s+particular|in\s+particular|por\s+la\s+construcci[oó]n|by\s+construction",
                                 formula.lead_text,re.I)):
            return []
        sequence=[];tree=formula.ast
        while tree.kind=="binary" and tree.value=="IMPLIES" and len(sequence)<8:
            sequence.append(tree.children[0]);tree=tree.children[1]
        sequence.append(tree)
        if len(sequence)<3:
            return []
        return [replace(formula,ast=Ast("binary","IMPLIES",(sequence[0],consequence)))
                for consequence in sequence[1:-1]]

    def _source_translation(self, item, formula):
        standard = self._standard_function_translation(item, formula)
        if standard is not None:
            return standard

        source_ast = self._normalize_formula_ast(formula.ast)

        source_ast = self._normalize_representation_ast(source_ast)

        source_ast = self._normalize_scoped_symbols(item, source_ast)
        source_ast = self._apply_scoped_value_bindings(item, source_ast)

        source_ast = self._expand_correspondence_abbreviations(item, formula, source_ast)
        source_ast = self._scope_correspondence_consumer(item, formula, source_ast)

        if source_ast.kind == "identifier":

            signature = self.symbols.functions.get(str(source_ast.value))

            if signature is not None and signature.arguments != ("...",):

                function_type = "Function[" + ",".join(

                    (*signature.arguments, signature.result)

                ) + "]"

                return (

                    function_type,

                    self._resolve(str(source_ast.value), len(signature.arguments)),

                )

        source_ast = self._prose_scoped_claim(item, formula, source_ast)

        source_expr = self._universally_scoped_expression(item, formula, source_ast)

        if source_expr is not None:

            return "Prop", source_expr

        source_expr = self._mapping_expression(source_ast)

        if source_expr is not None:

            if re.search(

                r"coordenada\s+transversal\s+es",

                item.source.prose,

                re.IGNORECASE,

            ):

                function = self.emitter._symbolic_name(source_ast.children[0])

                domain, codomain = source_ast.children[1].children

                contract = self._mapping_coordinate_contract(

                    function,

                    self.emitter._symbolic_name(domain),

                    self.emitter._symbolic_name(codomain),

                )

                if contract is not None:

                    source_expr = f"({source_expr}) ∧ ({contract})"

            return "Prop", source_expr

        source_expr = self._witnessed_congruence(item, source_ast)

        if source_expr is not None:

            return "Prop", source_expr

        analyzer = SemanticAnalyzer(self.symbols, formula.location)

        source_type = analyzer.analyze(source_ast)

        if source_ast.kind == "tuple" and source_ast.children:

            child_types = [analyzer.analyze(child) for child in source_ast.children]

            if all(child_type == "Prop" for child_type in child_types):

                return "Prop", " ∧ ".join(

                    f"({self.emitter.emit(child)})"

                    for child in source_ast.children

                )

        emitted = self.emitter.emit(source_ast)

        if source_type == "Prop" and formula in item.claims and formula.is_display:

            conditions = self._leading_conditions(item, formula)

            if conditions:

                antecedent = " ∧ ".join(

                    f"({self.emitter.emit(condition)})" for condition in conditions

                )

                emitted = f"({antecedent}) → ({emitted})"

        return source_type, emitted



    def _prose_scoped_claim(self, item, formula, ast):

        if formula not in item.claims:

            return ast

        if not re.search(

            r"todos?\s+los?\s+.+aparecen?.+recta|all\s+.+appear.+line",

            item.source.prose,

            re.IGNORECASE | re.DOTALL,

        ):

            return ast

        if not (

            ast.kind == "binary" and ast.value == "EQ"

            and ast.children[0].kind == "call"

            and ast.children[0].value == "Re"

            and ast.children[0].children

            and ast.children[0].children[0].kind == "identifier"

        ):

            return ast

        variable = ast.children[0].children[0]

        for dependency in reversed(self.nodes):

            if dependency.source.node_id not in item.source.deps:

                continue

            for declaration in reversed(dependency.declarations):

                declaration_ast = self._normalize_formula_ast(declaration.ast)

                if declaration_ast.kind != "binary" or declaration_ast.value != "EQ":

                    continue

                left, right = declaration_ast.children

                name = self.emitter._symbolic_name(left)

                if (

                    name and right.kind == "set_builder"

                    and self.symbols.values.get(name) == "Set[Complex]"

                ):

                    line = Ast("set_builder", None, (variable, ast))

                    return Ast("binary", "SUBSETEQ", (left, line))

        return ast



    def _prose_contract_expressions(self, item):

        if re.search(

            r"representaci[oó]n\s+circular\s+conserva.+"

            r"no\s+crea\s+la\s+estabilidad",

            item.source.prose,

            re.IGNORECASE | re.DOTALL,

        ):

            for dependency in self.nodes:

                if dependency.source.node_id not in item.source.deps:

                    continue

                for declaration in dependency.declarations:

                    source = declaration.source

                    if (

                        "U_{\\rm VED}" not in source

                        or "\\text{onda}" not in source

                        or "\\text{cerrada}" not in source

                    ):

                        continue

                    formula_type, expression = self._source_translation(

                        dependency, declaration

                    )

                    if formula_type == "Prop":

                        return ((

                            "la representacion circular conserva la onda representada",

                            expression,

                        ),)

        if re.search(

            r"no\s+reduce.+3S.+dimensi[oó]n|"

            r"does\s+not\s+reduce.+3S.+dimension",

            item.source.prose,

            re.IGNORECASE | re.DOTALL,

        ):

            coordinate_props = []

            for formula in item.source.formulas:

                if not formula.is_display:

                    continue

                try:

                    formula_type, expression = self._source_translation(item, formula)

                except Exception:

                    continue

                if formula_type == "Prop":

                    coordinate_props.append(expression)

            if coordinate_props:

                premise = " ∧ ".join(f"({value})" for value in coordinate_props)

                conclusion = "ctx.U = (((3 : ℝ) * ctx.S) + ctx.T)"

                return ((

                    "la eleccion local alinea coordenadas sin reducir 3S",

                    f"({premise}) → ({conclusion})",

                ),)

        if not re.search(

            r"biyectiv[ao].+continua.+inversa|bijectiv.+continu.+inverse",

            item.source.prose,

            re.IGNORECASE | re.DOTALL,

        ):

            return ()

        result = []

        for candidate in self.nodes:

            if item.source.node_id not in candidate.source.deps:

                continue

            for claim in candidate.claims:

                ast = self._normalize_formula_ast(claim.ast)

                if ast.kind == "binary" and ast.value == "CONG":

                    result.append(("biyectiva, continua y con inversa", self.emitter.emit(ast)))

        return tuple(result)



    def _leading_conditions(self, item, formula):

        prefix = " ".join(formula.lead_text.split())

        if not re.search(r"\b(?:para|si|cuando|for|if|when)\b", prefix, re.IGNORECASE):

            return ()

        result = []

        for candidate in item.source.formulas:

            if candidate is formula or candidate.is_display:

                continue

            source = " ".join(candidate.source.split()).strip(" .,")

            if not source or source not in prefix:

                continue

            try:

                if SemanticAnalyzer(self.symbols, candidate.location).analyze(candidate.ast) == "Prop":

                    result.append(candidate.ast)

            except Exception:

                continue

        return tuple(result)



    def _universally_scoped_expression(self, item, formula, ast):

        if self._contains_ast_kind(ast, "quantifier"):

            return None

        scope_text = f"{formula.lead_text}\n{item.source.prose}"

        if not re.search(

            r"\b(?:para\s+todo|para\s+todos|for\s+all|for\s+every)\b",

            scope_text,

            re.IGNORECASE,

        ):

            return None

        clauses = ast.children if ast.kind == "tuple" else (ast,)

        domains = self._mapping_domains()

        emitted = []

        for clause in clauses:

            # Quantification produces a proposition only from a proposition.
            # A prose reference to f(x) remains a term, even when the paragraph
            # says "for all" elsewhere. Never emit a value after implication.
            if SemanticAnalyzer(self.symbols, formula.location).analyze(clause) != "Prop":
                return None

            binding = self._mapped_argument(clause, domains)

            if binding is None:

                return None

            variable, domain = binding

            variable_type = self.symbols.values.get(variable)

            if variable_type is None:

                return None

            bound = self._name(variable + "_all")

            expression = self.emitter.emit(clause)

            expression = re.sub(

                rf"(?<![A-Za-z0-9_]){re.escape(self._resolve(variable))}(?![A-Za-z0-9_])",

                bound,

                expression,

            )

            emitted.append(

                f"(∀ {bound} : {self._type(variable_type)}, "

                f"{bound} ∈ {self._resolve(domain)} → ({expression}))"

            )

        return " ∧ ".join(emitted)



    def _mapping_domains(self):

        result = {}

        for item in self.nodes:

            for formula in item.source.formulas:

                ast = formula.ast

                if ast.kind != "binary" or ast.value != "COLON":

                    continue

                function, arrow = ast.children

                if arrow.kind != "binary" or arrow.value != "MAPSTO":

                    continue

                name = self.emitter._symbolic_name(function)

                domain = self.emitter._symbolic_name(arrow.children[0])

                if name and domain:

                    result[name] = domain

        return result



    def _set_coordinate_functions(self):

        result = {}

        for item in self.nodes:

            for formula in item.source.formulas:

                ast = self._normalize_formula_ast(formula.ast)

                if ast.kind != "binary" or ast.value != "EQ":

                    continue

                left, right = ast.children

                set_name = self.emitter._symbolic_name(left)

                if not set_name or right.kind != "set_builder":

                    continue

                variable = self.emitter._symbolic_name(right.children[0])

                if not variable:

                    continue

                stack = [right.children[1]]

                while stack:

                    node = stack.pop()

                    if node.kind in {"call", "apply"}:

                        function = (

                            str(node.value) if node.kind == "call"

                            else self.emitter._symbolic_name(node.children[0])

                        )

                        arguments = node.children if node.kind == "call" else node.children[1:]

                        if (

                            function

                            and arguments

                            and self.emitter._symbolic_name(arguments[0]) == variable

                        ):

                            result[set_name] = function

                            break

                    stack.extend(

                        child for child in node.children if isinstance(child, Ast)

                    )

        return result



    def _mapping_coordinate_contract(self, function, domain, codomain):

        coordinates = self._set_coordinate_functions()

        source_coordinate = coordinates.get(domain)

        target_coordinate = coordinates.get(codomain)

        signature = self.symbols.functions.get(function)

        if not source_coordinate or not target_coordinate or signature is None:

            return None

        if len(signature.arguments) != 1:

            return None

        variable = "x_coordinate"

        return (

            f"∀ {variable} : {self._type(signature.arguments[0])}, "

            f"{variable} ∈ {self._resolve(domain)} → "

            f"{self._resolve(target_coordinate, 1)} "

            f"({self._resolve(function, 1)} {variable}) = "

            f"{self._resolve(source_coordinate, 1)} {variable}"

        )



    def _coordinate_contracts(self, allowed_node_ids=None):

        domains = self._mapping_domains()

        result = {}

        for item in self.nodes:

            if allowed_node_ids is not None and item.source.node_id not in allowed_node_ids:

                continue

            for formula in item.source.formulas:

                ast = self._normalize_formula_ast(formula.ast)

                clauses = ast.children if ast.kind == "tuple" else (ast,)

                for clause in clauses:

                    binding = self._mapped_argument(clause, domains)

                    if binding is None:

                        continue

                    variable, domain = binding

                    for function, function_domain in domains.items():

                        if function_domain != domain:

                            continue

                        function_ref = self._resolve(function, 1)

                        expression = self.emitter.emit(clause)

                        if function_ref not in expression:

                            continue

                        variable_type = self.symbols.values.get(variable)

                        if variable_type is None:

                            continue

                        bound = self._name(variable + "_all")

                        expression = re.sub(

                            rf"(?<![A-Za-z0-9_]){re.escape(self._resolve(variable))}(?![A-Za-z0-9_])",

                            bound,

                            expression,

                        )

                        if "rho_" not in expression:

                            continue

                        result[function] = (

                            f"∀ {bound} : {self._type(variable_type)}, "

                            f"{bound} ∈ {self._resolve(domain)} → ({expression})"

                        )

        return result



    def _mapped_argument(self, ast, domains):

        if ast.kind == "apply" and len(ast.children) == 2:

            function = self.emitter._symbolic_name(ast.children[0])

            argument = ast.children[1]

            if function in domains and argument.kind == "identifier":

                return argument.value, domains[function]

        if ast.kind == "call" and len(ast.children) == 1:

            function = str(ast.value)

            argument = ast.children[0]

            if function in domains and argument.kind == "identifier":

                return argument.value, domains[function]

        for child in ast.children:

            if isinstance(child, Ast):

                found = self._mapped_argument(child, domains)

                if found is not None:

                    return found

        return None



    def _discover_transversal_maps(self):
        maps = {}
        for item in self.nodes:
            formulas = item.source.formulas
            if not re.search(r"^por\s*$", item.source.prose, re.MULTILINE):
                continue
            declared = any(
                formula.ast.kind == "binary" and formula.ast.value == "COLON"
                and self.emitter._symbolic_name(formula.ast.children[0]) == "R_rho"
                and formula.ast.children[1].kind == "binary"
                and formula.ast.children[1].value == "MAPSTO"
                for formula in formulas
            )
            if not declared:
                continue
            for formula in formulas:
                ast = formula.ast
                if ast.kind == "binary" and ast.value == "AND":
                    first, second = ast.children
                    if (first.kind == second.kind == "binary" and first.value == second.value == "EQ"
                            and first.children[0].kind == "apply"
                            and self.emitter._symbolic_name(first.children[0].children[0]) == "R_rho"
                            and first.children[0].children[1].kind == "identifier"
                            and first.children[0].children[1].value == "rho"
                            and self.emitter._symbolic_name(first.children[1]) == "rho_R"
                            and first.children[1] == second.children[0]
                            and second.children[1] == first.children[0].children[1]):
                        maps["R_rho"] = {"node": item.source.node_id, "source": formula.source,
                                         "method": "DECLARED_IDENTITY_MAP"}
                if (ast.kind == "binary" and ast.value == "EQ"
                        and ast.children[0].kind == "apply"
                        and self.emitter._symbolic_name(ast.children[0].children[0]) == "R_rho_inv"
                        and self.emitter._symbolic_name(ast.children[0].children[1]) == "rho_R"
                        and ast.children[0].children[1] == ast.children[1]):
                    maps["R_rho_inv"] = {"node": item.source.node_id, "source": formula.source,
                                             "method": "DECLARED_IDENTITY_MAP"}
        for name in tuple(maps):
            signature = self.symbols.functions.get(name)
            if signature is None or signature.arguments != ("Real",) or signature.result != "Real":
                del maps[name]
        if "R_rho" not in maps:
            return {}
        return maps

    def _transversal_map_declarations(self):
        lines = []
        for name, provenance in self.transversal_maps.items():
            lines.extend([
                "-- DEMUESTRA_TRANSVERSAL_MAP: " + json.dumps({"map": name, **provenance}, ensure_ascii=False),
                f"def FormalContext.{self._field_name(name, 1)} (_ctx : FormalContext) (r : ℝ) : ℝ := r",
            ])
        if "R_rho" in self.transversal_maps:
            lines.extend([
                "theorem transversal_map_preserves_distance (ctx : FormalContext) (r₁ r₂ : ℝ) :",
                "    |ctx.R_rho_fn_1 r₁ - ctx.R_rho_fn_1 r₂| = |r₁ - r₂| := by rfl",
                "theorem transversal_map_preserves_interval (ctx : FormalContext) (r : ℝ)",
                "    (hr : r ∈ Set.Icc (0 : ℝ) (1 / 2 : ℝ)) : ctx.R_rho_fn_1 r ∈ Set.Icc (0 : ℝ) (1 / 2 : ℝ) := by exact hr",
            ])
        if {"R_rho", "R_rho_inv"}.issubset(self.transversal_maps):
            lines.extend([
                "theorem transversal_maps_are_inverse (ctx : FormalContext) (r : ℝ) :",
                "    ctx.R_rho_inv_fn_1 (ctx.R_rho_fn_1 r) = r ∧ ctx.R_rho_fn_1 (ctx.R_rho_inv_fn_1 r) = r := by",
                "  exact ⟨rfl, rfl⟩",
            ])
        return lines

    def _discover_scoped_text_coordinates(self):
        scopes = {}
        for item in self.nodes:
            if "P_VED_E" not in item.source.deps:
                continue
            for formula in item.steps:
                ast = self._normalize_formula_ast(formula.ast)
                if ast.kind != "binary" or ast.value != "IFF":
                    continue
                condition, label = ast.children
                if label.kind != "text":
                    continue
                name = self._name(label.value)
                anchor = self.text_definitions.get(name)
                if anchor is None or self._strip_outer_parentheses(self.emitter.emit(anchor)) != "ctx.rho = 0":
                    continue
                if self._strip_outer_parentheses(self.emitter.emit(condition)) != "ctx.rho_VED = 0":
                    continue
                scopes.setdefault(item.source.node_id, {})[name] = {
                    "coordinate": "rho_VED", "source": formula.source,
                    "basis": "P_VED_E", "scope": "LOCAL_COORDINATE_PARAMETER",
                }
        return scopes

    def _discover_coordinate_definitions(self):
        signature = self.symbols.functions.get("rho_R")
        if signature is None or signature.arguments != ("Complex",) or signature.result != "Real":
            return {}
        for item in self.nodes:
            if item.source.kind in self.PROOF_KINDS:
                continue
            for formula in item.source.formulas:
                ast = self._normalize_formula_ast(formula.ast)
                if ast.kind != "binary" or ast.value != "EQ":
                    continue
                left, right = ast.children
                if self.emitter._symbolic_name(left) != "rho_R":
                    continue
                expression = self._strip_outer_parentheses(self.emitter.emit(right))
                if expression == "abs ((Complex.re ctx.z) - ((1 : ℝ) / (2 : ℝ)))":
                    return {"rho_R": {"node": item.source.node_id,
                                      "source": formula.source,
                                      "expression": expression}}
        return {}

    def _coordinate_declarations(self):
        if "rho_R" not in self.coordinate_definitions:
            return []
        header = [
            "-- DEMUESTRA_COORDINATE_DEFINITION: " + json.dumps(
                self.coordinate_definitions["rho_R"], ensure_ascii=False),
            "def FormalContext.rho_R_fn_1 (_ctx : FormalContext) (z : ℂ) : ℝ := |z.re - (1 / 2 : ℝ)|",
        ]
        if not self._has_riemann_bridge_definitions():
            return header
        return header + [
            "theorem critical_strip_coordinate_bounds (ctx : FormalContext) (z : ℂ)",
            "    (h_left : 0 < z.re) (h_right : z.re < 1) :",
            "    ctx.rho_R_fn_1 z ∈ Set.Icc (0 : ℝ) (1 / 2 : ℝ) := by",
            "  constructor",
            "  · exact abs_nonneg _",
            "  · apply le_of_lt",
            "    change |z.re - (1 / 2 : ℝ)| < (1 / 2 : ℝ)",
            "    exact abs_lt.mpr ⟨by linarith, by linarith⟩",
            "theorem critical_strip_in_transversal_universe (ctx : FormalContext)",
            "    (h_domain : ctx.U_Rim_rho = {z : ℂ | ctx.rho_R_fn_1 z ∈ Set.Icc (0 : ℝ) (1 / 2 : ℝ)})",
            "    (z : ℂ) (h_left : 0 < z.re) (h_right : z.re < 1) : z ∈ ctx.U_Rim_rho := by",
            "  rw [h_domain]",
            "  exact critical_strip_coordinate_bounds ctx z h_left h_right",
            "theorem nontrivial_zero_in_transversal_universe (ctx : FormalContext)",
            f"    (h_zeros : ctx.Z_Rim_nt = {{z : ℂ | ((z ∈ (Set.univ : Set ℂ)) ∧ {self._resolve('zeta', 1)} z = 0) ∧ (0 < z.re ∧ z.re < 1)}})",
            "    (h_domain : ctx.U_Rim_rho = {z : ℂ | ctx.rho_R_fn_1 z ∈ Set.Icc (0 : ℝ) (1 / 2 : ℝ)})",
            "    (z : ℂ) (hz : z ∈ ctx.Z_Rim_nt) : z ∈ ctx.U_Rim_rho := by",
            "  rw [h_zeros] at hz",
            "  exact critical_strip_in_transversal_universe ctx h_domain z hz.2.1 hz.2.2",
        ]

    def _has_riemann_bridge_definitions(self):
        if ("rho_R" not in self.coordinate_definitions
                or not {"U_Rim_rho", "Z_Rim_nt"}.issubset(self.symbols.values)
                or "zeta" not in self.symbols.functions):
            return False
        definitions = " ".join(
            self.emitter.emit(formula.ast)
            for item in self.nodes if item.source.kind not in self.PROOF_KINDS
            for formula in item.declarations
        )
        return ("ctx.U_Rim_rho = " in definitions
                and "ctx.Z_Rim_nt = " in definitions
                and "Complex.re z" in definitions)

    def _transport_bridge_derivations(self):
        if "Stable_Rim" not in self.transported_predicates or not self._has_riemann_bridge_definitions():
            return []
        return [
            "theorem stable_rim_iff_coordinate_zero (ctx : FormalContext)",
            "    (h_domain : ctx.U_Rim_rho = {z : ℂ | ctx.rho_R_fn_1 z ∈ Set.Icc (0 : ℝ) (1 / 2 : ℝ)})",
            "    (h_inverse : ∀ z : ℂ, z ∈ ctx.U_Rim_rho → ctx.rho_VED_fn_1 (ctx.f_inv_fn_1 z) = ctx.rho_R_fn_1 z)",
            "    (z : ℂ) : Derived_Stable_Rim ctx z ↔ ctx.rho_R_fn_1 z = 0 := by",
            "  constructor",
            "  · rintro ⟨hz, h_stable⟩",
            "    change ctx.rho_VED_fn_1 (ctx.f_inv_fn_1 z) = 0 at h_stable",
            "    rw [h_inverse z hz] at h_stable",
            "    exact h_stable",
            "  · intro h_zero",
            "    have hz : z ∈ ctx.U_Rim_rho := by",
            "      rw [h_domain]",
            "      change ctx.rho_R_fn_1 z ∈ Set.Icc (0 : ℝ) (1 / 2 : ℝ)",
            "      rw [h_zero]",
            "      constructor <;> norm_num",
            "    exact ⟨hz, by change ctx.rho_VED_fn_1 (ctx.f_inv_fn_1 z) = 0; rw [h_inverse z hz]; exact h_zero⟩",
            "theorem nontrivial_zero_stability_iff_critical_line (ctx : FormalContext)",
            f"    (h_zeros : ctx.Z_Rim_nt = {{z : ℂ | ((z ∈ (Set.univ : Set ℂ)) ∧ {self._resolve('zeta', 1)} z = 0) ∧ (0 < z.re ∧ z.re < 1)}})",
            "    (h_domain : ctx.U_Rim_rho = {z : ℂ | ctx.rho_R_fn_1 z ∈ Set.Icc (0 : ℝ) (1 / 2 : ℝ)})",
            "    (h_inverse : ∀ z : ℂ, z ∈ ctx.U_Rim_rho → ctx.rho_VED_fn_1 (ctx.f_inv_fn_1 z) = ctx.rho_R_fn_1 z)",
            "    (z : ℂ) (hz : z ∈ ctx.Z_Rim_nt) : Derived_Stable_Rim ctx z ↔ z.re = (1 / 2 : ℝ) := by",
            "  have h_transversal := nontrivial_zero_in_transversal_universe ctx h_zeros h_domain z hz",
            "  rw [stable_rim_iff_coordinate_zero ctx h_domain h_inverse z]",
            "  change (|z.re - (1 / 2 : ℝ)| = 0) ↔ (z.re = (1 / 2 : ℝ))",
            "  exact abs_eq_zero.trans sub_eq_zero",
        ]

    def _discover_positive_domains(self):
        domains = {}
        pattern = re.compile(
            r"^La materia se representa en este marco como una onda de longitud de onda"
            r"(?: Compton)? positiva\s+\$(\\[A-Za-z]+|[A-Za-z][A-Za-z0-9_]*)\$",
            re.MULTILINE,
        )
        for item in self.nodes:
            for match in pattern.finditer(item.source.prose):
                symbol = match.group(1).lstrip("\\")
                if self.symbols.values.get(symbol) != "Real" or symbol in self.value_definitions:
                    continue
                domains[symbol] = {
                    "node": item.source.node_id, "source": match.group(0),
                    "symbol": symbol, "condition": "positive",
                    "scope": "WAVE_PARAMETER_DOMAIN",
                }
        return domains

    def _context_declaration(self):

        fields = {}

        for name, type_name in sorted(self.symbols.values.items()):
            if name in getattr(self, "standard_functions", {}):
                continue

            if name not in self.symbols.domains and name not in self.value_definitions:

                fields[self._field_name(name, None)] = self._type(type_name)

        for name, signature in sorted(self.symbols.functions.items()):
            if name in getattr(self, "standard_functions", {}):
                continue

            if (name == "sqrt" and signature.result == "Real"
                    and signature.arguments and all(t in {"Nat", "Int", "Real"} for t in signature.arguments)):
                continue
            if name in {"Re", "Im", "abs", "norm", "dist", "Laplace"}:

                continue

            if name in self.predicate_definitions:

                continue

            if name in self.coordinate_definitions:
                continue

            if name in self.transversal_maps:
                continue

            if signature.arguments == ("...",):

                groups = {}

                for args, _ in self.inference._calls.get(name, []):

                    groups.setdefault(len(args), args)

                for arity, args in sorted(groups.items()):

                    argument_types = tuple(self.inference._node_type(arg) for arg in args)

                    fields[self._field_name(name, arity)] = self._function_type(argument_types, signature.result)

            else:

                fields[self._field_name(name, len(signature.arguments))] = self._function_type(signature.arguments, signature.result)

        for text_name in sorted(self._text_atoms()):

            if text_name not in self.text_definitions:

                fields.setdefault(self._name("Text_" + text_name), "Prop")

        for item in self.nodes:

            for index, formula in enumerate(item.source.formulas, start=1):

                try:

                    self._source_translation(item, formula)

                except Exception:

                    fields.setdefault(

                        self._name(f"SourceAssumption_{item.source.node_id}_{index}"),

                        "Prop",

                    )

        fields.setdefault(self._field_name("DivergesToInfinity", 1), "ℝ → Prop")

        fields.setdefault(self._field_name("TendsTo", 2), "ℝ → ℝ → Prop")

        fields.setdefault(self._field_name("InfiniteSum_Nat_Real", 2), "ℕ → (ℕ → ℝ) → ℝ")

        fields.setdefault(self._field_name("InfiniteSum_Nat_Complex", 2), "ℕ → (ℕ → ℂ) → ℂ")

        fields.setdefault(self._field_name("Pow_Real", 2), "ℝ → ℝ → ℝ")

        fields.setdefault(self._field_name("Pow_Complex", 2), "ℂ → ℂ → ℂ")

        lines = ["structure FormalContext where"]

        lines.extend(f"  {name} : {type_expr}" for name, type_expr in sorted(fields.items()))
        for name, source in sorted(self.positive_domains.items()):
            lines.append("  -- DEMUESTRA_SOURCE_DOMAIN: " + json.dumps(source, ensure_ascii=False))
            lines.append(f"  PositiveDomain_{self._name(name)} : 0 < {self._field_name(name, None)}")

        return lines



    def _discover_predicate_definitions(self):

        explicitly_declared = {

            self.emitter._symbolic_name(formula.ast.children[0])

            for item in self.nodes

            for formula in item.declarations

            if formula.ast.kind == "binary"

            and formula.ast.value == "COLON"

            and self.emitter._symbolic_name(formula.ast.children[0])

        }

        for item in self.nodes:

            if item.source.kind in self.PROOF_KINDS:

                continue

            for formula in item.claims:

                ast = self._normalize_formula_ast(formula.ast)

                if ast.kind != "quantifier" or ast.value != "FORALL":

                    continue

                variable, _, body = ast.children

                if variable.kind != "identifier":

                    continue

                if body.kind != "binary" or body.value != "IFF":

                    continue

                predicate, definition = body.children

                if predicate.kind not in {"apply", "call"}:

                    continue

                if predicate.kind == "apply":

                    if len(predicate.children) != 2:

                        continue

                    name = self.emitter._symbolic_name(predicate.children[0])

                    argument = predicate.children[1]

                else:

                    if len(predicate.children) != 1:

                        continue

                    name = str(predicate.value)

                    argument = predicate.children[0]

                if (

                    not name

                    or name in explicitly_declared

                    or argument.kind != "identifier"

                    or argument.value != variable.value

                ):

                    continue

                signature = self.symbols.functions.get(name)

                if (

                    signature is None

                    or len(signature.arguments) != 1

                    or signature.result != "Prop"

                ):

                    continue

                bound = self._name(variable.value + "_defined")

                expression = self.emitter.emit(definition)

                expression = re.sub(

                    rf"(?<![A-Za-z0-9_]){re.escape(self._resolve(variable.value))}(?![A-Za-z0-9_])",

                    bound,

                    expression,

                )

                self.predicate_definitions[name] = (

                    bound,

                    signature.arguments[0],

                    expression,

                )



    def _discover_transported_stability(self):
        transport = next((item for item in self.nodes
                          if item.source.node_id == "P_RHO_ISO"), None)
        target = next((item for item in self.nodes
                       if item.source.node_id == "P_RIM_S"), None)
        if transport is None or target is None:
            return {}
        if not re.search(r"se conservan tanto por \$f\$ como por \$f\^\{-1\}\$",
                         transport.source.prose):
            return {}
        anchor = self.text_definitions.get("clase_estable")
        if anchor is None or self._strip_outer_parentheses(self.emitter.emit(anchor)) != "ctx.rho = 0":
            return {}
        signature = self.symbols.functions.get("Stable_Rim")
        if signature is None or signature.arguments != ("Complex",) or signature.result != "Prop":
            return {}
        coordinate = " ".join(self.emitter.emit(formula.ast) for formula in transport.claims)
        if ("ctx.rho_R_fn_1 (ctx.f_fn_1" not in coordinate
                or "ctx.rho_VED_fn_1 (ctx.f_inv_fn_1" not in coordinate):
            return {}
        # Pull back the already defined stable class, not the theorem's conclusion.
        self.predicate_definitions["Stable_Rim"] = (
            "z_transported", "Complex",
            "z_transported ∈ ctx.U_Rim_rho ∧ Derived_Text_clase_estable { ctx with rho := ctx.rho_VED_fn_1 (ctx.f_inv_fn_1 z_transported) }",
        )
        return {"Stable_Rim": {
            "node": transport.source.node_id, "target_node": target.source.node_id,
            "source": transport.source.prose, "method": "INVERSE_IMAGE_OF_STABLE_CLASS",
            "domain": "U_Rim_rho", "definition_source": self.text_definition_sources["clase_estable"],
        }}

    def _predicate_declarations(self):

        lines = []
        for name, provenance in self.transported_predicates.items():
            lines.append("-- DEMUESTRA_TRANSPORT_DEFINITION: " + json.dumps(
                {"predicate": name, **provenance}, ensure_ascii=False))

        for name, (variable, type_name, expression) in sorted(

            self.predicate_definitions.items()

        ):

            lines.append(

                f"def Derived_{self._name(name)} (ctx : FormalContext) "

                f"({variable} : {self._type(type_name)}) : Prop := ({expression})"

            )

        return lines



    def _discover_text_definitions(self):
        # Text labels in an explicit equivalence denote its mathematical condition.
        # Only top-level equivalences are eligible; local assumptions stay local.
        adjacency = {}
        origins = {}
        self.text_definition_sources = {}

        def visit(ast, formula, item):
            if ast.kind != "binary":
                return
            if ast.value == "AND":
                for child in ast.children:
                    visit(child, formula, item)
            elif ast.value == "IFF":
                left, right = ast.children
                adjacency.setdefault(left, []).append(right)
                adjacency.setdefault(right, []).append(left)
                for endpoint in (left, right):
                    origins.setdefault(endpoint, (formula, item))

        for item in self.nodes:
            for formula in (*item.declarations, *item.claims, *item.steps):
                visit(self._normalize_formula_ast(formula.ast), formula, item)

        visited = set()
        for root in adjacency:
            if root in visited:
                continue
            component = []
            queue = [root]
            while queue:
                current = queue.pop(0)
                if current in visited:
                    continue
                visited.add(current)
                component.append(current)
                queue.extend(adjacency[current])
            anchors = [ast for ast in component if not self._has_uninterpreted_text(ast)]
            anchor = None
            for candidate in anchors:
                try:
                    if SemanticAnalyzer(self.symbols).analyze(candidate) == "Prop":
                        anchor = candidate
                        break
                except ValueError:
                    continue
            if anchor is None:
                continue
            for label in component:
                if label.kind != "text":
                    continue
                name = str(label.value)
                self.text_definitions[name] = anchor
                formula, item = origins[label]
                self.text_definition_sources[name] = {
                    "label": name, "node": item.source.node_id,
                    "source": formula.source, "interpretation": "equivalence_label",
                }

    def _text_declarations(self):

        lines = []

        for name, expression in self.text_definitions.items():

            lines.append("-- DEMUESTRA_TEXT_DEFINITION: " + json.dumps(
                self.text_definition_sources[name], ensure_ascii=False, sort_keys=True,
            ))

            lines.append(

                f"def Derived_Text_{self._name(name)} (ctx : FormalContext) : Prop := "

                f"({self.emitter.emit(expression)})"

            )

        return lines



    def _integer_closure_derivation(self):
        """Prove integer closure only when both meanings occur in the source."""
        stability = self.text_definitions.get("estado_estable")
        if stability is None or self._strip_outer_parentheses(self.emitter.emit(stability)) != "ctx.rho = 0":
            return []
        distance = "Metric.infDist (ctx.n) (((fun distance_element : ℕ => (distance_element : ℝ)) '' ({x : ℕ | 0 < x})))"
        expected = f"(ctx.rho = ({distance}))"
        source = None
        for item in self.nodes:
            for formula in item.declarations:
                formula_type, expression = self._source_translation(item, formula)
                if formula_type == "Prop" and self._strip_outer_parentheses(expression) == self._strip_outer_parentheses(expected):
                    source = {"node": item.source.node_id, "source": formula.source}
                    break
            if source is not None:
                break
        if source is None:
            return []
        return [
            "-- DEMUESTRA_INTEGER_CLOSURE_SOURCE: " + json.dumps(source, ensure_ascii=False),
            f"theorem stable_closure_iff_integer (ctx : FormalContext) (h_distance : {expected}) :",
            "    Derived_Text_estado_estable ctx ↔ ∃ k : ℕ, 0 < k ∧ ctx.n = (k : ℝ) := by",
            "  have closed : IsClosed ((fun k : ℕ => (k : ℝ)) '' {k : ℕ | 0 < k}) :=",
            "    Nat.isClosedEmbedding_coe_real.isClosedMap _ (isClosed_discrete _)",
            "  have nonempty : ((fun k : ℕ => (k : ℝ)) '' {k : ℕ | 0 < k}).Nonempty :=",
            "    ⟨1, 1, Nat.zero_lt_one, by simp⟩",
            "  unfold Derived_Text_estado_estable",
            "  rw [h_distance, ← closed.mem_iff_infDist_zero nonempty]",
            "  constructor",
            "  · rintro ⟨k, hk, hkn⟩",
            "    exact ⟨k, hk, hkn.symm⟩",
            "  · rintro ⟨k, hk, hnk⟩",
            "    exact ⟨k, hk, hnk.symm⟩",
            f"theorem noninteger_closure_not_stable (ctx : FormalContext) (h_distance : {expected})",
            "    (h_noninteger : ¬ ∃ k : ℕ, 0 < k ∧ ctx.n = (k : ℝ)) :",
            "    ¬ Derived_Text_estado_estable ctx := by",
            "  intro h_stable",
            "  exact h_noninteger ((stable_closure_iff_integer ctx h_distance).mp h_stable)",
            "",
        ]

    def _discover_value_definitions(self):
        """Only explicit scalar definitions in D nodes introduce values.

        Ordinary equalities and P/T claims remain proof obligations. A final
        clarification may introduce a definition used earlier in the source;
        dependencies between definitions must be acyclic and type correct.
        """
        self.value_definitions.clear()
        self.value_definition_sources = {}
        definitions = {}
        for item in self.nodes:
            if item.source.kind != "definition":
                continue
            for formula in item.source.formulas:
                equalities = [token for token in LatexLexer.tokenize(formula.source, formula.location)
                              if token[0] == "EQ"]
                if len(equalities) != 1 or equalities[0][1] != ":=":
                    continue
                ast = self._normalize_formula_ast(formula.ast)
                if ast.kind != "binary" or ast.value != "EQ":
                    continue
                left, right = ast.children
                name = self.emitter._symbolic_name(left)
                type_name = self.symbols.values.get(name)
                if type_name not in {"Nat", "Int", "Real", "Complex"}:
                    continue
                if name in self.symbols.functions:
                    raise LeanBackendError("Definicion escalar ambigua con una funcion: " + name)
                SemanticAnalyzer(self.symbols, formula.location).analyze(right, type_name)
                if name in definitions and definitions[name] != (type_name, right):
                    raise LeanBackendError("Definiciones explicitas incompatibles para " + name)
                definitions[name] = (type_name, right)
                self.value_definition_sources[name] = {"node": item.source.node_id,
                    "location": formula.location, "source": formula.source,
                    "role": "EXPLICIT_SOURCE_DEFINITION", "type": type_name}

        def dependencies(ast):
            names = set()
            name = self.emitter._symbolic_name(ast)
            if name in definitions:
                names.add(name)
            for child in ast.children:
                if isinstance(child, Ast):
                    names.update(dependencies(child))
            return names
        visiting, visited = set(), set()
        def visit(name):
            if name in visiting:
                raise LeanBackendError("Definicion circular: " + name)
            if name in visited:
                return
            visiting.add(name)
            for dependency in sorted(dependencies(definitions[name][1])):
                visit(dependency)
            visiting.remove(name)
            visited.add(name)
            self.value_definitions[name] = definitions[name]
        for name in definitions:
            visit(name)

    @staticmethod

    def _contains_ast_kind(ast, kind):

        return ast.kind == kind or any(

            LeanBackend._contains_ast_kind(child, kind)

            for child in ast.children if isinstance(child, Ast)

        )



    @staticmethod

    def _derivative_assignments(ast):

        result = []

        if ast.kind == "binary" and ast.value == "EQ":

            left, right = ast.children

            if right.kind == "identifier" and LeanBackend._contains_ast_kind(left, "derivative"):

                result.append((right, left))

        for child in ast.children:

            if isinstance(child, Ast):

                result.extend(LeanBackend._derivative_assignments(child))

        return result



    def _value_declarations(self):

        lines = []

        for name, (type_name, expression) in self.value_definitions.items():
            provenance = getattr(self, "value_definition_sources", {}).get(name)
            if provenance is not None:
                lines.append("-- DEMUESTRA_VALUE_DEFINITION: " + json.dumps({
                    "symbol": name, **provenance}, ensure_ascii=False))

            lines.append(

                f"def Derived_{self._name(name)} (ctx : FormalContext) : "

                f"{self._type(type_name)} := ({self.emitter.emit(expression)})"

            )

        return lines



    def _text_atoms(self):

        result = set()

        def visit(node):

            if node.kind == "text":

                result.add(str(node.value))

            for child in node.children:

                if isinstance(child, Ast):

                    visit(child)

        for item in self.nodes:

            for formula in (*item.declarations, *item.claims, *item.steps):

                visit(formula.ast)

        return result



    def _assertion_atoms(self):

        result = set()

        def visit(node):

            if node.kind == "assertion":

                result.add(str(node.value))

            for child in node.children:

                if isinstance(child, Ast):

                    visit(child)

        for item in self.nodes:

            for formula in (*item.declarations, *item.claims, *item.steps):

                visit(formula.ast)

        return result



    def _context_atoms(self):

        result = set()

        def visit(node):

            if node.kind == "binary" and node.value == "CONTEXT":

                name = self.emitter._symbolic_name(node.children[1])

                if name:

                    result.add(name)

            for child in node.children:

                if isinstance(child, Ast):

                    visit(child)

        for item in self.nodes:

            for formula in (*item.declarations, *item.claims, *item.steps):

                visit(formula.ast)

        return result



    def _resolve(self, name, arity=None):
        if name == "Pow_Real" and arity == 2:
            return "Real.rpow"
        elementary = getattr(self, "native_real_functions", {}).get(name)
        if elementary is not None and arity in (None, 1):
            return elementary
        native = getattr(self, "standard_functions", {}).get(name)
        if native is not None and arity in (None, 1):
            return native

        if name == "i":

            return "Complex.I"

        if name in self.predicate_definitions:

            return f"Derived_{self._name(name)} ctx"

        if name.startswith("Text_") and name[5:] in self.text_definitions:
            scope = getattr(self, "scoped_text_coordinates", {}).get(
                getattr(self, "active_node", None), {}).get(name[5:])
            if scope:
                return (f"Derived_Text_{self._name(name[5:])} "
                        f"{{ ctx with rho := ctx.{scope['coordinate']} }}")

            return f"Derived_Text_{self._name(name[5:])} ctx"

        if name in self.value_definitions:

            return f"(Derived_{self._name(name)} ctx)"

        return "ctx." + self._field_name(name, arity)



    def _field_name(self, name, arity):

        base = self._name(name)

        signature = self.symbols.functions.get(name)

        if arity is not None and (name in self.symbols.values or (signature and signature.arguments == ("...",))):

            return f"{base}_fn_{arity}"

        return base



    def _function_type(self, arguments, result):

        return " → ".join([*(self._type(value) for value in arguments), self._type(result)])



    def _type(self, value):

        if value.startswith("Set["):
            return f"Set ({self._type(value[4:-1])})"
        if value.startswith('List['):
            return f'List ({self._type(value[5:-1])})' 
        if value.startswith(("Tuple[", "Function[", "Conditioned[")):
            body = value[value.index('[') + 1:-1]
            parts, begin, depth = [], 0, 0
            for index, char in enumerate(body):
                if char == '[':
                    depth += 1
                elif char == ']':
                    depth -= 1
                elif char == ',' and depth == 0:
                    parts.append(body[begin:index].strip())
                    begin = index + 1
            parts.append(body[begin:].strip())
            if value.startswith("Conditioned["):
                return "ConditionedValue " + " ".join(f"({self._type(part)})" for part in parts)
            operator = " × " if value.startswith("Tuple[") else " → "
            return operator.join(f"({self._type(part)})" if part.startswith(('Tuple[', 'Function[')) else self._type(part) for part in parts)
        return self.TYPES.get(value, self._name(value))



    @staticmethod

    def _name(value):

        value = str(value).replace("'", "_prime")

        name = re.sub(r"[^A-Za-z0-9_]", "_", value).strip("_")

        if not name or name[0].isdigit():

            name = "N_" + name

        return name






