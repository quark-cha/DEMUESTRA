from .logging import detail_print as print, publication_status
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
import sys


# Contar columnas visibles sin contar escapes de color ni enlaces de la terminal.
import re
import unicodedata
import shutil
_ANSI = re.compile(r'(\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-?]*[ -/]*[@-~])')


def _cell_width(char):
    if unicodedata.category(char) in {'Mn', 'Me', 'Cf', 'Cc'}:
        return 0
    return 2 if unicodedata.east_asian_width(char) in {'W', 'F'} else 1


def _visible_width(text):
    return sum(_cell_width(char) for char in _ANSI.sub('', text))


def _fit_progress_text(text, columns):
    result = []
    used = 0
    stopped = False
    for part in _ANSI.split(text):
        if _ANSI.fullmatch(part):
            result.append(part)
            continue
        for char in part:
            width = _cell_width(char)
            if char in '\r\n\t':
                char, width = ' ', 1
            if stopped or used + width > columns:
                stopped = True
                continue
            result.append(char)
            used += width
    return ''.join(result)


@dataclass
class PublishFailure:
    phase: str
    operation: str
    item: Optional[str] = None
    error: Optional[str] = None
    http_status: Optional[int] = None
    cause: Optional[str] = None


@dataclass
class PublishResult:
    destination: str
    status: str = "PENDING"
    phases: List[Dict[str, Any]] = field(default_factory=list)
    files_equal: List[str] = field(default_factory=list)
    files_pending: List[str] = field(default_factory=list)
    files_uploaded: List[str] = field(default_factory=list)
    files_omitted: List[str] = field(default_factory=list)
    files_deleted: List[str] = field(default_factory=list)
    failures: List[PublishFailure] = field(default_factory=list)
    details: Dict[str, Any] = field(default_factory=dict)

    @property
    def success(self) -> bool:
        return self.status == "OK"

    def as_dict(self) -> Dict[str, Any]:
        return {
            "destination": self.destination,
            "success": self.success,
            "status": self.status,
            "phases": self.phases,
            "files_equal": self.files_equal,
            "files_pending": self.files_pending,
            "files_uploaded": self.files_uploaded,
            "files_omitted": self.files_omitted,
            "files_deleted": self.files_deleted,
            "failures": [f.__dict__ for f in self.failures],
            "details": self.details,
        }


class TreeTrace:
    def __init__(self, destination: str):
        self.destination = destination
        self.indent = 0
        self.current_phase = ""
        self.result = PublishResult(destination=destination)

    def start_destination(self) -> None:
        self.line(f"[DESTINO] {self.destination} START")
        publication_status(self.destination, 'RUNNING', self.result.details.get('url', ''))
        self.indent += 1

    def finish_destination(self, status: str) -> None:
        self.result.status = status
        self.indent = max(0, self.indent - 1)
        self.line(f"[DESTINO] {self.destination} {status}")
        visible_status = self.result.details.get('publication_status', status) if status == 'OK' else status
        detail = (f'{len(self.result.files_uploaded)} subidos, '
                  f'{len(self.result.files_equal)} iguales, {len(self.result.files_deleted)} retirados')
        publication_status(self.destination, visible_status, self.result.details.get('url', ''), detail)

    @contextmanager
    def phase(self, name: str, required: bool = True):
        previous = self.current_phase
        self.current_phase = name
        phase_info = {"name": name, "required": required, "status": "RUNNING"}
        self.result.phases.append(phase_info)
        self.line(f"+-- {name} START")
        self.indent += 1
        try:
            yield
        except Exception as exc:
            phase_info["status"] = "FAILED"
            self.failure(operation=name, error=exc)
            raise
        else:
            phase_info["status"] = "OK"
            self.line(f"`-- {name} OK")
        finally:
            self.indent = max(0, self.indent - 1)
            self.current_phase = previous

    def line(self, message: str) -> None:
        print(f"{'|   ' * self.indent}{message}")

    def kv(self, key: str, value: Any) -> None:
        self.line(f"|-- {key}: {value}")

    def file(self, status: str, name: str, detail: str = "") -> None:
        suffix = f" ({detail})" if detail else ""
        self.line(f"|-- [{status}] {name}{suffix}")

    def failure(
        self,
        operation: str,
        error: Optional[BaseException] = None,
        item: Optional[str] = None,
        http_status: Optional[int] = None,
        cause: Optional[str] = None,
    ) -> None:
        response = getattr(error, "response", None)
        if response is not None and http_status is None:
            http_status = getattr(response, "status_code", None)
        if response is not None and cause is None:
            cause = getattr(response, "text", "")[:1000]

        failure = PublishFailure(
            phase=self.current_phase or "sin fase",
            operation=operation,
            item=item,
            error=str(error) if error is not None else None,
            http_status=http_status,
            cause=cause,
        )
        self.result.failures.append(failure)

        parts = [f"[FALLO] fase={failure.phase}", f"operacion={operation}"]
        if item:
            parts.append(f"archivo={item}")
        if http_status:
            parts.append(f"http={http_status}")
        if failure.error:
            parts.append(f"error={failure.error}")
        if cause:
            parts.append(f"causa={cause}")
        from .logging import get_logger
        get_logger().error(" | ".join(parts))


