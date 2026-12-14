"""Portada unica de DEMUESTRA. Víctor Estrada Díaz, https://estradad.es/licencia.php"""
from pathlib import Path
import tempfile
import socket
import subprocess
import time
import unittest
import requests

SOURCE = Path(__file__).resolve().parents[1] / 'web-base/index.php'


class PortadaTests(unittest.TestCase):
    def test_root_redirects_to_catalog_preserving_language(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/'index.php').write_bytes(SOURCE.read_bytes())
            (root/'proyectos').mkdir()
            (root/'proyectos/index.php').write_text('<?php echo "CATALOGO_ACTUAL";', encoding='utf-8')
            with socket.socket() as listener:
                listener.bind(('127.0.0.1', 0))
                port = listener.getsockname()[1]
            process = subprocess.Popen([r'C:\xampp\php\php.exe', '-S', f'127.0.0.1:{port}', '-t', str(root)],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                url = f'http://127.0.0.1:{port}/?idioma=en'
                for _ in range(30):
                    try:
                        response = requests.get(url, allow_redirects=False, timeout=1)
                        break
                    except requests.ConnectionError:
                        time.sleep(0.1)
                else:
                    self.fail('El servidor PHP local no arranco.')
                self.assertEqual(response.status_code, 302)
                self.assertEqual(response.headers['Location'], 'proyectos/?idioma=en')
                final = requests.get(url, timeout=3)
                self.assertEqual(final.status_code, 200)
                self.assertEqual(final.text, 'CATALOGO_ACTUAL')
            finally:
                process.terminate()
                process.wait(timeout=10)


if __name__ == '__main__':
    unittest.main()
