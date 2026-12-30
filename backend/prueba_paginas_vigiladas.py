# encoding: utf-8
"""Prueba (sin red) de las páginas que mira vigilar_despliegue.py: /rankings, /casos, la ficha de Madrid y una búsqueda
de empresa (30-12-2026). Las pide a la web de verdad por la entrada de producción (app.app), con datos inventados:
  1. recién arrancada y sin datos (como en los primeros segundos tras un despliegue);
  2. con una ficha grande de Madrid (3.000 contratos) y esa empresa en varios municipios;
  3. lo mismo mientras otro hilo escribe en la base sin parar, como en el refresco nocturno;
  4. el atasco del 30-12-2026: 12.000 contratos menores de Madrid y cuatro hilos ocupando el procesador. Leídos fila a
     fila tardaban cerca de un minuto; de una vez, segundos. Y lo leído tiene que ser idéntico.
En los tres casos: 200, página entera y con su texto; en los cuatro idiomas, 200 y página entera.

    python backend/prueba_paginas_vigiladas.py            (proceso pesado: importa la web)
"""
import gzip
import io
import os
import sys
import threading
import time
import traceback
from urllib.parse import unquote

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
import vigilar_despliegue as V  # noqa: E402

os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="paginas_vigiladas_"), HTTP_PROXY="http://127.0.0.1:9",
                  HTTPS_PROXY="http://127.0.0.1:9", DINERO_HILOS_EN_POST_FORK="1")
salida = sys.stdout
sys.stdout = io.StringIO()                   # la carga de la web escribe mucho
import app  # noqa: E402
sys.stdout = salida
mal, bien = [], [0]
EMPRESA = "ELECNOR SERVICIOS Y PROYECTOS, S.A.U."


def comprobar(cond, texto):
    if cond:
        bien[0] += 1
    else:
        mal.append(texto)


def pedir(url):
    """(código, texto) por app.app, como lo sirve gunicorn: un fallo sin capturar es un 500 para el visitante."""
    ruta, _, consulta = url.replace(V.BASE, "").partition("?")
    visto = {}
    env = {"REQUEST_METHOD": "GET", "PATH_INFO": unquote(ruta), "QUERY_STRING": consulta, "HTTP_USER_AGENT": V.UA,
           "REMOTE_ADDR": "127.0.0.1", "HTTP_ACCEPT_ENCODING": "gzip", "wsgi.input": io.BytesIO()}
    try:
        cuerpo = b"".join(app.app(env, lambda s, h, e=None: visto.update(s=s, h=dict(h))))
    except Exception:
        return 500, traceback.format_exc()[-600:]
    if visto["h"].get("Content-Encoding") == "gzip":
        cuerpo = gzip.decompress(cuerpo)
    return int(visto["s"][:3]), cuerpo.decode("utf-8", "replace")


def repasar(momento, idiomas=("",), paginas=V.PAGINAS):
    for ruta, marca in paginas:
        for lang in idiomas:
            codigo, texto = pedir(V.BASE + ("/" + lang if lang else "") + ruta)
            donde = f"{momento}: {'/' + lang if lang else ''}{ruta}"
            comprobar(codigo == 200, f"{donde} da {codigo}: {texto[-200:] if codigo != 200 else ''}")
            comprobar(texto.rstrip().endswith("</html>"), f"{donde} no llega entera")
            if not lang:
                comprobar(marca in texto, f"{donde} sin «{marca}»")
                comprobar(V.comprobar_pagina(V.BASE + ruta, ruta, marca, pedir, dormir=lambda s: None) == [],
                          f"{donde}: el vigilante se queja")


def ficha(muni, n):
    return {"municipio": muni, "total_contratos": n, "contratos": [
        {"empresa": EMPRESA if k % 7 == 0 else f"EMPRESA INVENTADA {k % 90} SL", "nif": "" if k % 7 == 0 else f"B{k % 90:08d}",
         "titulo": f"Obra inventada {k}", "importe": "1.000,00 €", "importe_num": 1000.0 + k, "estado": "ADJ",
         "url": f"https://example.org/{muni}/{k}", "licitacion_id": f"{muni}-{k}", "fecha": "2026-10-01"}
        for k in range(n)]}


repasar("sin datos", paginas=[p for p in V.PAGINAS if "muni=" not in p[0]])
comprobar(pedir(V.BASE + V.PAGINAS[2][0])[0] in (200, 404), "la ficha sin datos no puede dar un 500")
app._db_set_municipio("Madrid", ficha("Madrid", 3000), "madrid")
for muni, prov in (("Alcalá de Henares", "madrid"), ("Archena", "murcia"), ("Mula", "murcia")):
    app._db_set_municipio(muni, ficha(muni, 60), prov)
