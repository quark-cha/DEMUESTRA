"""Estado por fuente y salida: una fecha no demuestra que el trabajo esté hecho.

Autor de PUBLICAR: Víctor Estrada Díaz. https://estradad.es/licencia.php
"""
import hashlib
import json
import os
from pathlib import Path
import tempfile
from markdown_it import MarkdownIt
from .imagenes import resolver_imagen_local


def digest(data):
    return hashlib.sha256(data).hexdigest()


def generator_signature():
    """La salida depende del MD y también del código que lo transforma."""
    package = Path(__file__).resolve().parent
    return digest(json.dumps([
        (path.relative_to(package).as_posix(), digest(path.read_bytes()))
        for path in sorted(package.rglob('*.py'))
        if '__pycache__' not in path.parts
    ], ensure_ascii=False).encode('utf-8'))


def source_signature(source, primary_only=False):
    source = Path(source).resolve()
    if primary_only:
        return digest(source.read_bytes())
    paths = [source] + [source.with_suffix(ext) for ext in ('.config', '.ini', '.glo', '.bib', '.sdi')]
    inputs = []
    language = source.name[:2].lower()
    parser = MarkdownIt('commonmark', {'html': True})
    for path in paths:
        data = path.read_bytes() if path.is_file() else None
        inputs.append((str(path), digest(data) if data is not None else None))
        if data is None:
            continue
        for token in parser.parse(data.decode('utf-8', errors='replace')):
            for child in token.children or []:
                if child.type != 'image':
                    continue
                image = resolver_imagen_local(child.attrGet('src') or '', path.parent, language)
                if image is not None:
                    inputs.append((str(image), digest(image.read_bytes())))
    return digest(json.dumps(inputs, ensure_ascii=False).encode('utf-8'))


class BuildState:
    def __init__(self, source, primary_only=False):
        self.source = Path(source).resolve()
        self.primary_only = primary_only
        self.source_hash = source_signature(self.source, primary_only)
        self.generator_hash = generator_signature()
        identity = digest((str(self.source) + '\n' + str(Path.cwd().resolve())).encode('utf-8'))
        self.path = Path('logs') / 'publicar_estado' / (identity + '.json')

    def signature(self, kind, options=None):
        return digest(json.dumps({'version': 2, 'source': self.source_hash,
                                  'generator': self.generator_hash, 'kind': kind,
                                  'options': options or {}}, sort_keys=True, ensure_ascii=False).encode('utf-8'))

    def _read(self):
        try:
            data = json.loads(self.path.read_text(encoding='utf-8'))
            return data if isinstance(data, dict) and isinstance(data.get('outputs'), dict) else {'outputs': {}}
        except (FileNotFoundError, ValueError, UnicodeError):
            return {'outputs': {}}

    def current(self, target, signature, force=False):
        target = Path(target).resolve()
        if force or source_signature(self.source, self.primary_only) != self.source_hash or not target.is_file() or target.stat().st_size == 0:
            return False
        record = self._read()['outputs'].get(str(target), {})
        return record.get('signature') == signature and record.get('sha256') == digest(target.read_bytes())

    def remember(self, target, signature):
        target = Path(target).resolve()
        if source_signature(self.source, self.primary_only) != self.source_hash:
            raise RuntimeError(f'La fuente cambió durante la generación: {self.source.name}; no se marca como hecho.')
        if not target.is_file() or target.stat().st_size == 0:
            raise RuntimeError(f'No se ha generado una salida válida: {target}')
        data = self._read()
        data.update(source=str(self.source), source_signature=self.source_hash)
        data['outputs'][str(target)] = {'signature': signature, 'sha256': digest(target.read_bytes())}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', dir=self.path.parent, prefix=self.path.name+'.', suffix='.tmp',
                                             delete=False, encoding='utf-8') as stream:
                temporary = Path(stream.name)
                json.dump(data, stream, ensure_ascii=False, indent=2)
                stream.write('\n')
            os.replace(temporary, self.path)
        finally:
            if temporary is not None and temporary.exists():
                temporary.unlink()

    def group_current(self, receipt, signature, force=False):
        if not self.current(receipt, signature, force):
            return None
        try:
            outputs = json.loads(Path(receipt).read_text(encoding='utf-8'))['outputs']
            if not isinstance(outputs, list) or not outputs:
                return None
            for item in outputs:
                target = Path(item['path'])
                if not target.is_file() or digest(target.read_bytes()) != item['sha256']:
                    return None
            return [Path(item['path']) for item in outputs]
        except (ValueError, KeyError, TypeError):
            return None

    def remember_group(self, receipt, signature, targets):
        outputs=[]
        for target in targets:
            target=Path(target).resolve()
            if not target.is_file() or target.stat().st_size == 0:
                raise RuntimeError(f'Falta una salida del libro: {target}')
            outputs.append({'path': str(target), 'sha256': digest(target.read_bytes())})
        receipt=Path(receipt)
        receipt.parent.mkdir(parents=True, exist_ok=True)
        receipt.write_text(json.dumps({'outputs': outputs}, ensure_ascii=False, indent=2), encoding='utf-8')
        self.remember(receipt, signature)
