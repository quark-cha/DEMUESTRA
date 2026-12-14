"""Víctor Estrada Díaz — https://estradad.es/licencia.php"""
from pathlib import Path
import hashlib
import tempfile
import unittest
from PckDemuestra.salida_lean_actual import revisar_salida_actual


class CurrentLeanOutputTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.source=Path(self.temp.name)/'Generated.lean'
        self.log=Path(self.temp.name)/'Current.log'
        self.source.write_text('namespace Example\ntheorem result (A : Prop) (h_A : (A)) : A := by exact h_A\nend Example\n',encoding='utf-8')
        self.log.write_text('warning: an unrelated (hOld : HistoricalHypothesis)\n',encoding='utf-8')
        self.report={'compiled':True,'result_theorem':'Example.result','evaluation_run_id':'run-current',
            'compiled_source_sha256':hashlib.sha256(self.source.read_bytes()).hexdigest(),
            'compiler_log_sha256':hashlib.sha256(self.log.read_bytes()).hexdigest()}

    def test_hypotheses_come_from_current_result_not_warning_text(self):
        result=revisar_salida_actual(self.report,self.source,self.log,'run-current')
        self.assertTrue(result['current_output'])
        self.assertEqual(result['hypotheses'],[('h_A','(A)')])
        self.assertFalse(result['internalized'])

    def test_missing_result_does_not_mean_dependencies_are_internalized(self):
        self.report['result_theorem']=None
        result=revisar_salida_actual(self.report,self.source,self.log,'run-current')
        self.assertEqual(result['status'],'PENDIENTE_SIN_TEOREMA_RESULTADO')
        self.assertEqual(result['hypotheses'],[])
        self.assertFalse(result['internalized'])

    def test_historical_log_or_other_run_is_not_read_as_proof(self):
        self.assertFalse(revisar_salida_actual(self.report,self.source,self.log,'run-older')['current_output'])
        self.log.write_text('(hCompat : LegacyProof)\n',encoding='utf-8')
        result=revisar_salida_actual(self.report,self.source,self.log,'run-current')
        self.assertFalse(result['current_output'])
        self.assertEqual(result['hypotheses'],[])

    def test_changed_source_or_missing_provenance_is_rejected(self):
        self.source.write_text('theorem different : True := by trivial\n',encoding='utf-8')
        self.assertFalse(revisar_salida_actual(self.report,self.source,self.log)['current_output'])
        self.assertFalse(revisar_salida_actual({'compiled':True},self.source,self.log)['current_output'])


if __name__=='__main__':
    unittest.main()
