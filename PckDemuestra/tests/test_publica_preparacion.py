"""Arranque de PUBLICAR. Víctor Estrada Díaz, https://estradad.es/licencia.php"""
import ast
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'vendor/PUBLICAR'))
from PckDemuestra.proyecto import archivos_lean_actuales


class PreparacionPublicaTests(unittest.TestCase):
    def test_cleanup_preserves_original_source_and_its_timestamp(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'proyecto/ES_1.md'
            source.parent.mkdir()
            source.write_text('MD original', encoding='utf-8')
            os.utime(source, ns=(1_000_000_000, 1_000_000_000))
            prepared = root / 'ES_1.md'
            prepared.write_bytes(source.read_bytes())
            ns = {'PROJECT_ROOT':root, 'MARKDOWNS_DEMOSTRACIONES_WEB_PREPARADOS':{'ES_1':source}}
            function = self.load('_restaurar_markdown_preparado', ns)
            function('ES_1')
            self.assertEqual(source.read_text(encoding='utf-8'), 'MD original')
            self.assertEqual(source.stat().st_mtime_ns, 1_000_000_000)
            self.assertFalse(prepared.exists())

    def test_concurrent_author_correction_is_never_overwritten_by_prepared_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'proyecto/ES_1.md'
            source.parent.mkdir()
            source.write_text('Correccion nueva del autor', encoding='utf-8')
            prepared = root / 'ES_1.md'
            prepared.write_text('Texto anterior preparado', encoding='utf-8')
            ns = {'PROJECT_ROOT':root, 'MARKDOWNS_DEMOSTRACIONES_WEB_PREPARADOS':{'ES_1':source}}
            function = self.load('_restaurar_markdown_preparado', ns)
            with self.assertRaisesRegex(RuntimeError, 'Se conservan ambas'):
                function('ES_1')
            self.assertEqual(source.read_text(encoding='utf-8'), 'Correccion nueva del autor')
            self.assertEqual(prepared.read_text(encoding='utf-8'), 'Texto anterior preparado')

    def test_isolated_project_never_converts_other_root_documents_or_books(self):
        tree = ast.parse((ROOT / 'publica.py').read_text(encoding='utf-8'))
        block = next(n for n in ast.walk(tree) if isinstance(n, ast.If)
                     and ast.unparse(n.test) == 'TEST & 2'
                     and any(isinstance(x, ast.Assign) and any(isinstance(t, ast.Name)
                             and t.id == 'seleccionados' for t in x.targets) for x in n.body))
        start = next(i for i,n in enumerate(block.body) if isinstance(n, ast.Assign)
                     and any(isinstance(t, ast.Name) and t.id == 'seleccionados' for t in n.targets))
        end = next(i for i,n in enumerate(block.body) if isinstance(n, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == 'md_objects' for t in n.targets)
                   and isinstance(n.value, ast.Name) and n.value.id == 'seleccionados')
        documents = [SimpleNamespace(documento=SimpleNamespace(nombre=name))
                     for name in ['ES_1.md', 'EN_INSTRUCTIONS.md', 'ES_TOT_otro_libro.md']]
        engine = SimpleNamespace(es_libro=Mock(return_value=False))
        ns = {'Path':Path, 'PROJECT_ROOT':ROOT, 'md_objects':documents, 'p':engine,
              'seleccion_aislada':True, 'proyectos_pendientes_ejecucion':['ES_1'],
              '_proyectos_publicables_web':lambda:['ES_1'],
              '_es_markdown_demostracion':lambda source:True}
        exec(compile(ast.Module(body=block.body[start:end+1], type_ignores=[]), '<seleccion>', 'exec'), ns)
        self.assertEqual(ns['md_objects'], [documents[0]])
        engine.es_libro.assert_called_once_with(ROOT / 'ES_1.md')

    def load(self, name, namespace):
        tree = ast.parse((ROOT / 'publica.py').read_text(encoding='utf-8'))
        func = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
        exec(compile(ast.Module(body=[func], type_ignores=[]), '<publica>', 'exec'), namespace)
        return namespace[name]

    def test_comparison_archive_contains_results_and_never_formal_inputs(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder)
            names = ['ES_1.json', 'ES_1.extracted.json', 'ES_1.lean', 'ES_1.pl',
                     'LEAN_ES_1.json', 'AUDITORIA_ES_1.json']
            for name in names:
                (project / name).write_text('{}', encoding='utf-8')
            function = self.load('_rutas_estado_evaluacion', {})
            self.assertEqual({p.name for p in function(project, 'ES_1')},
                             {'LEAN_ES_1.json', 'AUDITORIA_ES_1.json'})

    def test_previous_results_cannot_be_restored_as_current_evaluation(self):
        ns = {'_proyecto_dir':Mock(side_effect=AssertionError('No cargar resultados antiguos'))}
        function = self.load('restaurar_evaluacion_anterior', ns)
        with self.assertRaisesRegex(RuntimeError, 'solo para comparar'):
            function('ES_1', confirmar=True)
        ns['_proyecto_dir'].assert_not_called()

    def test_previous_completed_result_does_not_skip_current_generation(self):
        ns = {'PROJECT_ROOT':ROOT, '_nombres_proyectos':lambda path:['ES_1'],
              '_proyecto_forzado':lambda name:False,
              '_proyecto_completado_con_hash_vigente':Mock(side_effect=AssertionError('No reutilizar resultado'))}
        function = self.load('_proyectos_pendientes_web', ns)
        self.assertEqual(function(), ['ES_1'])
        ns['_proyecto_completado_con_hash_vigente'].assert_not_called()

    def test_formal_json_is_validated_without_rewriting_or_reading_old_public_json(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder)
            source = project / 'ES_1.extracted.json'
            source.write_text('{"nodes": []}', encoding='utf-8')
            (project / 'ES_1.json').write_text('ANTIGUO_NO_USAR', encoding='utf-8')
            original = source.read_bytes()
            ns = {'json':json, '_proyecto_dir':lambda name:project,
                  '_exigir_derivado_publicar':Mock(), 'validate_artifact':Mock(return_value=0)}
            function = self.load('normalizar_informes_adec_proyecto', ns)
            self.assertEqual(function('ES_1'), ['ES_1.extracted.json'])
            self.assertEqual(source.read_bytes(), original)
            self.assertEqual((project / 'ES_1.json').read_text(encoding='utf-8'), 'ANTIGUO_NO_USAR')

    def test_snapshot_can_be_prepared_without_reading_stale_formal_input(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder)
            source = project / 'ES_1.extracted.json'
            source.write_text(json.dumps({'nodes':[{'id':'OLD_NODE'}]}), encoding='utf-8')
            original = source.read_bytes()
            tree = ast.parse((ROOT / 'publica.py').read_text(encoding='utf-8'))
            func = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_adec_compatibilizar')
            ns = {'json':json, '_proyecto_dir':lambda name:project,
                  '_exigir_derivado_publicar':Mock(side_effect=ValueError('Regenerar')),
                  '_autoria_adec':Mock(), '_normalizar_relaciones_adec':Mock(),
                  'validate_artifact':Mock(return_value=1)}
            exec(compile(ast.Module(body=[func], type_ignores=[]), '<publica>', 'exec'), ns)
            data = {'passed':False, 'verdict':'PENDIENTE'}
            result = ns['_adec_compatibilizar']('ES_1', data, 'previous_evaluation_record',
                                               'SNAPSHOT', 'Anterior', 'Registro del respaldo')
            self.assertEqual([n['id'] for n in result['nodes']], ['SNAPSHOT'])
            ns['_exigir_derivado_publicar'].assert_not_called()
            self.assertFalse(result['passed'])
            self.assertEqual(result['verdict'], 'PENDIENTE')
            self.assertEqual(source.read_bytes(), original)

    def test_interrupted_snapshot_is_excluded_from_current_lean_inputs(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder)
            current = project / 'actual.lean'
            current.write_text('actual', encoding='utf-8')
            for name in ['anterior', '.anterior_nuevo_interrumpido', '.anterior_descartado_interrumpido']:
                old = project / name / 'viejo.lean'
                old.parent.mkdir()
                old.write_text('historico', encoding='utf-8')
            self.assertEqual(archivos_lean_actuales(project), [current.resolve()])


if __name__ == '__main__':
    unittest.main()
