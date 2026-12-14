"""Resolve language variants only in the image's declared local directory."""

from pathlib import Path
import re
from urllib.parse import unquote, urlsplit


def resolver_imagen_local(source, directory, language='es'):
    url = urlsplit(source)
    if not source or url.scheme or url.netloc or not url.path:
        return None
    relative = Path(unquote(url.path).replace('\\', '/'))
    if relative.is_absolute():
        return None
    original = (Path(directory)/relative).resolve()
    name = re.sub(r'^(?:ES|EN|FR|IT|PT|DE|RU|AR|CH|JP|ZH|JA|AST|EL|SK|CZ)_', '', original.name, flags=re.I)
    lang = (language or 'es').replace('_', '-').split('-', 1)[0].upper()
    candidates = [original.with_name(code+'_'+name) for code in (lang, 'EN', 'ES')]
    # Keep legacy unprefixed references after the author's language fallbacks.
    candidates.extend((original.with_name(name), original))
    for path in dict.fromkeys(candidates):
        if path.is_file():
            return path
    tried = ', '.join(path.name for path in dict.fromkeys(candidates))
    raise FileNotFoundError(f'Imagen del Markdown no encontrada: {original}. Variantes comprobadas: {tried}')
