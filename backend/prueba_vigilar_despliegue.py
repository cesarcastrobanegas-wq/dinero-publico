# encoding: utf-8
"""Prueba SIN RED de backend/vigilar_despliegue.py (29-11-2026): una web de mentira en memoria.

    python backend/prueba_vigilar_despliegue.py
"""
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vigilar_despliegue as V  # noqa: E402

AHORA = datetime(2026, 11, 30, 0, 50, tzinfo=timezone.utc)
ANTES = datetime(2026, 11, 29, 17, 48, 40, tzinfo=timezone.utc)
mal, bien = [], [0]


def comprobar(cond, texto):
    if cond:
        bien[0] += 1
    else:
        mal.append(texto)


def portada(fecha, lang="es"):
    etiqueta = {"es": "Datos actualizados el", "ca": "Dades actualitzades el", "gl": "Datos actualizados o",
                "eu": "Datuen eguneratze-data:"}[lang]
    return f'<html><div class="portada-actualizado">{etiqueta} {fecha}</div></html>'


def web(arranque="2026-11-30 00:48:10", fechas=None, caidas=(), portadas=True, diag_ok=True):
    """Devuelve una función pedir(url) que imita la web."""
    fechas = fechas or {"": "29-11-2026", "ca/": "29-11-2026", "gl/": "29-11-2026", "eu/": "29-11-2026"}
    llamadas = []
    paginas = dict(V.PAGINAS)

    def pedir(url):
        ruta = url.replace("https://dinero-publico.com", "")
        llamadas.append(ruta)
        if ruta in caidas:
            return 502, ""
        if ruta == "/api/diagnostico-arranque":
            if not diag_ok:
                return 503, ""
            d = {"arrancado_utc": arranque, "completo": "solo con la cabecera X-Admin-Token"}
            if portadas:
                d["portadas"] = {"es": {"montada_utc": "2026-11-30 00:49:00", "dia": "2026-11-30", "de_copia": False}}
            return 200, json.dumps(d)
        for lang in V.IDIOMAS:
            if ruta == "/" + lang:
                return 200, portada(fechas[lang], lang.strip("/") or "es")
        if ruta == "/sitemap.xml":
            return 200, "<urlset/>"
        if ruta in paginas:
            return 200, f"<html>{paginas[ruta]}</html>\n"
        return 404, ""
    pedir.llamadas = llamadas
    return pedir


nada = lambda s: None
# 1. Todo bien tras un despliegue
f = V.comprobar(pedir_fn=web(), dormir=nada, desde=ANTES, ahora=AHORA)
comprobar(f == [], f"todo bien: {f}")
f = V.comprobar(pedir_fn=web(), dormir=nada, reciente_min=45, ahora=AHORA)
comprobar(f == [], f"todo bien (reciente): {f}")
# 2. arrancado_utc no ha cambiado
f = V.comprobar(pedir_fn=web(arranque="2026-11-29 17:48:40"), dormir=nada, desde=ANTES, ahora=AHORA)
comprobar(len(f) == 1 and "no ha cambiado" in f[0], f"sin reinicio: {f}")
f = V.comprobar(pedir_fn=web(arranque="2026-11-29 17:48:40"), dormir=nada, reciente_min=45, ahora=AHORA)
comprobar(len(f) == 1 and "hace más de 45 min" in f[0], f"arranque viejo: {f}")
# 3. Fechas distintas entre idiomas
f = V.comprobar(pedir_fn=web(fechas={"": "29-11-2026", "ca/": "28-11-2026", "gl/": "29-11-2026",
                                     "eu/": "29-11-2026"}), dormir=nada, desde=ANTES, ahora=AHORA)
