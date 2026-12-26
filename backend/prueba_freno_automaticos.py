# encoding: utf-8
"""Prueba del freno E: navegadores automáticos (21-12-2026). Sin red: base vacía en una carpeta temporal, el DNS inverso
simulado (nada sale a internet) y la función WSGI de verdad (app.app). Las IP son de los rangos de documentación
(192.0.2.x, 198.51.100.x, 203.0.113.x) y 66.249.66.x (Google), solo como texto.

Comprueba: un Chrome sin Accept-Language, Sec-Fetch-Mode ni Sec-CH-UA recibe 403 y no cuenta como visita; los
navegadores de verdad (Chrome, Edge, Firefox, Safari, un Chrome viejo) pasan; los estáticos de un navegador sin
cabeceras pasan; HeadlessChrome recibe 403 en todo y su /sw.js sigue descontando la «vista»; Google verificado (también
con nombre de navegador), Googlebot, las vistas previas, /admin y el token no se frenan; una sola consulta DNS por red
y hora; el tope de consultas deja pasar; los modos «medir» y 0; ninguna IP guardada; la tabla del panel.

    python backend/prueba_freno_automaticos.py      (proceso pesado: importa la web; de uno en uno, ~2 min)
"""
import io
import os
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
import threading

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
import socket  # noqa: E402

from prueba_freno_extractor import CONSULTAS, GBOT, NAV, TOKEN, _directo, _inverso  # noqa: E402

CHROME = {"HTTP_ACCEPT_LANGUAGE": "es-ES,es;q=0.9", "HTTP_SEC_FETCH_MODE": "navigate",
          "HTTP_SEC_CH_UA": '"Chromium";v="130", "Google Chrome";v="130"'}
FIREFOX = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0"
SAFARI = "Mozilla/5.0 (iPhone; CPU iPhone OS 15_8 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.6 Mobile/15E148 Safari/604.1"
EDGE = NAV + " Edg/130.0"
HEADLESS = NAV.replace("Chrome/130.0", "HeadlessChrome/130.0")


