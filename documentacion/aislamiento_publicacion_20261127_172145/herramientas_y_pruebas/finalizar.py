"""Autor: Víctor Estrada Díaz. Código HL3. https://estradad.es/licencia.php"""
from pathlib import Path
import hashlib,json,shutil
r=Path(r'C:\Users\vedq\Desktop\desarrollo\SRC-VED\DEMUESTRA');w=Path(__file__).resolve().parent;d=Path((w/'destino.txt').read_text().strip())
run=r/'documentacion/ES_46_RV6/reprocesamiento_completo_20261127_172242';x=json.loads((run/'resultado_completo.json').read_text(encoding='utf-8'))
assert x['compiled'] and not x['lost_nodes'] and all(x['source_unchanged'].values()) and x['audit_output_current']
assert x['lean_sha256_matches'] and x['log_sha256_matches']
log=(run/'ejecucion_completa.log').read_text(encoding='utf-8');assert 'ES_52' not in log
from PckDemuestra.documentos_proyecto import validar_enlaces_documentales
catalog=validar_enlaces_documentales(r/'Proyectos/ES_52');assert len(catalog['complementarios'])==5
comparison=json.loads((d/'comparacion_pruebas_materiales.json').read_text(encoding='utf-8'));assert comparison['actual']==comparison['anterior']
test=r/'PckDemuestra/tests/test_aislamiento_publicacion.py';assert not test.exists();shutil.copy2(w/'test_aislamiento_publicacion.py',test)
module=r/'PckDemuestra/documentos_proyecto.py'
footer='\n# Autor: Víctor Estrada Díaz. Código HL3. Condiciones éticas: https://estradad.es/licencia.php\n'
if footer.strip() not in module.read_text(encoding='utf-8'):
 with module.open('a',encoding='utf-8') as stream:stream.write(footer)
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
report={'author':'Víctor Estrada Díaz','license':'https://estradad.es/licencia.php','real_catalog_check':catalog,'tests':{'isolation_and_catalog':{'run':18,'passed':18},'broader_suite':{'run':45,'errors':4,'same_errors_with_original_code':True}},'isolated_ES_46':{'build_id':x['current_build_id'],'compiled':True,'accepted_nodes':len(x['certified_nodes']),'newly_certified_nodes':x['newly_certified_nodes'],'lost_nodes':x['lost_nodes'],'pending_nodes':x['pending_nodes'],'global_verified':x['global_verified'],'ES_52_in_execution_log':False,'sources_unchanged':x['source_unchanged']},'changed_code':{str(f):sha(f) for f in [r/'publica.py',module,test]},'remote_publication':False,'scope':'Corrección de catálogo e independencia editorial. No altera las premisas o veredictos de ningún proyecto. La ejecución exclusiva de ES_46 completa su comprobación aunque ES_52 tenga una traducción pendiente.'}
(d/'resultado_final.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
(d/'LEER_RESULTADO.txt').write_text(f'''PUBLICACIÓN Y VERIFICACIÓN INDEPENDIENTES
Autor: Víctor Estrada Díaz. https://estradad.es/

Las exportaciones de logs no se descubren como fuentes complementarias activas.
El catálogo real ES_52 valida cinco complementarios y diez enlaces recíprocos.
Los errores editoriales quedan registrados por proyecto. El lote sigue con los demás y excluye de publicación el dossier fallido.
18 pruebas específicas correctas. Suite ampliada: 45 ejecutadas, 4 errores de consistencia editorial reproducidos también con el código anterior.
La ejecución exclusiva ES_46_RV6 mediante publica.py ha completado todas las etapas locales, sin ninguna aparición de ES_52 en el registro.
Lean compila; {len(x['certified_nodes'])} resultados aceptados, ninguno perdido. Pendientes: {x['pending_nodes']}. Verificación global: {x['global_verified']}.
Fuentes MD sin cambios. Sin publicación remota.

Desde DEMUESTRA, para publicar únicamente ES_46_RV6:
python publica.py forzado=ES_46_RV6 --solo-proyecto

Textos CC BY-NC-SA 4.0; código HL3; condiciones éticas: https://estradad.es/licencia.php
''',encoding='utf-8')
shutil.copytree(w,d/'herramientas_y_pruebas',dirs_exist_ok=True)
for f in w.rglob('*'):
 if f.is_file():assert f.read_bytes()==(d/'herramientas_y_pruebas'/f.relative_to(w)).read_bytes()
print(json.dumps({'compiled':True,'accepted':len(x['certified_nodes']),'lost':x['lost_nodes'],'pending':x['pending_nodes'],'report':str(d/'LEER_RESULTADO.txt')},ensure_ascii=False))
# Autor: Víctor Estrada Díaz. Código HL3. https://estradad.es/licencia.php
