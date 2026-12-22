# encoding: utf-8
"""Carpetas temporales de las pruebas que se borran solas al terminar (21-12-2026, encargo de César).

Las pruebas creaban su carpeta con tempfile.mkdtemp y no la borraban nunca: el 21-12 había en Temp 979 carpetas de
pruebas de Dinero Público con copias de la base (190,7 GB, con nombres de administradores y adjudicatarios). Ahora usan
temporal_pruebas.mkdtemp, que apunta la carpeta y la borra al salir el proceso, haya ido bien o mal.

En Windows una base SQLite abierta no se puede borrar mientras el proceso vive (la web abre su cache.db al importarse
y no la suelta): lo que no se deja borrar al salir lo borra un proceso pequeño aparte, que lo reintenta cada segundo
durante 3 minutos, cuando la prueba ya ha terminado.

Para conservar los ficheros y mirarlos (los PDF de las pruebas del informe, por ejemplo): DP_PRUEBAS_CONSERVAR=1.
"""
import atexit
import os
import shutil
import subprocess
import sys
import tempfile

_carpetas = []

_BORRAR_LUEGO = (
    "import os, shutil, sys, time\n"
    "for _ in range(180):\n"
    "    for d in sys.argv[1:]:\n"
    "        shutil.rmtree(d, ignore_errors=True)\n"
    "    if not any(os.path.exists(d) for d in sys.argv[1:]):\n"
    "        break\n"
    "    time.sleep(1)\n")


def conservar():
    return os.environ.get("DP_PRUEBAS_CONSERVAR", "") == "1"


def mkdtemp(prefix="prueba_", suffix=None, dir=None):
    """Como tempfile.mkdtemp, pero la carpeta se borra sola cuando termina el proceso."""
    d = tempfile.mkdtemp(suffix=suffix, prefix=prefix, dir=dir)
    _carpetas.append(d)
    return d


def _borrar_luego(quedan):
    opciones = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    if os.name == "nt":
        opciones["creationflags"] = 0x00000008 | 0x00000200          # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        opciones["start_new_session"] = True
    try:
        subprocess.Popen([sys.executable, "-I", "-c", _BORRAR_LUEGO, *quedan], **opciones)
    except OSError:
        pass


@atexit.register
def _limpiar():
    if conservar() or not _carpetas:
        return
    quedan = []
    for d in _carpetas:
        shutil.rmtree(d, ignore_errors=True)
        if os.path.exists(d):
            quedan.append(d)
    if quedan:
        _borrar_luego(quedan)
