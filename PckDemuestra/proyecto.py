from dataclasses import dataclass
from pathlib import Path

from .config import DEFAULT_LEAN_DIR, DEFAULT_LOG_DIR


def archivos_lean_actuales(raiz: Path) -> list[Path]:
    """Evalúa los derivados vigentes, sin incorporar copias históricas."""
    raiz = Path(raiz)
    archivos = {
        'anterior', 'historial', 'respaldos', 'backups', 'bck',
        'archivo_local', 'logs', '.lake', '__pycache__',
    }
    return sorted(
        path.resolve() for path in raiz.rglob('*.lean')
        if not archivos.intersection(part.casefold() for part in path.relative_to(raiz).parts[:-1])
        and not any(part.casefold().startswith('.anterior_')
                    for part in path.relative_to(raiz).parts[:-1])
    )


@dataclass
class Proyecto:
    raiz: Path

    @property
    def nombre(self) -> str:
        return self.raiz.name

    @property
    def lean_dir(self) -> Path:
        return self.raiz / DEFAULT_LEAN_DIR

    @property
    def log_dir(self) -> Path:
        return self.raiz / DEFAULT_LOG_DIR

    def lean_files(self) -> list[Path]:
        return archivos_lean_actuales(self.raiz)

    def asegurar_estructura(self) -> None:
        for nombre in ("docs", "json", "lean", "evaluaciones", "logs"):
            (self.raiz / nombre).mkdir(parents=True, exist_ok=True)

    def escribir_log(self, nombre: str, contenido: str) -> Path:
        self.log_dir.mkdir(parents=True, exist_ok=True)
        destino = self.log_dir / nombre
        destino.write_text(contenido, encoding="utf-8")
        return destino