for guardadas in ("_PAGINAS_CACHE", "_paginas_cache"):
    if isinstance(getattr(app, guardadas, None), dict):
        getattr(app, guardadas).clear()
repasar("con datos", ("", "ca", "gl", "eu"))
codigo, texto = pedir(V.BASE + V.PAGINAS[2][0])
comprobar("Obra inventada" in texto, "la ficha de Madrid no enseña sus contratos")
codigo, texto = pedir(V.BASE + V.PAGINAS[3][0])
comprobar(texto.count("ELECNOR") > 5, "la búsqueda no encuentra la empresa")

parar, escrituras, fallo_hilo = threading.Event(), [0], []


def refresco():
    while not parar.is_set():
        try:
            app._db_set_municipio("Madrid", ficha("Madrid", 3000 + escrituras[0] % 5), "madrid")
            escrituras[0] += 1
        except Exception as e:
            fallo_hilo.append(repr(e))
            return


h = threading.Thread(target=refresco, daemon=True)
h.start()
for _ in range(3):
    repasar("mientras se guardan datos")
parar.set()
h.join(60)
comprobar(escrituras[0] > 0 and not fallo_hilo, f"el hilo que escribe: {escrituras[0]} {fallo_hilo}")

# ── 4. El atasco ─────────────────────────────────────────────────────────────────────────────────────────────────
COLS = ("id, municipio, provincia, fuente, organisme, adjudicatari, nif, import_num, data_adjudicacio, tipus_contracte, "
        "descripcio, codi_cpv, exercici, ts, import_fuente, import_aviso")
raros = [0.1 + 0.2, 1 / 3, 0.0, 1e12, 18000.005, None, 99.99, 1234567.89, -5.5, 2, 1e-7]
with app._db_lock:
    app._db.executemany(f"INSERT INTO contratos_menors_locales ({COLS}) VALUES ({','.join('?' * 16)})", (
        (f"p{k}", "Madrid", "madrid", "prueba", "Ayuntamiento de Madrid", f'EMPRESA "Ñ" {k % 90} SL', f"B{k % 90:08d}",
         raros[k] if k < len(raros) else k * 1.21 if k % 50 == 0 else round(k * 1.21, 2), f"2026-0{k % 9 + 1}-01",
         "Servicios", f"Trabajo\n\t\\ {k} ·€", None if k % 3 else "45000000", "2026", time.time() + k / 7,
         raros[k] if k < len(raros) else None, "") for k in range(12000)))
    app._db.commit()
    siempre = app._db.execute(f"SELECT {COLS} FROM contratos_menors_locales WHERE municipio=? AND provincia=?",
                              ("Madrid", "madrid")).fetchall()
    de_una = app._menores_de_una_vez(app._db, "Madrid", "madrid")
    comprobar(app._menores_de_una_vez(app._db, "No existe", "madrid") == [], "municipio sin menores")
comprobar(len(siempre) >= 12000 and repr(siempre) == repr(de_una), "los menores leídos de una vez no son idénticos")
app._equiv_menores_mapa()
parar2 = threading.Event()


def ocupado():
    while not parar2.is_set():
        app.normalizar("Ayuntamiento de Peñíscola ñandú " * 3)


hilos = [threading.Thread(target=ocupado, daemon=True) for _ in range(4)]
for x in hilos:
    x.start()
t0 = time.time()
menores = app._db_contratos_menors_por_municipio("Madrid", "madrid")
tarda = time.time() - t0
t0 = time.time()
repasar("con el procesador ocupado", paginas=V.PAGINAS[2:3])
tarda_ficha = time.time() - t0
parar2.set()
comprobar(len(menores) >= 12000 and tarda < 15, f"leer los menores con el procesador ocupado: {tarda:.1f} s (tope 15)")
print(f"con cuatro hilos ocupados: leer {len(menores)} menores {tarda:.1f} s; dos fichas enteras {tarda_ficha:.1f} s")

print(f"{'TODO BIEN' if not mal else 'FALLOS'}: {bien[0]} bien, {len(mal)} mal ({escrituras[0]} escrituras a la vez)")
for m in mal:
    print("  MAL:", m)
sys.stdout.flush()
sys.exit(1 if mal else 0)
