import contextlib
import importlib.util
import io
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
STAGED = (HERE / 'engine_logging.py').exists()
SOURCE = HERE if STAGED else HERE.parent / 'PackPublica'
package = types.ModuleType('_progress_visibility')
package.__path__ = [str(SOURCE)]
sys.modules[package.__name__] = package

def load(name, filename):
    spec = importlib.util.spec_from_file_location(package.__name__ + '.' + name, SOURCE / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module

log = load('logging', 'engine_logging.py' if STAGED else 'logging.py')
trace = load('trace', 'trace.py')

class Terminal(io.StringIO):
    def isatty(self):
        return True

class ProgressTests(unittest.TestCase):
    def setUp(self):
        patch.object(log, 'get_logger', return_value=Mock()).start()
        self.addCleanup(patch.stopall)
        trace.ProgressBar.active_line = False

    def test_terminal_bar_shows_work_count_and_current_item(self):
        output = Terminal()
        with contextlib.redirect_stdout(output), patch('time.monotonic', side_effect=range(100)):
            progress = trace.ProgressBar('Artículos ES_TOT_UNIHOLOG.md', 2)
            self.assertEqual(list(progress.track(['ES_1', 'ES_2'])), ['ES_1', 'ES_2'])
        self.assertIn('[', output.getvalue())
        self.assertIn('1/2', output.getvalue())
        self.assertIn('ES_1', output.getvalue())
        self.assertIn('100%', output.getvalue())
        self.assertTrue(output.getvalue().endswith('\n'))
        self.assertFalse(trace.ProgressBar.active_line)

    def test_redirected_output_is_bounded_and_detailed_log_kept(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            progress = trace.ProgressBar('ZENODO hashes locales', 1000)
            self.assertEqual(len(list(progress.track(range(1000)))), 1000)
        self.assertEqual(len(output.getvalue().splitlines()), 11)
        self.assertGreater(log.get_logger().info.call_count, 1000)

    def test_file_log_does_not_break_live_bar(self):
        output = Terminal()
        with contextlib.redirect_stdout(output):
            progress = trace.ProgressBar('WEB subida', 10)
            progress.start()
            before = output.getvalue()
            trace.TreeTrace('WEB').line('detalle por archivo')
            self.assertEqual(output.getvalue(), before)
            self.assertTrue(trace.ProgressBar.active_line)
            log.publication_status('WEB', 'FAILED')
        self.assertIn('\n❌ WEB: falló', output.getvalue())
        self.assertFalse(trace.ProgressBar.active_line)

    def test_failed_iteration_never_reports_completion(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            with self.assertRaises(RuntimeError):
                for item in trace.ProgressBar('Libro', 3).track(range(3)):
                    raise RuntimeError('converter failed')
        self.assertNotIn('100%', output.getvalue())

    def test_long_arabic_heading_does_not_wrap_or_advance_line(self):
        for columns in (40, 80, 120):
            with self.subTest(columns=columns):
                output = Terminal()
                with contextlib.redirect_stdout(output), patch.object(trace.shutil, 'get_terminal_size', return_value=types.SimpleNamespace(columns=columns)), patch('time.monotonic', side_effect=range(100)):
                    progress = trace.ProgressBar('📚 AR_TOT_UNIHOLOG.md · secciones', 92)
                    progress.start()
                    for number in range(5):
                        progress.update(number, '# AR_0: ' + 'عنوان عربي طويل ' * 30)
                self.assertNotIn('\n', output.getvalue())
                frames = output.getvalue().split('\r')[1:]
                self.assertTrue(frames)
                for frame in frames:
                    self.assertTrue(frame.startswith('\x1b[2K'))
                    self.assertLessEqual(trace._visible_width(frame), columns - 1)
                    self.assertIn('/92', frame)

    def test_width_preserves_terminal_link_and_counts_wide_characters(self):
        text = '\x1b]8;;file:///C:/libro.md\x1b\\📚 中文.md\x1b]8;;\x1b\\'
        fitted = trace._fit_progress_text(text, 7)
        self.assertLessEqual(trace._visible_width(fitted), 7)
        self.assertIn('file:///C:/libro.md', fitted)
        self.assertTrue(fitted.endswith('\x1b]8;;\x1b\\'))

if __name__ == '__main__':
    unittest.main()
