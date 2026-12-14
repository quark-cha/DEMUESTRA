import re
from dataclasses import dataclass


class FormalSyntaxError(ValueError):
    pass


@dataclass(frozen=True)
class Ast:
    kind: str
    value: str | None = None
    children: tuple = ()


def derivative_symbol(node):
    """Return the stable symbol used for an atomic differential expression."""
    if node.kind != "derivative":
        raise ValueError("derivative_symbol requiere un nodo derivative")

    def fragment(value):
        if value.kind in {"identifier", "number", "constant", "sign"}:
            return str(value.value)
        if value.kind == "power":
            return f"{fragment(value.children[0])}_pow_{fragment(value.children[1])}"
        if value.kind == "subscript":
            return f"{fragment(value.children[0])}_{fragment(value.children[1])}"
        if value.kind == "decorated":
            return f"{value.value}_{fragment(value.children[0])}"
        if value.kind == "unary":
            return f"{str(value.value).lower()}_{fragment(value.children[0])}"
        if value.kind == "binary":
            operation = {
                "PLUS": "plus", "MINUS": "minus", "MUL": "mul", "DIV": "div",
            }.get(value.value, str(value.value).lower())
            return f"{fragment(value.children[0])}_{operation}_{fragment(value.children[1])}"
        return value.kind

    subject, variable = node.children
    raw = f"derivative_{node.value}_{fragment(subject)}_by_{fragment(variable)}"
    return re.sub(r"[^A-Za-z0-9_]", "_", raw).strip("_")


def expand_derivative(node):
    """Expand elementary symbolic derivatives; leave unknown ones atomic."""
    if node.kind != "derivative" or node.value != "1":
        return None
    subject, variable = node.children
    if variable.kind != "identifier":
        return None

    def derive(expression):
        if expression.kind in {"number", "constant"}:
            return Ast("number", "0")
        if expression.kind == "identifier":
            if expression.value == f"d{variable.value}":
                return Ast("number", "1")
            if str(expression.value).startswith("d") and len(str(expression.value)) > 1:
                subject = Ast("identifier", str(expression.value)[1:])
                return Ast("derivative", "1", (subject, variable))
            return Ast("derivative", "1", (expression, variable))
        if expression.kind == "unary" and expression.value == "NEG":
            return Ast("unary", "NEG", (derive(expression.children[0]),))
        if expression.kind == "binary" and expression.value in {"PLUS", "MINUS"}:
            return Ast("binary", expression.value, tuple(derive(child) for child in expression.children))
        if expression.kind == "binary" and expression.value == "MUL":
            left, right = expression.children
            return Ast("binary", "PLUS", (
                Ast("binary", "MUL", (derive(left), right)),
                Ast("binary", "MUL", (left, derive(right))),
            ))
        if (
            expression.kind == "power"
            and expression.children[1].kind == "number"
            and str(expression.children[1].value).isdigit()
        ):
            base, exponent = expression.children
            order = int(exponent.value)
            if order == 0:
                return Ast("number", "0")
            lower_power = base if order == 2 else Ast(
                "power", None, (base, Ast("number", str(order - 1)))
            )
            return Ast("binary", "MUL", (
                Ast("binary", "MUL", (Ast("number", str(order)), lower_power)),
                derive(base),
            ))
        return Ast("derivative", "1", (expression, variable))

    if subject.kind not in {"binary", "power", "unary"}:
        return None
    expanded = derive(subject)
    # Unsupported expressions stay atomic instead of expanding into themselves.
    return None if expanded == node else expanded


