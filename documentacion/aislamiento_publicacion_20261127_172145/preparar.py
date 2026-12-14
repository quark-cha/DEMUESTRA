"""Autor: Víctor Estrada Díaz. Código HL3. https://estradad.es/licencia.php"""
from pathlib import Path
import datetime,json,hashlib,shutil
r=Path(r'C:\Users\vedq\Desktop\desarrollo\SRC-VED\DEMUESTRA');w=Path(__file__).resolve().parent
d=r/'documentacion'/('aislamiento_publicacion_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'));(d/'originales').mkdir(parents=True)
p=r/'PckDemuestra/documentos_proyecto.py';s=p.read_text(encoding='utf-8-sig')
old="if {'bck', 'respaldos', 'archivo_local', '.git', '__pycache__'}.intersection(path.relative_to(root).parts):"
new="if {'bck', 'respaldos', 'archivo_local', '.git', '__pycache__', 'logs'}.intersection(part.casefold() for part in path.relative_to(root).parts):"
assert s.count(old)==1;s=s.replace(old,new,1)
payloads={p:s.encode('utf-8')}
p=r/'publica.py';s=p.read_text(encoding='utf-8-sig')
start=s.index('        for project_name in proyectos_publicables:\n            proyecto = _proyecto_dir(project_name)\n',s.index('# Los anexos editoriales'))
end=s.index('\n        if LOCAL_ONLY:',start)
old=s[start:end]
body=old.splitlines()[1:]
new='        for project_name in list(proyectos_publicables):\n            try:\n'+'\n'.join('    '+line if line else '' for line in body)+'\n'+'''            except Exception as exc:
                # A project-local editorial failure cannot stop other projects
                # or publish this project's incomplete/stale dossier.
                errores_derivados.append((project_name, exc))
                proyectos_publicables.remove(project_name)
                print(f"[ERROR editorial {project_name}] {type(exc).__name__}: {exc}. "
                      "El error queda aislado en este proyecto; se continua con los demas.")
'''
s=s[:start]+new+s[end:];payloads[p]=s.encode('utf-8')
meta={}
for p,new in payloads.items():
 raw=p.read_bytes();(d/'originales'/(str(p.relative_to(r)).replace('\\','__')+'.bin')).write_bytes(raw)
 meta[str(p)]={'before':hashlib.sha256(raw).hexdigest(),'after':hashlib.sha256(new).hexdigest()};p.write_bytes(new)
(d/'cambio.json').write_text(json.dumps({'author':'Víctor Estrada Díaz','license':'https://estradad.es/licencia.php','files':meta,'scope':'Excluir exportaciones de logs del descubrimiento de complementarios y aislar los errores editoriales por proyecto sin publicar el dossier fallido. No se cambian premisas, MD, traductores o certificados.'},ensure_ascii=False,indent=2),encoding='utf-8')
shutil.copy2(__file__,d/'preparar.py');(w/'destino.txt').write_text(str(d),encoding='utf-8');print(d)
# Autor: Víctor Estrada Díaz. Código HL3. https://estradad.es/licencia.php
