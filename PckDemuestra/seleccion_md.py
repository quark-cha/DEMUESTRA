"""Seleccion de fuentes evaluables sin modificar los documentos."""

from pathlib import Path
from .salida_archivos import enlace_archivo


# Regla única de PUBLICAR, compartida con su copia incluida en DEMUESTRA.
try:
    from PackPublica.seleccion_md import PATRON_CABECERA, es_markdown_demostracion
except ModuleNotFoundError as error:
    if error.name != 'PackPublica':
        raise
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'vendor' / 'PUBLICAR'))
    from PackPublica.seleccion_md import PATRON_CABECERA, es_markdown_demostracion


def aviso_no_demostracion(ruta):
    return f"ℹ {enlace_archivo(ruta)} — No es un archivo para demostración"


def fuente_principal(proyecto):
    proyecto = Path(proyecto)
    if (proyecto / "documentos_proyecto.json").is_file():
        from .documentos_proyecto import leer_catalogo, ruta_local
        catalogo = leer_catalogo(proyecto)
        return ruta_local(proyecto, catalogo["principal"])
    esperado = proyecto / f"{proyecto.name}.md"
    if esperado.is_file():
        return esperado
    fuentes = sorted(p for p in proyecto.glob("*.md")
                     if es_markdown_demostracion(p))
    if len(fuentes) > 1:
        raise ValueError(f"Varias fuentes evaluables en {proyecto}: {fuentes}")
    return fuentes[0] if fuentes else None


def proyecto_evaluable(proyecto):
    fuente = fuente_principal(proyecto)
    return fuente is not None and es_markdown_demostracion(fuente)


def fuente_derivado(proyecto, artefacto):
    """Localiza la fuente actual por huella, tambien en proyectos con varios MD."""
    import hashlib
    import json
    from PackPublica.procedencia_formal import recibo_derivado
    try:
        registro = json.loads(recibo_derivado(artefacto).read_text(encoding="utf-8"))
        esperado = registro.get("source_sha256")
    except (OSError, ValueError, AttributeError):
        esperado = None
    excluidos = {"anterior", "historial", "respaldos", "backups", "bck",
                 "archivo_local", "logs", ".lake", "__pycache__"}
    proyecto = Path(proyecto)
    for fuente in sorted(proyecto.rglob("*.md")):
        partes = fuente.relative_to(proyecto).parts[:-1]
        if (excluidos.intersection(p.casefold() for p in partes)
                or any(p.casefold().startswith('.anterior_') for p in partes)):
            continue
        if (esperado and es_markdown_demostracion(fuente)
                and hashlib.sha256(fuente.read_bytes()).hexdigest() == esperado):
            return fuente
    raise ValueError(
        f"No se encuentra la fuente MD actual del derivado {Path(artefacto).name}. "
        "Regenerar mediante PUBLICAR. Este fallo del proceso no refuta el documento.")
