"""Ámbitos universales: conservar hipótesis sin identificar puntos distintos.
Autor: Víctor Estrada Díaz. https://estradad.es/licencia.php
"""
import unittest
from PackPublica.formal_lean_backend import LeanBackend

class AmbitosUniversalesTests(unittest.TestCase):
    def test_conserva_hipotesis_exterior(self):
        proof = LeanBackend._scoped_dependency_proof(
            '∀ y : ℝ, (y ∈ D) → ((R y) ∧ Q)',
            [('∀ x : ℝ, (x ∈ D) → (R x)', 'h_rule'), ('Q', 'h_Q')])
        self.assertIsNotNone(proof)
        self.assertIn('h_Q', proof[0])

    def test_especializa_universal_sin_guarda(self):
        self.assertIsNotNone(LeanBackend._scoped_dependency_proof(
            '∀ y : ℝ, (y ∈ D) → (R y)', [('∀ x : ℝ, R x', 'h_all')]))

    def test_no_captura_variable_libre(self):
        self.assertIsNone(LeanBackend._scoped_dependency_proof(
            '∀ x : ℝ, R x', [('R x', 'h_fixed')]))

    def test_no_identifica_punto_fijo_con_punto_arbitrario(self):
        self.assertIsNone(LeanBackend._scoped_dependency_proof(
            '∀ z : ℂ, Complex.re z = 0', [('Complex.re ctx.z = 0', 'h_fixed')]))

    def test_no_inventa_positividad_estricta(self):
        self.assertIsNone(LeanBackend._scoped_dependency_proof(
            '∀ x : ℝ, (x > 0) → (A ^ 2 + B ^ 2 > 0)',
            [('0 ≤ A ^ 2 + B ^ 2', 'h_nonnegative')]))

if __name__ == '__main__':
    unittest.main()
