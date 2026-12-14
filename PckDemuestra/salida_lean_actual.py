"""Procedencia de la salida de Lean de PUBLICAR.
Autor: Víctor Estrada Díaz — https://estradad.es/licencia.php
"""
from pathlib import Path
import hashlib
import re


def revisar_salida_actual(report, source, log, run_id=None):
    """Do not infer proof hypotheses from historical logs or warning text."""
    result={'current_output':False, 'result_available':False, 'hypotheses':[],
            'axioms':[], 'internalized':False, 'status':'SALIDA_NO_VIGENTE'}
    expected_source=report.get('compiled_source_sha256')
    expected_log=report.get('compiler_log_sha256')
    if not expected_source or not expected_log:
        return result
    if run_id and report.get('evaluation_run_id') != run_id:
        return result
    source,log=Path(source),Path(log)
    if not source.is_file() or not log.is_file():
        return result
    if hashlib.sha256(source.read_bytes()).hexdigest()!=expected_source:
        return result
    if hashlib.sha256(log.read_bytes()).hexdigest()!=expected_log:
        return result
    result['current_output']=True
    theorem=report.get('result_theorem')
    if not report.get('compiled') or not theorem:
        result['status']='PENDIENTE_SIN_TEOREMA_RESULTADO'
        return result
    name=str(theorem).rsplit('.',1)[-1]
    text=source.read_text(encoding='utf-8')
    declaration=re.search(r'(?m)^\s*(?:theorem|lemma)\s+'+re.escape(name)+r'(?=\s|\()',text)
    if declaration is None:
        result['status']='TEOREMA_RESULTADO_NO_LOCALIZADO'
        return result
    signature=text[declaration.end():].split(':=',1)[0]
    # PUBLICAR names the explicit proof arguments h_*. Extract the complete
    # balanced binder, rather than treating compiler warnings as assumptions.
    for match in re.finditer(r'\((h[A-Za-z0-9_\']*)\s*:',signature):
        depth=1
        end=match.end()
        for index in range(match.end(),len(signature)):
            char=signature[index]
            if char=='(':
                depth+=1
            elif char==')':
                depth-=1
                if depth==0:
                    end=index
                    break
        if depth!=0:
            result['status']='FIRMA_RESULTADO_NO_COMPLETA'
            return result
        result['hypotheses'].append((match.group(1),signature[match.end():end].strip()))
    output=log.read_text(encoding='utf-8',errors='replace')
    axioms=re.search(re.escape(str(theorem))+r"[^\n]*depends on axioms:\s*\[([^\]]*)\]",output)
    if axioms:
        result['axioms']=[part.strip() for part in axioms.group(1).split(',') if part.strip()]
    result['result_available']=True
    result['internalized']=not result['hypotheses']
    result['status']='INTERNALIZADAS' if result['internalized'] else 'PENDIENTE_HIPOTESIS_EXPLICITAS'
    return result


# Autor: Víctor Estrada Díaz. Textos CC BY-NC-SA 4.0; código HL3 conforme a
# https://estradad.es/licencia.php. Conservar atribución y condiciones éticas.
# Prohibido destinar el material a guerra, dominación, explotación, vigilancia
# masiva, discriminación o usos contrarios a los derechos y la dignidad humana.
