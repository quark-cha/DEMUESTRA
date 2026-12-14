"""Trabajo incremental por Markdown; no ejecutar conversores ni red en estos casos."""
from contextlib import redirect_stdout, redirect_stderr
import ast
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PackPublica.documento import Documento
from PackPublica.md import Md
from PackPublica.pdf import Pdf
from PackPublica.docx import Docx
from PackPublica.odt import Odt
from PackPublica.json import Json
from PackPublica.lean import Lean
from PackPublica.prolog import Prolog
from PackPublica.incremental import BuildState
from PackPublica.logging import get_logger, detail_print
from PackPublica.logging import document_work
from PackPublica.libro import Libro


class IncrementalTests(unittest.TestCase):
    def setUp(self):
        self.previous = Path.cwd()
        self.temp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1])
        self.root = Path(self.temp.name)
        os.chdir(self.root)
        self.addCleanup(self.restore)
        author=patch.dict(os.environ,{'AUTHOR_NAME':'Autor de prueba','PUBLICAR_CONFIG_ROOT':str(self.root)})
        author.start();self.addCleanup(author.stop)
        self.source = self.root/'ES_52_prueba.md'
        self.source.write_text('# ES_52: Prueba\n\nTexto con $x=1$.\n', encoding='utf-8')
        self.counts = {'pdf':0,'docx':0,'odt':0}
        def writer(kind):
            def write(obj, target):
                self.counts[kind] += 1
                target.write_bytes((kind+' completed').encode('utf-8'))
            return write
        for cls,kind in ((Pdf,'pdf'),(Docx,'docx'),(Odt,'odt')):
            mock=patch.object(cls,'_escribir',writer(kind));mock.start();self.addCleanup(mock.stop)
        self.out=io.StringIO();self.err=io.StringIO()
        self.output=redirect_stdout(self.out);self.output.__enter__();self.addCleanup(self.output.__exit__,None,None,None)
        self.errors=redirect_stderr(self.err);self.errors.__enter__();self.addCleanup(self.errors.__exit__,None,None,None)

    def restore(self):
        import logging
        logger=logging.getLogger('Publicacion')
        for handler in list(logger.handlers):
            if getattr(handler,'_publicar_file',False):logger.removeHandler(handler);handler.close()
        os.chdir(self.previous)
        self.temp.cleanup()

    def build(self, md=None, **options):
        return (md or Md(Documento(self.source))).generar_derivados(generar_json=False,generar_lean=False,generar_prolog=False,**options)

    def artifacts(self):
        return [self.root/folder/('ES_52_prueba'+ext) for folder,ext in [('htmls','.html'),('pdfs','.pdf'),('docxs','.docx'),('odts','.odt')]]

    def test_second_run_keeps_every_output_and_never_calls_converters(self):
        self.build();before={p:(p.read_bytes(),p.stat().st_mtime_ns) for p in self.artifacts()}
        with patch.object(Md,'convertir_mathml',side_effect=AssertionError('HTML repetido')):
            result=self.build()
        self.assertEqual(self.counts,{'pdf':1,'docx':1,'odt':1})
        self.assertEqual(before,{p:(p.read_bytes(),p.stat().st_mtime_ns) for p in before})
        self.assertEqual(Path(result['pdf']),Path('pdfs/ES_52_prueba.pdf'))
        self.assertIn('⏭️ [ES_52_prueba.md]',self.out.getvalue())

    def test_missing_pdf_only_regenerates_pdf(self):
        self.build();self.artifacts()[1].unlink()
        with patch.object(Md,'convertir_mathml',side_effect=AssertionError('HTML repetido')):self.build()
        self.assertEqual(self.counts,{'pdf':2,'docx':1,'odt':1})

    def test_missing_odt_does_not_regenerate_docx(self):
        self.build();self.artifacts()[3].unlink();self.build()
        self.assertEqual(self.counts,{'pdf':1,'docx':1,'odt':2})

    def test_tampered_pdf_is_rebuilt_without_other_outputs(self):
        self.build();self.artifacts()[1].write_bytes(b'altered');self.build()
        self.assertEqual(self.counts,{'pdf':2,'docx':1,'odt':1})

    def test_changed_markdown_with_same_timestamp_is_not_skipped(self):
        md=Md(Documento(self.source));self.build(md);stamp=self.source.stat()
        self.source.write_text('# ES_52: Corregido\n\n$x=2$\n',encoding='utf-8')
        os.utime(self.source,ns=(stamp.st_atime_ns,stamp.st_mtime_ns));self.build(md)
        self.assertIn('Corregido',self.artifacts()[0].read_text(encoding='utf-8'))
        self.assertEqual(self.counts['pdf'],2)

    def test_page_size_only_rebuilds_pdf(self):
        self.build(page_size='6x9');self.build(page_size='A4')
        self.assertEqual(self.counts,{'pdf':2,'docx':1,'odt':1})

    def test_force_is_explicit_and_propagates_to_all_formats(self):
        self.build();md=Md(Documento(self.source));md.forzado=True;self.build(md)
        self.assertEqual(self.counts,{'pdf':2,'docx':2,'odt':2})

    def test_failure_is_logged_visible_and_never_marked_done(self):
        def fail(obj,target):target.write_bytes(b'partial');raise RuntimeError('fallo deliberado')
        with patch.object(Pdf,'_escribir',fail):
            with self.assertRaisesRegex(RuntimeError,'fallo deliberado'):self.build()
        self.assertIn('fallo deliberado',self.err.getvalue())
        self.assertIn('fallo deliberado',Path('logs/publicacion.log').read_text(encoding='utf-8'))
        self.build();self.assertEqual(self.counts['pdf'],1)

    def test_concurrent_source_correction_is_not_overwritten_or_certified(self):
        corrected='# ES_52: Última corrección del autor\n'
        def change(obj,target):target.write_bytes(b'PDF');self.source.write_text(corrected,encoding='utf-8')
        with patch.object(Pdf,'_escribir',change),self.assertRaisesRegex(RuntimeError,'fuente cambió'):
            self.build()
        self.assertEqual(self.source.read_text(encoding='utf-8'),corrected)

    def test_formal_json_lean_and_prolog_are_not_generated_twice(self):
        for cls,method,folder,ext in [(Json,'json','json','.json'),(Lean,'lean','lean','.lean'),(Prolog,'prolog','prolog','.pl')]:
            with self.subTest(kind=method),patch.object(cls,'_generar',return_value='generated '+method) as generate:
                getattr(Md(Documento(self.source)),method)().save()
                target=Path(folder)/('ES_52_prueba'+ext);stamp=target.stat().st_mtime_ns
                getattr(Md(Documento(self.source)),method)().save()
                self.assertEqual(generate.call_count,1)
                self.assertEqual(target.stat().st_mtime_ns,stamp)
                target.write_text('corrupted',encoding='utf-8')
                getattr(Md(Documento(self.source)),method)().save()
                self.assertEqual(generate.call_count,2)

    def test_cached_book_does_not_read_or_fetch_assembled_content(self):
        Md(Documento(self.source)).html()
        doc=Documento(self.source)
        with patch.object(doc,'obtener_contenido_completo',side_effect=AssertionError('lectura repetida')):
            Md(doc).html()

    def test_image_changes_invalidate_html_without_changing_markdown(self):
        (self.root/'img').mkdir();image=self.root/'img/test.png';image.write_bytes(b'first')
        self.source.write_text('# ES_52: Imagen\n\n![x](img/test.png)\n',encoding='utf-8')
        self.build();first=self.artifacts()[0].read_bytes();image.write_bytes(b'second');self.build()
        self.assertNotEqual(first,self.artifacts()[0].read_bytes());self.assertEqual(self.counts['pdf'],2)

    def test_non_book_auxiliary_change_invalidates_the_source(self):
        first=BuildState(self.source).source_hash
        self.source.with_suffix('.ini').write_text('Prefacio actualizado',encoding='utf-8')
        self.assertNotEqual(first,BuildState(self.source).source_hash)

    def test_book_articles_only_trigger_from_primary_markdown(self):
        primary=self.root/'ES_TOT_prueba.md'
        primary.write_text('# ES_4: Uno\n\nTexto.\n\n# ES_7: Dos\n\nTexto.\n',encoding='utf-8')
        book=Libro(primary)
        first=book.generar_articulos_individuales()
        self.assertEqual(len(first),2)
        counts=dict(self.counts)
        primary.with_suffix('.abstract').write_text('Auxiliar sin cambio del MD principal',encoding='utf-8')
        with patch.object(Libro,'_extraer_secciones',side_effect=AssertionError('Libro repetido')):
            result=Libro(primary).generar_articulos_individuales()
        self.assertEqual(len(result),2);self.assertEqual(counts,self.counts)
        primary.write_text('# ES_4: Uno actualizado\n\nTexto corregido.\n',encoding='utf-8')
        result=Libro(primary).generar_articulos_individuales()
        self.assertEqual(len(result),1);self.assertEqual(self.counts['pdf'],counts['pdf']+1)

    def test_unchanged_primary_does_not_reopen_articles_after_completion(self):
        primary=self.root/'ES_TOT_prueba.md'
        primary.write_text('# ES_4: Uno\n\nTexto.\n',encoding='utf-8')
        Libro(primary).generar_articulos_individuales()
        (self.root/'articulos/pdfs/ES_4.pdf').unlink()
        Libro(primary).generar_articulos_individuales()
        self.assertEqual(self.counts['pdf'],1)

    def test_completed_book_does_not_repair_individual_outputs_without_primary_change(self):
        primary=self.root/'ES_TOT_prueba.md'
        primary.write_text('# ES_4: Uno\n\nTexto.\n\n# ES_7: Dos\n\nTexto.\n',encoding='utf-8')
        Libro(primary).generar_articulos_individuales()
        before={p:(p.read_bytes(),p.stat().st_mtime_ns) for p in (self.root/'articulos').rglob('*') if p.is_file()}
        missing=self.root/'articulos/pdfs/ES_4.pdf'
        missing.unlink()
        Libro(primary).generar_articulos_individuales()
        self.assertEqual(self.counts,{'pdf':2,'docx':2,'odt':2})
        self.assertFalse(missing.exists())
        for path,expected in before.items():
            if path != missing:self.assertEqual((path.read_bytes(),path.stat().st_mtime_ns),expected)

    def test_arabic_book_cannot_overwrite_spanish_article(self):
        spanish=self.root/'ES_TOT_prueba.md'
        spanish.write_text('# ES_20: Español\n\nTexto español actual.\n',encoding='utf-8')
        Libro(spanish).generar_articulos_individuales()
        before={p:(p.read_bytes(),p.stat().st_mtime_ns) for p in (self.root/'articulos').rglob('*') if p.is_file()}
        arabic=self.root/'AR_TOT_prueba.md'
        arabic.write_text('# ES_20: عنوان\n\nنص عربي\n',encoding='utf-8')
        result=Libro(arabic).generar_articulos_individuales()
        self.assertEqual(result[0].fichero.stem,'AR_20')
        for path,expected in before.items():
            self.assertEqual((path.read_bytes(),path.stat().st_mtime_ns),expected)
        counts=dict(self.counts)
        with patch.object(Libro,'_extraer_secciones',side_effect=AssertionError('Libro ya terminado')):
            Libro(spanish).generar_articulos_individuales()
            Libro(arabic).generar_articulos_individuales()
        self.assertEqual(self.counts,counts)

    def test_primary_book_is_one_complete_unit_skip_all_or_regenerate_all(self):
        primary=self.root/'ES_TOT_prueba.md'
        first='# ES_4: Uno\n\nTexto.\n\n# ES_7: Dos\n\nTexto intacto.\n'
        primary.write_text(first,encoding='utf-8')
        staged=Path(__file__).resolve().parent/'uni_publica.py'
        script=staged if staged.exists() else Path(r'C:\Users\vedq\Desktop\desarrollo\SRC-VED\UNIHOLOG/publica.py')
        tree=ast.parse(script.read_text(encoding='utf-8-sig'))
        block=next(n for n in ast.walk(tree) if isinstance(n,ast.If) and isinstance(n.test,ast.BoolOp) and ast.unparse(n.test)=='TEST & 1 or TEST & 2')
        namespace=dict(TEST=2,PAGE_SIZE='6x9',Libro=Libro,print=detail_print,document_work=document_work)
        def run():
            namespace['md_objects']=[Md(Libro(primary))]
            exec(compile(ast.Module(body=[block],type_ignores=[]),str(script),'exec'),namespace)
        with patch.object(Libro,'obtener_contenido_completo',lambda book:book.md.read_text(encoding='utf-8')):
            run()
            self.assertEqual(self.counts,{'pdf':3,'docx':3,'odt':3})
            before={p:(p.read_bytes(),p.stat().st_mtime_ns) for folder in ['htmls','pdfs','docxs','odts','articulos'] for p in (self.root/folder).rglob('*') if p.is_file()}
            with patch.object(Md,'html',side_effect=AssertionError('No trabajar con MD intacto')):
                run()
            self.assertEqual(self.counts,{'pdf':3,'docx':3,'odt':3})
            for path,expected in before.items():self.assertEqual((path.read_bytes(),path.stat().st_mtime_ns),expected)
            primary.write_text(first.replace('Uno','Uno corregido'),encoding='utf-8')
            run()
            # También se regenera ES_7, aunque ese fragmento no cambió.
            self.assertEqual(self.counts,{'pdf':6,'docx':6,'odt':6})

    def test_custom_output_and_in_memory_html_changes_are_respected(self):
        md=Md(Documento(self.source));target=Path('articulos/htmls/prueba.html')
        html=md.html(destino=target);stamp=target.stat().st_mtime_ns
        self.assertFalse(Path('htmls/ES_52_prueba.html').exists())
        html=md.html(destino=target);html.save();self.assertEqual(target.stat().st_mtime_ns,stamp)
        html.contenido+='<!-- cambio de enlaces -->';html.save()
        self.assertIn('cambio de enlaces',target.read_text(encoding='utf-8'))

    def test_pdf_can_be_generated_without_persisting_html(self):
        self.build(generar_html=False,generar_docx=False)
        self.assertFalse(self.artifacts()[0].exists());self.assertTrue(self.artifacts()[1].exists())

    def test_corrupt_state_is_not_trusted(self):
        self.build();state=BuildState(self.source);state.path.write_text('{bad',encoding='utf-8')
        self.build();self.assertEqual(self.counts['pdf'],2)

    def test_console_has_only_markdown_status_and_details_go_to_log(self):
        self.build();lines=self.out.getvalue().splitlines()
        self.assertEqual(len(lines),1);self.assertTrue(lines[0].startswith('✅ [ES_52_prueba.md]'))
        self.assertIn(str(self.source).replace('\\','/'),lines[0])
        self.assertEqual(self.err.getvalue(),'')
        detail_print('detalle interno del conversor')
        self.assertNotIn('detalle interno',self.out.getvalue())
        log=Path('logs/publicacion.log').read_text(encoding='utf-8')
        self.assertEqual(log.count('detalle interno del conversor'),1)
        self.assertEqual(len(get_logger().handlers),2)

    def test_uniholog_caller_keeps_one_line_and_skips_existing_work(self):
        script=Path(__file__).resolve().parents[2]/'uniholog_publica.py'
        if not script.is_file():
            script=Path(r'C:\Users\vedq\Desktop\desarrollo\SRC-VED\UNIHOLOG\publica.py')
        tree=ast.parse(script.read_text(encoding='utf-8-sig'))
        block=next(node for node in ast.walk(tree) if isinstance(node,ast.If)
                   and isinstance(node.test,ast.BoolOp) and ast.unparse(node.test)=='TEST & 1 or TEST & 2')
        ns={'TEST':2,'PAGE_SIZE':'6x9','Libro':Libro,'print':detail_print,'document_work':document_work}
        for _ in range(2):
            ns['md_objects']=[Md(Documento(self.source))]
            exec(compile(ast.Module(body=[block],type_ignores=[]),str(script),'exec'),ns)
        self.assertEqual(self.counts,{'pdf':1,'docx':1,'odt':1})
        lines=self.out.getvalue().splitlines();self.assertEqual(len(lines),2)
        self.assertTrue(lines[0].startswith('✅ [ES_52_prueba.md]'))
        self.assertTrue(lines[1].startswith('⏭️ [ES_52_prueba.md]'))


if __name__=='__main__':unittest.main()
