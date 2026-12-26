# encoding: utf-8
"""Prueba SIN RED de que la web funciona importada COMO EN RENDER (01-12-2026).

En Render la web arranca con «gunicorn backend.app:app» desde la raíz del repositorio: app.py es el módulo
«backend.app» y la carpeta backend/ NO está en sys.path. Un «import modulo_nuestro» suelto da ImportError allí,
aunque en local (python backend/app.py, o las pruebas con sys.path.insert) funcione. Pasó con el #89: la imagen de cada
pieza (/casos/<slug>/imagen.png y .jpg) hacía «import imagen_casos», fallaba en producción y redirigía a la imagen
genérica /static/og-image.png (la excepción solo salía en el log). prueba_imagen_casos.py no lo veía porque mete
backend/ en sys.path.

Dos comprobaciones:
  1. Estática (rápida): todo import de un módulo de backend/ en app.py, también dentro de funciones, va con el
     respaldo de paquete («from . import x» o «from backend import x»; el suelto solo en el except ImportError).
  2. Real (pesada: importa la web): en un proceso aparte, desde la raíz y sin backend/ en sys.path, se importa
     «backend.app» y cada pieza con imagen debe responder 200 con su imagen, no 302.

    python backend/prueba_imports_paquete.py      (proceso pesado: importa la web; de uno en uno)
    python backend/prueba_imports_paquete.py --solo-estatica
"""
import ast
import os
import subprocess
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(BASE_DIR)
LOCALES = {f[:-3] for f in os.listdir(BASE_DIR) if f.endswith(".py")}


def _con_respaldo(nodo_try, nombre):
    """True si el try importa `nombre` como paquete y el suelto está solo en un except que coge ImportError."""
    for n in ast.walk(ast.Module(body=nodo_try.body, type_ignores=[])):
        if isinstance(n, ast.ImportFrom) and (
                (n.level == 1 and not n.module and any(a.name == nombre for a in n.names))
                or (n.level == 1 and n.module == nombre)
                or (n.level == 0 and n.module == "backend" and any(a.name == nombre for a in n.names))
                or (n.level == 0 and n.module == f"backend.{nombre}")):
            return True
    return False


def estatica():
    """Lista de «línea: import x» de módulos de backend/ sin el respaldo de paquete."""
    with open(os.path.join(BASE_DIR, "app.py"), encoding="utf-8") as f:
        arbol = ast.parse(f.read())
    padres = {}
    for p in ast.walk(arbol):
        for h in ast.iter_child_nodes(p):
            padres[h] = p
    malos = []
    for n in ast.walk(arbol):
        if isinstance(n, ast.Import):
            nombres = [a.name.split(".")[0] for a in n.names]
        elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
            nombres = [n.module.split(".")[0]]
        else:
            continue
        for nombre in nombres:
            if nombre not in LOCALES or nombre == "backend":
                continue
            # subir hasta el except ImportError que lo envuelve y mirar su try
            p, ok = n, False
            while p in padres:
                hijo, p = p, padres[p]
                if isinstance(p, ast.Try) and hijo not in p.body and _con_respaldo(p, nombre):
                    ok = True
                    break
            if not ok:
                malos.append(f"línea {n.lineno}: import {nombre} sin «from . import {nombre}» delante")
    return malos


# Lo que corre en el proceso aparte: como gunicorn (raíz del repo, backend/ fuera de sys.path).
_HIJO = r"""
import io, os, sys
sys.path = [p for p in sys.path if os.path.abspath(p or ".") != os.path.abspath("backend")]
real, sys.stdout = sys.stdout, io.StringIO()
try:
    import backend.app as app
finally:
    capturado, sys.stdout = sys.stdout.getvalue(), real
from PIL import Image
publicados = [c["slug"] for c in app._CASOS if c["slug"] not in app._CASOS_BORRADOR_POR_SLUG]
con_imagen = [s for s in publicados if s in app._CASOS_IMAGEN]
print("PIEZAS", len(con_imagen))
for slug in con_imagen:
    ruta = app._caso_imagen_ruta("/casos/" + slug)
    salida, sys.stdout = sys.stdout, io.StringIO()
    try:
        code, h, body = app._route_get(ruta, {}, gzip_ok=False)
    finally:
        log, sys.stdout = sys.stdout.getvalue().strip(), salida
    tam = ""
    if code == 200:
        tam = "%dx%d" % Image.open(io.BytesIO(body)).size
    print("IMAGEN", ruta, code, h.get("Content-Type") or h.get("Location"), tam, log.replace("\n", " | "))
"""


def real():
    """Lista de fallos al pedir cada imagen con la web importada como paquete."""
    env = dict(os.environ, DATA_DIR=temporal_pruebas.mkdtemp(prefix="imports_paquete_"), HTTP_PROXY="http://127.0.0.1:9",
               HTTPS_PROXY="http://127.0.0.1:9", PYTHONIOENCODING="utf-8", PYTHONPATH="")
    r = subprocess.run([sys.executable, "-c", _HIJO], cwd=RAIZ, env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=1800)
    lineas = r.stdout.splitlines()
    malos = []
    if r.returncode != 0:
        return [f"el proceso falló ({r.returncode}): {r.stderr.strip()[-1500:]}"]
    piezas = next((int(l.split()[1]) for l in lineas if l.startswith("PIEZAS ")), 0)
    imagenes = [l for l in lineas if l.startswith("IMAGEN ")]
    if piezas < 1 or len(imagenes) != piezas:
        malos.append(f"piezas con imagen: {piezas}, respuestas: {len(imagenes)}")
    for l in imagenes:
        partes = l.split(" ", 5)
        ruta, code, tipo = partes[1], partes[2], partes[3]
        tam = partes[4] if len(partes) > 4 else ""
        esperado = "image/jpeg" if ruta.endswith(".jpg") else "image/png"
        if code != "200" or tipo != esperado or tam != "1200x675":
            malos.append(f"{ruta}: {code} {tipo} {tam} {partes[5] if len(partes) > 5 else ''}".strip())
    print(f"  {len(imagenes)} imágenes pedidas a backend.app (como en Render)")
    return malos


def main():
    mal = estatica()
    print(f"Estática: {len(mal)} imports sin respaldo de paquete")
    if "--solo-estatica" not in sys.argv:
        mal_real = real()
        print(f"Real: {len(mal_real)} imágenes mal")
        mal += mal_real
    for m in mal:
        print("  MAL:", m)
    print("BIEN" if not mal else f"{len(mal)} MAL")
    return 1 if mal else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
