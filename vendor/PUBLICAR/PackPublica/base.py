from pathlib import Path
from .logging import get_logger, note_work
from .incremental import BuildState, digest

_get_logger = get_logger


class Publicacion:
    carpeta_salida = None
    extension = None

    def __init__(self, documento=None):
        self.documento = documento
        self.origen = None
        self.contenido = ''
        self.logger = get_logger()
        self.reutilizado = False
        self._build_state = None
        md_source = getattr(documento, 'md', None)
        self._source_sha256 = digest(Path(md_source).read_bytes()) if md_source and Path(md_source).is_file() else None

    def _destination(self, fichero=None):
        if fichero is not None:
            return Path(fichero)
        if getattr(self, '_default_destination', None) is not None:
            return Path(self._default_destination)
        if self.carpeta_salida is None or self.extension is None:
            raise NotImplementedError(f'{type(self).__name__} debe definir carpeta_salida y extension')
        source = getattr(self.documento, 'md', None) or getattr(self.origen, 'fichero', None)
        return Path(self.carpeta_salida) / ((Path(source).stem if source else 'documento') + self.extension)

    def _cache(self):
        source = getattr(self.documento, 'md', None) or getattr(self.origen, 'fichero', None)
        if source is None or not Path(source).is_file():
            return None, None
        if self._build_state is None:
            self._build_state = BuildState(source, primary_only=getattr(self.documento, 'primary_md_only', False))
        options = dict(getattr(self, '_cache_options', {}))
        if getattr(self.origen, '_texto_override', False):
            options['override'] = digest(self.origen.texto.encode('utf-8'))
        if hasattr(self, 'page_size'):
            options['page_size'] = self.page_size
        if type(self).__name__ in ('Pdf', 'Docx'):
            value = self.contenido or ''
            options['html'] = digest(value.encode('utf-8') if isinstance(value, str) else value)
        if getattr(self, 'docx_path', None) is not None:
            options['docx'] = digest(Path(self.docx_path).read_bytes())
        return self._build_state, self._build_state.signature(type(self).__name__, options)

    def _forced(self):
        # Los derivados formales se reconstruyen siempre desde el MD por PUBLICAR.
        return self.extension in {'.json', '.lean', '.pl', '.prolog'} or bool(
            getattr(self, 'forzado', False) or getattr(self.origen, 'forzado', False))

    def _cached_content(self):
        state, signature = self._cache()
        target = self._destination()
        if state is not None and state.current(target, signature, self._forced()):
            self.reutilizado = True
            self.logger.info('Sin cambios, se reutiliza %s', target.resolve())
            return target.read_text(encoding='utf-8')
        return None

    def save(self, fichero=None):
        if self.extension in {'.json', '.lean', '.pl', '.prolog'}:
            from .seleccion_md import exigir_fuente_demostracion
            source = getattr(self.documento, 'md', None) or getattr(self.origen, 'fichero', None)
            if source is None:
                raise ValueError('La generación formal requiere una fuente Markdown con cabecera válida.')
            exigir_fuente_demostracion(source)
            if self._source_sha256 is not None and digest(Path(source).read_bytes()) != self._source_sha256:
                raise RuntimeError('El MD cambio durante la traduccion; regenerar mediante PUBLICAR.')
        target = self._destination(fichero)
        state, signature = self._cache()
        same_content = True
        if not self._forced() and not callable(getattr(self, '_escribir', None)) and target.is_file():
            content = self.contenido or getattr(self, 'cuerpo', '')
            if isinstance(content, str):
                same_content = content == target.read_text(encoding='utf-8')
            else:
                same_content = isinstance(content, bytes) and content == target.read_bytes()
        if same_content and state is not None and state.current(target, signature, self._forced()):
            self.reutilizado = True
            self.logger.info('Trabajo ya hecho, se omite %s', target.resolve())
            return target
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            if callable(getattr(self, '_escribir', None)):
                self._escribir(target)
            else:
                content = self.contenido
                if not content and getattr(self, 'cuerpo', None):
                    content = self.cuerpo
                if isinstance(content, str):
                    target.write_text(content, encoding='utf-8')
                elif isinstance(content, bytes):
                    target.write_bytes(content)
                else:
                    raise TypeError(f'Tipo de contenido no soportado: {type(content).__name__}')
            if state is not None:
                state.remember(target, signature)
            if self.extension in {'.json', '.lean', '.pl', '.prolog'}:
                from .procedencia_formal import registrar_derivado
                registrar_derivado(source, target, expected_source_sha256=self._source_sha256)
        except Exception:
            self.logger.exception('Error generando %s', target.resolve())
            raise
        self.reutilizado = False
        note_work()
        self.logger.info('Generado %s', target.resolve())
        return target

    def __str__(self):
        return str(self.contenido) if self.contenido else ''
