"""Panel web. Víctor Estrada Díaz — https://estradad.es/licencia.php"""
from pathlib import Path
import socket
import json
import subprocess
import time
import unittest
import requests
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT/'web-base/index.php').exists():
    ROOT = Path(r'C:\Users\vedq\Desktop\desarrollo\SRC-VED\DEMUESTRA')


class PanelWebTests(unittest.TestCase):
    def test_status_labels_and_responsive_layout(self):
        subprocess.run([r'C:\xampp\php\php.exe', '-l', str(ROOT/'web-base/index.php')], check=True, capture_output=True)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        process = subprocess.Popen([r'C:\xampp\php\php.exe', '-S', f'127.0.0.1:{port}', '-t', str(ROOT/'Proyectos')], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            url = f'http://127.0.0.1:{port}/ES_46_RV6/'
            for _ in range(50):
                try:
                    requests.get(url, timeout=1).raise_for_status()
                    break
                except requests.ConnectionError:
                    time.sleep(.1)
            else:
                self.fail('No arranca el servidor PHP')
            with sync_playwright() as p:
                browser = p.chromium.launch()
                page = browser.new_page()
                for width in (360, 768, 1280):
                    page.set_viewport_size({'width': width, 'height': 1000})
                    page.goto(url)
                    self.assertTrue(page.locator('.body').first.inner_text().startswith('Lean: COMPILA CORRECTAMENTE'))
                    report = (ROOT/'Proyectos/ES_46_RV6/LEAN_ES_46_RV6.md').read_text(encoding='utf-8')
                    self.assertEqual(report.splitlines()[2], '**Lean: COMPILA CORRECTAMENTE**')
                    labels = page.locator('.status-label').all_text_contents()
                    evaluation = json.loads((ROOT/'Proyectos/ES_46_RV6/LEAN_ES_46_RV6.json').read_text(encoding='utf-8'))
                    pending = {item['node'] for item in evaluation['pending_proof_details']}
                    for expected in (f'{len(pending)} nodos pendientes', 'Alcanzable', 'Desde premisas (7/7)'):
                        self.assertIn(expected, labels)
                    headings = page.locator('.status-heading').all_text_contents()
                    self.assertIn('Lean parcial', headings)
                    self.assertIn('Prolog estructural', headings)
                    self.assertTrue(all('CERTIFICADO_' not in label and 'CERTIFICACION_' not in label for label in labels))
                    checks = page.locator('.status-row').evaluate_all('''rows => rows.map(row => {
                        const box = row.getBoundingClientRect();
                        const head = row.querySelector('.status-heading').getBoundingClientRect();
                        const detail = row.querySelector('.status-detail').getBoundingClientRect();
                        return head.bottom <= detail.top && head.right <= box.right + 1 && detail.right <= box.right + 1 && row.scrollWidth <= row.clientWidth;
                    })''')
                    self.assertTrue(checks and all(checks), f'Solapamiento a {width}px')
                    output = ROOT/'documentacion/ES_46_RV6/panel_web_20261126'
                    output.mkdir(parents=True, exist_ok=True)
                    page.locator('.assessment').screenshot(path=str(output/f'panel_{width}.png'))
                    page.locator('.body').first.screenshot(path=str(output/f'compilacion_{width}.png'))
                browser.close()
        finally:
            process.terminate()
            process.wait(timeout=10)


if __name__ == '__main__':
    unittest.main()