comprobar(len(f) == 1 and "misma fecha" in f[0] and "/ca/ 28-11-2026" in f[0], f"fechas distintas: {f}")
# 4. Una portada caída y /casos caída (con reintentos)
p = web(caidas=("/gl/", "/casos"))
f = V.comprobar(pedir_fn=p, dormir=nada, desde=ANTES, ahora=AHORA)
comprobar(any("/gl/ responde 502" in x for x in f) and any("/casos responde 502" in x for x in f), f"caídas: {f}")
comprobar(p.llamadas.count("/gl/") == 3, f"reintenta 3 veces cada página: {p.llamadas.count('/gl/')}")
# 4 bis. Las cuatro páginas pesadas (30-12-2026): caída, cortada, sin contenido y un 500 que luego se arregla
comprobar(len(V.PAGINAS) == 4 and {"/rankings", "/casos"} < {r for r, _ in V.PAGINAS}, "están las cuatro páginas")
for ruta, _marca in V.PAGINAS:
    f = V.comprobar(pedir_fn=web(caidas=(ruta,)), dormir=nada, desde=ANTES, ahora=AHORA)
    comprobar(f == [f"{ruta} responde 502"], f"caída {ruta}: {f}")
    for texto, espera in (("<html>a medias", "cortada"), ("", "cortada"), ("<html>otra cosa</html>", "sin su contenido")):
        f = V.comprobar(pedir_fn=lambda u, t=texto: (200, t) if u == V.BASE + ruta else web()(u), dormir=nada,
                        desde=ANTES, ahora=AHORA)
        comprobar(len(f) == 1 and f[0].startswith(ruta) and espera in f[0], f"{espera} {ruta}: {f}")
    for primero, n in ((500, 1), (502, 0)):      # el 502 de un reinicio no se avisa; un 500, sí
        cola = [primero]
        f = V.comprobar(pedir_fn=lambda u: (cola.pop(), "") if u == V.BASE + ruta and cola else web()(u), dormir=nada,
                        desde=ANTES, ahora=AHORA)
        comprobar(len(f) == n and (not n or "error 500" in f[0]), f"{primero} y luego bien {ruta}: {f}")
# 5. Sin «portadas» en el diagnóstico
f = V.comprobar(pedir_fn=web(portadas=False), dormir=nada, desde=ANTES, ahora=AHORA)
comprobar(f == ["«portadas» no aparece en /api/diagnostico-arranque"], f"sin portadas: {f}")
# 6. El diagnóstico no responde: un solo fallo, no sigue
p = web(diag_ok=False)
f = V.comprobar(pedir_fn=p, dormir=nada, desde=ANTES, ahora=AHORA)
comprobar(len(f) == 1 and "503" in f[0] and p.llamadas.count("/api/diagnostico-arranque") == 6, f"web caída: {f}")
# 7. Una portada sin fecha
def sin_fecha(url):
    if url.endswith("/eu/"):
        return 200, "<html>sin fecha</html>"
    return web()(url)
f = V.comprobar(pedir_fn=sin_fecha, dormir=nada, desde=ANTES, ahora=AHORA)
comprobar(f == ["/eu/ no dice la fecha de datos («Datos actualizados el …»)"], f"sin fecha: {f}")
# 8. Esperar al reinicio
t = [0.0]
estados = iter(["2026-11-29 17:48:40", "2026-11-29 17:48:40", "2026-11-30 00:48:10"])
def diag_que_cambia(url):
    return 200, json.dumps({"arrancado_utc": next(estados)})
ok = V.esperar_reinicio(ANTES, pedir_fn=diag_que_cambia, espera_max_min=60, pausa=120,
                        dormir=lambda s: t.__setitem__(0, t[0] + s), reloj=lambda: t[0])
comprobar(ok and t[0] == 240, f"espera al reinicio: {ok} {t[0]}")
t = [0.0]
ok = V.esperar_reinicio(ANTES, pedir_fn=lambda u: (200, json.dumps({"arrancado_utc": "2026-11-29 17:48:40"})),
                        espera_max_min=10, pausa=120, dormir=lambda s: t.__setitem__(0, t[0] + s), reloj=lambda: t[0])
comprobar(not ok and t[0] >= 600, f"sin reinicio en 10 min: {ok} {t[0]}")
# 9. El correo: lo que se manda (sin abrir la red) y que nunca sale la clave
enviado = {}
class Resp:
    status = 200
    def __enter__(self): return self
    def __exit__(self, *a): return False
