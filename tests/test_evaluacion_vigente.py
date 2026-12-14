"""Regresiones del evaluador, sin crear ni editar archivos Lean."""
import io
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PckDemuestra.demuestra import Demuestra
from PckDemuestra.proyecto import Proyecto, archivos_lean_actuales


class EvaluacionVigenteTests(unittest.TestCase):
    def test_completed_receipt_is_invalidated_by_evaluator_change(self):
        tree = ast.parse((ROOT / 'publica.py').read_text(encoding='utf-8'))
        names = {'_proyecto_completado_con_hash_vigente', '_marcar_evaluacion_terminada'}
        selected = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'ES_99.md'
            source.write_text('# ES_99: Prueba documental\n', encoding='utf-8')
            engine = root / 'publica.py'
            engine.write_text('# evaluador inicial\n', encoding='utf-8')
            reports = ['LEAN_ES_99.json', 'PROLOG_ES_99.json']
            for name in reports:
                (root / name).write_text('{}', encoding='utf-8')
            (root / 'SEMAFORO_ES_99.json').write_text('{"state":"SIN_CAMBIOS"}', encoding='utf-8')
            digest = lambda path: hashlib.sha256(Path(path).read_bytes()).hexdigest()
            namespace = {
                'PROJECT_ROOT': root, 'json': json, 'os': os,
                '_proyecto_dir': lambda name: root,
                '_markdown_proyecto': lambda project: source,
                '_sha256_archivo': digest,
                '_leer_json_opcional': lambda path: json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {},
                '_nombres_informes_evaluacion': lambda name: reports,
            }
            exec(compile(ast.Module(body=selected, type_ignores=[]), str(ROOT / 'publica.py'), 'exec'), namespace)
            self.assertTrue(namespace['_marcar_evaluacion_terminada']('ES_99', digest(source), False))
            self.assertTrue(namespace['_proyecto_completado_con_hash_vigente']('ES_99'))
            original = source.read_bytes()
            engine.write_text('# evaluador corregido\n', encoding='utf-8')
            self.assertFalse(namespace['_proyecto_completado_con_hash_vigente']('ES_99'))
            self.assertEqual(source.read_bytes(), original)

    def test_historical_copies_cannot_change_current_result(self):
        root = Path(tempfile.gettempdir()) / 'evaluacion_sin_derivados'
        paths = [root / rel for rel in (
            'ES_46_RV6.lean', 'lean/apoyo.lean',
            'anterior/ES_46_RV6.lean', 'historial/5020154/ES_46_RV6.lean',
            'lean/RESPALDOS/copia.lean', '.lake/archivo.lean',
        )]
        expected = sorted(path.resolve() for path in paths[:2])
        with patch.object(Path, 'rglob', return_value=iter(paths)):
            self.assertEqual(archivos_lean_actuales(root), expected)
        for getter in (Demuestra._archivos_lean, lambda p: Proyecto(p).lean_files()):
            with patch.object(Path, 'rglob', return_value=iter(paths)):
                self.assertEqual(getter(root), expected)

    def test_lean_output_does_not_crash_in_a_cp1252_console(self):
        output_bytes, error_bytes = io.BytesIO(), io.BytesIO()
        output = io.TextIOWrapper(output_bytes, encoding='cp1252')
        errors = io.TextIOWrapper(error_bytes, encoding='cp1252')
        result = subprocess.CompletedProcess(['lake'], 0, stdout='x : ℝ → ℂ\n', stderr='')
        try:
            with tempfile.TemporaryDirectory() as directory:
                with patch.object(sys, 'stdout', output), patch.object(sys, 'stderr', errors):
                    with patch('PckDemuestra.demuestra._crear_logger'):
                        app = Demuestra(directory)
                    with patch('PckDemuestra.demuestra._ejecutar', return_value=result):
                        self.assertEqual(app._compilar_archivo(Path(directory) / 'generado.lean'), 0)
                    output.flush()
                self.assertIn('ℝ → ℂ', output_bytes.getvalue().decode('utf-8'))
        finally:
            output.detach()
            errors.detach()


if __name__ == '__main__':
    unittest.main()
