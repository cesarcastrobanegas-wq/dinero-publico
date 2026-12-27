# encoding: utf-8
"""Prueba SIN RED del informe gratis de contratación pública (/informe-gratis, 09-12-2026):
  - apagado (sin INFORME_GRATIS_ACTIVO=1): 404, no guarda, no crea el fichero, sin enlaces y sin apartado legal;
  - encendido: el formulario en los 4 idiomas, con las dos casillas separadas y sin marcar, campo trampa, sin precios;
    enlaces en la portada, el pie y la ficha de empresa; apartado en la política de privacidad;
  - errores (sin privacidad, correo, CPV, sin sector ni CPV): 400 y no se guarda nada;
  - un envío válido queda PENDIENTE con el texto y la fecha de cada casilla, y solo sale el correo de confirmación
    (con baja de un clic); nada a César hasta confirmar;
  - el campo trampa, el límite por IP y el reenvío antes de 10 minutos no envían nada;
  - confirmar: GET no confirma (solo autoenvía), POST confirma y manda el aviso a César y el «recibido» en el idioma de
    la persona; repetirlo no manda nada más; enlaces con la clave mal: no valen;
  - panel /admin/revision/interesados: sin sesión pide la clave; con ella lista, CSV (sin fórmulas), «informe
    enviado» y borrar (con csrf); /admin/interesados lleva al panel;
  - baja desde el correo (página y List-Unsubscribe): borra la solicitud entera;
  - limpieza: pendientes de 7 días y confirmadas de 12 meses.
Correos de prueba de dominios reservados (example.com), ningún dato de nadie.

    python backend/prueba_informe_gratis.py      (proceso pesado: importa la web; de uno en uno)
"""
import io
import os
import re
import sqlite3
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
mal, bien = [], [0]
IDIOMAS = ("es", "ca", "gl", "eu")


def comprobar(cond, texto):
    if cond:
        bien[0] += 1
    else:
        mal.append(texto)