class ProgressBar:
    active_line = False

    def __init__(self, title: str, total: int, width: int = 32):
        self.title = title
        self.total = max(0, int(total))
        self.width = max(10, int(width))
        self.current = 0
        self._active = False
        self._last_len = 0

    def start(self) -> None:
        if self.total <= 0:
            return
        self._active = True
        self._render("")

    def update(self, current: int, label: str = "") -> None:
        if self.total <= 0:
            return
        self.current = min(max(0, int(current)), self.total)
        self._render(label)

    def advance(self, label: str = "") -> None:
        self.update(self.current + 1, label)

    def finish(self, label: str = "completado") -> None:
        if self.total <= 0:
            return
        if label.casefold() not in {'fallo', 'error', 'failed'}:
            self.current = self.total
        self._render(label)
        self._active = False
        if self.__class__.active_line:
            sys.stdout.write('\n')
            sys.stdout.flush()
        self.__class__.active_line = False

    def track(self, items, label=str):
        self.start()
        for index, item in enumerate(items):
            self.update(index, label(item))
            yield item
            self.update(index + 1, label(item))
        self.finish()

    def message(self, text: str) -> None:
        if self.__class__.active_line:
            sys.stdout.write("\n")
            sys.stdout.flush()
            self.__class__.active_line = False
        print(text)

    @classmethod
    def wait(cls, title: str, seconds: int, step: int = 1) -> None:
        total = max(0, int(seconds))
        if total <= 0:
            return

        progress = cls(title, total)
        progress.start()
        elapsed = 0
        step = max(1, int(step))
        while elapsed < total:
            pause = min(step, total - elapsed)
            import time

            time.sleep(pause)
            elapsed += pause
            remaining = total - elapsed
            progress.update(elapsed, f"faltan {remaining}s")
        progress.finish("reintentando")

    def _render(self, label: str) -> None:
        from .logging import get_logger
        get_logger().info('%s %s/%s %s', self.title, self.current, self.total, label)
        from .logging import _console_line
        import time
        now = time.monotonic()
        percent = int(100 * self.current / self.total) if self.total else 0
        bucket = percent // 10
        if sys.stdout.isatty():
            if self.current not in (0, self.total) and now - getattr(self, '_last_render', 0) < 0.2:
                return
            columns = max(1, shutil.get_terminal_size(fallback=(100, 20)).columns - 1)
            bar_width = min(self.width, max(4, columns // 5))
            filled = int(bar_width * self.current / self.total) if self.total else 0
            bar = '#' * filled + '-' * (bar_width - filled)
            status = f'[{bar}] {percent:3d}% {self.current}/{self.total}'
            title_columns = max(0, columns - _visible_width(status) - 1)
            title = _fit_progress_text(self.title, title_columns)
            message = f'{title} {status}'
            remaining = columns - _visible_width(message)
            if label and remaining > 4:
                message += _fit_progress_text(' · ' + label, remaining)
            message = _fit_progress_text(message, columns)
            # Limpiar y volver al inicio sin alcanzar la última columna (evita autowrap).
            sys.stdout.write('\r\x1b[2K' + message)
            sys.stdout.flush()
            self._last_len = _visible_width(message)
            self.__class__.active_line = True
            self._last_render = now
        elif bucket != getattr(self, '_last_bucket', -1):
            _console_line(f'{self.title}: {percent}% ({self.current}/{self.total}) · {label}')
        self._last_bucket = bucket
