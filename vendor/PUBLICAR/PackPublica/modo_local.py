"""Modo local de PUBLICAR. Víctor Estrada Díaz, https://estradad.es/licencia.php"""
import os


def es_modo_local():
    return any(os.environ.get(key, '').strip().lower() in {'1', 'true', 'yes', 'si', 'sí'}
               for key in ('PUBLICAR_OFFLINE', 'DEMUESTRA_LOCAL_ONLY'))
