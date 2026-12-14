"""Filas de ecuaciones alineadas legibles sin modificar el Markdown del autor."""
from pathlib import Path
import sys,unittest,xml.etree.ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PackPublica.md import Md
NS={'m':'http://www.w3.org/1998/Math/MathML'}

class AlignedMathML(unittest.TestCase):
    def setUp(self):self.renderer=object.__new__(Md)

    def test_cuatro_ecuaciones_conservan_filas_y_columnas(self):
        source=r'$$\begin{aligned}x&=a_1+b_1i\\y&=a_2+b_2j\\z&=a_3+b_3k\\t&=a_4+b_4l\end{aligned}$$'
        tree=ET.fromstring(self.renderer.convertir_mathml(source))
        rows=tree.findall('.//m:mtr',NS)
        self.assertEqual(len(rows),4)
        self.assertEqual([len(row.findall('m:mtd',NS)) for row in rows],[2,2,2,2])
        self.assertEqual([''.join(row.find('m:mtd',NS).itertext()) for row in rows],['x','y','z','t'])

    def test_formula_individual_sigue_siendo_mathml_valido(self):
        tree=ET.fromstring(self.renderer.convertir_mathml(r'$G(n)=\frac{ñc^3}{2nh}$'))
        self.assertEqual(tree.attrib['display'],'inline')
        self.assertIsNotNone(tree.find('.//m:mfrac',NS))

    def test_texto_con_variable_no_se_convierte_dos_veces(self):
        source=r'$$z=\frac vc\quad\text{(para $z$ pequeño)}$$'
        tree=ET.fromstring(self.renderer.convertir_mathml(source))
        self.assertEqual(tree.attrib['display'],'block')
        self.assertFalse(tree.findall('.//m:math',NS))
        self.assertNotIn('$',''.join(tree.itertext()))
        self.assertEqual(len([e for e in tree.findall('.//m:mi',NS) if e.text=='z']),2)

if __name__=='__main__':unittest.main()
