"""Entrada común de PUBLICAR para proyectos de Víctor Estrada Díaz.
https://estradad.es/licencia.php — Código HL3 y condiciones éticas del autor.
El proyecto selecciona fuentes y destinos; la conversión pertenece a PUBLICAR.
"""
from pathlib import Path
import argparse,os,json,re,sys,shutil,hashlib

def nombre_paquete_compatible(project_name,lang,configured):
    anterior=f'{lang.upper()}_{project_name}.zip'
    return anterior if anterior in configured else f'{project_name}_{lang.upper()}.zip'

def colocar_paquetes_compatibles(root,configured,staging):
    """Copiar salidas verificadas a la ubicación antigua; nunca mover fuentes."""
    for name in configured:
        if not str(name).lower().endswith('.zip'):continue
        if Path(name).name!=name:raise ValueError('El paquete compatible debe estar en la raíz del proyecto.')
        source=staging/name;target=root/name
        if not source.is_file():raise RuntimeError('Falta el paquete preparado: '+name)
        def sha(path):
            with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
        expected=sha(source)
        if target.exists() and sha(target)==expected:continue
        if target.exists():
            backup=root/'respaldos'/'paquetes_publica'/sha(target)
            backup.mkdir(parents=True,exist_ok=True);shutil.copy2(target,backup/name)
        temporary=target.with_name(target.name+'.tmp')
        shutil.copy2(source,temporary)
        if sha(temporary)!=expected:raise RuntimeError('La copia del paquete no coincide: '+name)
        os.replace(temporary,target)

def fuentes(root,solo=None):
    from .publication_policy import is_internal_document
    docs=[p for p in sorted(root.glob('*.md')) if not is_internal_document(p)
          and not p.stem.casefold().endswith('linkedin')]
    if solo:
        names=set(solo)
        if any(Path(n).name!=n or Path(n).suffix.lower()!='.md' for n in names):
            raise ValueError('--solo admite nombres Markdown de la raíz de este proyecto.')
        missing=names-{p.name for p in docs}
        if missing:raise ValueError('Fuentes inexistentes o internas: '+', '.join(sorted(missing)))
        docs=[p for p in docs if p.name in names]
    return docs

def destinos(root,source):
    from .seleccion_md import es_markdown_demostracion
    formal=es_markdown_demostracion(source)
    return {kind:str(root/folder/(source.stem+ext)) for kind,folder,ext in
            [('html','htmls','.html'),('pdf','pdfs','.pdf'),('json','json','.json'),('lean','lean','.lean'),('prolog','prolog','.pl')]
            if kind in {'html','pdf'} or formal}

def _metadata(root):
    # Configuración opcional sin secretos: nunca se acepta un token dentro.
    path=root/'config.json'
    if not path.is_file():return {}
    data=json.loads(path.read_text(encoding='utf-8'))
    if any(k.lower() in {'token','password','ftp_password','zenodo_token','api_key'} and data[k] for k in data):
        raise ValueError('Retira las credenciales de config.json. PUBLICAR utiliza el entorno común externo.')
    return data

