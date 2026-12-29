# encoding: utf-8
"""Panel de visitas, 18-12-2026 (encargo de César):
  5. cada página con JavaScript avisa «vista» por /api/evento: el panel cuenta aparte los visitantes que ejecutan la
     página (personas, casi seguro) y las señales de navegador de las páginas de «personas»;
  6. el aviso «app» de la app instalada sale ANTES de la salida temprana del script (antes nunca se mandaba);
  7. los robots de vista previa (facebookexternalhit y compañía) reciben solo el <head> de la página.

    python backend/prueba_visitas_18_12.py   (proceso pesado: importa la web; de uno en uno)

Sin red, base vacía en una carpeta temporal, IP de documentación (192.0.2.x, 198.51.100.x).
"""
import datetime as dt
import gzip
import io
import os
import re
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
import threading

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

CHROME = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
FACEBOOK = "facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)"
CABECERAS_NAVEGADOR = {"HTTP_ACCEPT_LANGUAGE": "es-ES,es;q=0.9", "HTTP_SEC_FETCH_MODE": "navigate",
                       "HTTP_SEC_CH_UA": '"Chromium";v="131"', "HTTP_REFERER": "https://www.google.com/"}


def main():
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="visitas_18_12_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9")
    os.environ["FRENO_AUTOMATICOS"] = "0"   # sus peticiones son un Chrome sin cabeceras: el freno E se prueba aparte
    import app
    for hilo in threading.enumerate():
        if hilo.name == "carga-place-menores":
            hilo.join(timeout=1800)
    mal = []

    def pedir(path, ua, ip, metodo="GET", cuerpo=b"", gz=False, **extra):
        env = {"REQUEST_METHOD": metodo, "PATH_INFO": path, "QUERY_STRING": "", "HTTP_USER_AGENT": ua,
               "HTTP_X_FORWARDED_FOR": ip, "CONTENT_LENGTH": str(len(cuerpo)), "wsgi.input": io.BytesIO(cuerpo)}
        if gz:
            env["HTTP_ACCEPT_ENCODING"] = "gzip"
        env.update(extra)
        estado, cab = [], {}

        def sr(s, h, e=None):
            estado.append(s)
            cab.update(h)
        partes = app.app(env, sr)
        datos = b"".join(partes)
        if hasattr(partes, "close"):
            partes.close()
        return estado[0][:3], cab, datos

    def contados(clase, nombre=None):
        # lo pendiente en memoria más lo que el volcado en segundo plano ya ha pasado a la base
        with app._visitas_lock:
            mem = sum(v[0] for (d, c, n), v in app._visitas_pend.items() if c == clase and (nombre is None or n == nombre))
        with app._db_lock:
            try:
                base = app._db.execute("SELECT COALESCE(SUM(peticiones), 0) FROM visitas_dia WHERE clase=? AND "
                                       "(? IS NULL OR nombre=?)", (clase, nombre, nombre)).fetchone()[0]
            except Exception:
                base = 0
        return mem + base

    # 6. El script de la plantilla: «vista» y «app» antes de la salida temprana de la app instalada.
    code, cab, html_ = pedir("/aviso-legal", CHROME, "192.0.2.10", **CABECERAS_NAVEGADOR)
    html_ = html_.decode("utf-8")
    if code != "200":
        mal.append(f"/aviso-legal da {code}")
    # 19-12-2026: el aviso es dpEvento(dpAuto ? 'vista_auto' : 'vista') (navegadores automáticos aparte)
    m_vista = re.search(r"dpEvento\([^)]*'vista'\)", html_)
    i_vista, i_app = (m_vista.start() if m_vista else -1), html_.find("dpEvento('app')")
    i_salida = html_.find("return;  // ya instalada")
    if not (0 <= i_vista < i_salida and 0 <= i_app < i_salida):
        mal.append(f"avisos «vista»/«app» no van antes de la salida de la app instalada ({i_vista}, {i_app}, {i_salida})")
    if html_.count("function dpEvento(") != 1:
        mal.append("dpEvento definida más de una vez o ninguna")
    if "dpEvento('instalacion')" not in html_:
        mal.append("falta el aviso de instalación")

    # 5a. Señales de navegador: una página con todas, otra de un «Chrome» sin Sec-Fetch ni Sec-CH-UA ni idioma.
    pedir("/aviso-legal", CHROME, "198.51.100.20")
    s = {n: contados("senal_persona", n) for n in ("paginas", "todas_las_senales", "con_alguna_falta", "sin_sec_fetch",
                                                    "sin_accept_language", "chrome_sin_client_hints", "sin_referer")}
    esperado = {"paginas": 2, "todas_las_senales": 1, "con_alguna_falta": 1, "sin_sec_fetch": 1,
                "sin_accept_language": 1, "chrome_sin_client_hints": 1, "sin_referer": 1}
    if s != esperado:
        mal.append(f"señales: {s}, esperaba {esperado}")
    if contados("hora_persona") != 2:
        mal.append(f"páginas por hora: {contados('hora_persona')}, esperaba 2")
    pedir("/aviso-legal", "curl/8.0", "198.51.100.30")
    if contados("senal_persona", "paginas") != 2:
        mal.append("un programa que no se hace pasar por navegador cuenta en las señales")

    # 5b. Aviso «vista»: cuenta como evento y marca la huella del visitante con js=1.
    for _ in range(3):
        if pedir("/api/evento", CHROME, "192.0.2.10", "POST", b"vista")[0] != "204":
            mal.append("POST /api/evento vista no da 204")
    if contados("evento", "vista_js") != 3:
        mal.append(f"eventos vista_js: {contados('evento', 'vista_js')}, esperaba 3")
    pedir("/api/evento", CHROME, "192.0.2.10", "POST", b"app")
    app._visitas_volcar()
    semana = app._visitas_semana()
    with app._db_lock:
        huellas = app._db.execute("SELECT app, js FROM visitas_huellas WHERE semana=?", (semana,)).fetchall()
        en_base = " ".join(str(f) for f in app._db.execute("SELECT * FROM visitas_dia").fetchall())
        en_base += " ".join(str(f) for f in app._db.execute("SELECT * FROM visitas_huellas").fetchall())
    if sorted(huellas) != [(0, 0), (1, 1)]:
        mal.append(f"huellas (app, js): {sorted(huellas)}, esperaba una con JS y app y otra sin")
    for ip in ("192.0.2.10", "198.51.100.20", "198.51.100.30"):
        if ip in en_base:
            mal.append(f"la IP {ip} ha llegado a la base")
    _c, _h, cuerpo = app._visitas_pagina({}, autorizado=True)
    panel = cuerpo.decode("utf-8") if isinstance(cuerpo, bytes) else cuerpo
    for texto in ("Visitantes con JavaScript (personas y programas)", "Únicos con JavaScript",
                  "Señales de navegador en las páginas de «personas»", "Páginas de «personas» por hora"):
        if texto not in panel:
            mal.append(f"el panel no enseña «{texto}»")

    # 5c. Días ya cerrados: el volcado deja la cifra de visitantes con JS del día.
    ayer = (app._ahora_madrid() - dt.timedelta(days=1)).strftime("%Y-%m-%d")
    with app._db_lock:
        app._db.execute("INSERT OR REPLACE INTO visitas_huellas (semana, huella, dias, app, js) VALUES (?,?,?,?,?)",
                        (semana, "huella-de-prueba-1", ayer, 0, 1))
        app._db.execute("INSERT OR REPLACE INTO visitas_huellas (semana, huella, dias, app, js) VALUES (?,?,?,?,?)",
                        (semana, "huella-de-prueba-2", ayer, 0, 0))
        app._db.commit()
    app._visitas_estado["dia_cerrado"] = None      # el cierre de días va una vez al día
    app._visitas_volcar()
    with app._db_lock:
        f = dict(app._db.execute("SELECT nombre, peticiones FROM visitas_dia WHERE dia=? AND clase='visitantes'",
                                 (ayer,)).fetchall())
    if f.get("personas") != 2 or f.get("con_js") != 1:
        mal.append(f"volcado de ayer: {f}, esperaba personas 2 y con_js 1")

    # 7. Vista previa: solo el <head>, con y sin gzip; un navegador recibe la página entera.
    for gz in (False, True):
        code, cab, cuerpo = pedir("/aviso-legal", FACEBOOK, "192.0.2.40", gz=gz)
        crudo = gzip.decompress(cuerpo) if cab.get("Content-Encoding") == "gzip" else cuerpo
        texto = crudo.decode("utf-8")
        if code != "200" or not texto.endswith("</head><body></body></html>"):
            mal.append(f"vista previa (gzip={gz}): no es solo el <head> ({code}, {texto[-60:]!r})")
        if 'property="og:title"' not in texto or "<title>" not in texto:
            mal.append(f"vista previa (gzip={gz}): faltan el título o las etiquetas og:")
        if cab.get("Content-Length") != str(len(cuerpo)):
            mal.append(f"vista previa (gzip={gz}): Content-Length {cab.get('Content-Length')} y el cuerpo mide {len(cuerpo)}")
        if len(crudo) > len(html_) / 2:
            mal.append(f"vista previa (gzip={gz}): {len(crudo)} bytes, casi como la página entera ({len(html_)})")
    _c, _h, entera = pedir("/aviso-legal", CHROME, "192.0.2.41", **CABECERAS_NAVEGADOR)
    if b"</footer>" not in entera and b"<footer" not in entera:
        mal.append("un navegador ya no recibe la página entera")
    code, cab, img = pedir("/favicon.ico", FACEBOOK, "192.0.2.40")
    if app._PREVIEWS_ESTADO["ligeras"] != 2:
        mal.append(f"páginas ligeras servidas: {app._PREVIEWS_ESTADO['ligeras']}, esperaba 2 (la imagen no cuenta)")
    for ua in ("meta-externalagent/1.1", "Mozilla/5.0 (compatible; Googlebot/2.1)", "PerplexityBot/1.0"):
        if app._RE_UA_PREVIEW.search(ua):
            mal.append(f"«{ua}» recibiría la versión ligera y no es una vista previa")

    if mal:
        print(f"FALLOS: {len(mal)}")
        for m in mal:
            print("  - " + m)
        return 1
    print("TODO BIEN: avisos de vista y de la app, señales de navegador y vista previa ligera")
    return 0


if __name__ == "__main__":
    r = main()
    sys.stdout.flush()
    os._exit(r)