def main():
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="freno_e_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", ADMIN_TOKEN=TOKEN)
    for v in ("FRENO_REDES_BLOQUEADAS", "FRENO_PAGINAS_HORA_RED", "FRENO_RANKINGS_PAG_HORA", "FRENO_AUTOMATICOS"):
        os.environ.pop(v, None)
    import app
    for hilo in threading.enumerate():
        if hilo.name == "carga-place-menores":
            hilo.join(timeout=1800)
    socket.gethostbyaddr, socket.gethostbyname_ex = _inverso, _directo
    mal, bien = [], [0]

    def comprobar(cond, texto):
        if cond:
            bien[0] += 1
        else:
            mal.append(texto)

    def peticion(ruta, ip, ua=NAV, metodo="GET", cab=None):
        path, _, query = ruta.partition("?")
        env = dict({"REQUEST_METHOD": metodo, "PATH_INFO": path, "QUERY_STRING": query, "HTTP_USER_AGENT": ua,
                    "HTTP_X_FORWARDED_FOR": ip, "wsgi.input": io.BytesIO(b""), "CONTENT_LENGTH": "0"}, **(cab or {}))
        res = {}

        def sr(estado, c, exc=None):
            res["estado"], res["cab"] = estado, dict(c)
        cuerpo = b"".join(app.app(env, sr))
        return res["estado"][:3], res["cab"], cuerpo

    def f(ip, ruta="/rankings", ua=NAV, t=None, **cab):
        return app._freno_extractores(dict({"PATH_INFO": ruta, "REQUEST_METHOD": "GET", "HTTP_X_FORWARDED_FOR": ip,
                                            "HTTP_USER_AGENT": ua}, **cab), t)

    def contado(nombre, clase="freno"):
        with app._visitas_lock:
            return sum(v[0] for (d, c, n), v in app._visitas_pend.items() if c == clase and n == nombre)

    def personas():
        """Páginas de «personas»: lo que espera en memoria más lo ya volcado a la base (se vuelca en otro hilo)."""
        import time
        for _ in range(100):
            if not app._visitas_estado.get("volcando"):
                break
            time.sleep(0.1)
        app._visitas_volcar()
        with app._db_lock:
            r = app._db.execute("SELECT COALESCE(SUM(paginas), 0) FROM visitas_dia WHERE clase='persona'").fetchone()
        return r[0]

    comprobar(app._FRENO_AUTOMATICOS == "1", f"modo por defecto {app._FRENO_AUTOMATICOS!r}, esperaba '1'")

    # ── Navegadores de verdad: pasan ─────────────────────────────────────────────────────────────────────────────
    de_verdad = [("Chrome", NAV, CHROME), ("Edge", EDGE, CHROME),
                 ("Firefox", FIREFOX, {"HTTP_ACCEPT_LANGUAGE": "es", "HTTP_SEC_FETCH_MODE": "navigate"}),
                 ("Safari 15 (sin Sec-Fetch)", SAFARI, {"HTTP_ACCEPT_LANGUAGE": "es-ES"}),
                 ("Chrome viejo (solo Accept-Language)", NAV, {"HTTP_ACCEPT_LANGUAGE": "es"}),
                 ("Chrome sin Accept-Language pero con Sec-Fetch", NAV, {"HTTP_SEC_FETCH_MODE": "navigate"}),
                 ("Chrome con solo Sec-CH-UA", NAV, {"HTTP_SEC_CH_UA": '"Chromium";v="130"'}),
                 ("Firefox sin nada (no dice ser Chrome)", FIREFOX, {})]
    for nombre, ua, cab in de_verdad:
        comprobar(f("198.51.100.10", ua=ua, **cab) is None, f"frena a un navegador de verdad: {nombre}")
    antes = personas()
    est, _c, _b = peticion("/rankings", "198.51.100.11", cab=CHROME)
    comprobar(est == "200" and personas() > antes, f"Chrome de verdad: {est}, visitas {antes} -> {personas()}")

    # ── El navegador automático: Chrome sin ninguna de las tres cabeceras ────────────────────────────────────────
    antes = personas()
    for ruta in ("/rankings", "/", "/?muni=Murcia&provincia=murcia", "/ca/empresa/B00000001", "/entidad?id=1"):
        est, cab, cuerpo = peticion(ruta, "203.0.113.20")
        comprobar(est == "403" and len(cuerpo) < 20 and cab.get("Cache-Control") == "no-store",
                  f"automático en {ruta}: {est} {cab.get('Cache-Control')}")
    comprobar(contado("E_sin_cabeceras") == 5, f"E_sin_cabeceras contadas {contado('E_sin_cabeceras')}, esperaba 5")
    comprobar(personas() == antes, "lo frenado cuenta como visita")
    est, _c, cuerpo = peticion("/rankings", "203.0.113.20", metodo="HEAD")
    comprobar(est == "403" and cuerpo == b"", f"HEAD: {est} con cuerpo {cuerpo!r}")
    for ruta in ("/static/style.css", "/sw.js", "/manifest.json", "/robots.txt", "/favicon.ico", "/apple-touch-icon.png"):
        comprobar(f("203.0.113.20", ruta=ruta) is None, f"frena el estático {ruta} a un navegador sin cabeceras")
    comprobar(app._freno_extractores({"PATH_INFO": "/api/evento", "REQUEST_METHOD": "POST", "HTTP_USER_AGENT": NAV,
                                      "HTTP_X_FORWARDED_FOR": "203.0.113.20"}) is None, "frena un POST")

    # ── Sin pantalla declarado: 403 en todo, y su /sw.js sigue descontando la «vista» ────────────────────────────
    for ruta in ("/static/style.css", "/static/icon-512.png", "/manifest.json", "/rankings"):
        r = f("203.0.113.30", ruta=ruta, ua=HEADLESS, **CHROME)
        comprobar(r is not None and r[0].startswith("403"), f"HeadlessChrome en {ruta}: {r and r[0]}")
    ip_v = "203.0.113.31"
    comprobar(app._visitas_evento({"HTTP_USER_AGENT": NAV, "HTTP_X_FORWARDED_FOR": ip_v}, "vista"), "vista no anotada")
    antes_auto = contado("vista_auto", "evento")
    est, _c, _b = peticion("/sw.js", ip_v, ua=HEADLESS)
    comprobar(est == "403", f"HeadlessChrome en /sw.js: {est}")
    comprobar(contado("vista_auto", "evento") == antes_auto + 1, "el /sw.js frenado ya no descuenta la vista")
    comprobar(contado("E_sin_pantalla") == 5, f"E_sin_pantalla contadas {contado('E_sin_pantalla')}, esperaba 5")

    # ── Nunca: Google y Bing verificados, buscadores declarados, vistas previas, /admin y el token ──────────────
    app._buscadores_verificados.clear()
    comprobar(f("66.249.66.5") is None, "frena a Google verificado con nombre de navegador y sin cabeceras")
    comprobar(contado("E_buscador_verificado") >= 1, "Google verificado sin contar")
    comprobar(peticion("/rankings", "66.249.66.6")[0] == "200", "Google verificado (app entera) no da 200")
    for ua in (GBOT, "facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)",
               "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm) Chrome/116.0",
               "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; OAI-SearchBot/1.3) Chrome/130.0"):
        comprobar(f("192.0.2.40", ua=ua) is None, f"frena a un robot declarado (va por su cupo): {ua[:40]}")
    for ruta in ("/admin/revision", "/admin/visitas", "/api/diagnostico-arranque"):
        comprobar(f("203.0.113.20", ruta=ruta) is None and f("203.0.113.20", ruta=ruta, ua=HEADLESS) is None,
                  f"frena {ruta}")
    comprobar(f("203.0.113.20", HTTP_X_ADMIN_TOKEN=TOKEN) is None, "frena con el token")
    comprobar(f("203.0.113.20", ua=HEADLESS, HTTP_X_ADMIN_TOKEN=TOKEN) is None, "frena HeadlessChrome con el token")
    comprobar(f("203.0.113.20", HTTP_X_ADMIN_TOKEN="otro") is not None, "un token falso pasa")

    # ── DNS: una consulta fallida por red y hora; con el tope agotado, pasa ─────────────────────────────────────
    T = 1_800_000_000.0
    CONSULTAS.clear()
    res = [f(f"198.51.100.{i}", t=T) for i in range(50, 90)]
    comprobar(all(r and r[0].startswith("403") for r in res), "una red de automáticos no se frena entera")
    comprobar(len(CONSULTAS) == 1, f"{len(CONSULTAS)} consultas DNS para una red, esperaba 1")
    CONSULTAS.clear()
    r = f("198.51.100.50", t=T + 3600)
    comprobar(r and r[0].startswith("403") and not CONSULTAS, "la IP ya comprobada no se guarda el día")
    app._FRENO_E_DNS_HORA = 2
    T3 = T + 7200
    res = [f(f"192.0.{i}.7", t=T3) for i in (10, 11, 12, 13)]
    comprobar([bool(r) for r in res] == [True] * 4, f"tope de consultas: {[bool(r) for r in res]}")
    res = [f(ip, t=T3) for ip in ("66.249.70.9", "40.77.167.9")]
    comprobar(res == [None, None], f"tope de consultas, redes de Google y Microsoft: {res}")
    comprobar(contado("E_sin_comprobar") == 2, f"E_sin_comprobar {contado('E_sin_comprobar')}, esperaba 2")
    app._FRENO_E_DNS_HORA = 3000

    # ── Modos ────────────────────────────────────────────────────────────────────────────────────────────────────
    app._FRENO_AUTOMATICOS = "medir"
    comprobar(f("203.0.113.50") is None and f("203.0.113.50", ua=HEADLESS) is None, "en modo medir frena")
    comprobar(contado("E_sin_cabeceras_medir") == 1 and contado("E_sin_pantalla_medir") == 1, "modo medir sin contar")
    app._FRENO_AUTOMATICOS = "0"
    n = contado("E_sin_cabeceras") + contado("E_sin_cabeceras_medir")
    comprobar(f("203.0.113.51") is None and f("203.0.113.51", ua=HEADLESS) is None, "apagado frena")
    comprobar(contado("E_sin_cabeceras") + contado("E_sin_cabeceras_medir") == n, "apagado cuenta")
    app._FRENO_AUTOMATICOS = "1"

    # ── Sin IP guardada, panel y diagnóstico ─────────────────────────────────────────────────────────────────────
    texto = repr(app._freno_e) + repr(app._freno_estado)      # (visitas_dia guarda la red recortada a /24, a propósito)
    comprobar(not any(x in texto for x in ("198.51.100", "192.0.", "203.0.113", "66.249.66")), "hay IP guardadas")
    _c, _h, b = app._visitas_pagina({"dias": ["7"]}, autorizado=True)
    pag = b.decode("utf-8") if isinstance(b, bytes) else str(b)
    comprobar("E: navegadores automáticos (Chrome sin sus cabeceras)" in pag and "FRENO_AUTOMATICOS" in pag,
              "panel: falta E en la tabla de frenos")
    d = app._bots_diagnostico()["freno_extractores"]
    comprobar(d.get("automaticos", {}).get("modo") == "1", f"diagnóstico: {d.get('automaticos')}")

    print(f"{bien[0]} bien, {len(mal)} mal")
    for m in mal:
        print("  MAL:", m)
    sys.exit(1 if mal else 0)


if __name__ == "__main__":
    main()