def main():
    data_dir = temporal_pruebas.mkdtemp(prefix="informe_gratis_")
    os.environ.update(DATA_DIR=data_dir, HTTP_PROXY="http://127.0.0.1:9", HTTPS_PROXY="http://127.0.0.1:9",
                      RESEND_API_KEY="re_prueba_sin_red", AVISO_COMENTARIOS_EMAIL="avisos@example.com",
                      ADMIN_TOKEN="clave-de-prueba-informe-gratis", I18N_PUBLICADOS="gl,ca,eu")   # como en Render
    os.environ.pop("INFORME_GRATIS_ACTIVO", None)
    real = sys.stdout
    sys.stdout = io.StringIO()                       # app.py habla mucho al importar
    try:
        import app
    finally:
        sys.stdout = real
    IGRA = app.IGRA
    enviados = []
    app._aviso_comentarios_enviar = lambda payload, api_key, tipo="comentario": enviados.append((payload, tipo)) or (200, "{}")

    def esperar_envios(n, maximo=5):
        fin = time.time() + maximo
        while len(enviados) < n and time.time() < fin:
            time.sleep(0.05)
        time.sleep(0.15)

    def texto(body):
        return body.decode("utf-8") if isinstance(body, bytes) else body

    def get(ruta, qs=None):
        code, h, body = app._route_get_i18n(ruta, qs or {}, gzip_ok=False)
        return code, h, texto(body)

    def post(ruta, ip="192.0.2.10", **campos):
        params = {k: [v] for k, v in campos.items()}
        marca = app._IP_PETICION.set(ip)
        try:
            code, h, body = app._route_post_i18n(ruta, params)
        finally:
            app._IP_PETICION.reset(marca)
        return code, h, texto(body)

    def wsgi(metodo, ruta, query="", cuerpo=b"", cookie=""):
        captura = {}
        environ = {"REQUEST_METHOD": metodo, "PATH_INFO": ruta, "QUERY_STRING": query, "CONTENT_LENGTH": str(len(cuerpo)),
                   "wsgi.input": io.BytesIO(cuerpo), "HTTP_COOKIE": cookie, "wsgi.url_scheme": "http",
                   "REMOTE_ADDR": "192.0.2.50", "HTTP_USER_AGENT": "prueba"}
        partes = app._app_wsgi(environ, lambda estado, cab, exc=None: captura.update(estado=estado, cab=dict(cab)))
        return int(captura["estado"].split()[0]), captura["cab"], b"".join(partes).decode("utf-8", "replace")

    db_ruta = os.path.join(data_dir, "informe_gratis.db")
    app._portada_empresas_datos = lambda: (7, [])     # el bloque verde sale aunque la base de la prueba esté vacía
    validos = dict(nombre="Persona de Prueba", empresa="Construcciones de Prueba SL", correo="Contacto@Example.com",
                   provincia="Murcia", sector="obras", cpv="", comentario="Obras de urbanización", privacidad="si")

    # ── apagado ──────────────────────────────────────────────────────────────────────────────────────────────────
    comprobar(not app.INFORME_GRATIS_ACTIVO, "por defecto está apagado")
    code, _h, _b = get("/informe-gratis")
    comprobar(code == 404, f"apagado: GET da 404 ({code})")
    code, _h, b = post("/informe-gratis", **validos)
    comprobar(not os.path.exists(db_ruta), "apagado: el POST no crea el fichero")
    comprobar(app._informe_gratis_portada_html() == "", "apagado: sin bloque en la portada")
    comprobar("/informe-gratis" not in app._header_html(), "apagado: sin enlace en el menú")
    comprobar("/informe-gratis" not in app._footer_html(), "apagado: sin enlace en el pie")
    comprobar(app._informe_gratis_recuadro_html(desde="empresa") == "", "apagado: sin aviso en la ficha de empresa")
    comprobar('id="informe-gratis"' not in app.render_aviso_legal_html(), "apagado: el aviso legal no cambia")
    comprobar(not enviados, "apagado: no sale ningún correo")
    _c, _h, b = get("/sitemap.xml")
    comprobar("/informe-gratis" not in b, "apagado: fuera del mapa del sitio")
    app.LISTA_ESPERA_ACTIVA = True
    code, h, _b = get("/empresas/piloto")
    comprobar(code == 200 and "Location" not in h, f"apagado: la lista de espera sigue como estaba ({code})")
    app.LISTA_ESPERA_ACTIVA = False

    # ── encendido: formulario y enlaces ──────────────────────────────────────────────────────────────────────────
    app.INFORME_GRATIS_ACTIVO = True
    for lang in IDIOMAS:
        ruta = "/informe-gratis" if lang == "es" else f"/{lang}/informe-gratis"
        code, h, b = get(ruta)
        accion = "/informe-gratis" if lang == "es" else f"/{lang}/informe-gratis"
        comprobar(code == 200 and f'action="{accion}"' in b, f"{lang}: formulario con su action ({code})")
        comprobar("no-store" in h.get("Cache-Control", "") and "noindex" not in h.get("X-Robots-Tag", "")
                  and "noindex" not in b.split("</head>")[0], f"{lang}: sin caché e INDEXABLE (sin noindex)")
        casillas = re.findall(r'<input type="checkbox"[^>]*>', b)
        comprobar(len(casillas) == 2 and not any("checked" in c for c in casillas), f"{lang}: dos casillas sin marcar")
        comprobar('name="privacidad" value="si" required' in b and "required" not in casillas[1],
                  f"{lang}: la 1 obligatoria y la 2 opcional")
        comprobar('name="web"' in b, f"{lang}: campo trampa")
        comprobar("#informe-gratis" in b, f"{lang}: la casilla 1 enlaza la política de privacidad")
        comprobar("texto del" not in b, f"{lang}: la coletilla de lo guardado no se enseña en el formulario")
        for prohibida in ("€", "precio", "Precio", "contrata ", "Contrata ", "plan de pago", "Planes"):
            comprobar(prohibida not in b.split('<div class="static-page">', 1)[-1].split("</form>")[0],
                      f"{lang}: sin «{prohibida}» en el formulario")
        for campo in ("nombre", "empresa", "correo", "provincia", "sector", "cpv", "comentario"):
            comprobar(f'name="{campo}"' in b, f"{lang}: campo {campo}")
        # 13-12-2026: a medida, sin contar cómo se hace por dentro (nada de «a mano»)
        a_medida = {"es": "Hecho a la medida de tu sector y tu provincia", "gl": "Feito á medida do teu sector",
                    "ca": "Fet a la mida del teu sector", "eu": "probintziaren neurrira egina"}[lang]
        comprobar(a_medida in b and ("¿Buscas algo más concreto?" in b) == (lang == "es"),
                  f"{lang}: texto nuevo «a medida»")
        # 26-12-2026: pocos campos a la vista, qué se recibe y cuándo
        a_la_vista = re.sub(r"(?s)<details.*?</details>", "", b.split('<form class="lesp-form"', 1)[1].split("</form>")[0])
        a_la_vista = re.sub(r'(?s)<div class="lesp-trampa".*?</div>', "", a_la_vista)
        comprobar(re.findall(r'<(?:input type="(?:text|email)"|select) name="(\w+)"', a_la_vista) ==
                  ["empresa", "correo", "provincia", "sector"], f"{lang}: solo cuatro campos a la vista")
        comprobar('id="ig-mas"><summary>' in b, f"{lang}: lo opcional, plegado al entrar")
        cuando = {"es": "en 2 o 3 días laborables", "gl": "en 2 ou 3 días laborables", "ca": "en 2 o 3 dies laborables",
                  "eu": "2 edo 3 laneguneko epean"}[lang]
        comprobar(b.index(cuando) < b.index('<form class="lesp-form"'), f"{lang}: cuándo llega, antes del formulario")
        comprobar("autofocus" not in b and "aria-invalid" not in b.split("</style>")[-1], f"{lang}: sin errores al entrar")
        for mano in ("a mano", "a man ", "a mà", "Eskuz", "Preparámolo", "preparamos a"):
            comprobar(mano not in b, f"{lang}: sin «{mano}»")
    _c, _h, b = get("/ca/informe-gratis")
    comprobar("Informe gratuït de contractació pública" in b and "política de privacitat" in b, "ca: traducido")
    _c, _h, b = get("/eu/informe-gratis")
    comprobar("Kontratazio publikoaren doako txostena" in b, "eu: traducido")
    comprobar('href="/informe-gratis"' in app._informe_gratis_portada_html(), "encendido: bloque en la portada")
    comprobar(app._header_html().count('href="/informe-gratis"') == 2, "encendido: enlace en el menú (escritorio y móvil)")
    comprobar('href="/informe-gratis"' in app._footer_html(), "encendido: enlace en el pie")
    comprobar('href="/informe-gratis"' in app._informe_gratis_recuadro_html(desde="empresa"), "encendido: aviso en la ficha de empresa")
    legal = app.render_aviso_legal_html()
    for trozo in ('id="informe-gratis"', "César Castro Banegas", "12 meses", "7 días", "6.1.a", "segunda casilla",
                  "Resend", "aepd.es", "Baja con un clic"):
        comprobar(trozo in legal, f"política de privacidad: «{trozo}»")
    seccion = legal.split('id="informe-gratis"', 1)[-1]
    for trozo in ("Plus Five Five, Inc.", "https://resend.com/legal/dpa", "https://render.com/dpa",
                  "Decisión 2021/914", "Marco de Privacidad de Datos UE-EE. UU.", "Render (Estados Unidos)"):
        comprobar(trozo in seccion, f"política: encargados con su garantía «{trozo}»")
    comprobar("Resend, Inc." not in legal, "política: ya no dice «Resend, Inc.»")
    app.ALERTAS_ACTIVAS = True
    alertas = app.render_aviso_legal_html().split('id="alertas"', 1)[-1].split('id="informe-gratis"', 1)[0]
    app.ALERTAS_ACTIVAS = False
    comprobar("https://resend.com/legal/dpa" in alertas and "https://render.com/dpa" in alertas,
              "apartado de alertas: Resend y Render con su garantía y enlace")
    legal_ca = app._alertas_en_idioma("ca", app.render_aviso_legal_html)
    comprobar("Marc de Privacitat de Dades" in legal_ca and "clàusules contractuals tipus" in legal_ca, "política en catalán: encargados traducidos")
    _c, _h, b = get("/sitemap.xml")
    comprobar("/informe-gratis</loc>" in b, "encendido: en el mapa del sitio")
    comprobar("/ca/informe-gratis" in b and "/eu/informe-gratis" in b, "encendido: en el mapa con sus idiomas")
    code, h, _b = get("/empresas/piloto")
    comprobar(code == 302 and h.get("Location") == "/informe-gratis", f"lista de espera: GET lleva a /informe-gratis ({code})")
    code, h, _b = get("/ca/empresas/piloto")
    comprobar(code == 302 and h.get("Location") == "/ca/informe-gratis", f"lista de espera en catalán ({h.get('Location')})")
    code, h, _b = post("/empresas/piloto", empresa="Prueba SL", sector="obras", provincia="Murcia",
                       correo="piloto@example.com", consentimiento="si")
    comprobar(code == 303 and h.get("Location") == "/informe-gratis" and
              not os.path.exists(os.path.join(data_dir, "lista_espera.db")), "lista de espera: POST lleva al nuevo sin guardar")
    _c, _h, b = get("/informe-gratis/revisa")
    comprobar("noindex" in _h.get("X-Robots-Tag", ""), "revisa: sigue con noindex")

    # ── errores: 400 y nada guardado ─────────────────────────────────────────────────────────────────────────────
    for cambio, que in ((dict(privacidad=""), "sin la casilla de privacidad"), (dict(correo="no-es-correo"), "correo"),
                        (dict(cpv="12ab"), "CPV mal escrito"), (dict(sector="", cpv=""), "ni sector ni CPV"),
                        (dict(sector="inventado"), "sector que no existe"), (dict(provincia="Narnia"), "provincia"),
                        (dict(empresa=""), "sin empresa")):
        code, _h, b = post("/informe-gratis", ip="192.0.2.99", **dict(validos, **cambio))
        comprobar(code == 400 and "lesp-error" in b, f"error ({que}): 400 con el aviso ({code})")
        comprobar(b.count(' autofocus') == 1 and b.count('aria-invalid="true"') == 1 and b.count('id="ig-e-') == 1,
                  f"error ({que}): marcado y con el foco solo el campo que falla")
        # lo que la persona ya había escrito o marcado no se pierde
        if "correo" not in cambio:
            comprobar('value="Contacto@Example.com"' in b or 'value="contacto@example.com"' in b, f"error ({que}): el correo sigue puesto")
        casilla = re.search(r'<input type="checkbox" name="privacidad"[^>]*>', b).group(0)
        comprobar(("checked" in casilla) == ("privacidad" not in cambio), f"error ({que}): la casilla como la dejó")
    n = sqlite3.connect(db_ruta).execute("SELECT count(*) FROM solicitudes").fetchone()[0] if os.path.exists(db_ruta) else 0
    comprobar(n == 0 and not enviados, f"errores: nada guardado ni enviado ({n})")
    code, _h, b = post("/informe-gratis", ip="192.0.2.99", **dict(validos, sector="", cpv="45233000"))
    comprobar(code == 303, f"solo con CPV vale ({code})")
    esperar_envios(1)
    # 26-12-2026: el nombre es opcional; el correo saluda sin él y el aviso a César pone un guion
    code, _h, b = post("/informe-gratis", ip="192.0.2.98", **dict(validos, nombre="", correo="sin-nombre@example.com"))
    comprobar(code == 303, f"sin nombre vale ({code})")
    esperar_envios(2)
    comprobar(len(enviados) == 2 and enviados[-1][0]["text"].startswith("Hola:"), "sin nombre: el correo empieza por «Hola:»")
    sol = app._informe_gratis_almacen()._solicitud(sqlite3.connect(db_ruta).execute("SELECT max(id) FROM solicitudes").fetchone()[0])
    comprobar("Nombre: —" in app._informe_gratis_correo_aviso(dict(sol, confirmado=time.time()))["text"], "sin nombre: aviso con guion")
    sqlite3.connect(db_ruta).execute("DELETE FROM solicitudes").connection.commit()
    enviados.clear()

    # ── envío válido (en catalán): pendiente y solo el correo de confirmación ────────────────────────────────────
    code, h, _b = post("/ca/informe-gratis", **validos)
    comprobar(code == 303 and h.get("Location") == "/ca/informe-gratis/revisa", f"válido: a la página de revisa ({code}, {h.get('Location')})")
    _c, _h, b = get("/ca/informe-gratis/revisa")
    comprobar(_c == 200 and "«Correu no desitjat»" in b and "«Promocions»" in b and "«Altres»" in b, "revisa: en catalán")
    comprobar(not os.path.exists(os.path.join(BASE_DIR, "informe_gratis.db")), "nada en la carpeta del repositorio")
    con = sqlite3.connect(db_ruta)
    fila = con.execute("SELECT id, nombre, empresa, correo, provincia, sector, cpv, comentario, idioma, estado, "
                       "privacidad_texto, privacidad_ts, aviso_servicio, aviso_texto, aviso_ts FROM solicitudes").fetchall()
    comprobar(len(fila) == 1, f"válido: una fila ({len(fila)})")
    sid, nombre, empresa, correo, prov, sector, cpv, coment, idioma, estado, ptxt, pts, aviso, atxt, ats = fila[0]
    comprobar((nombre, empresa, correo, prov, sector, coment, idioma, estado) ==
              ("Persona de Prueba", "Construcciones de Prueba SL", "contacto@example.com", "Murcia", "obras",
               "Obras de urbanización", "ca", "pendiente"), f"válido: datos guardados ({fila[0][:10]})")
    comprobar(ptxt.startswith("He llegit i accepto la política de privacitat.") and IGRA.TEXTO_VERSION in ptxt
              and "<" not in ptxt and pts, f"casilla 1: texto exacto y fecha ({ptxt})")
    comprobar(aviso == 0 and atxt is None and ats is None, "casilla 2 sin marcar: nada guardado de ella")
    esperar_envios(1)
    comprobar(len(enviados) == 1, f"válido: solo un correo ({len(enviados)})")
    payload, tipo = enviados[0]
    comprobar(tipo == "informe-gratis-confirmacion" and payload["to"] == ["contacto@example.com"], "confirmación: tipo y destino")
    comprobar(payload["subject"].startswith("Confirma el teu correu"), f"confirmación en catalán ({payload['subject']})")
    enlace = re.search(r"https?://\S+/ca/informe-gratis/confirmar\?s=(\d+)&k=([0-9a-f]+)", payload["text"])
    comprobar(bool(enlace), "confirmación: enlace firmado en el idioma de la persona")
    comprobar("/informe-gratis/baja?s=" in payload["text"] and "List-Unsubscribe" in payload["headers"]
              and payload["headers"].get("List-Unsubscribe-Post") == "List-Unsubscribe=One-Click", "confirmación: baja de un clic")
    comprobar("avisos@example.com" not in str(payload), "confirmación: nada a César todavía")

    # repetida antes de 10 minutos: no se reenvía; trampa: ni guarda ni envía
    code, _h, _b = post("/ca/informe-gratis", **dict(validos, comentario="otra vez"))
    time.sleep(0.3)
    comprobar(code == 303 and len(enviados) == 1, "repetida antes de 10 min: no se reenvía")
    comprobar(con.execute("SELECT count(*), max(comentario) FROM solicitudes").fetchone() == (1, "otra vez"),
              "repetida: actualiza la misma fila")
    code, _h, _b = post("/informe-gratis", ip="192.0.2.77", **dict(validos, correo="robot@example.com", web="http://spam.example.com"))
    time.sleep(0.3)
    comprobar(code == 303 and len(enviados) == 1 and con.execute("SELECT count(*) FROM solicitudes").fetchone()[0] == 1,
              "trampa: ni se guarda ni se envía")

    # casilla 2 marcada: se guarda su texto y su fecha
    code, _h, _b = post("/informe-gratis", ip="192.0.2.11", **dict(validos, correo="otra@example.com", aviso_servicio="si"))
    esperar_envios(2)
    f2 = con.execute("SELECT aviso_servicio, aviso_texto, aviso_ts FROM solicitudes WHERE correo='otra@example.com'").fetchone()
    comprobar(f2 and f2[0] == 1 and f2[1].startswith("Quiero recibir un aviso cuando el servicio") and f2[2],
              f"casilla 2: texto exacto y fecha ({f2})")

    # límite por IP: la sexta de la misma IP en una hora no se guarda
    antes = con.execute("SELECT count(*) FROM solicitudes").fetchone()[0]
    for i in range(IGRA.ALTAS_MAX_IP_HORA + 1):
        code, _h, b = post("/informe-gratis", ip="198.51.100.7", **dict(validos, correo=f"ip{i}@example.com"))
    comprobar(code == 429 and "Prueba dentro de una hora" in b and 'value="Construcciones de Prueba SL"' in b,
              f"límite por IP: se dice que no se ha recogido, sin perder lo escrito ({code})")
    despues = con.execute("SELECT count(*) FROM solicitudes").fetchone()[0]
    comprobar(despues - antes == IGRA.ALTAS_MAX_IP_HORA, f"límite por IP: {despues - antes} guardadas de {IGRA.ALTAS_MAX_IP_HORA + 1}")
    esperar_envios(2 + IGRA.ALTAS_MAX_IP_HORA)
    comprobar(len(enviados) == 2 + IGRA.ALTAS_MAX_IP_HORA, f"límite por IP: correos ({len(enviados)})")
    comprobar("198.51.100" not in open(db_ruta, "rb").read().decode("latin-1"), "la IP no se guarda en el fichero")

    # ── confirmar ────────────────────────────────────────────────────────────────────────────────────────────────
    s_id, firma = enlace.group(1), enlace.group(2)
    code, _h, b = get("/ca/informe-gratis/confirmar", {"s": [s_id], "k": ["0" * 32]})
    comprobar("no és vàlid" in b or "no es válido" in b, "confirmar con la clave mal: no vale")
    code, h, b = get("/ca/informe-gratis/confirmar", {"s": [s_id], "k": [firma]})
    comprobar(code == 200 and 'id="auto"' in b and "noindex" in h.get("X-Robots-Tag", ""), "confirmar (GET): se autoenvía")
    comprobar(con.execute("SELECT estado FROM solicitudes WHERE id=?", (s_id,)).fetchone()[0] == "pendiente",
              "el GET no confirma (los programas de correo abren los enlaces)")
    n_antes = len(enviados)
    code, _h, b = post("/ca/informe-gratis/confirmar", s=s_id, k=firma)
    esperar_envios(n_antes + 2)
    comprobar(code == 200 and con.execute("SELECT estado FROM solicitudes WHERE id=?", (s_id,)).fetchone()[0] == "confirmada",
              "confirmar (POST): confirmada")
    nuevos = enviados[n_antes:]
    tipos = sorted(t for _p, t in nuevos)
    comprobar(tipos == ["informe-gratis-aviso", "informe-gratis-recibido"], f"al confirmar: aviso y recibido ({tipos})")
    for p_, t_ in nuevos:
        if t_ == "informe-gratis-aviso":
            comprobar(p_["to"] == ["avisos@example.com"] and p_["reply_to"] == "contacto@example.com", "aviso: a César, responder a la persona")
            for trozo in ("Persona de Prueba", "Construcciones de Prueba SL", "contacto@example.com", "Murcia",
                          "Obras y construcción", "otra vez", "Casilla 1", "He llegit i accepto", "Casilla 2 (aviso del servicio): no"):
                comprobar(trozo in p_["text"], f"aviso: «{trozo}»")
        else:
            comprobar(p_["to"] == ["contacto@example.com"] and p_["subject"] == "Hem rebut la teva sol·licitud d'informe",
                      f"recibido: a la persona y en catalán ({p_['subject']})")
            comprobar("List-Unsubscribe" in p_["headers"] and "/informe-gratis/baja?s=" in p_["text"], "recibido: baja de un clic")
    code, _h, _b = post("/informe-gratis/confirmar", s=s_id, k=firma)
    time.sleep(0.3)
    comprobar(code == 200 and len(enviados) == n_antes + 2, "confirmar dos veces: no se repiten los correos")

    # ── panel ────────────────────────────────────────────────────────────────────────────────────────────────────
    code, h, b = wsgi("GET", "/admin/interesados")
    comprobar(code == 303 and h.get("Location") == "/admin/revision/interesados", f"/admin/interesados lleva al panel ({code})")
    code, _h, b = wsgi("GET", "/admin/revision/interesados")
    comprobar("Revisión interna" in b and "contacto@example.com" not in b, "panel sin sesión: pide la clave")
    code, _h, b = wsgi("GET", "/admin/revision/interesados.csv")
    comprobar("contacto@example.com" not in b, "CSV sin sesión: nada")
    cookie_val = app._revision_cookie_nueva()
    cookie = f"dp_rev={cookie_val}"
    code, h, b = wsgi("GET", "/admin/revision/interesados", cookie=cookie)
    comprobar(code == 200 and "contacto@example.com" in b and "Marcar informe enviado" in b and "Exportar CSV" in b,
              f"panel con sesión: lista ({code})")
    comprobar("noindex" in h.get("X-Robots-Tag", "") and h.get("Cache-Control") == "no-store", "panel: noindex y sin caché")
    # una empresa con forma de fórmula, para el CSV
    post("/informe-gratis", ip="192.0.2.12", **dict(validos, correo="formula@example.com", empresa="=HYPERLINK(\"x\")"))
    code, h, b = wsgi("GET", "/admin/revision/interesados.csv", cookie=cookie)
    comprobar(code == 200 and h.get("Content-Type", "").startswith("text/csv") and "attachment" in h.get("Content-Disposition", ""),
              f"CSV: descarga ({code})")
    comprobar(b.startswith("﻿") and "privacidad_texto" in b and "He llegit i accepto" in b and "contacto@example.com" in b,
              "CSV: cabecera, textos de consentimiento y datos")
    comprobar('"\'=HYPERLINK' in b and '"=HYPERLINK' not in b, "CSV: sin fórmulas")
    csrf = app._revision_csrf(cookie_val)
    code, _h, _b = wsgi("POST", "/admin/revision/interesados/accion", cuerpo=f"s={s_id}&accion=enviado".encode(), cookie=cookie)
    comprobar(code == 403, f"acción sin csrf: 403 ({code})")
    code, h, _b = wsgi("POST", "/admin/revision/interesados/accion", cuerpo=f"s={s_id}&accion=enviado&csrf={csrf}".encode(), cookie=cookie)
    comprobar(code == 303 and "hecho=enviado" in h.get("Location", ""), f"marcar enviado ({code}, {h.get('Location')})")
    comprobar(con.execute("SELECT informe_enviado FROM solicitudes WHERE id=?", (s_id,)).fetchone()[0], "enviado: fecha guardada")
    wsgi("POST", "/admin/revision/interesados/accion", cuerpo=f"s={s_id}&accion=no_enviado&csrf={csrf}".encode(), cookie=cookie)
    comprobar(con.execute("SELECT informe_enviado FROM solicitudes WHERE id=?", (s_id,)).fetchone()[0] is None, "quitar «enviado»")
    _c, _h, b = wsgi("GET", "/admin/revision", cookie=cookie)
    comprobar("/admin/revision/interesados" in b, "la cola de revisión enlaza el panel")
    fid = con.execute("SELECT id FROM solicitudes WHERE correo='formula@example.com'").fetchone()[0]
    code, h, _b = wsgi("POST", "/admin/revision/interesados/accion", cuerpo=f"s={fid}&accion=borrar&csrf={csrf}".encode(), cookie=cookie)
    comprobar("hecho=borrado" in h.get("Location", "") and
              con.execute("SELECT count(*) FROM solicitudes WHERE id=?", (fid,)).fetchone()[0] == 0, "borrar a petición")

    # ── baja desde el correo ─────────────────────────────────────────────────────────────────────────────────────
    alm = app._informe_gratis_almacen()
    k_baja = alm.firma("baja", int(s_id))
    code, _h, b = get("/informe-gratis/baja", {"s": [s_id], "k": [k_baja]})
    comprobar('id="auto"' in b and con.execute("SELECT count(*) FROM solicitudes WHERE id=?", (s_id,)).fetchone()[0] == 1,
              "baja (GET): se autoenvía y no borra")
    code, _h, b = post("/informe-gratis/baja", s=s_id, k="mal")
    comprobar(con.execute("SELECT count(*) FROM solicitudes WHERE id=?", (s_id,)).fetchone()[0] == 1, "baja con la clave mal: no borra")
    code, _h, b = post("/informe-gratis/baja", s=s_id, k=k_baja)
    comprobar(code == 200 and con.execute("SELECT count(*) FROM solicitudes WHERE id=?", (s_id,)).fetchone()[0] == 0,
              "baja (POST): borra la solicitud entera")
    oid = con.execute("SELECT id FROM solicitudes WHERE correo='otra@example.com'").fetchone()[0]
    code, _h, _b = wsgi("POST", "/informe-gratis/baja-correo", query=f"s={oid}&k={alm.firma('baja', oid)}")
    comprobar(code == 200 and con.execute("SELECT count(*) FROM solicitudes WHERE id=?", (oid,)).fetchone()[0] == 0,
              "baja de un clic (List-Unsubscribe): borra")

    # ── almacén: limpieza y CSV ──────────────────────────────────────────────────────────────────────────────────
    a = IGRA.Almacen(os.path.join(data_dir, "solo_almacen.db"))
    ahora = time.time()
    d, _e = IGRA.validar(dict(validos, correo="vieja@example.com"))
    s1, _m = a.alta(d, "texto 1", "texto 2", ip="203.0.113.1", ahora=ahora - 8 * 86400)
    d2, _e = IGRA.validar(dict(validos, correo="confirmada@example.com"))
    s2, _m = a.alta(d2, "texto 1", "texto 2", ip="203.0.113.2", ahora=ahora - 400 * 86400)
    a.db.execute("UPDATE solicitudes SET estado='confirmada', confirmado=? WHERE id=?", (ahora - 370 * 86400, s2["id"]))
    d3, _e = IGRA.validar(dict(validos, correo="reciente@example.com"))
    s3, _m = a.alta(d3, "texto 1", "texto 2", ip="203.0.113.3", ahora=ahora)
    comprobar(a.confirmar(s1["id"], ahora) == (None, False), "pendiente de más de 7 días: no se puede confirmar")
    r = a.limpiar(ahora)
    comprobar(r == {"pendientes": 1, "viejas": 1} and a.solicitud(s3["id"]), f"limpieza ({r})")
    csv = IGRA.csv_texto([dict(a.solicitud(s3["id"]), comentario="-1+2", empresa="@SUMA")])
    comprobar("\"'-1+2\"" in csv and "\"'@SUMA\"" in csv and ";" in csv.splitlines()[0], "csv_texto: neutraliza fórmulas")

    print(f"{bien[0]} comprobaciones bien, {len(mal)} mal")
    for m in mal[:60]:
        print("  MAL:", m)
    return 1 if mal else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
