# encoding: utf-8
"""Prueba del freno D (15-12-2026): extractor repartido de fichas en los cuatro idiomas. Sin red: base vacía en una
carpeta temporal, el DNS inverso simulado (nada sale a internet) y la función WSGI de verdad (app.app). Las IP son de
los rangos de documentación (192.0.2.x, 198.51.100.x, 203.0.113.x, 2001:db8::) y 66.249.66.x (Google), solo como texto.

    python backend/prueba_freno_fichas.py      (proceso pesado: importa la web; de uno en uno, ~3 min)
"""
import io
import os
import re
import socket
import sys
import tempfile
import threading

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

NAV = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
BOT = "Mozilla/5.0 (compatible; PerplexityBot/1.0; +https://perplexity.ai/perplexitybot)"
TOKEN = "token-de-prueba-0123456789abcdef"
CONSULTAS = []


def _inverso(ip):
    CONSULTAS.append(ip)
    if ip.startswith("66.249.66."):
        return (f"crawl-{ip.replace('.', '-')}.googlebot.com", [], [ip])
    raise socket.herror("sin nombre")


def _directo(nombre):
    m = re.match(r"crawl-(\d+)-(\d+)-(\d+)-(\d+)\.googlebot\.com$", nombre)
    return (nombre, [], [".".join(m.groups())] if m else [])


