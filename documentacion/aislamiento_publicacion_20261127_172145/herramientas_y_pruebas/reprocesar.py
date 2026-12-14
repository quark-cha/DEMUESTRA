"""Verificación local autorizada. Autor: Víctor Estrada Díaz.
Condiciones: https://estradad.es/licencia.php
"""
from pathlib import Path
import sys,os,runpy,json,hashlib,datetime,shutil,builtins,traceback

ROOT=Path(r'C:\Users\vedq\Desktop\desarrollo\SRC-VED\DEMUESTRA')
PROJECT='ES_46_RV6'
P=ROOT/'Proyectos'/PROJECT
PUBLICA=ROOT/'publica.py'
stamp=datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
D=ROOT/'documentacion'/PROJECT/f'reprocesamiento_completo_{stamp}'
D.mkdir(parents=True,exist_ok=False)
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
names=[f'{prefix}_{PROJECT}.json' for prefix in
       ('LEAN','PROLOG','PROLOG_MD_DIRECTO','PROLOG_JSON','PROLOG_DESDE_LEAN','AUDITORIA')]
sources=[P/f'{PROJECT}.md',ROOT.parent/'UNIHOLOG'/f'{PROJECT}.md']
source_before={str(p):{'sha256':sha(p),'mtime_ns':p.stat().st_mtime_ns} for p in sources}
(D/'fuentes_antes.json').write_text(json.dumps(source_before,indent=2),encoding='utf-8')
before={name:read(P/name) if (P/name).exists() else {} for name in names}
(D/'comparacion_anterior').mkdir()
for name in names:
    if (P/name).exists(): shutil.copy2(P/name,D/'comparacion_anterior'/name)
tracked={'preparar_demostraciones_web','evaluar_lean_proyecto',
         'evaluar_prolog_json_inicial','guardar_resultado_prolog_desde_lean',
         'evaluar_prolog_proyecto','evaluar_prolog_md_directo',
         'evaluar_formalizaciones_proyectos','auditar_cierre_proyecto'}
events=[]
def profile(frame,event,arg):
    if event not in ('call','return'):return
    filename=frame.f_code.co_filename
    name=frame.f_code.co_name
    if (filename==str(PUBLICA) and name in tracked) or (
        name=='_generar' and Path(filename).name in ('json.py','lean.py','prolog.py')
        and 'PackPublica' in filename):
        record={'utc':now(),'event':event,'function':name,'file':filename}
        events.append(record)
        print('TRAZA',json.dumps(record,ensure_ascii=False),flush=True)

os.environ['PUBLICAR_OFFLINE']='1'
os.environ['DEMUESTRA_LOCAL_ONLY']='1'
os.environ['PYTHONIOENCODING']='utf-8'
sys.path.insert(0,str(ROOT))
sys.argv=[str(PUBLICA),'forzado='+PROJECT,'--solo-proyecto']
builtins.input=lambda *a,**k:(_ for _ in ()).throw(RuntimeError('Sin entradas interactivas'))
started=now()
out=(D/'ejecucion_completa.log').open('w',encoding='utf-8',buffering=1)
saved_stdout,saved_stderr=sys.stdout,sys.stderr
print(str(D),flush=True)
sys.stdout=sys.stderr=out
error=None
try:
    sys.setprofile(profile)
    runpy.run_path(str(PUBLICA),run_name='__main__')
except SystemExit as exc:
    if exc.code not in (0,None):
        error=f'SystemExit: {exc.code}'
        traceback.print_exc()
except BaseException as exc:
    error=f'{type(exc).__name__}: {exc}'
    traceback.print_exc()
finally:
    sys.setprofile(None)
    sys.stdout,sys.stderr=saved_stdout,saved_stderr
    out.close()
    (D/'traza_etapas.json').write_text(json.dumps(events,ensure_ascii=False,indent=2),encoding='utf-8')

assert error is None,error
after={name:read(P/name) for name in names}
(D/'resultados_actuales').mkdir()
for name in names:shutil.copy2(P/name,D/'resultados_actuales'/name)
lean=after[names[0]];audit=after[names[-1]]
sources_ok={str(p):source_before[str(p)]=={'sha256':sha(p),'mtime_ns':p.stat().st_mtime_ns} for p in sources}
old_nodes=set(before[names[0]].get('partial_kernel_certificate',{}).get('certified_nodes',[]))
new_nodes=set(lean.get('partial_kernel_certificate',{}).get('certified_nodes',[]))
reports={name:{'generated_on':after[name].get('generated_on'),
               'sha256':sha(P/name),'passed':after[name].get('passed'),
               'verdict':after[name].get('verdict')} for name in names}
completed={e['function'] for e in events if e['event']=='return'}
summary={'author':'Víctor Estrada Díaz','license':'https://estradad.es/licencia.php',
         'started_utc':started,'finished_utc':now(),'project':PROJECT,
         'published':False,'build_id':os.environ.get('PUBLICAR_BUILD_ID'),
         'previous_build_id':before[names[0]].get('evaluation_run_id'),
         'current_build_id':lean.get('evaluation_run_id'),
         'stages_completed':sorted(completed),'reports':reports,
         'source_unchanged':sources_ok,'compiled':lean['compiled'],
         'global_verified':lean['passed'],'certified_nodes':sorted(new_nodes),
         'lost_nodes':sorted(old_nodes-new_nodes),'newly_certified_nodes':sorted(new_nodes-old_nodes),
         'pending_nodes':lean.get('undetermined_json_nodes',[]),
         'pending_details':lean.get('pending_proof_details',[]),
         'audit_output_current':audit.get('lean_output_current'),
         'lean_sha256_matches':sha(P/f'{PROJECT}.lean')==lean['compiled_source_sha256'],
         'log_sha256_matches':sha(P/lean['log'])==lean['compiler_log_sha256']}
(D/'resultado_completo.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
assert tracked<=completed,tracked-completed
assert summary['current_build_id']!=summary['previous_build_id']
assert summary['current_build_id']==summary['build_id']
assert all(sources_ok.values())
assert summary['compiled'] and summary['audit_output_current']
assert summary['lean_sha256_matches'] and summary['log_sha256_matches']
assert not summary['lost_nodes']
assert all(reports[n]['generated_on']>=started for n in names)
shutil.copy2(Path(__file__),D/Path(__file__).name)
print(json.dumps({k:summary[k] for k in ('current_build_id','compiled','stages_completed','lost_nodes','newly_certified_nodes','pending_nodes')},ensure_ascii=False,indent=2))
print('INFORME',str(D/'resultado_completo.json'))

# Autor: Víctor Estrada Díaz. Código: HL3 según https://estradad.es/licencia.php.
