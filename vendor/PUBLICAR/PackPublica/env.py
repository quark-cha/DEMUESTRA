"""Configuración exclusivamente mediante variables del sistema/proceso.
Autor: Víctor Estrada Díaz. VED-HL3-NC 1.0.
https://estradad.es/licencia.php
No lee ni escribe .env/.conf, no solicita secretos ni realiza conexiones.
"""
import os
from pathlib import Path

class ENV:
    def __init__(self,env_filename=None):
        # Se conserva el argumento histórico para compatibilidad; no se abre.
        self._base_dir=Path(os.environ.get('PUBLICAR_CONFIG_ROOT') or Path(__file__).resolve().parent.parent.parent)
        self._env_path=None
        self._vars={}
        self._loaded=True
        self._idioma=os.environ.get('PUBLICAR_LANGUAGE','es')
        self.licencia=None

    def require(self,*keys):
        missing=[key for key in keys if not os.environ.get(key)]
        if missing:
            raise RuntimeError('Faltan variables del sistema: '+', '.join(missing)+'. Configurarlas fuera del programa; no se solicitan ni guardan secretos en archivos.')
        for key in keys:self._vars[key]=os.environ[key]
        return True

    def get(self,key,default=None):
        return os.environ.get(key,default)

    def __getattr__(self,name):
        if name.startswith('_'):raise AttributeError(name)
        value=os.environ.get(name)
        if value is not None:return value
        raise AttributeError('Variable del sistema no definida: '+name)

    def __contains__(self,key):return key in os.environ

    def __repr__(self):return '<ENV origen=variables_del_sistema; sin_archivos_de_credenciales>'

env=ENV()
__all__=['ENV','env']


# AUTORÍA, LICENCIAS Y CONDICIONES DE USO
#
# AUTOR: VÍCTOR ESTRADA DÍAZ
# WEB: https://estradad.es/
# LICENCIA Y CONDICIONES DEL AUTOR: https://estradad.es/licencia.php
#
# Todo tercero que utilice material original del autor debe reconocer expresamente
# la autoría de Víctor Estrada Díaz, conservar la referencia a su obra y respetar
# las licencias y condiciones éticas publicadas en la página indicada.
# El autor considera no autorizado y contrario a sus condiciones todo uso que
# omita la atribución exigida o incumpla su licencia ética. El acceso al material
# no elimina estas condiciones ni concede autorización para otros usos.
#
# TEXTOS: CC BY-NC-SA 4.0 — atribución, uso no comercial y compartir igual,
# conforme al texto de la licencia aplicable.
# CÓDIGO: VED-HL3-NC 1.0 — HL3 con condición adicional no comercial.
# Identificador propio: LicenseRef-VED-HL3-NC-1.0; no es HL3 estándar.
# Para nuevas concesiones identificadas con esta adaptación, la explotación
# comercial exige autorización previa, expresa y por escrito de Víctor Estrada Díaz.
# Se conservan las condiciones éticas de HL3 y la atribución obligatoria.
# No se revocan permisos anteriores ni se modifican licencias de terceros.
# Las copias de máquinas congeladas conservan sus bytes y sus avisos históricos.
# Base HL3: https://firstdonoharm.dev/version/3/0/full.html
#
# Queda estrictamente prohibido destinar el material original del autor a la
# guerra, la dominación, la explotación, la vigilancia masiva, la discriminación
# o cualquier uso contrario a los derechos humanos, a la dignidad humana o a los
# principios éticos de su licencia.
#
# Conservar la autoría, los avisos y las referencias a las licencias. Este aviso
# no sustituye el texto completo enlazado ni cambia las licencias de materiales
# de terceros.
#
# Licencia y condiciones completas del autor:
# https://estradad.es/licencia.php
