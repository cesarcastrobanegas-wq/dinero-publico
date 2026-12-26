# encoding: utf-8
"""19-12-2026: un navegador automático que se presenta como una persona no cuenta como «vista». Sin red, con una base
vacía y con la función WSGI de verdad. IP de documentación. Uso: python backend/prueba_visitas_automaticas.py (pesado)."""
import io
import os
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="visitas_auto_"), HTTP_PROXY="http://127.0.0.1:9",
                  HTTPS_PROXY="http://127.0.0.1:9")
import app  # noqa: E402

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
UA_2 = UA.replace("130.0", "131.0")
AUTO = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) HeadlessChrome/130.0 Safari/537.36"
mal = []
app._visitas_estado["volcando"] = True      # sin el volcado de fondo: se llevaba los datos y los escribía después de leer


def pedir(ip, ua, evento=None):
    cuerpo = (evento or "").encode()
    env = {"REQUEST_METHOD": "POST" if evento else "GET", "PATH_INFO": "/api/evento" if evento else "/sw.js",
           "QUERY_STRING": "", "HTTP_USER_AGENT": ua, "HTTP_X_FORWARDED_FOR": ip, "CONTENT_LENGTH": str(len(cuerpo)),
           "wsgi.input": io.BytesIO(cuerpo)}
    estado = []
    list(app.app(env, lambda s, h, e=None: estado.append(s)) or [])
    return estado[0][:3]


def cifras():
    """(vistas de personas, vistas automáticas, visitantes con JavaScript) ya en la base."""
    app._visitas_volcar()
    with app._db_lock:
        ev = dict(app._db.execute("SELECT nombre, sum(peticiones) FROM visitas_dia WHERE clase='evento' GROUP BY nombre"))
        js = app._db.execute("SELECT count(*) FROM visitas_huellas WHERE js > 0").fetchone()[0]
    return ev.get("vista_js", 0), ev.get("vista_auto", 0), js


def debe(que, esperado):
    hay = cifras()
    if hay != esperado:
        mal.append(f"{que}: {hay}, se esperaba {esperado}")


pedir("192.0.2.1", UA, "vista")
pedir("192.0.2.1", UA)
debe("una persona (su /sw.js llega con su mismo navegador)", (1, 0, 1))
pedir("192.0.2.2", UA, "vista")
pedir("192.0.2.2", AUTO)
debe("automático: primero la vista y luego /sw.js", (1, 1, 1))
pedir("192.0.2.3", AUTO)
pedir("192.0.2.3", UA, "vista")
debe("automático: primero /sw.js y luego la vista", (1, 2, 1))
pedir("192.0.2.4", UA, "vista")
cifras()                                         # la vista ya está en la base cuando llega el /sw.js
pedir("192.0.2.4", AUTO)
debe("automático: vista ya guardada", (1, 3, 1))
pedir("192.0.2.5", UA, "vista")
pedir("192.0.2.5", UA_2, "vista")
pedir("192.0.2.5", AUTO)
debe("conexión compartida: solo se descuenta una", (2, 4, 2))
pedir("192.0.2.6", UA, "vista_auto")
debe("el propio navegador se declara automático", (2, 5, 2))
pedir("192.0.2.7", AUTO)
pedir("192.0.2.8", UA, "vista")
debe("el /sw.js de una conexión no toca las demás", (3, 5, 3))
with app._visitas_lock:                          # fuera de margen: no se empareja
    app._vista_auto_emparejar({"HTTP_X_FORWARDED_FOR": "192.0.2.9"}, None, ahora_s=36000.0)
    tarde = app._vista_auto_emparejar({"HTTP_X_FORWARDED_FOR": "192.0.2.9"}, ("d", "s", "h"),
                                      ahora_s=36000.0 + app._VISTA_AUTO_MARGEN_S + 1)
if tarde is not False:
    mal.append("una vista fuera de margen se ha descontado")
if "192.0.2" in repr(app._vista_auto):
    mal.append("hay una IP en memoria")
_c, _h, cuerpo = app._visitas_pagina({}, autorizado=True)
if "Navegadores automáticos (descontados)" not in cuerpo.decode("utf-8"):
    mal.append("el panel no enseña la columna nueva")
portada = open(os.path.join(BASE_DIR, "app.py"), encoding="utf-8").read()
if "dpEvento(dpAuto ? 'vista_auto' : 'vista')" not in portada:
    mal.append("la página no distingue los navegadores automáticos")
print("\n".join(["FALLOS:"] + mal) if mal else "TODO BIEN: los navegadores automáticos no cuentan como personas")
sys.stdout.flush()
os._exit(1 if mal else 0)
