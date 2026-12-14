"""Víctor Estrada Díaz — https://estradad.es/licencia.php"""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]


class ScopePanelTests(unittest.TestCase):
    def test_independent_goals_and_error_diagnostics_are_preserved(self):
        template=str(ROOT/'web-base/index.php').replace('\\','/')
        code='''<?php
ob_start(); require TEMPLATE; ob_end_clean();
$project=['lean_compiled'=>true,'lean_goal'=>'LEAN_TARGET','prolog_goal'=>'GRAPH_TARGET','prolog_direct_goal'=>'MD_TARGET'];
$cases=[
 ['evaluator'=>'Lean','state'=>'CERTIFICACION_GLOBAL_PENDIENTE','category'=>'inconclusive','detail'=>'old'],
 ['evaluator'=>'Prolog desde el JSON inicial','state'=>'ALCANZABLE_EN_GRAFO_DECLARADO','category'=>'passed','detail'=>'old'],
 ['evaluator'=>'Prolog directo del MD','state'=>'DERIVADO','category'=>'passed','detail'=>'old'],
 ['evaluator'=>'Prolog directo del MD','state'=>'ERROR','category'=>'tool_error','detail'=>'Diagnóstico real conservado'],
 ['evaluator'=>'Otro evaluador','state'=>'DESCONOCIDO','category'=>'inconclusive','detail'=>'Alcance original']
];
echo json_encode(array_map(fn($c)=>classification_detail($c,$project),$cases));
'''.replace('TEMPLATE',json.dumps(template))
        with tempfile.TemporaryDirectory() as folder:
            script=Path(folder)/'test.php'
            script.write_text(code,encoding='utf-8')
            result=subprocess.run([r'C:\xampp\php\php.exe',str(script)],capture_output=True,text=True,encoding='utf-8',timeout=15)
        self.assertEqual(result.returncode,0,result.stderr)
        data=json.loads(result.stdout)
        self.assertEqual(data[0],'Objetivo: LEAN_TARGET.')
        self.assertIn('GRAPH_TARGET',data[1])
        self.assertNotIn('LEAN_TARGET',data[1])
        self.assertIn('MD_TARGET',data[2])
        self.assertIn('premisas y reglas declaradas',data[2])
        self.assertEqual(data[3],'Diagnóstico real conservado')
        self.assertEqual(data[4],'Alcance original')


if __name__=='__main__':
    unittest.main()