class LatexLexer:
    """Lexer determinista para el lenguaje matematico de PUBLICAR."""

    COMMANDS = {
        "forall": "FORALL",
        "exists": "EXISTS",
        "in": "IN",
        "mid": "GIVEN",
        "notin": "NOTIN",
        "land": "AND",
        "wedge": "AND",
        "lor": "OR",
        "vee": "OR",
        "neg": "NOT",
        "lnot": "NOT",
        "Rightarrow": "IMPLIES",
        "Longrightarrow": "IMPLIES",
        "implies": "IMPLIES",
        "iff": "IFF",
        "Leftrightarrow": "IFF",
        "leftrightarrow": "CORRESPONDS",
        "Longleftrightarrow": "IFF",
        "longleftrightarrow": "CORRESPONDS",
        "le": "LE",
        "leq": "LE",
        "ge": "GE",
        "geq": "GE",
        "neq": "NE",
        "ne": "NE",
        "lt": "LT",
        "gt": "GT",
        "pm": "PM",
        "times": "MUL",
        "cdot": "MUL",
        "mathbb": "MATHBB",
        "operatorname": "OPERATOR",
        "Re": "RE",
        "Im": "RE",
        "frac": "FRAC",
        "tfrac": "FRAC",
        "to": "TO",
        "longrightarrow": "MAPSTO",
        "mapsto": "MAPSTO",
        "lim": "LIMIT",
        "sum": "SUM",
        "sqrt": "SQRT",
        "log": "LOG",
        "infty": "INFINITY",
        "pi": "PI",
        "mathcal": "MODIFIER",
        "mathsf": "MODIFIER",
        "mathbf": "MODIFIER",
        "tilde": "MODIFIER",
        "subset": "SUBSET",
        "subseteq": "SUBSETEQ",
        "cong": "CONG",
        "sqcup": "UNION",
        "cup": "UNION",
        "ldots": "ELLIPSIS",
        "zeta": "IDENT_COMMAND",
        "varepsilon": "IDENT_COMMAND",
        "rho": "IDENT_COMMAND",
        "lambda": "IDENT_COMMAND",
    }

    SIMPLE = {
        "=": "EQ", "<": "LT", ">": "GT", "+": "PLUS", "-": "MINUS",
        "*": "MUL", "/": "DIV", "(": "LPAREN", ")": "RPAREN",
        "[": "LBRACK", "]": "RBRACK", "{": "LBRACE", "}": "RBRACE",
        ",": "COMMA", ":": "COLON", "|": "BAR", "^": "CARET", "_": "SUB",
    }

    SKIP_COMMANDS = {"left", "right", "quad", "qquad", "rm", "mathrm"}

    @classmethod
    def tokenize(cls, source, location=None):
        text = normalize_display_continuations(str(source or ""))
        tokens = []
        index = 0
        while index < len(text):
            char = text[index]
            if char.isspace() or char in "$.;":
                index += 1
                continue
            if char == "\\":
                if index + 1 < len(text) and text[index + 1] in ",;! ":
                    index += 2
                    continue
                if index + 1 < len(text) and text[index + 1] in "{}":
                    brace = text[index + 1]
                    tokens.append(("SET_LBRACE" if brace == "{" else "SET_RBRACE", brace, index))
                    index += 2
                    continue
                match = re.match(r"\\([A-Za-z]+)", text[index:])
                if not match:
                    raise cls._error(text, index, location, "comando LaTeX incompleto")
                command = match.group(1)
                index += len(match.group(0))
                if command == "text" and index < len(text) and text[index] == "{":
                    end = index + 1
                    depth = 1
                    while end < len(text) and depth:
                        depth += (text[end] == "{") - (text[end] == "}")
                        end += 1
                    if depth:
                        raise cls._error(text, index, location, "texto LaTeX sin cerrar")
                    value = re.sub(r"\s+", "_", text[index + 1:end - 1].strip())
                    logical = {"y": "AND", "and": "AND", "en": "CONTEXT", "in": "CONTEXT"}
                    tokens.append((logical.get(value.lower(), "TEXT"), value or "texto", index))
                    index = end
                    continue
                if command in cls.SKIP_COMMANDS:
                    continue
                token = cls.COMMANDS.get(command)
                if token is None:
                    tokens.append(("IDENT", command, index))
                else:
                    tokens.append((token, command, index))
                continue
            # A definition states an equality; recognition does not prove it.
            # Keep the source spelling in the token and the original formula.
            if text.startswith(":=", index):
                tokens.append(("EQ", ":=", index))
                index += 2
                continue
            if char in cls.SIMPLE:
                tokens.append((cls.SIMPLE[char], char, index))
                index += 1
                continue
            number = re.match(r"(?:[0-9]+(?:\.[0-9]+)?)", text[index:])
            if number:
                value = number.group(0)
                tokens.append(("NUMBER", value, index))
                index += len(value)
                continue
            ident = re.match(r"[A-Za-z][A-Za-z0-9']*", text[index:])
            if ident:
                value = ident.group(0)
                tokens.append(("IDENT", value, index))
                index += len(value)
                continue
            raise cls._error(text, index, location, f"simbolo no reconocido {char!r}")
        tokens.append(("EOF", "", len(text)))
        return tokens

    @staticmethod
    def _error(source, index, location, message):
        where = f" en {location}" if location else ""
        return FormalSyntaxError(
            f"Error lexico{where}: {message} en columna {index + 1}. Formula: {source.strip()}"
        )


