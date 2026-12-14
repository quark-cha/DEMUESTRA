"""Regresiones de variables con subindice y anexos sin marcadores logicos."""
from pathlib import Path
from types import SimpleNamespace
import unittest

from PackPublica.formal_ast import parse_formula, FormalSyntaxError
from PackPublica.formal_semantic import SemanticAnalyzer, LeanExpressionEmitter, SymbolTable, FunctionType
from PackPublica.json import Json
from PackPublica.formal import FormalGraph
from PackPublica.formal_compile import FormalGraphCompiler
from PackPublica.formal_roles import FormalRoleClassifier
from PackPublica.formal_symbols import SymbolInference
from PackPublica.lean import Lean, LeanSemanticAuditError


class CuantificadoresYAnexosTests(unittest.TestCase):
    def test_subindices_con_y_sin_llaves_conservan_el_enlace(self):
        for binder in ('s_0', 's_{0}'):
            ast = parse_formula(r'\forall ' + binder + r'\in\mathbb C, ' + binder + '=' + binder)
            self.assertEqual(ast.children[0].value, 's_0')
            self.assertEqual(SemanticAnalyzer().analyze(ast), 'Prop')
            self.assertEqual(LeanExpressionEmitter().emit(ast), '∀ s_0 : ℂ, s_0 = s_0')

    def test_existencial_admite_dos_puntos_y_conserva_el_dominio(self):
        ast = parse_formula(r'\exists x_0\in\mathbb R:x_0=0')
        self.assertEqual(SemanticAnalyzer().analyze(ast), 'Prop')
        self.assertEqual(LeanExpressionEmitter().emit(ast), '∃ x_0 : ℝ, x_0 = 0')

    def test_variables_ordinarias_siguen_funcionando(self):
        ast = parse_formula(r'\forall x\in\mathbb R,x=x')
        self.assertEqual(LeanExpressionEmitter().emit(ast), '∀ x : ℝ, x = x')

    def test_subindice_cuantificado_no_se_confunde_con_familia_global(self):
        symbols = SymbolTable()
        symbols.domains['Complex'] = 'Complex'
        symbols.indexed_families.add('s')
        symbols.functions['s'] = FunctionType(('Nat',), 'Real')
        ast = parse_formula(r'\forall s_0\in\mathbb C,s_0=s_0')
        self.assertEqual(SemanticAnalyzer(symbols).analyze(ast), 'Prop')
        self.assertEqual(LeanExpressionEmitter(symbols=symbols).emit(ast), '∀ s_0 : ℂ, s_0 = s_0')

    def test_anexo_no_se_anade_a_la_ultima_proposicion(self):
        text = ('# ES_1: Prueba\n\n## Desarrollo\n\n$P_Uno$ — Identidad.\n\n'
                '$$x=x.$$\n\n## Anexo\n\nTexto del anexo.\n\n### Cobertura\n\n'
                r'$$\forall s_0\in\mathbb C,s_0=s_0.$$' + '\n')
        frontend = object.__new__(Json)
        frontend.md = SimpleNamespace(texto=text, fichero=Path('ES_1.md'))
        nodes = frontend._nodes_from_logical_markers(text)
        self.assertEqual([node['id'] for node in nodes], ['P_Uno', 'anexo', 'cobertura'])
        self.assertNotIn('s_0', nodes[0]['description'])
        self.assertIn('s_0', nodes[-1]['description'])
        self.assertEqual(nodes[-1]['kind'], 'concept')
        self.assertNotIn('proof', nodes[-1])
        self.assertEqual(nodes[-1]['source']['start_line'], text[:text.index('### Cobertura')].count('\n') + 1)

    def test_subseccion_de_prueba_sigue_unida_a_su_proposicion(self):
        text = ('# ES_1: Prueba\n\n## Desarrollo\n\n$P_Uno$ — Identidad.\n\n'
                '$$x=x.$$\n\n### Detalle\n\n$$y=y.$$\n')
        frontend = object.__new__(Json)
        frontend.md = SimpleNamespace(texto=text, fichero=Path('ES_1.md'))
        nodes = frontend._nodes_from_logical_markers(text)
        self.assertEqual(len(nodes), 1)
        self.assertIn('y=y', nodes[0]['description'])

    def test_grafo_lean_conserva_el_anexo_sin_inventar_premisas(self):
        text = ('# ES_1: Prueba\n\n## Desarrollo\n\n$P_Uno$ — Identidad.\n\n'
                '$$x=x.$$\n\n## Anexo\n\nTexto explicativo.\n\n'
                '### Paso\n\n$$x=0\\Longrightarrow x^2=0.$$\n')
        graph = FormalGraph(SimpleNamespace(texto=text, fichero=Path('ES_1.md')))
        nodes = FormalRoleClassifier().classify_all(FormalGraphCompiler(graph).parse())
        self.assertEqual(len(nodes), 3)
        note = nodes[-1]
        self.assertFalse(note.declarations)
        self.assertFalse(note.claims)
        self.assertEqual(len(note.steps), 1)
        self.assertNotIn('Longrightarrow', nodes[0].source.prose)

    def test_limite_de_sumas_parciales_es_sucesion_natural(self):
        ast = parse_formula(r'\lim_{M\to\infty}\sum_{j=1}^{M}j/M^2=1/2')
        formula = SimpleNamespace(ast=ast)
        symbols = SymbolInference().infer([SimpleNamespace(declarations=[], claims=[], steps=[formula])])
        self.assertEqual(symbols.values['M'], 'Nat')
        self.assertEqual(SemanticAnalyzer(symbols).analyze(ast), 'Prop')
        code = LeanExpressionEmitter(symbols=symbols).emit(ast)
        self.assertIn('fun M : ℕ', code)
        self.assertIn('Filter.Tendsto', code)

    def test_un_teorema_sin_conclusion_sigue_bloqueado(self):
        source = SimpleNamespace(node_id='T_Prueba', kind='theorem', deps=(), formulas=(object(),))
        item = SimpleNamespace(source=source, declarations=(), claims=(), steps=(object(),))
        graph = SimpleNamespace(nodes=[{'id': 'T_Prueba'}])
        with self.assertRaises(LeanSemanticAuditError):
            object.__new__(Lean)._coverage_audit(graph, [item])

    def test_nota_sin_formulas_no_se_exige_como_teorema(self):
        source = SimpleNamespace(node_id='nota', kind='concept', deps=(), formulas=())
        item = SimpleNamespace(source=source, declarations=(), claims=(), steps=())
        graph = SimpleNamespace(nodes=[{'id': 'nota'}])
        aliases, transparent = object.__new__(Lean)._coverage_audit(graph, [item])
        self.assertEqual(aliases, {})
        self.assertEqual(transparent, {})

    def test_logaritmo_sin_parentesis_es_aplicacion_no_multiplicacion(self):
        for expression in (r'\log j', r'\log(j)', r'\log{j}'):
            ast = parse_formula(expression)
            self.assertEqual(ast.kind, 'call')
            self.assertEqual(ast.value, 'log')
            self.assertEqual(ast.children[0].value, 'j')
        ast = parse_formula(r'\tau(x)\log j')
        self.assertEqual(ast.kind, 'binary')
        self.assertEqual(ast.value, 'MUL')
        self.assertEqual(ast.children[1].kind, 'call')
        self.assertEqual(ast.children[1].value, 'log')

    def test_conjunto_de_signos_tiene_el_tipo_del_elemento(self):
        symbols = SymbolTable()
        symbols.values['eps'] = 'Real'
        ast = parse_formula(r'eps\in\{-1,1\}')
        code = LeanExpressionEmitter(symbols=symbols).emit(ast)
        self.assertIn('Set ℝ', code)
        self.assertIn('eps', code)


if __name__ == '__main__':
    unittest.main()

# Autor: Víctor Estrada Díaz. https://estradad.es/
# Código: HL3. Licencia y condiciones éticas: https://estradad.es/licencia.php
