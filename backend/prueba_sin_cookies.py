# encoding: utf-8
"""Prueba SIN RED de que la web no usa cookies de análisis ni de publicidad (29-12-2026, encargo de César): ninguna página
carga Google Analytics, AdSense ni el aviso de cookies, ninguna respuesta pública pone cookies, la única cookie es la de la
sesión del panel, el aviso legal lo dice en los cuatro idiomas y el contador propio de visitas sigue contando igual.

    python backend/prueba_sin_cookies.py      (proceso pesado: importa la web; de uno en uno)
"""
import io
import os
import re
import sys
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
PROHIBIDO = re.compile(r"googletagmanager|google-analytics|\bgtag\b|G-86Q210M1DC|adsbygoogle|googlesyndication|doubleclick|fundingchoices"
                       r"|__tcfapi|cookie-banner|cookie-aceptar|cookie-preferencias|Preferencias de cookies|Google Analytics|AdSense")
RUTAS = ("/", "/aviso-legal", "/convocatorias", "/rankings", "/casos", "/metodologia", "/quien-soy", "/sueldos-concejales",
         "/fondos-ue", "/entidades", "/informe-gratis", "/guias/contrato-menor", "/alertas", "/no-existe-esta-pagina",
         "/?muni=Burgos&provincia=burgos")
mal, bien = [], [0]


def comprobar(cond, texto):
    if cond:
        bien[0] += 1
    else:
        mal.append(texto)


def main():
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="sin_cookies_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", I18N_PUBLICADOS="gl,ca,eu", DINERO_HILOS_EN_POST_FORK="1",
                      INFORME_GRATIS_ACTIVO="1", GOOGLE_SITE_VERIFICATION="codigo-de-prueba", FRENO_AUTOMATICOS="0")
    import app

    def pide(ruta, metodo="GET", cuerpo=b""):
        ruta_sin_q, _, query = ruta.partition("?")
        env = {"REQUEST_METHOD": metodo, "PATH_INFO": ruta_sin_q, "QUERY_STRING": query, "HTTP_USER_AGENT": UA,
               "HTTP_X_FORWARDED_FOR": "192.0.2.10", "HTTP_ACCEPT_LANGUAGE": "es", "CONTENT_LENGTH": str(len(cuerpo)),
               "wsgi.input": io.BytesIO(cuerpo)}
        r = []
        b = b"".join(app.app(env, lambda s, h, e=None: r.append((s[:3], h))))
        return r[0][0], r[0][1], b.decode("utf-8", "replace")

    for lang in ("", "/gl", "/ca", "/eu"):
        for ruta in RUTAS if not lang else ("/", "/aviso-legal", "/convocatorias"):
            code, cab, t = pide(lang + ruta)
            sin_borrado = t.replace(app._BORRAR_COOKIES_VIEJAS_JS, "")
            comprobar(code in ("200", "301", "302", "404"), f"{lang}{ruta}: {code}")
            comprobar(not PROHIBIDO.search(sin_borrado), f"{lang}{ruta}: queda {PROHIBIDO.findall(sin_borrado)[:3]}")
            comprobar("document.cookie" not in sin_borrado, f"{lang}{ruta}: la página toca las cookies")
            comprobar(not any(k.lower() == "set-cookie" for k, _v in cab), f"{lang}{ruta}: la respuesta pone una cookie")
            fuera = {h for h in re.findall(r"<(?:script|iframe|img)[^>]+src=\"https?://([^/\"]+)", t) if h != "dinero-publico.com"}
            comprobar(not fuera, f"{lang}{ruta}: carga programas o imágenes de {fuera}")
    comprobar("_BORRAR_COOKIES_VIEJAS_JS" not in pide("/")[2] and "/^(_ga|" in pide("/")[2], "se borran las cookies viejas de Google")
    with open(app.__file__, encoding="utf-8") as f:
        codigo = f.read()
    comprobar(set(re.findall(r'"Set-Cookie": f?"(\w+)=', codigo)) == {"dp_rev"}, "la única cookie que pone la web es la del panel")
    comprobar(codigo.count("Path=/admin/revision; Max-Age") == 2, "y solo en /admin/revision")

    for lang, texto in (("", "Esta web no usa cookies de análisis ni de publicidad; solo una cookie técnica para la sesión del administrador."),
                        ("/gl", "Esta web non usa cookies de análise nin de publicidade"), ("/ca", "Aquest web no fa servir galetes d'anàlisi"),
                        ("/eu", "Webgune honek ez du analisi- edo publizitate-cookierik")):
        t = pide(lang + "/aviso-legal")[2].replace("&#x27;", "'").replace("&#39;", "'")
        comprobar(texto in t and 'id="cookies"' in t, f"aviso legal {lang or '/es'}")
        comprobar(not lang or "Por eso no te pedimos permiso" not in t, f"aviso legal {lang}: traducido entero")
    comprobar('content="codigo-de-prueba"' in pide("/")[2], "la etiqueta de Google Search Console sigue saliendo")
    code, _cab, t = pide("/ads.txt")
    comprobar(code == "404" and "pub-" not in t, f"/ads.txt ya no existe ({code})")
    comprobar("7682507700250366" not in codigo and not app._ad_banner_html(), "sin el código de cliente de AdSense ni anuncios")

    # el contador propio no dependía de nada de esto
    app._visitas_volcar()
    t = pide("/")[2]
    comprobar("dpEvento(dpAuto ? 'vista_auto' : 'vista');" in t and "function dpGesto(" in t, "la página sigue avisando de la vista y del primer gesto")
    for ev in (b"vista", b"gesto"):
        comprobar(pide("/api/evento", "POST", ev)[0] == "204", f"{ev}: 204")
    app._visitas_volcar()
    with app._db_lock:
        n = dict(app._db.execute("SELECT nombre, peticiones FROM visitas_dia WHERE clase='evento'").fetchall())
        js = app._db.execute("SELECT count(*) FROM visitas_huellas WHERE js=1").fetchone()[0]
    comprobar(n.get("vista_js") == 1 and n.get("gesto") == 1 and js == 1, f"visitante con JavaScript, contado ({n}, {js})")

    print(f"{bien[0]} comprobaciones bien, {len(mal)} mal")
    for m in mal:
        print("  MAL:", m)
    if not mal:
        print("TODO BIEN")
    sys.exit(1 if mal else 0)


if __name__ == "__main__":
    main()
