"""Resultado nuevo del kernel; Víctor Estrada Díaz, https://estradad.es/licencia.php"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from PckDemuestra.evidencia_lean import evidencia_declaraciones_actuales


class EvidenciaActualTests(unittest.TestCase):
    source = '''namespace Prueba
theorem derive_A (h_D : True) : True := by
  exact h_D
def Node_B : Prop := True
-- theorem derive_B : True := by sorry
end Prueba
'''
    assertions = [{'id':'A', 'proof_status':'TEOREMA_EMITIDO'},
                  {'id':'B', 'proof_status':'NO_DETERMINADO'}]

    def test_only_proved_declarations_of_current_successful_compilation_are_counted(self):
        result = evidencia_declaraciones_actuales(self.source, self.assertions, True, 'actual', 'actual')
        self.assertEqual(result['certified_nodes'], ['A'])
        self.assertEqual(result['declarations'][0]['theorem'], 'Prueba.derive_A')
        self.assertEqual(result['declarations'][0]['hypotheses'], ['h_D'])
        self.assertEqual(result['undetermined_nodes'], ['B'])
        self.assertFalse(result['historical_certificate_used'])
        self.assertIn('NO_CONCLUSION_GLOBAL', result['scope'])

    def test_failure_or_changed_source_cannot_certify_any_node(self):
        for compiled, before, after in [(False,'actual','actual'), (True,'antes','despues'), (True,None,None)]:
            result = evidencia_declaraciones_actuales(self.source, self.assertions, compiled, before, after)
            self.assertEqual(result['certified_nodes'], [])
            self.assertEqual(result['status'], 'NO_EMITIDO')

    def test_proof_holes_are_not_accepted_as_current_evidence(self):
        for source in [self.source.replace('exact h_D', 'sorry'),
                       self.source + '\naxiom extra : False\n']:
            result = evidencia_declaraciones_actuales(source, self.assertions, True, 'actual', 'actual')
            self.assertEqual(result['certified_nodes'], [])

    def test_comment_and_string_contents_do_not_invent_theorems_or_proof_holes(self):
        source = self.source + '\n/- exterior /- sorry -/ theorem derive_B : True := by sorry -/\ndef texto := "sorry"\n'
        result = evidencia_declaraciones_actuales(source, self.assertions, True, 'actual', 'actual')
        self.assertEqual(result['certified_nodes'], ['A'])


if __name__ == '__main__':
    unittest.main()
