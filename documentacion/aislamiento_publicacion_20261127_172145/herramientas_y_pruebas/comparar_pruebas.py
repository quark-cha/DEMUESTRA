"""Autor: Víctor Estrada Díaz. Código HL3. https://estradad.es/licencia.php"""
from pathlib import Path
import types,sys,unittest,json
from unittest.mock import patch
w=Path(__file__).resolve().parent;d=Path((w/'destino.txt').read_text().strip())
r=Path(r'C:\Users\vedq\Desktop\desarrollo\SRC-VED\DEMUESTRA');sys.path[:0]=[str(r),str(r/'PckDemuestra/tests')]
import test_publicacion_materiales
import PckDemuestra.documentos_proyecto as current
baseline=types.ModuleType('documentos_antes');baseline.__file__=str(d/'originales/PckDemuestra__documentos_proyecto.py.bin')
exec(compile(Path(baseline.__file__).read_bytes(),baseline.__file__,'exec'),baseline.__dict__)
result={}
for name,module in [('actual',current),('anterior',baseline)]:
 with (d/f'pruebas_materiales_{name}.log').open('w',encoding='utf-8') as stream:
  with patch.object(current,'archivos_publicables',module.archivos_publicables):
   suite=unittest.defaultTestLoader.loadTestsFromModule(test_publicacion_materiales)
   out=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
   result[name]={'tests_run':out.testsRun,'errors':[test.id() for test,error in out.errors],'failures':[test.id() for test,error in out.failures]}
assert result['actual']==result['anterior']
(d/'comparacion_pruebas_materiales.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False))
# Autor: Víctor Estrada Díaz. Código HL3. https://estradad.es/licencia.php
