"""Traza de PUBLICAR: un estado por Markdown; detalle en logs/publicacion.log."""
import builtins
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
import logging
from pathlib import Path
import sys

_task = ContextVar('publicar_document_task', default=None)


def _console_line(message, stream=None):
    stream = stream or sys.stdout
    if hasattr(stream, 'reconfigure') and getattr(stream, 'encoding', '').lower().replace('-', '') != 'utf8':
        stream.reconfigure(encoding='utf-8', errors='replace')
    trace_module = sys.modules.get(__package__ + '.trace')
    progress = getattr(trace_module, 'ProgressBar', None)
    if progress is not None and progress.active_line:
        builtins.print(file=sys.stdout, flush=True)
        progress.active_line = False
    builtins.print(message, file=stream, flush=True)


class _ErrorConsole(logging.Handler):
    def emit(self, record):
        _console_line(self.format(record), sys.stderr)


def get_logger():
    logger = logging.getLogger('Publicacion')
    logger.setLevel(logging.INFO)
    logger.propagate = False
    path = (Path.cwd() / 'logs' / 'publicacion.log').resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    for handler in list(logger.handlers):
        if getattr(handler, '_publicar_file', False) and Path(handler.baseFilename) != path:
            logger.removeHandler(handler)
            handler.close()
    if not any(getattr(h, '_publicar_file', False) for h in logger.handlers):
        handler = logging.FileHandler(path, encoding='utf-8')
        handler._publicar_file = True
        handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
        logger.addHandler(handler)
    # El mismo logger puede ser compartido por importaciones con alias.
    # La identidad de clase cambia entre alias; conservar una sola consola.
    consoles = [h for h in logger.handlers if getattr(h, '_publicar_console', False)
                or (type(h).__name__ == '_ErrorConsole'
                    and type(h).__module__.endswith('.logging'))]
    for duplicate in consoles[1:]:
        logger.removeHandler(duplicate)
        duplicate.close()
    if consoles:
        consoles[0]._publicar_console = True
    if not consoles:
        handler = _ErrorConsole()
        handler._publicar_console = True
        handler.setLevel(logging.ERROR)
        handler.setFormatter(logging.Formatter('%(levelname)s: %(message)s'))
        logger.addHandler(handler)
    return logger


def detail_print(*values, sep=' ', end='\n', file=None, flush=False):
    """Compatibilidad con trazas antiguas, sin inundar stdout."""
    if file is not None and file not in (sys.stdout, sys.stderr):
        return builtins.print(*values, sep=sep, end=end, file=file, flush=flush)
    message = sep.join(str(v) for v in values).rstrip('\r\n')
    if not message:
        return
    error = file is sys.stderr or any(marker in message for marker in ('❌', '[ERROR', '[FALLO', 'ERROR:'))
    logger = get_logger()
    (logger.error if error else logger.info)(message)


def file_link(source):
    path = Path(source).resolve()
    if sys.stdout.isatty():
        return f'\x1b]8;;{path.as_uri()}\x1b\\{path.name}\x1b]8;;\x1b\\'
    name = path.name.replace('[', '\\[').replace(']', '\\]')
    target = path.as_posix().replace('<', '%3C').replace('>', '%3E')
    return f'[{name}](<{target}>)'


def note_work():
    task = _task.get()
    if task is not None:
        task['changed'] = True


def note_pending(reason):
    task = _task.get()
    if task is not None:
        task['pending'] = reason


def document_status(icon, source, detail=''):
    suffix = ' · ' + detail if detail else ''
    _console_line(f'{icon} {file_link(source)}{suffix}')


@contextmanager
def document_work(source):
    source = Path(source).resolve()
    if _task.get() is not None:
        yield
        return
    task = {'source': source, 'changed': False}
    token = _task.set(task)
    try:
        yield
    except Exception:
        get_logger().exception('Fallo procesando %s', source)
        document_status('❌', source)
        raise
    else:
        if task.get('pending'):
            document_status('⚠️', source, task['pending'])
        else:
            document_status('✅' if task['changed'] else '⏭️', source)
    finally:
        _task.reset(token)


def document_operation(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with document_work(getattr(self, 'fichero', None) or self.md):
            return method(self, *args, **kwargs)
    return wrapped


def publication_status(destination, status, url='', detail=''):
    """Resumen visible del destino; los archivos individuales quedan en el log."""
    labels = {
        'RUNNING': ('🌐', 'en curso'), 'OK': ('✅', 'completado y verificado'),
        'PUBLISHED': ('✅', 'publicado y verificado'),
        'UNCHANGED': ('⏭️', 'sin cambios; publicación verificada'),
        'DRAFT': ('📝', 'borrador; pendiente de publicar'),
        'FAILED': ('❌', 'falló'), 'PARTIAL': ('⚠️', 'incompleto'),
        'DISABLED': ('⏭️', 'desactivado en la configuración'),
        'ENABLED': ('📋', 'previsto tras generar los documentos'),
    }
    icon, label = labels.get(status, ('ℹ️', str(status)))
    parts = [f'{icon} {destination}: {label}']
    if detail:
        parts.append(str(detail))
    if url and str(url).startswith(('https://', 'http://')):
        parts.append(str(url))
    message = ' · '.join(parts)
    get_logger().info(message)
    _console_line(message)


def publication_plan(project, *, web, zenodo):
    for destination, enabled in (('WEB', web), ('ZENODO', zenodo)):
        publication_status(f'{project} · {destination}', 'ENABLED' if enabled else 'DISABLED')


def web_public_url(remote_dir):
    prefix = '/estradad.es/'
    if str(remote_dir).startswith(prefix):
        from urllib.parse import quote
        return 'https://estradad.es/' + quote(str(remote_dir)[len(prefix):].rstrip('/'), safe='/') + '/'
    return ''