def main():
    os.environ.update(DATA_DIR=tempfile.mkdtemp(prefix="freno_d_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", ADMIN_TOKEN=TOKEN)
    os.environ["FRENO_AUTOMATICOS"] = "0"      # estas peticiones simuladas no llevan las cabeceras de un Chrome (freno E)
    for v in ("FRENO_FICHAS_HORA", "FRENO_FICHAS_MODO", "FRENO_PAGINAS_HORA_RED", "FRENO_BOTON"):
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

    def env(ruta, ip, ua=NAV, metodo="GET", token=None, referer=None):
        path, _, query = ruta.partition("?")
        e = {"REQUEST_METHOD": metodo, "PATH_INFO": path, "QUERY_STRING": query, "HTTP_USER_AGENT": ua,
             "HTTP_X_FORWARDED_FOR": ip, "wsgi.input": io.BytesIO(b""), "CONTENT_LENGTH": "0"}
        if token:
            e["HTTP_X_ADMIN_TOKEN"] = token
        if referer is not None:
            e["HTTP_REFERER"] = referer
        return e

    def peticion(ruta, ip, ua=NAV, metodo="GET"):
        res = {}

        def sr(estado, cab, exc=None):
            res["estado"], res["cab"] = estado, dict(cab)
        cuerpo = b"".join(app.app(env(ruta, ip, ua, metodo), sr))
        return res["estado"][:3], res["cab"], cuerpo

    def freno(ruta, ip, ua=NAV, **kw):
        return app._freno_extractores(env(ruta, ip, ua, **kw))

    def contado(nombre):
        with app._visitas_lock:
            return sum(v[0] for (d, c, n), v in app._visitas_pend.items() if c == "freno" and n == nombre)

    def nueva_hora():
        with app._freno_lock:
            app._freno_fichas_estado.update(hora=-1, n=0, dns=0)

    def nuevo_dia():
        with app._freno_lock:
            app._freno_fichas_estado.update(dia="", hora=-1, n=0, dns=0)

    # ── Valores por defecto ──────────────────────────────────────────────────────────────────────────────────────
    comprobar(app._FRENO_FICHAS_MODO == "frenar", f"modo por defecto {app._FRENO_FICHAS_MODO}, esperaba «frenar»")
    comprobar(app._FRENO_FICHAS_HORA == 300, f"tope por defecto {app._FRENO_FICHAS_HORA}, esperaba 300")

    comprobar(app._FRENO_BOTON is True, "el botón no está encendido por defecto")
    app._FRENO_BOTON = False           # primero, la comprobación automática (España, o FRENO_BOTON=0); el botón, al final

    # ── Qué es una ficha ─────────────────────────────────────────────────────────────────────────────────────────
    es = app._freno_fichas_es_ficha
    for ruta, q in (("/", "muni=Pueblo+Ficticio&provincia=zaragoza"), ("/gl/", "muni=X&provincia=y"), ("/eu", "muni=X"),
                    ("/ca/", "muni=X&pag=2&pag_cm=3&provincia=y"), ("/entidad", "id=a:b"), ("/gl/entidad", "id=a:b"),
                    ("/empresa/B99999990", ""), ("/eu/empresa/B99999990", "")):
        comprobar(es(ruta, q), f"no es ficha: {ruta}?{q}")
    for ruta, q in (("/", ""), ("/gl/", ""), ("/rankings", "pag_alc=2"), ("/fondos-ue", ""), ("/convocatorias", "muni=X"),
                    ("/static/style.css", "v=1"), ("/buscar", "muni=X"), ("/empresa/", "")):
        comprobar(not es(ruta, q), f"es ficha y no debería: {ruta}?{q}")

    # ── Modo «medir»: nunca frena, solo cuenta ───────────────────────────────────────────────────────
    app._FRENO_FICHAS_HORA = 3
    app._FRENO_FICHAS_MODO = "medir"
    nuevo_dia()
    for i in range(3):                                         # dentro del tope
        comprobar(freno("/?muni=X&provincia=y", f"192.0.2.{i + 1}") is None, f"medir: frena dentro del tope ({i})")
    for i in range(5):                                         # por encima del tope: pasa, pero se cuenta
        comprobar(freno("/gl/?muni=X&provincia=y", f"198.51.100.{i + 1}") is None, "medir: frena")
    comprobar(contado("D_habria") == 5 and contado("D_habria_ip") == 5,
              f"medir: contadas {contado('D_habria')} / {contado('D_habria_ip')}, esperaba 5 / 5")
    freno("/gl/?muni=Y&provincia=y", "198.51.100.1")           # la misma IP otra vez: una página más, la misma IP
    comprobar(contado("D_habria") == 6 and contado("D_habria_ip") == 5, "medir: IP repetida contada dos veces")
    # Dos de esas IP piden después la hoja de estilos: eran personas
    for ip in ("198.51.100.1", "198.51.100.2"):
        comprobar(freno("/static/style.css?v=abc", ip) is None, "medir: la hoja de estilos no pasa")
    freno("/static/style.css?v=abc", "198.51.100.1")           # la misma persona otra vez: no se cuenta dos veces
    comprobar(contado("D_habria_persona") == 2, f"medir: personas {contado('D_habria_persona')}, esperaba 2")

    # ── Modo «frenar» ────────────────────────────────────────────────────────────────────────────────────────────
    app._FRENO_FICHAS_MODO = "frenar"
    nuevo_dia()
    for i in range(3):
        freno("/?muni=X&provincia=y", f"192.0.2.{i + 10}")
    est, cab, cuerpo = peticion("/eu/?muni=X&provincia=y", "203.0.113.7")
    html = cuerpo.decode("utf-8")
    comprobar(est == "429" and cab.get("Content-Type", "").startswith("text/html"), f"frenar: {est} {cab.get('Content-Type')}")
    comprobar(cab.get("Cache-Control") == "no-store" and cab.get("X-Robots-Tag") == "noindex", "frenar: cabeceras")
    comprobar(list(cab).count("Content-Type") == 1, "frenar: dos Content-Type")
    comprobar('lang="eu"' in html and "Egiaztatzen" in html and 'http-equiv="refresh" content="1"' in html
              and re.search(r'href="/static/comprobar\.css\?n=[0-9a-f]{12}"', html) and len(cuerpo) < 1200,
              "frenar: la página de comprobación no es la esperada")
    comprobar("muni" not in html, "frenar: la página de comprobación repite la consulta")
    comprobar(contado("D_comprobacion") == 1 and contado("D_comprobacion_ip") == 1, "frenar: no se cuenta")
    # El navegador baja la hoja de comprobación (sin caché) y recarga: ya ve la ficha
    est, cab, cuerpo = peticion("/static/comprobar.css?n=0123456789ab", "203.0.113.7")
    comprobar(est == "200" and cab.get("Content-Type", "").startswith("text/css") and cab.get("Cache-Control") == "no-store"
              and cuerpo == b"/* ok */\n", f"frenar: hoja de comprobación {est} {cab}")
    comprobar(contado("D_superada") == 1, f"frenar: superadas {contado('D_superada')}, esperaba 1")
    comprobar(freno("/eu/?muni=X&provincia=y", "203.0.113.7") is None, "frenar: tras la comprobación sigue frenada")
    for _ in range(20):                                        # y ya no se frena en todo el día
        comprobar(freno("/entidad?id=a:b", "203.0.113.7") is None, "frenar: IP demostrada frenada")
    # Quien pide la hoja de estilos normal antes (cualquier persona que entra por la portada) no ve nunca la comprobación
    freno("/static/style.css?v=abc", "203.0.113.8")
    comprobar(freno("/ca/?muni=X&provincia=y", "203.0.113.8") is None, "frenar: IP con style.css frenada")
    # IPv6: la misma /64 es el mismo cliente
    for n, ruta in enumerate(("/sw.js", "/api/evento")):       # con la hoja de estilos ya guardada (caché de un año)
        freno(ruta, f"203.0.113.{60 + n}")
        comprobar(freno("/ca/?muni=X&provincia=y", f"203.0.113.{60 + n}") is None, f"frenar: IP con {ruta} frenada")
    freno("/static/style.css?v=abc", "2001:db8:1:2::10")
    comprobar(freno("/?muni=X", "2001:db8:1:2:aaaa::99") is None, "frenar: IPv6 de la misma /64 frenada")
    comprobar(freno("/?muni=X", "2001:db8:1:3::10") is not None, "frenar: IPv6 de otra /64 no frenada")
    # Un extractor que solo baja HTML: frenado siempre, en todos los idiomas y en entidades y empresas
    for i, ruta in enumerate(("/?muni=X&provincia=y", "/gl/?muni=X", "/ca/entidad?id=a:b", "/eu/empresa/B99999990")):
        r = freno(ruta, f"198.51.100.{50 + i}")
        comprobar(r is not None and r[0].startswith("429"), f"frenar: extractor pasa en {ruta}")
    # HEAD también
    comprobar(freno("/?muni=X", "198.51.100.60", metodo="HEAD") is not None, "frenar: HEAD pasa")
    # Lo que no es ficha no se toca
    for ruta in ("/", "/gl/", "/fondos-ue", "/convocatorias?muni=X", "/rankings"):
        comprobar(freno(ruta, "198.51.100.61") is None, f"frenar: frena {ruta}")
    # Bots con nombre (tienen su propio cupo) y token de administración: nunca
    comprobar(freno("/?muni=X", "198.51.100.62", ua=BOT) is None, "frenar: frena a un bot con nombre")
    import vigilar_despliegue                       # nuestra vigilancia reconoce la página de comprobación de verdad
    for ruta in ("/", "/gl/"):
        comprobar(vigilar_despliegue._RE_COMPROBAR.search(app._freno_fichas_html(ruta).decode("utf-8")),
                  f"la vigilancia de despliegues no encuentra la hoja de comprobación en {ruta}")
    comprobar(freno("/?muni=X", "198.51.100.63", token=TOKEN) is None, "frenar: frena con el token")
    # POST (el buscador de la portada) no se toca
    comprobar(freno("/?muni=X", "198.51.100.64", metodo="POST") is None, "frenar: frena un POST")

    # ── Quien llega de Google, Bing o una red social pasa sin esperar; lo que solo se le parece, no ───────────────
    antes_ref = contado("D_llega_de_fuera")
    buenos = ("https://www.google.com/", "https://www.google.es/", "https://www.google.co.uk/search?q=x", "https://google.com.mx",
              "https://news.google.com/", "android-app://com.google.android.googlequicksearchbox/", "https://www.bing.com/",
              "https://l.facebook.com/", "https://m.facebook.com/", "https://l.instagram.com/", "https://t.co/abc", "https://x.com/",
              "https://www.linkedin.com/", "android-app://com.linkedin.android/", "https://web.whatsapp.com/", "https://t.me/")
    for i, r in enumerate(buenos):
        comprobar(freno("/?muni=X&provincia=y", f"203.0.113.{140 + i}", referer=r) is None, f"frenar: frena a quien llega de {r}")
    comprobar(contado("D_llega_de_fuera") - antes_ref == len(buenos), "frenar: no se cuenta a quien llega de fuera")
    comprobar(freno("/?muni=X", "203.0.113.140") is not None, "frenar: el Referer deja la IP demostrada")
    for i, r in enumerate(("", "https://dinero-publico.com/", "https://google.com.malo.example/", "https://google.evil.com/", "https://migoogle.com/",
                           "https://malo.example/?u=https://www.google.com/", "https://netx.com/", "https://bing.com" + "@malo.example/",
                           "google", "https://notfacebook.com/", "https://xt.co/")):
        comprobar(freno("/?muni=X", f"203.0.113.{170 + i}", referer=r) is not None, f"frenar: deja pasar con Referer {r!r}")

    # ── Google y Bing ────────────────────────────────────────────────────────────────────────────────────────────
    CONSULTAS.clear()
    comprobar(freno("/?muni=X", "66.249.66.20") is None, "Google verificado (con nombre de navegador) frenado")
    comprobar(contado("D_buscador_verificado") == 1, "Google verificado no contado")
    comprobar(CONSULTAS == ["66.249.66.20"], f"consultas DNS {CONSULTAS}")
    CONSULTAS.clear()
    for i in range(30):                                        # un extractor con muchas IP no hace consultas de DNS
        freno("/?muni=X", f"203.0.113.{100 + i}")
    comprobar(CONSULTAS == [], f"el extractor provoca {len(CONSULTAS)} consultas DNS")
    # Quien dice ser Googlebot o bingbot en el nombre es un bot, no una «persona»: D no lo toca (tiene el cupo de bots)
    comprobar(freno("/?muni=X", "203.0.113.200", ua=NAV + " Googlebot/2.1") is None, "D frena a un bot con nombre")
    # Con nombre de navegador desde las redes de Google sin DNS de Google: se pregunta y se frena
    r = freno("/?muni=X", "66.249.70.9")
    comprobar(r is not None and CONSULTAS == ["66.249.70.9"], f"red de Google sin DNS de Google: {r and r[0]} {CONSULTAS}")
    # Tope de consultas por hora
    app._FRENO_FICHAS_DNS_HORA, antes = 2, len(CONSULTAS)
    nueva_hora()
    for i in range(3):
        freno("/?muni=X", f"192.0.2.{200 + i}")                # llena el tope de fichas de la nueva hora
    for i in range(5):
        freno("/?muni=X", f"66.249.71.{10 + i}")
    comprobar(len(CONSULTAS) - antes == 2, f"tope de DNS: {len(CONSULTAS) - antes} consultas, esperaba 2")

    # ── Nueva hora: vuelve a haber sitio; nuevo día: se olvidan las IP ──────────────────────────────────────────
    nueva_hora()
    comprobar(freno("/?muni=X", "198.51.100.50") is None, "nueva hora: frena dentro del tope")
    nuevo_dia()
    for i in range(3):
        freno("/?muni=X", f"192.0.2.{220 + i}")
    with app._freno_lock:
        n_dem = len(app._freno_fichas_estado["demostradas"])
    comprobar(n_dem == 0, f"nuevo día: quedan {n_dem} IP demostradas en memoria")
    comprobar(freno("/?muni=X", "203.0.113.7") is not None, "nuevo día: la IP demostrada ayer pasa sin comprobar")

    # ── Botón «Ver la ficha» (2-01-2027) ─────────────────────────────────────────────────────────────────────────
    import ipaddress
    app._FRENO_BOTON = True
    HOST = "dinero-publico.com"

    def completa(ruta, ip, ua=NAV, metodo="GET", referer=None, cuerpo=b"", largo=None):
        e = env(ruta, ip, ua, metodo, referer=referer)
        e.update({"HTTP_HOST": HOST, "wsgi.input": io.BytesIO(cuerpo), "CONTENT_LENGTH": str(len(cuerpo) if largo is None else largo)})
        return e

    def pasa(ruta, ip, **kw):
        return app._freno_extractores(completa(ruta, ip, **kw))

    def llenar():
        nuevo_dia()
        for i in range(3):
            comprobar(pasa("/?muni=X", f"192.0.2.{i + 1}") is None, "botón: sale por debajo del tope de la hora")
    en_es = {ip: app._ip_de_espana(ipaddress.ip_address(ip)) for ip in
             ("80.58.61.250", "88.0.0.1", "2a0c:5a80::1", "8.8.8.8", "119.188.3.1", "192.0.2.1", "2001:db8::1", "0.0.0.1", "255.255.255.255")}
    comprobar(en_es["80.58.61.250"] and en_es["88.0.0.1"] and sum(en_es.values()) in (2, 3), f"redes de España: {en_es}")
    comprobar(sum(len(t[0]) for t in app._REDES_ES.values()) > 3000, "faltan redes de España")
    vacias = app._redes_de_espana("no-existe.txt")
    comprobar(vacias == {4: ([], []), 6: ([], [])}, "sin el fichero de redes no arranca bien")
    llenar()
    TXT = {"": ("es", "Ver la ficha"), "/gl": ("gl", "Ver a ficha"), "/ca": ("ca", "Veure la fitxa"), "/eu": ("eu", "Ikusi fitxa")}
    for i, (pre, (lang, boton)) in enumerate(TXT.items()):
        for j, ruta in enumerate(("/?muni=X&provincia=y", "/entidad?id=a:b", "/empresa/B99999990")):
            r = pasa(pre + ruta, f"198.51.100.{10 * i + j}")
            h = r[1].decode("utf-8") if r else ""
            comprobar(r and r[0].startswith("429") and f'lang="{lang}"' in h and f">{boton}</button>" in h and 'method="post"' in h
                      and "comprobar.css" not in h and "refresh" not in h and "muni" not in h and "B9999" not in h and len(h) < 1200,
                      f"botón: {pre}{ruta} -> {r and r[0]} {h[:80]}")
            for palabra in ("robot", "persona", "humano", "sospech", "bloque", "automátic"):
                comprobar(palabra not in h.partition("<body")[2].lower(), f"botón: el texto no es neutro ({palabra})")
        r = pasa(pre + "/informe-gratis?nif=B99999990&provincia=y", f"198.51.100.{10 * i + 5}")
        comprobar(r and (">Jarraitu<" if lang == "eu" else ">Continuar<") in r[1].decode("utf-8"), f"botón: informe en {lang}")
    comprobar(pasa("/informe-gratis", "198.51.100.70") is None and pasa("/informe-gratis?provincia=y", "198.51.100.70") is None,
              "botón: el informe gratis sin empresa no debe pedirlo")
    # Cargar la hoja de estilos o ejecutar la página ya no basta desde fuera de España
    for n, ruta in enumerate(("/static/style.css?v=1", "/static/comprobar.css?n=1", "/api/evento", "/sw.js")):
        pasa(ruta, f"198.51.100.{80 + n}")
        comprobar(pasa("/?muni=X", f"198.51.100.{80 + n}") is not None, f"botón: con {ruta} ya pasa")
        # ...pero quien ya está en la web y pasa de una página a otra, sí
        comprobar(pasa("/?muni=X", f"198.51.100.{80 + n}", referer=f"https://{HOST}/rankings") is None, f"botón: navegando no pasa ({ruta})")
    comprobar(pasa("/?muni=X", "198.51.100.90", referer=f"https://{HOST}/") is not None, "botón: basta con inventar el Referer")
    comprobar(pasa("/?muni=X", "198.51.100.80", referer=f"https://{HOST}.malo.example/") is not None, "botón: Referer parecido")
    # Pulsar: vuelve a la misma dirección y pasa todo el día, en fichas e informe
    ip = "198.51.100.100"
    antes = contado("D_boton_pulsado")
    comprobar(pasa("/gl/?muni=Pi%C3%B1or&provincia=ourense", ip) is not None, "botón: la primera vez no sale")
    res = {}
    cuerpo = b"".join(app.app(completa("/gl/?muni=Pi%C3%B1or&provincia=ourense", ip, metodo="POST", cuerpo=b"ver_ficha=1"),
                              lambda e, c, x=None: res.update(e=e, c=dict(c))))
    comprobar(res["e"].startswith("303") and res["c"].get("Location") == "/gl/?muni=Pi%C3%B1or&provincia=ourense" and cuerpo == b"",
              f"botón: pulsar -> {res}")
    for ruta in ("/gl/?muni=Pi%C3%B1or", "/eu/entidad?id=a:b", "/empresa/B99999990", "/informe-gratis?nif=B99999990"):
        comprobar(pasa(ruta, ip) is None, f"botón: pulsado y sigue saliendo en {ruta}")
    pasa("/?muni=X", ip, metodo="POST", cuerpo=b"ver_ficha=1")
    comprobar(contado("D_boton_pulsado") == antes + 1, "botón: la misma IP se cuenta dos veces")
    r = pasa("/empresa/n-espa\u00c3\u00b1a", "198.51.100.101", metodo="POST", cuerpo=b"ver_ficha=1")
    comprobar(r and dict(r[2])["Location"] == "/empresa/n-espa%C3%B1a", f"botón: dirección con ñ {r}")
    r = pasa("/?muni=X\r\nSet-Cookie:a=b", "198.51.100.102", metodo="POST", cuerpo=b"ver_ficha=1")
    comprobar(r and not re.search(r"[\r\n]", dict(r[2])["Location"]), "botón: salto de línea en la redirección")
    # Otro POST no es el botón y su contenido llega entero a quien lo lea
    e = completa("/?muni=X", "198.51.100.103", metodo="POST", cuerpo=b"otra_cosa=1")
    comprobar(app._freno_extractores(e) is None and e["wsgi.input"].read() == b"otra_cosa=1", "botón: se come otro POST")
    comprobar(pasa("/?muni=X", "198.51.100.103") is not None, "botón: otro POST da paso")
    # España: nunca el botón; se le sigue pidiendo solo la hoja de estilos, y nada en el informe gratis
    h = pasa("/?muni=X", "80.58.61.250")
    comprobar(h and b"comprobar.css" in h[1] and b"ver_ficha" not in h[1], "botón: sale desde España")
    comprobar(pasa("/informe-gratis?nif=B99999990", "80.58.61.250") is None, "botón: informe frenado desde España")
    pasa("/static/comprobar.css?n=1", "80.58.61.250")
    comprobar(pasa("/?muni=X", "80.58.61.250") is None, "botón: España, tras la hoja de estilos, no pasa")
    # Buscadores de IA, redes y buscadores (Referer), y bots, asistentes y vistas previas (nombre): sin botón
    for i, r in enumerate(buenos + ("https://chatgpt.com/", "https://www.perplexity.ai/search/x", "https://claude.ai/", "https://gemini.google.com/",
                                    "https://copilot.microsoft.com/", "https://duckduckgo.com/", "https://es.search.yahoo.com/")):
        comprobar(pasa("/?muni=X", f"203.0.113.{i + 1}", referer=r) is None, f"botón: sale a quien llega de {r}")
    for i, u in enumerate((
            "WhatsApp/2.23.20.0", "WhatsApp/2.2587.9 W", "WhatsApp/2.24.1.1 A",
            "facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)", "facebookcatalog/1.0", "Twitterbot/1.0",
            "meta-externalagent/1.1 (+https://developers.facebook.com/docs/sharing/webmasters/crawler)",
            "meta-externalfetcher/1.1 (+https://developers.facebook.com/docs/sharing/webmasters/crawler)",
            "LinkedInBot/1.0 (compatible; Mozilla/5.0; Apache-HttpClient +http://www.linkedin.com)", "TelegramBot (like TwitterBot)",
            "Slackbot-LinkExpanding 1.0 (+https://api.slack.com/robots)", "Mozilla/5.0 (compatible; Discordbot/2.0; +https://discordapp.com)",
            "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)", "Mozilla/5.0 (compatible; Google-InspectionTool/1.0;)",
            "Mozilla/5.0 (Linux; Android 6.0.1; Nexus 5X) AppleWebKit/537.36 Chrome/142.0 Mobile Safari/537.36 (compatible; GoogleOther)",
            "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)", "Mozilla/5.0 (compatible; BingPreview/1.0b)",
            "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; OAI-SearchBot/1.0; +https://openai.com/searchbot)",
            "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; ChatGPT-User/1.0; +https://openai.com/bot", BOT,
            "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; Perplexity-User/1.0; +https://perplexity.ai/perplexity-user)",
            "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; Claude-User/1.0; +Claude-User@anthropic.com)",
            "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; Claude-SearchBot/1.0; +Claude-SearchBot@anthropic.com)",
            "Mozilla/5.0 AppleWebKit/537.36 (compatible; MistralAI-User/1.0; +https://docs.mistral.ai/robots)",
            "Mozilla/5.0 (compatible; DuckAssistBot/1.0; +http://duckduckgo.com/duckassistbot.html)", "Applebot/0.1")):
        for ruta in ("/?muni=X", "/empresa/B99999990", "/informe-gratis?nif=B99999990"):
            comprobar(pasa(ruta, f"203.0.113.{60 + i}", ua=u) is None, f"botón: sale a {u[:60]} en {ruta}")
    # Google con nombre de navegador: verificado, y también con las consultas de DNS de la hora agotadas
    app._FRENO_FICHAS_DNS_HORA = 200
    comprobar(pasa("/?muni=X", "66.249.66.99") is None, "botón: sale a Google verificado")
    app._FRENO_FICHAS_DNS_HORA = 0
    comprobar(pasa("/?muni=X", "66.249.66.98") is None and pasa("/?muni=X", "40.77.167.5") is None, "botón: Google o Bing con el DNS agotado")
    comprobar(pasa("/?muni=X", "203.0.113.250") is not None, "botón: con el DNS agotado pasa cualquiera")
    app._FRENO_FICHAS_DNS_HORA = 200
    # Medir: no sale; otro día: se olvida quién lo pulsó; FRENO_BOTON=0: la comprobación automática de antes
    app._FRENO_FICHAS_MODO = "medir"
    comprobar(pasa("/?muni=X", "198.51.100.110") is None, "botón: sale en modo medir")
    app._FRENO_FICHAS_MODO = "frenar"
    llenar()
    comprobar(pasa("/?muni=X", ip) is not None, "botón: pulsado ayer y hoy pasa")
    app._FRENO_BOTON = False
    h = pasa("/?muni=X", "198.51.100.111")
    comprobar(h and b"comprobar.css" in h[1] and pasa("/informe-gratis?nif=B99999990", "198.51.100.111") is None, "FRENO_BOTON=0 no lo quita")
    app._FRENO_BOTON = True

    # ── Apagado ──────────────────────────────────────────────────────────────────────────────────────────────────
    app._FRENO_FICHAS_HORA = 0
    for i in range(10):
        comprobar(freno("/?muni=X", f"198.51.100.{120 + i}") is None, "apagado: frena")

    # ── Panel y diagnóstico ──────────────────────────────────────────────────────────────────────────────────────
    filas = [("2026-12-11", "freno", "D_habria", 7, 0, 0, 0.0), ("2026-12-11", "freno", "D_habria_persona", 2, 0, 0, 0.0)]
    tabla = app._freno_tabla_html(filas, lambda t, cab, fs, nota="": t + "|" + "|".join(cab) + "|" + repr(fs) + "|" + nota,
                                  lambda n: str(n))
    comprobar("D (midiendo): fichas que habría frenado" in tabla and "'7'" in tabla and "FRENO_FICHAS_MODO" in tabla,
              "panel: falta el freno D")
    comprobar("IP que pasaron la comprobación (navegadores, también automáticos)" in tabla and "(personas" not in tabla
              and "son personas" not in tabla and "botón «Ver la ficha»" in tabla, "panel: llama personas a los que pasan la comprobación")
    diag = app._freno_diagnostico()
    comprobar(diag.get("fichas_modo") == "frenar" and "fichas_ip_demostradas_hoy" in diag, f"diagnóstico {diag}")

    # ── Contador de visitas: las rutas de personas con cifras se agrupan ─────────────────────────────────────────
    app._FRENO_FICHAS_HORA = 300
    import time
    with app._visitas_lock:
        app._visitas_pend.clear()
        app._visitas_estado["ultimo_volcado"] = time.time() + 3600      # que no vuelque a la base en medio
    app._visitas_anotar(env("/gl/empresa/B99999990", "192.0.2.77"), "200 OK", [("Content-Type", "text/html"),
                                                                            ("Content-Length", "10")], None, 0.0)
    with app._visitas_lock:
        rutas = {n for (d, c, n) in app._visitas_pend if c == "ruta_persona"}
    comprobar(rutas == {"/gl/empresa/*"}, f"rutas de personas {rutas}")

    print(f"{bien[0]} bien, {len(mal)} mal")
    for m in mal:
        print("  MAL:", m)
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
