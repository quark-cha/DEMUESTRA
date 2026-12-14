import re
try:
    from .formal_ast import Ast, derivative_symbol, expand_derivative
    from .formal_semantic import FunctionType, SymbolTable, type_components
except ImportError:
    from PackPublica_formal_ast import Ast, derivative_symbol, expand_derivative
    from PackPublica_formal_semantic import FunctionType, SymbolTable, type_components


class SymbolInferenceError(ValueError):
    pass


class SymbolInference:
    """Infiere declaraciones Lean desde el uso matematico, no desde nombres."""

    def __init__(self):
        self.table = SymbolTable()
        self.table.domains.update({
            "N": "Nat", "Nat": "Nat", "Z": "Int", "Int": "Int",
            "R": "Real", "Real": "Real", "C": "Complex", "Complex": "Complex",
        })
        self.table.functions.update({
            "Re": FunctionType(("Complex",), "Real"),
            "Im": FunctionType(("Complex",), "Real"),
            "abs": FunctionType(("Real",), "Real"),
            "zeta": FunctionType(("Complex",), "Complex"),
        })
        self.table.values["i"] = "Complex"
        self._sets = {}
        self._set_elements = {}
        self._set_nodes = {}
        self._numeric = set()
        self._complex = set()
        self._calls = {}

    def infer(self, classified_nodes):
        classified_nodes = tuple(classified_nodes)
        # An explicit prose declaration supplies the same domain as n in N.
        # Do not infer naturalness from the mere presence of a finite sum.
        pattern = re.compile(r"(?:^|\bdonde\s+)([A-Za-z][A-Za-z0-9_]*)\s+es\s+un\s+entero\s+no\s+negativo\b", re.I | re.M)
        for item in classified_nodes:
            prose = getattr(getattr(item, "source", None), "prose", "")
            for match in pattern.finditer(prose):
                self.table.declare_value(match.group(1), "Nat")
        formulas = [
            formula.ast
            for node in classified_nodes
            for formula in (*node.declarations, *node.claims, *node.steps)
        ]
        for ast in formulas:
            self._constraints(ast)
        for name in sorted(self._all_names(formulas)):
            if name in self.table.domains or name in self.table.functions or name in self.table.values:
                continue
            if name in self._sets:
                element = self._set_elements.get(name)
                element_type = "Complex" if element in self._complex else self._sets[name]
                self.table.values[name] = f"Set[{element_type}]"
            elif name in self._complex:
                self.table.values[name] = "Complex"
            else:
                self.table.values[name] = "Real"
        for name, entries in self._calls.items():
            arities = {len(args) for args, _ in entries}
            if len(arities) != 1:
                self.table.functions.setdefault(name, FunctionType(("...",), "Real"))
                continue
            args, result = entries[-1]
            columns = zip(*(entry_args for entry_args, _ in entries))
            argument_types = tuple(self._widest(self._node_type(arg) for arg in column) for column in columns)
            results = {item_result for _, item_result in entries if item_result}
            if "Prop" in results:
                result_type = "Prop"
            elif results:
                result_type = self._widest(results)
            else:
                result_type = "Real"
            self.table.functions.setdefault(name, FunctionType(argument_types, result_type))
        for name, element in self._set_nodes.items():
            self.table.values[name] = f"Set[{self._widest(self._node_type(value) for value in element)}]"
        for ast in formulas:
            self._harmonize_set_equalities(ast)
        self._infer_indexed_families(formulas)
        return self.table

    def _infer_indexed_families(self, formulas):
        occurrences = {}
        occurrence_types = {}
        bound_families = set()
        def visit(node, bound=None):
            bound = {} if bound is None else bound
            if node.kind == "summation":
                variable, lower, upper, body = node.children
                visit(lower, bound)
                visit(upper, bound)
                scope = dict(bound)
                if variable.kind == "identifier":
                    scope[variable.value] = "Real" if node.value == "finite_set" else "Nat"
                visit(body, scope)
                return
            if node.kind == "subscript":
                base = self._name(node.children[0])
                if base:
                    occurrences.setdefault(base, []).append(node)
                    index = node.children[1]
                    occurrence_types[id(node)] = (
                        bound[index.value] if index.kind == "identifier" and index.value in bound
                        else self._node_type(index)
                    )
                    if index.kind == "identifier" and index.value in bound:
                        bound_families.add(base)
            for child in node.children:
                if isinstance(child, Ast):
                    visit(child, bound)
        for ast in formulas:
            visit(ast)
        for base, nodes in occurrences.items():
            if base not in bound_families and not any(node.children[1].kind == "binary" and
                       node.children[1].value in {"PLUS", "MINUS", "MUL", "DIV"}
                       for node in nodes):
                continue
            index_types = [occurrence_types[id(node)] for node in nodes]
            if any(kind not in {"Nat", "Int", "Real"} for kind in index_types):
                continue
            result_types = [self.table.values.get(self._name(node), "Real") for node in nodes]
            signature = FunctionType((self._widest(index_types),), self._widest(result_types))
            existing = self.table.functions.get(base)
            if existing is not None and existing != signature:
                numeric = {"Nat", "Int", "Real", "Complex"}
                if (len(existing.arguments) != 1 or
                    existing.arguments[0] not in {"Nat", "Int", "Real"} or
                    existing.result not in numeric or signature.result not in numeric):
                    raise SymbolInferenceError(f"Tipos incompatibles de {base}: funcion y familia indexada.")
                signature = FunctionType((self._widest((existing.arguments[0], signature.arguments[0])),),
                                         self._widest((existing.result, signature.result)))
            self.table.functions[base] = signature
            self.table.indexed_families.add(base)

    @staticmethod
    def _widest(types):
        order = ["Nat", "Int", "Real", "Complex"]
        values = list(types)
        if values and all(value.startswith("Tuple[") and value.endswith("]") for value in values):
            components = [value[6:-1].split(",") for value in values]
            if len({len(value) for value in components}) == 1 and not any(
                "[" in item or "]" in item for value in components for item in value
            ):
                return "Tuple[" + ",".join(SymbolInference._widest(column) for column in zip(*components)) + "]"
        if values and all(value.startswith('Conditioned[') for value in values):
            components = [type_components(value) for value in values]
            return 'Conditioned[' + ','.join(SymbolInference._widest(column) for column in zip(*components)) + ']'
        numeric = [item for item in values if item in order]
        return order[max(order.index(item) for item in numeric)] if len(numeric) == len(values) else values[-1]

    def _constraints(self, node, expected=None):
        if node.kind in {"sequence_limit", "converges"}:
            variable, target, expression = node.children[:3]
            if variable.kind == "identifier" and target.kind == "constant" and target.value == "INFINITY":
                def counts_partial_sums(value):
                    if value.kind == "summation" and value.value != "finite_set":
                        upper = value.children[2]
                        if upper.kind == "identifier" and upper.value == variable.value:
                            return True
                    return any(counts_partial_sums(child) for child in value.children)
                if counts_partial_sums(expression):
                    # A limit of partial sums is a sequence in its counting
                    # parameter. An isolated finite sum does not imply this.
                    self.table.values.setdefault(variable.value, "Nat")
        if node.kind == 'power' and (node.children[0].kind == 'set' or self._node_type(node.children[0]).startswith('Set[')):
            name = self._name(node.children[1])
            if name and name not in self.table.values:
                self.table.values[name] = 'Nat'
        if node.kind == "assertion":
            if (self._node_type(node.children[0]) != "Prop"
                    or str(node.value).startswith("description_")):
                name = "Assertion_" + str(node.value)
                self._calls.setdefault(name, []).append((node.children, "Prop"))
            for child in node.children:
                self._constraints(child)
            return
        if (
            node.kind == "binary" and node.value == "COLON"
            and node.children[1].kind == "binary"
            and node.children[1].value == "MAPSTO"
        ):
            function, arrow = node.children
            name = self._name(function)
            domain, codomain = arrow.children
            output = (codomain.children[0] if codomain.kind == "binary" and
                      codomain.value == "IN" else codomain)
            if name:
                self._calls.setdefault(name, []).append(
                    ((domain,), self._node_type(output))
                )
            self._constraints(domain)
            self._constraints(codomain)
            return
        if node.kind == "derivative":
            expanded = expand_derivative(node)
            if expanded is not None:
                self._constraints(expanded, expected)
                return
            subject, variable = node.children
            if variable.kind == "identifier":
                self.table.functions.setdefault(
                    "Derivative_" + str(variable.value),
                    FunctionType(("Real",), "Real"),
                )
            if subject.kind == "identifier":
                self.table.values.setdefault(
                    "DerivativeSubject_" + str(subject.value), "Real"
                )
            return
        if node.kind == "quantifier" and len(node.children) == 3:
            variable, domain, body = node.children
            domain_name = self._name(domain)
            variable_name = self._name(variable)
            if domain_name and variable_name:
                self._sets.setdefault(domain_name, "Real")
                self._set_elements.setdefault(domain_name, variable_name)
                if self._contains_call(body, "Re", variable_name) or self._contains_call(body, "zeta", variable_name):
                    self._sets[domain_name] = "Complex"
                    self._set_elements[domain_name] = variable_name
        if node.kind == "binary" and node.value == "EQ":
            left, right = node.children
            left_name = self._name(left)
            if (left.kind == "identifier" and left_name in {"N", "Z", "R", "C"}
                and right.kind not in {"set", "set_builder"}
                and self._node_type(right) in {"Nat", "Int", "Real", "Complex"}):
                self.table.domains.pop(left_name, None)
                self.table.values[left_name] = self._node_type(right)
            if left_name and right.kind in {"set", "set_builder"}:
                element = right.children[0] if right.children else None
                element_name = self._name(element) if element else None
                self._sets[left_name] = "Real"
                self._set_nodes.setdefault(left_name, []).append(element)
                if element_name:
                    self._set_elements[left_name] = element_name
            if left_name:
                right_type = self._node_type(right)
                if right_type.startswith("Set["):
                    self.table.values[left_name] = right_type
            # Equality constrains both sides to the same type. Passing that
            # expectation into nested calls lets inverse identities infer
            # codomains such as f : Real -> Complex without using names.
            self._constraints(left, self._node_type(right))
            self._constraints(right, self._node_type(left))
            return
        if node.kind == "binary" and node.value in {"IN", "NOTIN"}:
            left, right = node.children
            domain = self._domain_type(right)
            left_name = self._name(left)
            right_name = self._name(right)
            # Membership constrains the element even when it is a function
            # application.  Without this, n(f^-1(z)) kept the default Real
            # result while N+ was emitted as Set Nat.
            if domain:
                self._constraints(left, domain)
            if left_name and domain:
                previous = self.table.values.get(left_name)
                numeric = {"Nat", "Int", "Real", "Complex"}
                self.table.values[left_name] = (
                    self._widest((previous, domain))
                    if previous in numeric and domain in numeric else domain
                )
            elif left_name and right_name:
                self._sets[right_name] = "Real"
                self._set_elements[right_name] = left_name
        if node.kind == "binary" and node.value == "CONG":
            for child in node.children:
                name = self._name(child)
                if name and name not in self.table.values:
                    self.table.values[name] = "Set[Real]"
        if node.kind == "binary" and node.value == "UNION":
            left, right = node.children
            left_name = self._name(left)
            right_name = self._name(right)
            left_type = self._node_type(left)
            right_type = self._node_type(right)
            set_type = left_type if left_type.startswith("Set[") else right_type
            if not set_type.startswith("Set["):
                set_type = "Set[Real]"
            if left_name:
                self.table.values[left_name] = set_type
            if right_name:
                self.table.values[right_name] = set_type
        if node.kind in {"call", "apply"}:
            name, args = self._call(node)
            if name:
                self._calls.setdefault(name, []).append((args, expected))
            if name in {"Re", "Im"} and args:
                arg = self._name(args[0])
                if arg:
                    self._complex.add(arg)
            if name == "zeta" and args:
                arg = self._name(args[0])
                if arg:
                    self._complex.add(arg)
        if node.kind == "summation":
            variable, _lower, _upper, body = node.children
            previous = self.table.values.get(variable.value) if variable.kind == "identifier" else None
            if variable.kind == "identifier":
                self.table.values[variable.value] = "Real" if node.value == "finite_set" else "Nat"
            try:
                self._constraints(body, expected)
            finally:
                if variable.kind == "identifier":
                    if previous is None:
                        self.table.values.pop(variable.value, None)
                    else:
                        self.table.values[variable.value] = previous
            return
        child_expected = "Prop" if node.kind == "binary" and node.value in {"AND", "OR", "IMPLIES", "IFF"} else None
        for child in node.children:
            if isinstance(child, Ast):
                self._constraints(child, child_expected)

    def _node_type(self, node):
        if node.kind == "number":
            return "Nat"
        if node.kind == "derivative":
            expanded = expand_derivative(node)
            if expanded is not None:
                return self._node_type(expanded)
            return "Real"
        if node.kind == "unary" and node.value == "NEG":
            child_type = self._node_type(node.children[0])
            return "Int" if child_type == "Nat" else child_type
        if node.kind == "unary" and node.value == "PM":
            child_type = self._node_type(node.children[0])
            return "Int" if child_type == "Nat" else child_type
        if node.kind == "text":
            return "Prop"
        if node.kind == "assertion":
            return "Prop"
        if node.kind in {"call", "apply"}:
            name, _ = self._call(node)
            signature = self.table.functions.get(name)
            if signature:
                return signature.result
        if node.kind == 'set':
            return 'Set[' + self._widest(self._node_type(child) for child in node.children) + ']'
        if node.kind == 'power':
            base_type = self._node_type(node.children[0])
            if base_type.startswith('Set['):
                if node.children[1].kind == 'sign':
                    return base_type
                return 'Set[List[' + base_type[4:-1] + ']]'
            symbolic = self._name(node)
            if symbolic in self.table.values:
                return self.table.values[symbolic]
            base, exponent = (self._node_type(child) for child in node.children)
            if base in {'Nat', 'Int', 'Real', 'Complex'} and exponent in {'Nat', 'Int', 'Real', 'Complex'}:
                return base if exponent in {'Nat', 'Int'} else self._widest((base, exponent))
        if node.kind == "tuple":
            return "Tuple[" + ",".join(self._node_type(child) for child in node.children) + "]"
        if node.kind == "binary" and node.value == "GIVEN":
            return "Conditioned[" + ",".join(self._node_type(child) for child in node.children) + "]"
        if node.kind == "binary" and node.value in {"PLUS", "MINUS", "PM", "MUL", "DIV"}:
            return self._widest(self._node_type(child) for child in node.children)
        if node.kind == "binary" and node.value in {
            "EQ", "NE", "LT", "LE", "GT", "GE", "IN", "NOTIN",
            "SUBSET", "SUBSETEQ", "CONG", "AND", "OR", "IMPLIES", "IFF",
        }:
            return "Prop"
        if node.kind == "binary" and node.value == "UNION":
            left = self._node_type(node.children[0])
            right = self._node_type(node.children[1])
            if left.startswith("Set["):
                return left
            if right.startswith("Set["):
                return right
            return "Set[Real]"
        if node.kind == "summation":
            return self._node_type(node.children[3])
        name = self._name(node)
        if name in self.table.values:
            return self.table.values[name]
        domain = self._domain_type(node)
        if domain:
            return f"Set[{domain}]"
        if name in self._complex:
            return "Complex"
        return "Real"

    def _all_names(self, nodes):
        result = set()
        def visit(node):
            if node.kind == "derivative":
                expanded = expand_derivative(node)
                if expanded is not None:
                    visit(expanded)
                return
            name = self._name(node)
            if name and node.kind in {"identifier", "subscript", "decorated", "power"}:
                result.add(name)
            for child in node.children:
                if isinstance(child, Ast):
                    visit(child)
        for node in nodes:
            visit(node)
        return result

    def _domain_type(self, node):
        if node.kind == 'power':
            power_type = self._node_type(node)
            if power_type.startswith('Set['):
                return power_type[4:-1]
        if node.kind == "power" and node.children[1].kind == "sign":
            node = node.children[0]
        name = self._name(node)
        return self.table.domains.get(name)

    def _call(self, node):
        if node.kind == "call":
            return node.value, node.children
        return self._name(node.children[0]), node.children[1:]

    def _contains_call(self, node, name, argument_name):
        if node.kind in {"call", "apply"}:
            call_name, args = self._call(node)
            if call_name == name and args and self._name(args[0]) == argument_name:
                return True
        return any(
            self._contains_call(child, name, argument_name)
            for child in node.children if isinstance(child, Ast)
        )

    def _harmonize_set_equalities(self, node):
        if node.kind == "binary" and node.value == "EQ":
            left, right = node.children
            if right.kind == "binary" and right.value == "UNION":
                names = [self._name(left), *(self._name(child) for child in right.children)]
                names = [name for name in names if name]
                set_types = [
                    self.table.values.get(name)
                    for name in names
                    if str(self.table.values.get(name, "")).startswith("Set[")
                ]
                if set_types:
                    precise = next(
                        (type_name for type_name in set_types if type_name != "Set[Real]"),
                        set_types[0],
                    )
                    for name in names:
                        self.table.values[name] = precise
        if node.kind == "binary" and node.value == "UNION":
            names = [self._name(child) for child in node.children]
            names = [name for name in names if name]
            set_types = [
                self.table.values.get(name)
                for name in names
                if str(self.table.values.get(name, "")).startswith("Set[")
            ]
            if set_types:
                precise = next(
                    (type_name for type_name in set_types if type_name != "Set[Real]"),
                    set_types[0],
                )
                for name in names:
                    self.table.values[name] = precise
        for child in node.children:
            if isinstance(child, Ast):
                self._harmonize_set_equalities(child)

    def _name(self, node):
        if node.kind == "derivative":
            return derivative_symbol(node)
        if node.kind in {"identifier", "number", "sign", "constant"}:
            return str(node.value)
        if node.kind == "decorated":
            inner = self._name(node.children[0])
            return f"{node.value}_{inner}" if inner else None
        if node.kind == "subscript":
            left, right = (self._name(child) for child in node.children)
            return f"{left}_{right}" if left and right else None
        if node.kind == "tuple":
            values = [self._name(child) for child in node.children]
            return "_".join(values) if all(values) else None
        if (
            node.kind == "power"
            and node.children[0].kind in {"subscript", "decorated"}
            and node.children[1].kind in {"identifier", "text"}
        ):
            left, right = (self._name(child) for child in node.children)
            return f"{left}_{right}" if left and right else None
        if node.kind == "power" and node.children[1].kind == "unary" and node.children[1].value == "NEG":
            left = self._name(node.children[0])
            return f"{left}_inv" if left else None
        if node.kind == "limit":
            left, right = (self._name(child) for child in node.children)
            return f"{left}_to_{right}" if left and right else None
        return None
