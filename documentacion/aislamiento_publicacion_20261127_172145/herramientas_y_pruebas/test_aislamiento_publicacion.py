"""Autor: Víctor Estrada Díaz. Código HL3. https://estradad.es/licencia.php"""
import ast,sys,types,unittest,tempfile
from pathlib import Path
from unittest.mock import patch
import test_documentos_proyecto as old

class CatalogLogsTests(old.DocumentosTests):
 def test_exported_log_is_not_a_new_active_document(self):
  self.make_marked_project();export=self.root/'logs/publicar_export';export.mkdir(parents=True)
  (export/'ES_52_Indice_recursos.md').write_text('# -ES_52: Exportación de registro',encoding='utf-8')
  self.assertEqual(old.MODULE.validar_enlaces_documentales(self.root)['complementarios'],['anexo.md'])
 def test_logs_exclusion_is_case_insensitive(self):
  self.make_marked_project();export=self.root/'LOGS';export.mkdir()
  (export/'copia.md').write_text('# -ES_52: Copia',encoding='utf-8')
  self.assertEqual(old.MODULE.validar_enlaces_documentales(self.root)['enlaces_comprobados'],2)

class EditorialIsolationTests(unittest.TestCase):
 def test_real_publication_loop_continues_after_one_project_fails(self):
  source=Path(r'C:/Users/vedq/Desktop/desarrollo/SRC-VED/DEMUESTRA/publica.py')
  tree=ast.parse(source.read_text(encoding='utf-8-sig'))
  loops=[n for n in ast.walk(tree) if isinstance(n,ast.For) and isinstance(n.target,ast.Name) and n.target.id=='project_name' and any(isinstance(k,ast.Call) and isinstance(k.func,ast.Name) and k.func.id=='generar_locales' for k in ast.walk(n))]
  self.assertEqual(len(loops),1)
  code=compile(ast.fix_missing_locations(ast.Module(body=[loops[0]],type_ignores=[])),str(source),'exec')
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp);calls=[]
   for name in ['ES_52','ES_42']:
    p=root/name;p.mkdir();(p/'documentos_proyecto.json').write_text('{}')
   def generate(project):
    calls.append(project.name)
    if project.name=='ES_52':raise ValueError('fallo local simulado')
    return {'documentos':[]}
   fake=types.ModuleType('PckDemuestra.documentos_proyecto');fake.generar_locales=generate;fake.sincronizar_locales=lambda *args:[]
   ns={'proyectos_publicables':['ES_52','ES_42','ES_46_RV6'],'_proyecto_dir':lambda name:root/name,'PROJECT_ROOT':root,'errores_derivados':[],'print':lambda *args:None,'enlace_archivo':str}
   with patch.dict(sys.modules,{'PckDemuestra.documentos_proyecto':fake}):exec(code,ns)
   self.assertEqual(calls,['ES_52','ES_42'])
   self.assertEqual(ns['proyectos_publicables'],['ES_42','ES_46_RV6'])
   self.assertEqual([name for name,error in ns['errores_derivados']],['ES_52'])
   self.assertFalse((root/'ES_46_RV6').exists())

if __name__=='__main__':unittest.main()
# Autor: Víctor Estrada Díaz. Código HL3. https://estradad.es/licencia.php
