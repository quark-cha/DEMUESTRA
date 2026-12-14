"""El filtro de DEMUESTRA no puede ocultar formatos pendientes al motor."""
import ast
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest


class DemoGateTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1])
        self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.source=self.root/'ES_instrucciones.md';self.source.write_text('# Ejemplo',encoding='utf-8')
        script=Path(__file__).resolve().parents[2]/'demuestra_publica.py'
        # Al instalar la prueba en PUBLICAR, el script real de DEMUESTRA es vecino.
        if not script.is_file():
            script=Path(__file__).resolve().parents[2]/'DEMUESTRA/publica.py'
        if not script.is_file():
            script=Path(__file__).resolve().parents[3]/'publica.py'
        tree=ast.parse(script.read_text(encoding='utf-8-sig'))
        selected=[node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name in
                  {'_salidas_documento_raiz','_documento_raiz_vigente','_marcar_documento_raiz'}]
        self.assertEqual(len(selected),3)
        self.ns={'Path':Path,'PROJECT_ROOT':self.root,'json':json,'os':os,
                 '_sha256_archivo':lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest(),
                 '_leer_json_opcional':lambda p:json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}}
        exec(compile(ast.Module(body=selected,type_ignores=[]),str(script),'exec'),self.ns)
        self.hash=self.ns['_sha256_archivo'](self.source)

    def create_outputs(self):
        for path in self.ns['_salidas_documento_raiz'](self.source.name):
            path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'completed')

    def test_pdf_alone_never_means_the_markdown_is_complete(self):
        path=self.root/'pdfs/ES_instrucciones.pdf';path.parent.mkdir();path.write_bytes(b'PDF')
        (self.root/'hashes_documentos_raiz.json').write_text(json.dumps({self.source.name:{'completed':True,'source_sha256':self.hash}}))
        self.assertFalse(self.ns['_documento_raiz_vigente'](self.source.name,self.hash))
        with self.assertRaisesRegex(RuntimeError,'Faltan formatos'):
            self.ns['_marcar_documento_raiz'](self.source.name,self.hash)

    def test_all_outputs_recorded_then_missing_or_tampered_output_is_pending(self):
        self.create_outputs();self.ns['_marcar_documento_raiz'](self.source.name,self.hash)
        self.assertTrue(self.ns['_documento_raiz_vigente'](self.source.name,self.hash))
        path=self.root/'docxs/ES_instrucciones.docx';path.write_bytes(b'changed')
        self.assertFalse(self.ns['_documento_raiz_vigente'](self.source.name,self.hash))
        path.unlink();self.assertFalse(self.ns['_documento_raiz_vigente'](self.source.name,self.hash))

    def test_new_source_is_never_marked_using_previous_hash(self):
        self.create_outputs();self.source.write_text('# Última corrección',encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError,'fuente cambió'):
            self.ns['_marcar_documento_raiz'](self.source.name,self.hash)


if __name__=='__main__':unittest.main()