class FormalParser:
    """Parser Pratt para proposiciones y expresiones matematicas."""

    PRECEDENCE = {
        "COLON": 5,
        "GIVEN": 7,
        "MAPSTO": 6,
        "IFF": 10, "CORRESPONDS": 10, "IMPLIES": 20, "OR": 30, "AND": 40,
        "CONTEXT": 45,
        "EQ": 50, "NE": 50, "LT": 50, "LE": 50, "GT": 50, "GE": 50,
        "IN": 50, "NOTIN": 50, "SUBSET": 50, "SUBSETEQ": 50,
        "CONG": 50,
        "UNION": 55,
        "PLUS": 60, "MINUS": 60, "PM": 60,
        "MUL": 70, "DIV": 70,
    }

    def __init__(self, source, location=None):
        self.source = str(source or "")
        self.location = location
        self.tokens = LatexLexer.tokenize(self.source, location)
        self.index = 0

    def parse(self):
        # Una etiqueta formal como P_{ST}: nombra la formula, no forma parte de ella.
        colon = self._declaration_label_colon()
        if colon is not None:
            self.index = colon + 1
        result = self._expr(0)
        comma_values = []
        while self._accept("COMMA"):
            self._reject_trailing_universal(result)
            if self._current()[0] in {"EOF", "RBRACE", "RBRACK", "RPAREN", "SET_RBRACE"}:
                break
            comma_values.append(self._expr(0))
        if comma_values:
            # ``n = 1, 2, 3, ...`` is an enumeration, but
            # ``dy = 0, dz = 0`` is a conjunction of complete propositions.
            # The old code discarded the EQ node in the latter case and kept
            # only its operands, corrupting the formula before type checking.
            if (
                result.kind == "binary"
                and result.value == "EQ"
                and not any(self._propish(value) for value in comma_values)
            ):
                result = Ast("enumeration", None, (*result.children, *comma_values))
            elif result.kind == "tuple" and all(self._propish(value) for value in comma_values):
                condition = comma_values[0]
                for value in comma_values[1:]:
                    condition = Ast("binary", "AND", (condition, value))
                result = Ast("set_builder", None, (result, condition))
            elif all(self._propish(value) for value in (result, *comma_values)):
                for value in comma_values:
                    result = Ast("binary", "AND", (result, value))
            else:
                result = Ast("tuple", None, (result, *comma_values))
        while self._accept("RBRACE"):
            pass
        self._expect("EOF")
        return result

    def _declaration_label_colon(self):
        if not re.match(
            r"^\s*(?:\\boxed\s*\{\s*)?[DAPT]"
            r"(?:_\s*\{[^}]+\}|_[A-Za-z0-9]+)"
            r"(?:\([^)]*\))?\s*:",
            self.source,
        ):
            return None
        depth = 0
        for index, token in enumerate(self.tokens):
            if token[0] in {"LPAREN", "LBRACK", "LBRACE", "SET_LBRACE"}:
                depth += 1
            elif token[0] in {"RPAREN", "RBRACK", "RBRACE", "SET_RBRACE"}:
                depth -= 1
            elif token[0] == "COLON":
                return index
            if token[0] in {"EQ", "IFF", "IMPLIES"}:
                return None
        return None

    def _current(self):
        return self.tokens[self.index]

    def _accept(self, kind):
        if self._current()[0] == kind:
            token = self._current()
            self.index += 1
            return token
        return None

    def _expect(self, kind):
        token = self._accept(kind)
        if token is None:
            actual = self._current()
            raise FormalSyntaxError(
                f"Error sintactico en {self.location or 'formula'}: se esperaba {kind}, "
                f"se encontro {actual[0]} ({actual[1]!r}). Formula: {self.source.strip()}"
            )
        return token

    def _expr(self, minimum):
        left = self._postfix(self._prefix())
        while True:
            kind = self._current()[0]
            precedence = self.PRECEDENCE.get(kind, -1)
            implicit = kind in {
                "NUMBER", "IDENT", "IDENT_COMMAND", "MATHBB", "MODIFIER", "RE", "OPERATOR", "FRAC",
                "SQRT", "LOG", "PI", "INFINITY", "TEXT", "LPAREN", "LBRACE", "LBRACK",
            }
            if (implicit and kind == "TEXT" and left.kind == "assertion"
                    and str(left.value).startswith("description_")):
                token = self._current()
                self.index += 1
                left = Ast("assertion", left.value + "__" + token[1], left.children)
                continue
            if implicit and kind == "TEXT" and minimum > self.PRECEDENCE["AND"]:
                break
            if implicit and kind == "TEXT" and minimum <= self.PRECEDENCE["AND"]:
                token = self._current()
                self.index += 1
                left = Ast("assertion", token[1], (left,))
                continue
            if implicit:
                kind = "AND" if self._current()[0] == "TEXT" and self._propish(left) else "MUL"
                precedence = self.PRECEDENCE[kind]
            if precedence < minimum:
                break
            if implicit:
                operator = ("MUL", "implicit", self._current()[2])
            else:
                operator = self._current()
                self.index += 1
            right_minimum = precedence if kind == "IMPLIES" else precedence + 1
            right = self._expr(right_minimum)
            if implicit and operator[0] == "MUL" and left.kind == "text":
                # Text adjoining mathematics is a description with an explicit
                # parameter, never an arithmetic product or a proved assertion.
                left = Ast("assertion", "description_" + left.value + "__ARG", (right,))
                continue
            if (implicit and operator[0] == "MUL" and left.kind == "assertion"
                    and str(left.value).startswith("description_")):
                subject = left.children[0]
                parameters = subject.children if subject.kind == "tuple" else (subject,)
                left = Ast("assertion", left.value + "__ARG", (Ast("tuple", None, (*parameters, right)),))
                continue
            if operator[0] == "PLUS" and all(
                    value.kind == "text" or (value.kind == "assertion"
                    and str(value.value).startswith("description_"))
                    for value in (left, right)):
                # Preserve a descriptive combination, without asserting an
                # arithmetic sum or replacing the source operator by AND.
                left = Ast("assertion", "description_combination_PLUS",
                           (Ast("tuple", None, (left, right)),))
                continue
            comparison = {"EQ", "NE", "LT", "LE", "GT", "GE", "IN", "NOTIN"}
            if operator[0] in comparison and left.kind == "binary" and left.value in comparison:
                left = Ast("binary", "AND", (
                    left,
                    Ast("binary", operator[0], (left.children[1], right)),
                ))
            elif operator[0] in comparison and left.kind == "binary" and left.value == "AND":
                previous = self._last_comparison(left, comparison)
                if previous is not None:
                    left = Ast("binary", "AND", (
                        left,
                        Ast("binary", operator[0], (previous.children[1], right)),
                    ))
                else:
                    left = Ast("binary", operator[0], (left, right))
            elif operator[0] == "IFF" and left.kind == "binary" and left.value == "IFF":
                left = Ast("binary", "AND", (
                    left,
                    Ast("binary", "IFF", (left.children[1], right)),
                ))
            elif operator[0] == "IFF" and left.kind == "binary" and left.value == "AND":
                previous = self._last_comparison(left, {"IFF"})
                if previous is not None:
                    left = Ast("binary", "AND", (
                        left,
                        Ast("binary", "IFF", (previous.children[1], right)),
                    ))
                else:
                    left = Ast("binary", "IFF", (left, right))
            elif operator[0] == "MAPSTO" and left.kind == "binary" and left.value == "MAPSTO":
                left = Ast("binary", "AND", (
                    left,
                    Ast("binary", "MAPSTO", (left.children[1], right)),
                ))
            elif operator[0] == "MAPSTO" and left.kind == "binary" and left.value == "AND":
                previous = self._last_comparison(left, {"MAPSTO"})
                if previous is not None:
                    left = Ast("binary", "AND", (
                        left,
                        Ast("binary", "MAPSTO", (previous.children[1], right)),
                    ))
                else:
                    left = Ast("binary", "MAPSTO", (left, right))
            elif operator[0] == "EQ" and left.kind == "sequence_limit":
                variable, target, expression = left.children
                left = Ast("converges", None, (variable, target, expression, right))
            else:
                left = Ast("binary", operator[0], (left, right))
        if minimum == 0:
            self._reject_trailing_universal(left)
        return left

    def _reject_trailing_universal(self, proposition):
        if self._current()[0] != "FORALL" or not self._propish(proposition):
            return
        saved_index = self.index
        trailing = False
        try:
            self.index += 1
            self._expect("IDENT")
            if self._accept("IN"):
                self._expr(51)
            trailing = all(
                token[0] in {"EOF", "RBRACE", "RBRACK", "RPAREN", "SET_RBRACE"}
                for token in self.tokens[self.index:]
            )
        except FormalSyntaxError:
            pass
        finally:
            self.index = saved_index
        if trailing:
            raise FormalSyntaxError(
                f"CUANTIFICADOR_UNIVERSAL_AL_FINAL en {self.location or 'formula'}: "
                "se detecto un 'para todo' al final de la afirmacion. "
                "Coloque el cuantificador al principio, conservando su dominio y alcance. "
                "En esta afirmacion el orden no cambia su significado matematico, "
                "pero la herramienta no procesa correctamente el cuantificador al final. "
                "Es una limitacion del traductor, no una refutacion matematica. "
                "No se ha modificado la fuente automaticamente. "
                f"Formula: {self.source.strip()}"
            )

    @classmethod
    def _last_comparison(cls, node, comparison):
        if node.kind == "binary" and node.value in comparison:
            return node
        if node.kind == "binary" and node.value == "AND":
            return cls._last_comparison(node.children[1], comparison)
        return None

    @staticmethod
    def _propish(node):
        return node.kind in {"quantifier", "text"} or (
            node.kind == "binary" and node.value in {
                "EQ", "NE", "LT", "LE", "GT", "GE", "IN", "NOTIN",
                "SUBSET", "SUBSETEQ", "AND", "OR", "IMPLIES", "IFF",
            }
        )

    def _postfix(self, node):
        while self._current()[0] in {"CARET", "SUB", "TO", "LPAREN"}:
            operator = self._current()[0]
            if operator == "LPAREN":
                if node.kind not in {"identifier", "subscript", "decorated", "power", "call", "apply"}:
                    break
                if node.kind == "power" and node.children[0].kind not in {
                    "identifier", "subscript", "decorated"
                }:
                    break
                if node.kind == "power" and node.children[0].kind == "identifier":
                    base, exponent = node.children
                    inverse = (exponent.kind == "unary" and exponent.value == "NEG" and
                               exponent.children[0].kind == "number" and exponent.children[0].value == "1")
                    if base.value not in {"sin", "cos", "tan", "sinh", "cosh", "tanh"} and not inverse:
                        break
                if (
                    node.kind == "identifier"
                    and re.fullmatch(r"d[A-Za-z]'?", str(node.value))
                ):
                    break
                self.index += 1
                args = []
                if self._current()[0] != "RPAREN":
                    args.append(self._expr(0))
                    while self._accept("COMMA"):
                        args.append(self._expr(0))
                self._expect("RPAREN")
                if (
                    node.kind == "power"
                    and node.children[0].kind == "identifier"
                    and node.children[0].value in {"sin", "cos", "tan", "sinh", "cosh", "tanh"}
                ):
                    function, exponent = node.children
                    node = Ast("power", None, (Ast("apply", None, (function, *args)), exponent))
                else:
                    node = Ast("apply", None, (node, *args))
                continue
            self.index += 1
            if operator == "TO":
                target = self._postfix(self._prefix())
                node = Ast("limit", None, (node, target))
                continue
            if self._current()[0] in {"PLUS", "MINUS", "PM"}:
                sign = self._current()[0]
                self.index += 1
                operand = Ast("sign", sign)
            else:
                if self._current()[0] in {"LBRACE", "LPAREN"}:
                    operand = self._group()
                elif self._current()[0] == "IDENT":
                    operand = Ast("identifier", self._current()[1])
                    self.index += 1
                else:
                    operand = self._prefix()
            node = Ast("power" if operator == "CARET" else "subscript", None, (node, operand))
        return node

    def _prefix(self):
        token = self._current()
        if token[0] == "LIMIT":
            self.index += 1
            self._expect("SUB")
            specification = self._group()
            if specification.kind != "limit":
                raise FormalSyntaxError(
                    f"Error sintactico en {self.location or 'formula'}: "
                    "el subindice de lim debe tener la forma variable\\to destino."
                )
            expression = self._expr(self.PRECEDENCE["EQ"] + 1)
            return Ast(
                "sequence_limit",
                None,
                (*specification.children, expression),
            )
        if token[0] == "SUM":
            self.index += 1
            variable = Ast("identifier", "n")
            lower = Ast("number", "0")
            upper = Ast("constant", "INFINITY")
            finite_indices = None
            if self._accept("SUB"):
                specification = self._group() if self._current()[0] in {"LBRACE", "LPAREN"} else self._prefix()
                if specification.kind == "binary" and specification.value == "EQ":
                    variable, lower = specification.children
                else:
                    variable = specification
                parts = specification.children if specification.kind == "tuple" else (specification,)
                last = parts[-1]
                if last.kind == "binary" and last.value == "IN":
                    final_variable, domain = last.children
                    indices = (*parts[:-1], final_variable)
                    if all(index.kind == "identifier" for index in indices) and domain.kind == "set":
                        if len({index.value for index in indices}) != len(indices):
                            raise FormalSyntaxError("Una sumatoria no puede ligar dos veces el mismo indice.")
                        finite_indices = indices, domain
            if self._accept("CARET"):
                upper = self._group() if self._current()[0] in {"LBRACE", "LPAREN"} else self._prefix()
            body = self._expr(self.PRECEDENCE["MUL"])
            if finite_indices:
                if upper.kind != "constant" or upper.value != "INFINITY":
                    raise FormalSyntaxError("Una sumatoria sobre conjunto no admite un limite superior adicional.")
                indices, domain = finite_indices
                for index in reversed(indices):
                    body = Ast("summation", "finite_set", (index, domain, upper, body))
                return body
            return Ast("summation", None, (variable, lower, upper, body))
        if token[0] in {"FORALL", "EXISTS"}:
            self.index += 1
            variable_node = Ast("identifier", self._expect("IDENT")[1])
            while self._accept("SUB"):
                index = self._group() if self._current()[0] == "LBRACE" else self._prefix()
                variable_node = Ast("subscript", None, (variable_node, index))

            def binder_name(node):
                if node.kind in {"identifier", "number"}:
                    return str(node.value)
                if node.kind == "decorated":
                    return f"{node.value}_{binder_name(node.children[0])}"
                if node.kind == "subscript":
                    return f"{binder_name(node.children[0])}_{binder_name(node.children[1])}"
                raise FormalSyntaxError(
                    f"Variable cuantificada no atomica en {self.location or 'formula'}: {self.source.strip()}"
                )

            variable = binder_name(variable_node)
            domain = None
            if self._accept("IN"):
                domain = self._expr(51)
            if not self._accept("COMMA"):
                self._accept("COLON")
            body = self._expr(0)
            def bind_references(node):
                if node.kind == "subscript":
                    try:
                        if binder_name(node) == variable:
                            return Ast("identifier", variable)
                    except FormalSyntaxError:
                        pass
                return Ast(node.kind, node.value, tuple(bind_references(child) for child in node.children))
            body = bind_references(body)
            children = (Ast("identifier", variable), body) if domain is None else (
                Ast("identifier", variable), domain, body
            )
            return Ast("quantifier", token[0], children)
        if token[0] == "NOT":
            self.index += 1
            return Ast("unary", "NOT", (self._expr(80),))
        if token[0] == "MINUS":
            self.index += 1
            return Ast("unary", "NEG", (self._expr(80),))
        if token[0] == "PM":
            self.index += 1
            if self._current()[0] in {"RBRACE", "RBRACK", "RPAREN", "COMMA", "EQ"}:
                return Ast("sign", "PM")
            return Ast("unary", "PM", (self._expr(80),))
        if token[0] == "FRAC":
            self.index += 1
            numerator = self._fraction_operand()
            denominator = self._fraction_operand()
            derivative = self._derivative_fraction(numerator, denominator)
            if derivative is not None:
                return derivative
            return Ast("binary", "DIV", (numerator, denominator))
        if token[0] == "LOG":
            self.index += 1
            if self._current()[0] in {"COLON", "EQ", "COMMA", "EOF", "RPAREN", "RBRACE"}:
                return Ast("identifier", "log")
            return Ast("call", "log", (self._operator_argument(),))
        if token[0] == "SQRT":
            self.index += 1
            return Ast("call", "sqrt", (self._fraction_operand(),))
        if token[0] in {"PI", "INFINITY"}:
            self.index += 1
            return Ast("constant", token[0])
        if token[0] in {"IDENT_COMMAND", "ELLIPSIS"}:
            self.index += 1
            return Ast("identifier", token[1])
        if token[0] == "TEXT":
            self.index += 1
            return Ast("text", token[1])
        if token[0] == "MODIFIER":
            self.index += 1
            if self._current()[0] == "IDENT":
                subject = Ast("identifier", self._current()[1])
                self.index += 1
                return Ast("decorated", token[1], (subject,))
            return Ast("decorated", token[1], (self._fraction_operand(),))
        if token[0] == "SET_LBRACE":
            self.index += 1
            elements = []
            if self._current()[0] != "SET_RBRACE":
                first = self._expr(self.PRECEDENCE["COLON"] + 1)
                if self._accept("COLON"):
                    condition = self._expr(0)
                    if first.kind == "binary" and first.value == "IN":
                        element = first.children[0]
                        condition = Ast("binary", "AND", (first, condition))
                    else:
                        element = first
                    while self._accept("COMMA"):
                        if self._current()[0] == "SET_RBRACE":
                            break
                        condition = Ast("binary", "AND", (condition, self._expr(0)))
                    self._expect("SET_RBRACE")
                    return Ast("set_builder", None, (element, condition))
                elements.append(first)
                while self._accept("COMMA"):
                    if self._current()[0] == "SET_RBRACE":
                        break
                    elements.append(self._expr(0))
            self._expect("SET_RBRACE")
            return Ast("set", None, tuple(elements))
        if token[0] == "IDENT" and token[1] == "boxed":
            self.index += 1
            return self._group()
        if token[0] == "IDENT" and token[1] == "text":
            self.index += 1
            if self._current()[0] != "LBRACE":
                return Ast("identifier", "text")
            self.index += 1
            words = []
            while self._current()[0] not in {"RBRACE", "EOF"}:
                words.append(self._current()[1])
                self.index += 1
            self._expect("RBRACE")
            return Ast("identifier", "text_" + "_".join(words))
        if token[0] == "RE":
            self.index += 1
            argument = self._operator_argument()
            return Ast("call", token[1], (argument,))
        if token[0] == "OPERATOR":
            self.index += 1
            name = self._group_identifier()
            if name in {"Re", "Im"}:
                argument = self._operator_argument()
                return Ast("call", name, (argument,))
            return Ast("identifier", name)
        if token[0] == "BAR":
            self.index += 1
            value = self._expr(0)
            self._expect("BAR")
            return Ast("call", "abs", (value,))
        if token[0] == "NUMBER":
            self.index += 1
            return Ast("number", token[1])
        if token[0] in {"IDENT", "MATHBB"}:
            self.index += 1
            name = token[1]
            if token[0] == "MATHBB":
                name = self._group_identifier()
                name = {"N": "Nat", "Z": "Int", "R": "Real", "C": "Complex"}.get(name, name)
            node = Ast("identifier", name)
            if (
                not re.fullmatch(r"d[A-Za-z]'?", str(name))
                and self._accept("LPAREN")
            ):
                args = []
                if self._current()[0] != "RPAREN":
                    args.append(self._expr(0))
                    while self._accept("COMMA"):
                        args.append(self._expr(0))
                self._expect("RPAREN")
                node = Ast("call", name, tuple(args))
            return node
        if token[0] in {"LPAREN", "LBRACK", "LBRACE"}:
            return self._group()
        raise FormalSyntaxError(
            f"Error sintactico en {self.location or 'formula'}: token inesperado "
            f"{token[0]} ({token[1]!r}). Formula: {self.source.strip()}"
        )

    def _group(self):
        opening = self._current()[0]
        closing = {"LPAREN": "RPAREN", "LBRACK": "RBRACK", "LBRACE": "RBRACE"}.get(opening)
        if closing is None:
            raise FormalSyntaxError(f"Se esperaba un grupo en {self.location or 'formula'}.")
        self.index += 1
        values = [self._expr(0)]
        while self._accept("COMMA"):
            self._reject_trailing_universal(values[0])
            if self._current()[0] == closing:
                break
            values.append(self._expr(0))
        if len(values) == 2 and (opening, self._current()[0]) in {
            ("LPAREN", "RBRACK"), ("LBRACK", "RPAREN"),
        }:
            self.index += 1
            return Ast("interval", "Ioc" if opening == "LPAREN" else "Ico", tuple(values))
        self._expect(closing)
        if len(values) == 1:
            return values[0]
        kind = "interval" if opening == "LBRACK" and len(values) == 2 else "tuple"
        return Ast(kind, opening, tuple(values))

    def _group_identifier(self):
        opening = self._current()[0]
        closing = {"LBRACE": "RBRACE", "LPAREN": "RPAREN"}.get(opening)
        if closing is None:
            return self._expect("IDENT")[1]
        self.index += 1
        value = self._expect("IDENT")[1]
        self._expect(closing)
        return value

    def _fraction_operand(self):
        if self._current()[0] in {"LPAREN", "LBRACE", "LBRACK"}:
            return self._group()
        token = self._current()
        if token[0] == "NUMBER" and len(token[1]) > 1 and token[1].isdigit():
            self.index += 1
            head, tail = token[1][0], token[1][1:]
            if tail:
                self.tokens.insert(self.index, ("NUMBER", tail, token[2] + 1))
            return Ast("number", head)
        return self._prefix()

    def _derivative_fraction(self, numerator, denominator):
        denominator_data = self._differential_denominator(denominator)
        if denominator_data is None:
            return None
        variable, denominator_order = denominator_data

        subject = None
        numerator_order = 1
        if numerator.kind == "identifier" and numerator.value == "d":
            if self._current()[0] not in {"LPAREN", "LBRACE", "LBRACK"}:
                return None
            subject = self._group()
        elif numerator.kind == "identifier" and str(numerator.value).startswith("d"):
            value = str(numerator.value)
            if len(value) <= 1:
                return None
            subject = Ast("identifier", value[1:])
        elif (
            numerator.kind == "binary"
            and numerator.value == "MUL"
            and numerator.children[0].kind == "power"
            and numerator.children[0].children[0] == Ast("identifier", "d")
            and numerator.children[0].children[1].kind == "number"
        ):
            numerator_order = int(numerator.children[0].children[1].value)
            subject = numerator.children[1]
        else:
            return None

        if numerator_order != denominator_order:
            return None
        return Ast("derivative", str(numerator_order), (subject, variable))

    @staticmethod
    def _differential_denominator(node):
        order = 1
        base = node
        if node.kind == "power" and node.children[1].kind == "number":
            base = node.children[0]
            order = int(node.children[1].value)
        if base.kind != "identifier":
            return None
        value = str(base.value)
        if not value.startswith("d") or len(value) <= 1:
            return None
        return Ast("identifier", value[1:]), order

    def _group_or_parenthesized(self):
        if self._current()[0] in {"LPAREN", "LBRACE", "LBRACK"}:
            return self._group()
        return self._prefix()

    def _operator_argument(self):
        if self._current()[0] in {"LPAREN", "LBRACE", "LBRACK"}:
            return self._group()
        return self._postfix(self._prefix())


def normalize_display_continuations(source):
    # A two-line continuation is one relation, not two independent equations.
    # Preserve unsupported layouts for the normal explicit syntax diagnostic.
    def continuation(match):
        body = match.group(1)
        rows = re.split(r"\\\\(?:\[[^]]*\])?", body)
        if len(rows) != 2 or r'\begin' in body:
            return match.group(0)
        left, right = (re.sub(r'(?<!\\)&', '', row).strip() for row in rows)
        if not re.match(r'^(?:=|\\iff\b)', right):
            return match.group(0)
        if right.startswith('=') and re.search(r'=|\\(?:iff|Rightarrow|implies|le|ge|ne)\b', left):
            return match.group(0)
        return left + ' ' + right
    source = re.sub(r'\\begin\{aligned\}(.*?)\\end\{aligned\}',
                    continuation, source, flags=re.DOTALL)
    return source


def parse_formula(source, location=None):
    return FormalParser(source, location).parse()
