"""Víctor Estrada Díaz — https://estradad.es/licencia.php"""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import publica


class ExecutionIsolationTests(unittest.TestCase):
    def test_incomplete_reports_are_archived_without_using_or_replacing_previous(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            project=root/'Proyectos/ES_999'
            project.mkdir(parents=True)
            source=project/'ES_999.md'
            source.write_text('# ES_999: Fuente actual\n',encoding='utf-8')
            formal=project/'ES_999.lean'
            formal.write_text('-- derivado actual\n',encoding='utf-8')
            report=project/'LEAN_ES_999.json'
            report.write_text('{"execution":"incomplete"}',encoding='utf-8')
            previous=project/'anterior/AUDITORIA_ES_999.json'
            previous.parent.mkdir()
            previous.write_text('{"comparison_only":true}',encoding='utf-8')
            with patch.object(publica,'PROJECT_ROOT',root),patch.object(publica,'_proyecto_dir',return_value=project):
                self.assertFalse(publica.guardar_evaluacion_anterior('ES_999'))
            self.assertFalse(report.exists())
            archived=list((root/'documentacion').rglob('LEAN_ES_999.json'))
            self.assertEqual(len(archived),1)
            self.assertIn('incomplete',archived[0].read_text(encoding='utf-8'))
            self.assertIn('comparison_only',previous.read_text(encoding='utf-8'))
            self.assertEqual(formal.read_text(encoding='utf-8'),'-- derivado actual\n')
            self.assertEqual(source.read_text(encoding='utf-8'),'# ES_999: Fuente actual\n')

    def test_audit_error_does_not_skip_independent_tools_or_finish_successfully(self):
        with tempfile.TemporaryDirectory() as folder:
            project=Path(folder)
            with patch.object(publica,'_proyecto_dir',return_value=project), \
                 patch.object(publica,'evaluar_lean_proyecto',return_value=False) as lean, \
                 patch.object(publica,'evaluar_prolog_proyecto',return_value=True) as prolog, \
                 patch.object(publica,'evaluar_prolog_md_directo',return_value=True) as direct, \
                 patch.object(publica,'evaluar_prolog_json_inicial',return_value=True) as initial, \
                 patch.object(publica,'auditar_cierre_proyecto',side_effect=RuntimeError('test failure')), \
                 patch.object(publica,'normalizar_informes_adec_proyecto',return_value=[]), \
                 patch.object(publica,'actualizar_semaforo_evaluacion',return_value={'color':'yellow','state':'INCOMPLETO'}):
                with self.assertRaisesRegex(RuntimeError,'error interno'):
                    publica.evaluar_formalizaciones_proyectos(['ES_999'])
                for tool in (lean,prolog,direct,initial):
                    tool.assert_called_once()


if __name__=='__main__':
    unittest.main()
