"""Evidencia de la ejecucion actual, sin cargar certificados anteriores.
Obra de Víctor Estrada Díaz. https://estradad.es/licencia.php
"""
import re


def _codigo_lean(text):
    """Omite comentarios anidados y cadenas, conservando separacion y lineas."""
    result = []
    index, depth, string = 0, 0, False
    while index < len(text):
        char = text[index]
        if depth:
            if text.startswith('/-', index):
                depth += 1; result.append('  '); index += 2
            elif text.startswith('-/', index):
                depth -= 1; result.append('  '); index += 2
            else:
                result.append('\n' if char == '\n' else ' '); index += 1
        elif string:
            if char == '\\':
                result.append('  '); index += 2
            else:
                string = char != '"'
                result.append('\n' if char == '\n' else ' '); index += 1
        elif text.startswith('--', index):
            end = text.find('\n', index)
            end = len(text) if end < 0 else end
            result.append(' ' * (end-index)); index = end
        elif text.startswith('/-', index):
            depth = 1; result.append('  '); index += 2
        elif char == '"':
            string = True; result.append(' '); index += 1
        else:
            result.append(char); index += 1
    return ''.join(result)


def evidencia_declaraciones_actuales(text, assertions, compiled, source_before, source_after):
    """Resume teoremas con prueba aceptados al compilar el archivo actual.

    NO ejecuta Lean, no considera compiladas las definiciones Node y no certifica
    la conclusion global. El llamador debe aportar el resultado real del kernel.
    """
    result = {'certificate_type':'LEAN_KERNEL_CURRENT_RUN_CONDITIONAL_DECLARATIONS',
              'status':'NO_EMITIDO', 'certified_nodes':[], 'declarations':[],
              'failed_translation_nodes':[], 'undetermined_nodes':[],
              'historical_certificate_used':False,
              'scope':'DECLARACIONES_CONDICIONALES_CON_SUS_HIPOTESIS_NO_CONCLUSION_GLOBAL'}
    if not compiled or not source_before or source_before != source_after:
        result['diagnosis'] = 'No hay compilacion actual correcta de una fuente que permanezca intacta.'
        return result
    code = _codigo_lean(text)
    if re.search(r'\b(?:sorry|sorryAx|admit|axiom|constant)\b', code):
        result['diagnosis'] = 'La fuente actual requiere auditar huecos o axiomas antes de emitir evidencia automatica.'
        return result
    namespace = re.search(r'^namespace\s+([A-Za-z0-9_.]+)\s*$', code, re.MULTILINE)
    namespace = namespace.group(1) + '.' if namespace else ''
    declarations = {m.group(1):m.group(2) for m in re.finditer(
        r'^theorem\s+(derive_[A-Za-z0-9_]+)\b(.*?)\s*:=', code, re.MULTILINE | re.DOTALL)}
    for assertion in assertions:
        node = assertion.get('id')
        if not node:
            continue
        name = 'derive_' + re.sub(r'[^A-Za-z0-9_]', '_', node)
        if name in declarations:
            result['certified_nodes'].append(node)
            result['declarations'].append({
                'node':node, 'theorem':namespace+name,
                'hypotheses':sorted(set(re.findall(r'\b(h_[A-Za-z0-9_]+)\b', declarations[name]))),
                'status':'CERTIFICADO_POR_KERNEL_CON_HIPOTESIS',
            })
        elif assertion.get('proof_status') == 'NO_DETERMINADO':
            result['undetermined_nodes'].append(node)
    result['certified_nodes'] = sorted(set(result['certified_nodes']))
    result['undetermined_nodes'] = sorted(set(result['undetermined_nodes']))
    if result['certified_nodes']:
        result['status'] = 'CERTIFICADO_PARCIAL'
    result['diagnosis'] = (
        'Declaraciones con prueba aceptadas por el kernel en esta ejecucion. '
        'Se conservan sus hipotesis; no acreditan automaticamente el objetivo global.')
    return result
