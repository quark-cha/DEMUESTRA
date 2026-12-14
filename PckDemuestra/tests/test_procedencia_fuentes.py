"""Procedencia por fuente actual; Víctor Estrada Díaz, https://estradad.es/licencia.php."""
import ast
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

DEMO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(DEMO.parent / 'PUBLICAR'))
from PackPublica.documento import Documento
from PackPublica.md import Md
from PackPublica.lean import Lean
from PackPublica.seleccion_md import es_markdown_demostracion
from PackPublica.procedencia_formal import exigir_derivado

tree = ast.parse((DEMO / 'PckDemuestra/seleccion_md.py').read_text(encoding='utf-8'))
function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'fuente_derivado')
namespace = {'Path': Path, 'es_markdown_demostracion': es_markdown_demostracion}
exec(compile(ast.Module(body=[function], type_ignores=[]), '<seleccion_md>', 'exec'), namespace)
source_for = namespace['fuente_derivado']


class ProcedenciaFuentesTests(unittest.TestCase):
    def setUp(self):
        logger = patch('PackPublica.base.get_logger')
        logger.start()
        self.addCleanup(logger.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.project = Path(self.temp.name)
        previous = Path.cwd()
        os.chdir(self.project)
        self.addCleanup(os.chdir, previous)
        self.first = self.project / 'ES_1.md'
        self.second = self.project / 'ES_2.md'
        self.first.write_text('# ES_1: Primer documento\n', encoding='utf-8')
        self.second.write_text('# ES_2: Segundo documento\n', encoding='utf-8')
        with patch.object(Lean, '_generar', return_value='traduccion de prueba'):
            self.target = Md(Documento(self.second)).lean().save(self.project / 'ES_2.lean')

    def test_each_derivative_uses_its_own_md_in_multi_document_project(self):
        found = source_for(self.project, self.target)
        self.assertEqual(found, self.second)
        exigir_derivado(found, self.target)

    def test_historical_source_cannot_replace_changed_current_md(self):
        history = self.project / 'respaldos'
        history.mkdir()
        (history / self.second.name).write_bytes(self.second.read_bytes())
        self.second.write_text('# ES_2: Fuente actual modificada\n', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'no refuta'):
            source_for(self.project, self.target)

    def test_artifact_without_publicar_receipt_is_not_a_current_input(self):
        arbitrary = self.project / 'manual.lean'
        arbitrary.write_text('traduccion sin procedencia', encoding='utf-8')
        with self.assertRaises(ValueError):
            source_for(self.project, arbitrary)


if __name__ == '__main__':
    unittest.main()
