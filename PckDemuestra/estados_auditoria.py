"""Estados de presentación; no modifica los criterios booleanos de certificación."""

CIERRE_LEAN = frozenset({
    'lean_aprobado', 'verificacion_lean_completa', 'prueba_validada_completa',
    'objetivo_verificado_por_kernel', 'dependencias_lean_internalizadas',
})


def estados_controles(controles, lean):
    estados = {}
    compilado = lean.get('compiled')
    for nombre, superado in controles.items():
        if superado:
            estados[nombre] = 'PASS'
        elif nombre in CIERRE_LEAN:
            estados[nombre] = 'PENDIENTE'
        elif nombre == 'compilacion_lean_correcta':
            estados[nombre] = 'ERROR_COMPILACION' if compilado is False else 'SIN_EVALUAR'
        else:
            estados[nombre] = 'NO_SUPERADO'
    return estados

# Autor: Víctor Estrada Díaz. https://estradad.es/
# Código: HL3. Condiciones éticas: https://estradad.es/licencia.php