def main(entry,argv=None):
    root=Path(entry).resolve().parent
    parser=argparse.ArgumentParser(description='PUBLICAR: generar documentos localmente; enviar solo con opción explícita.')
    parser.add_argument('--listar',action='store_true',help='Mostrar fuentes y carpetas de destino, sin convertir ni conectar')
    parser.add_argument('--solo',action='append',metavar='ARCHIVO.md')
    parser.add_argument('--page-size',default='A4')
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--web',action='store_true',help='Generar y enviar únicamente los PDF a la web configurada')
    mode.add_argument('--zenodo',action='store_true',help='Generar y publicar mediante ZenodoPublisher')
    parser.add_argument('--concept',type=int,help='Identificador del registro/concepto de Zenodo')
    args=parser.parse_args(argv)
    if args.solo and (args.web or args.zenodo):parser.error('La publicación remota requiere el conjunto completo; --solo es una prueba local.')
    docs=fuentes(root,args.solo)
    if args.listar:
        print(json.dumps({'proyecto':root.name,'raiz':str(root),'fuentes':[p.name for p in docs],
          'destinos':{p.name:destinos(root,p) for p in docs},'envios':False},ensure_ascii=False,indent=2))
        return 0
    remote=args.web or args.zenodo
    if not remote:
        os.environ['PUBLICAR_OFFLINE']='1';os.environ['DEMUESTRA_LOCAL_ONLY']='1'
    elif any(os.environ.get(k,'').lower() in {'1','true','yes','si'} for k in ('PUBLICAR_OFFLINE','DEMUESTRA_LOCAL_ONLY')):
        raise ValueError('El entorno está en modo local. No se realizará un envío remoto.')
    config=_metadata(root)
    previous=Path.cwd()
    try:
        os.chdir(root)  # Publicacion._destination usa carpetas relativas al proyecto.
        from .publicar import Publicar
        publisher=Publicar(entry)
        objects=[]
        for source in docs:
            document=publisher.clasificar(source)
            from .md import Md
            objects.append(Md(document))
        outputs=[]
        for md in objects:
            generated=md.generar_derivados(page_size=args.page_size,generar_html=True,generar_pdf=True,generar_docx=False,
                generar_json=True,generar_lean=True,generar_prolog=True)
            for kind,path in generated.items():
                if path is None:continue
                target=Path(path).resolve()
                if not target.is_relative_to(root):raise RuntimeError('PUBLICAR produjo una salida fuera del proyecto.')
                if not target.is_file():raise RuntimeError('Falta una salida declarada de PUBLICAR.')
                outputs.append(str(target))
        if args.web:
            from .FTPClient import FTPClient
            from .WebPublisher import WebPublisher
            destination=os.environ.get('PUBLICAR_WEB_ROOT','/estradad.es/teorias/pdf').rstrip('/')+'/'+root.name
            names={p.stem+'.pdf' for p in docs}
            class SelectedPDFs(WebPublisher):
                def _is_excluded(self,path):return path.name not in names or super()._is_excluded(path)
            result=SelectedPDFs(FTPClient(),local_dir=root/'pdfs',remote_dir=destination,extensions={'.pdf'}).sync()
            if isinstance(result,dict) and result.get('success') is False:raise RuntimeError('Falló la publicación web.')
        elif args.zenodo:
            concept=args.concept
            if not concept:
                match=re.search(r'(\d+)$',str(config.get('doi','')))
                concept=int(match.group(1)) if match else config.get('deposit_id')
            if not concept:raise ValueError('Indica --concept o configura el DOI del proyecto, sin credenciales.')
            from .ZenodoPublisher import ZenodoPublisher
            class ProjectZenodoPublisher(ZenodoPublisher):
                @staticmethod
                def _language_zip_name(project_name,lang):
                    return nombre_paquete_compatible(project_name,lang,config.get('files',[]))
            z=ProjectZenodoPublisher();z.source_pdf_dir=root/'pdfs'
            if any(str(p).lower().endswith('.zip') for p in config.get('files',[])):z.zenodo_zip=True
            expected={p.stem+'.pdf' for p in docs}
            z.zenodo_exclude_patterns.extend(p.name for p in (root/'pdfs').glob('*.pdf') if p.name not in expected)
            meta=config.get('metadata',{})
            z.title=meta.get('title',root.name);z.description=meta.get('description',z.description)
            ready=z.generate_state_files(conceptrecid=int(concept),pdf_dir=root/'zenodo')
            if not ready.get('success'):raise RuntimeError('Falló la preparación y consulta de Zenodo.')
            colocar_paquetes_compatibles(root,config.get('files',[]),root/'zenodo')
            result=z.publish_from_state(init_local=False,pdf_dir=root/'zenodo')
            if not result.get('success'):raise RuntimeError('Zenodo no confirmó la publicación.')
        print(json.dumps({'proyecto':root.name,'estado':'COMPLETO','salidas':outputs,'envio_solicitado':bool(remote)},ensure_ascii=False))
        return 0
    finally:os.chdir(previous)