def urlopen_falso(req, timeout=30):
    enviado["url"], enviado["datos"], enviado["cab"] = req.full_url, json.loads(req.data), dict(req.headers)
    return Resp()
cod = V.enviar_aviso(["/gl/ responde 502"], "un despliegue", "re_clave_falsa", "destino@example.org",
                     urlopen=urlopen_falso)
comprobar(cod == 200 and enviado["url"] == "https://api.resend.com/emails", f"envío: {cod} {enviado.get('url')}")
comprobar(enviado["datos"]["from"] == "Dinero Público <avisos@dinero-publico.com>", "remitente")
comprobar("/gl/ responde 502" in enviado["datos"]["text"] and "re_clave_falsa" not in enviado["datos"]["text"],
          "texto del correo con el fallo y sin la clave")
# 9 bis. Freno D de fichas (1-01-2027): con «Comprobando…» hace lo que un navegador y repite UNA vez; otro 429 no se toca
import io
import urllib.error
pedidas, demostrada, supera = [], [False], [True]
HOJA = '<link rel="stylesheet" href="/static/comprobar.css?n=0123456789ab">'
class Pagina(Resp):
    def read(self): return b"<html>ficha</html>"
def urlopen_freno(req, timeout=60):
    pedidas.append(req.full_url.replace(V.BASE, ""))
    if "/static/comprobar.css" in req.full_url:
        demostrada[0] = supera[0]
    elif "cupo" in req.full_url or not demostrada[0]:
        cuerpo = b"Demasiadas peticiones" if "cupo" in req.full_url else HOJA.encode()
        raise urllib.error.HTTPError(req.full_url, 429, "x", {}, io.BytesIO(cuerpo))
    return Pagina()
original, V.urllib.request.urlopen = V.urllib.request.urlopen, urlopen_freno
try:
    r = V.pedir(V.BASE + "/?muni=X")
    comprobar(r == (200, "<html>ficha</html>") and pedidas == ["/?muni=X", "/static/comprobar.css?n=0123456789ab", "/?muni=X"],
              f"pasa la comprobación: {r} {pedidas}")
    pedidas.clear()
    comprobar(V.pedir(V.BASE + "/?q=cupo") == (429, "") and len(pedidas) == 1, f"429 de cupo: {pedidas}")
    pedidas.clear(); demostrada[0] = supera[0] = False
    comprobar(V.pedir(V.BASE + "/?muni=X") == (429, "") and len(pedidas) == 3, f"no insiste más de una vez: {pedidas}")
    # El botón «Ver la ficha» (2-01-2027): lo pulsa una vez (POST a la misma dirección); si vuelve a salir, no insiste
    for pasa in (True, False):
        envios = []
        def urlopen_boton(req, timeout=60):
            envios.append((req.full_url.replace(V.BASE, ""), req.data))
            if req.data == b"ver_ficha=1" and pasa:
                return Pagina()
            raise urllib.error.HTTPError(req.full_url, 429, "x", {}, io.BytesIO(b'<button name="ver_ficha" value="1">'))
        V.urllib.request.urlopen = urlopen_boton
        r = V.pedir(V.BASE + "/?muni=X")
        comprobar(r == ((200, "<html>ficha</html>") if pasa else (429, ""))
                  and envios == [("/?muni=X", None), ("/?muni=X", b"ver_ficha=1")], f"botón ({pasa}): {r} {envios}")
finally:
    V.urllib.request.urlopen = original
# 10. Sin secretos: no se envía y sale con 1
os.environ.pop("RESEND_API_KEY", None)
os.environ.pop("AVISO_DESPLIEGUE_EMAIL", None)
comprobar(V.avisar(["algo"], "un despliegue") == 1, "sin secretos: código 1")

print(f"{bien[0]} bien, {len(mal)} mal")
for m in mal:
    print("  MAL:", m)
sys.exit(1 if mal else 0)
