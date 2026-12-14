from contextlib import redirect_stdout,redirect_stderr
import hashlib
import importlib.util
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PackPublica.pdf import Pdf
from PackPublica.publicar import Publicar


class VComputacionIncrementalTests(unittest.TestCase):
    def setUp(self):
        self.old=Path.cwd()
        self.temp=tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]);self.root=Path(self.temp.name)
        self.addCleanup(self.restore)
        os.chdir(self.root)
        prepared=Path(__file__).resolve().parents[2]/'vcomputacion_publica.py'
        original=Path(r'C:\Users\vedq\Desktop\desarrollo\SRC-VED\V-COMPUTACION\publica.py')
        source=prepared if prepared.is_file() else original
        sys.path.insert(0,str(original.parent))
        spec=importlib.util.spec_from_file_location('vcomputacion_under_test',source)
        self.module=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.module)
        self.module.ROOT=self.root
        self.md=self.root/'ES_52_01_ConceptosVcomputacion.md'
        self.md.write_text('# ES_52: Ejemplo\n\nAutor: Autor de prueba\n\n$x=1$\n',encoding='utf-8')
        self.module.selected_documents=lambda:[self.md]
        self.out=io.StringIO();self.err=io.StringIO();self.calls=0
        self.stdout=redirect_stdout(self.out);self.stdout.__enter__();self.addCleanup(self.stdout.__exit__,None,None,None)
        self.stderr=redirect_stderr(self.err);self.stderr.__enter__();self.addCleanup(self.stderr.__exit__,None,None,None)
        def pdf(obj,target):self.calls+=1;target.write_bytes(b'%PDF-1.4\nfixture\n%%EOF\n')
        self.pdf=patch.object(Pdf,'_escribir',pdf);self.pdf.start();self.addCleanup(self.pdf.stop)
        author=patch.dict(os.environ,{'AUTHOR_NAME':'Autor de prueba','PUBLICAR_CONFIG_ROOT':str(self.root)});author.start();self.addCleanup(author.stop)

    def restore(self):
        import logging
        logger=logging.getLogger('Publicacion')
        for h in list(logger.handlers):
            if getattr(h,'_publicar_file',False):logger.removeHandler(h);h.close()
        os.chdir(self.old);self.temp.cleanup()

    def run_formats(self):return self.module.generate_formats(self.root)

    def test_second_run_does_not_render_or_write_any_existing_result(self):
        self.run_formats()
        paths=[self.root/'htmls'/self.md.with_suffix('.html').name,self.root/'pdfs'/self.md.with_suffix('.pdf').name,self.root/'publicacion_local.json']
        before={p:(hashlib.sha256(p.read_bytes()).hexdigest(),p.stat().st_mtime_ns) for p in paths}
        with patch.object(Publicar,'test',side_effect=AssertionError('trabajo repetido')):self.run_formats()
        self.assertEqual(self.calls,1)
        self.assertEqual(before,{p:(hashlib.sha256(p.read_bytes()).hexdigest(),p.stat().st_mtime_ns) for p in paths})
        self.assertEqual(len(self.out.getvalue().splitlines()),2)
        self.assertIn('⏭️ [ES_52_01_',self.out.getvalue())

    def test_missing_pdf_does_not_rewrite_html(self):
        self.run_formats();html=self.root/'htmls'/self.md.with_suffix('.html').name
        before=html.stat().st_mtime_ns;(self.root/'pdfs'/self.md.with_suffix('.pdf').name).unlink()
        self.run_formats();self.assertEqual(self.calls,2);self.assertEqual(html.stat().st_mtime_ns,before)

    def test_missing_html_does_not_regenerate_pdf(self):
        self.run_formats();(self.root/'htmls'/self.md.with_suffix('.html').name).unlink()
        self.run_formats();self.assertEqual(self.calls,1)

    def test_markdown_change_with_same_timestamp_is_processed(self):
        self.run_formats();stamp=self.md.stat()
        self.md.write_text('# ES_52: Corregido\n\nAutor: Autor de prueba\n',encoding='utf-8')
        os.utime(self.md,ns=(stamp.st_atime_ns,stamp.st_mtime_ns));self.run_formats();self.assertEqual(self.calls,2)

    def test_pdf_modified_after_final_link_processing_is_rebuilt(self):
        self.run_formats();(self.root/'pdfs'/self.md.with_suffix('.pdf').name).write_bytes(b'altered')
        self.run_formats();self.assertEqual(self.calls,2)


if __name__=='__main__':unittest.main()
