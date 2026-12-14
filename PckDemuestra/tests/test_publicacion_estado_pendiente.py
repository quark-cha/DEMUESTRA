from contextlib import redirect_stdout,redirect_stderr
import ast,hashlib,importlib.util,io,json,logging,os
from pathlib import Path
import re,sys,tempfile,unittest
from types import SimpleNamespace
from unittest.mock import Mock

WORK=Path(__file__).resolve().parent
DEMO=WORK.parents[1] if (WORK.parents[1]/'publica.py').is_file() else Path(r'C:\Users\vedq\Desktop\desarrollo\SRC-VED\DEMUESTRA')
PACKAGE=DEMO.parent/'PUBLICAR'
FILES={'logging':WORK/'engine_logging.py','publica':WORK/'publica.py','demuestra':WORK/'demuestra.py'}
if not FILES['logging'].is_file():
    FILES={'logging':PACKAGE/'PackPublica/logging.py','publica':DEMO/'publica.py','demuestra':DEMO/'PckDemuestra/demuestra.py'}
sys.path.insert(0,str(PACKAGE))
if FILES['logging']==PACKAGE/'PackPublica/logging.py':
    from PackPublica import logging as trace
else:
    spec=importlib.util.spec_from_file_location('PackPublica.logging',FILES['logging'])
    trace=importlib.util.module_from_spec(spec);sys.modules[spec.name]=trace;spec.loader.exec_module(trace)
from PackPublica.lean import LeanCompilationError

def functions(path,names,namespace):
    tree=ast.parse(path.read_text(encoding='utf-8-sig'))
    nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
    assert len(nodes)==len(names)
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),namespace)


class TracePendingTests(unittest.TestCase):
    def setUp(self):
        self.old=Path.cwd();self.temp=tempfile.TemporaryDirectory(dir=WORK);self.root=Path(self.temp.name)
        os.chdir(self.root);self.addCleanup(self.restore)
        self.out=io.StringIO();self.err=io.StringIO()
        self.stdout=redirect_stdout(self.out);self.stdout.__enter__();self.addCleanup(self.stdout.__exit__,None,None,None)
        self.stderr=redirect_stderr(self.err);self.stderr.__enter__();self.addCleanup(self.stderr.__exit__,None,None,None)
        self.source=self.root/'ES_52_prueba.md';self.source.write_text('# ES_52: Prueba',encoding='utf-8')

    def restore(self):
        logger=logging.getLogger('Publicacion')
        for handler in list(logger.handlers):logger.removeHandler(handler);handler.close()
        os.chdir(self.old);self.temp.cleanup()

    def test_handled_translation_failure_is_pending_even_when_pdf_was_generated(self):
        with trace.document_work(self.source):
            trace.note_work();trace.note_pending('Lean pendiente')
        text=self.out.getvalue();self.assertTrue(text.startswith('⚠️ ['));self.assertIn('Lean pendiente',text)
        self.assertNotIn('✅',text);self.assertEqual(len(text.splitlines()),1)

    def test_pending_does_not_leak_to_the_next_markdown(self):
        with trace.document_work(self.source):trace.note_pending('Lean pendiente')
        with trace.document_work(self.source):trace.note_work()
        self.assertEqual([line.split(' ')[0] for line in self.out.getvalue().splitlines()],['⚠️','✅'])

    def test_unhandled_failure_still_has_error_status(self):
        with self.assertRaisesRegex(RuntimeError,'fallo real'):
            with trace.document_work(self.source):raise RuntimeError('fallo real')
        self.assertIn('❌',self.out.getvalue());self.assertIn('fallo real',self.err.getvalue())

    def test_lean_subprocess_is_logged_by_line_without_reprinting_each_character(self):
        logger=Mock();ns={'re':re,'get_logger':lambda:logger,'_limpiar_barras_actividad':lambda value:value}
        functions(FILES['publica'],{'_capturar_salida_lean'},ns)
        output='Compilando proyecto\narchivo.lean:12:1: error: unsolved goals\nDetalle final\n'
        result=ns['_capturar_salida_lean'](SimpleNamespace(stdout=io.StringIO(output)),'ES_52')
        self.assertEqual(result,output);self.assertEqual(logger.info.call_count,2);self.assertEqual(logger.error.call_count,1)
        self.assertEqual(self.out.getvalue(),'')

    def test_real_fallback_preserves_source_and_does_not_emit_a_success_check(self):
        namespace={'Path':Path,'json':json,'PAGE_SIZE':'6x9',
                   'document_work':trace.document_work,'note_pending':trace.note_pending,'get_logger':trace.get_logger,
                   '_sha256_archivo':lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest(),
                   '_proyecto_dir':lambda name:self.root}
        functions(FILES['publica'],{'_generar_derivados_publicables'},namespace)
        class FakeMd:
            def generar_derivados(self,**options):
                trace.note_work()
                error = LeanCompilationError('LIMITACION_DEL_TRADUCTOR: probabilidad condicionada')
                error.publicar_derivados = {'pdf':'archivo.pdf', 'lean':None}
                raise error
        before=self.source.read_bytes()
        result,diagnostic=namespace['_generar_derivados_publicables'](FakeMd(),self.source,'ES_52_prueba')
        self.assertEqual(self.source.read_bytes(),before)
        self.assertEqual(diagnostic['formal_certification'],'PENDIENTE')
        self.assertEqual(diagnostic['document_verdict'],'NO_EMITIDO')
        self.assertIn('⚠️',self.out.getvalue());self.assertNotIn('✅',self.out.getvalue())
        self.assertIn('LIMITACION_DEL_TRADUCTOR',self.err.getvalue())
        self.assertIn('Traceback',Path('logs/publicacion.log').read_text(encoding='utf-8'))
        self.assertEqual(result['pdf'],'archivo.pdf')

    def test_lean_driver_console_has_only_errors(self):
        ns={'logging':logging,'Path':Path};functions(FILES['demuestra'],{'_crear_logger'},ns)
        logger=logging.getLogger('Demuestra');old_handlers=logger.handlers[:];old_flag=getattr(logger,'_demuestra_configurado',None)
        logger.handlers=[];logger._demuestra_configurado=False
        try:
            ns['_crear_logger'](self.root);logger.info('detalle de validación');logger.error('fallo de validación')
            self.assertNotIn('detalle de validación',self.err.getvalue())
            self.assertIn('fallo de validación',self.err.getvalue())
            self.assertIn('detalle de validación',Path('logs/demuestra.log').read_text(encoding='utf-8'))
        finally:
            for handler in logger.handlers:handler.close()
            logger.handlers=old_handlers
            if old_flag is None:delattr(logger,'_demuestra_configurado')
            else:logger._demuestra_configurado=old_flag


if __name__=='__main__':unittest.main()
