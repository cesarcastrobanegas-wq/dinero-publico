# encoding: utf-8
"""Prueba SIN RED de la lista de espera de empresas (02-12-2026): formulario «Pide gratis un informe de muestra de tu
sector / apúntate como empresa piloto» en /empresas/piloto.
  - apagada (sin LISTA_ESPERA_ACTIVA=1): la ruta da 404, el POST no guarda y la portada no enseña el botón;
  - encendida: el formulario sale en los 4 idiomas (con su prefijo en el action), sin precios, con la casilla de
    consentimiento y el campo trampa, sin caché y con noindex;
  - un envío válido se guarda en DATA_DIR/lista_espera.db (fuera del repositorio) y manda el aviso a César (Resend
    simulado: no sale nada a la red) con «responder a» la empresa;
  - sin consentimiento, con un correo mal escrito, sector o provincia que no existen: 400 y no se guarda nada;
  - el mismo correo y empresa no duplica; el campo trampa y el tope por hora no guardan ni avisan;
  - la limpieza borra las de más de 12 meses en espera, nunca las piloto.
Correos de prueba de dominios reservados (example.com / .invalid), ningún dato de nadie.

    python backend/prueba_lista_espera.py      (proceso pesado: importa la web; de uno en uno)
"""
import io
import os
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
    data_dir = temporal_pruebas.mkdtemp(prefix="lista_espera_")
    os.environ.update(DATA_DIR=data_dir, HTTP_PROXY="http://127.0.0.1:9", HTTPS_PROXY="http://127.0.0.1:9",
                      LISTA_ESPERA_ACTIVA="1", RESEND_API_KEY="re_prueba_sin_red",
                      AVISO_COMENTARIOS_EMAIL="avisos@example.com")
    real = sys.stdout
    sys.stdout = io.StringIO()                       # app.py habla mucho al importar
    try:
        import app
    finally:
        sys.stdout = real
    LESP = app.LESP
    enviados = []
    app._aviso_comentarios_enviar = lambda payload, api_key, tipo="comentario": enviados.append((payload, tipo)) or (200, "{}")

    def esperar_envios(n, maximo=5):
        fin = time.time() + maximo
        while len(enviados) < n and time.time() < fin:
            time.sleep(0.05)

    def texto(body):
        return body.decode("utf-8") if isinstance(body, bytes) else body

    def get(ruta):
        code, h, body = app._route_get_i18n(ruta, {}, gzip_ok=False)
        return code, h, texto(body)

    def post(ruta, **campos):
        params = {k: [v] for k, v in campos.items()}
        code, h, body = app._route_post_i18n(ruta, params)
        return code, h, texto(body)

    db_ruta = os.path.join(data_dir, "lista_espera.db")
    app._portada_empresas_datos = lambda: (7, [])     # el bloque verde sale aunque la base de la prueba esté vacía

    # ── apagada ──────────────────────────────────────────────────────────────────────────────────────────────────
    app.LISTA_ESPERA_ACTIVA = False
    code, _h, _b = get("/empresas/piloto")
    comprobar(code == 404, f"apagada: GET da 404 ({code})")
    code, _h, b = post("/empresas/piloto", empresa="Prueba SL", sector="obras", provincia="Murcia",
                       correo="empresa@example.com", consentimiento="si")
    comprobar(code != 200 or "Gracias" not in b, f"apagada: el POST no guarda ({code})")
    comprobar("/empresas/piloto" not in app._portada_empresas_html(), "apagada: la portada no enseña el botón")
    comprobar(not enviados, "apagada: no se avisa")

    # ── encendida: el formulario ─────────────────────────────────────────────────────────────────────────────────
    app.LISTA_ESPERA_ACTIVA = True
    bloque = app._portada_empresas_html()
    comprobar('href="/empresas/piloto" data-dp-evento="portada_piloto"' in bloque, "portada: botón al formulario")
    comprobar("Pide gratis un informe de muestra de tu sector" in bloque, "portada: texto del botón")
    comprobar("clic_portada_piloto" in app._VISITAS_EVENTOS.values(), "el clic del botón nuevo se cuenta")
    for lang in IDIOMAS:
        pref = "" if lang == "es" else f"/{lang}"
        code, h, b = get(f"{pref}/empresas/piloto")
        etq = f"formulario [{lang}]"
        comprobar(code == 200, f"{etq}: responde {code}")
        comprobar(f'action="{pref}/empresas/piloto"' in b, f"{etq}: action con su prefijo")
        for campo in ('name="empresa"', 'name="sector"', 'name="provincia"', 'name="correo"',
                      'type="checkbox" name="consentimiento" value="si" required'):
            comprobar(campo in b, f"{etq}: campo {campo}")
        comprobar('name="web"' in b and 'class="lesp-trampa"' in b, f"{etq}: campo trampa oculto")
        comprobar("Protección de datos" in b and 'href="' + pref + '/aviso-legal"' in b, f"{etq}: información RGPD")
        cuerpo = b[b.find('<div class="static-page">'):]
        cuerpo = cuerpo[:cuerpo.find("</form>")]
        comprobar("€" not in cuerpo and "precio:" not in cuerpo.lower() and "pagar" not in cuerpo.lower(),
                  f"{etq}: sin precios ni pagos")
        comprobar("no-store" in h.get("Cache-Control", "") and "noindex" in h.get("X-Robots-Tag", ""),
                  f"{etq}: sin caché y noindex")

    # ── envíos que no valen ──────────────────────────────────────────────────────────────────────────────────────
    validos = dict(empresa="Construcciones de Prueba SL", sector="obras", provincia="Murcia",
                   correo="Contacto@Example.com", consentimiento="si")
    for etq, cambio, campo in (("sin consentimiento", {"consentimiento": ""}, "consentimiento"),
                               ("correo mal escrito", {"correo": "no-es-un-correo"}, "correo"),
                               ("sector que no existe", {"sector": "tragaperras"}, "sector"),
                               ("provincia que no existe", {"provincia": "Atlántida"}, "provincia"),
                               ("empresa vacía", {"empresa": " "}, "empresa")):
        code, _h, b = post("/empresas/piloto", **dict(validos, **cambio))
        comprobar(code == 400 and 'class="lesp-error"' in b, f"{etq}: 400 con el error ({code})")
    code, _h, b = post("/empresas/piloto", **dict(validos, empresa="<script>alert(1)</script>", consentimiento=""))
    comprobar("<script>alert(1)</script>" not in b and "&lt;script&gt;" in b, "lo escrito se devuelve escapado")
    comprobar(not LESP.Almacen(db_ruta).lista(), "los envíos que no valen no guardan nada")
    comprobar(not enviados, "los envíos que no valen no avisan")

    # ── envío válido ─────────────────────────────────────────────────────────────────────────────────────────────
    code, h, b = post("/ca/empresas/piloto", **validos)
    comprobar(code == 200 and "lesp-form" not in b, f"válido: 200 con las gracias ({code})")
    comprobar("no-store" in h.get("Cache-Control", ""), "válido: gracias sin caché")
    comprobar(os.path.exists(db_ruta), "válido: se crea DATA_DIR/lista_espera.db")
    comprobar(not os.path.exists(os.path.join(BASE_DIR, "lista_espera.db")), "nada en la carpeta del repositorio")
    filas = sqlite3.connect(db_ruta).execute(
        "SELECT empresa, sector, provincia, correo, estado, consentimiento FROM solicitudes").fetchall()
    comprobar(filas == [("Construcciones de Prueba SL", "obras", "Murcia", "contacto@example.com", "espera",
                         LESP.CONSENTIMIENTO_VERSION)], f"válido: fila guardada ({filas})")
    esperar_envios(1)
    comprobar(len(enviados) == 1, f"válido: un aviso ({len(enviados)})")
    if enviados:
        payload, tipo = enviados[0]
        comprobar(tipo == "lista-espera" and payload["to"] == ["avisos@example.com"], "aviso: tipo y destino")
        comprobar(payload["reply_to"] == "contacto@example.com", "aviso: responder a la empresa")
        comprobar("Construcciones de Prueba SL" in payload["subject"] and "Obras" in payload["subject"]
                  and "Murcia" in payload["subject"], f"aviso: asunto ({payload['subject']})")
        comprobar("Nueva empresa en la lista de espera" in payload["text"] and "contacto@example.com" in payload["text"],
                  "aviso: cuerpo")
        comprobar(payload["from"] == app._avisos_remitente(), "aviso: mismo remitente que los comentarios")

    # el mismo correo y empresa: no duplica
    code, _h, _b = post("/empresas/piloto", **dict(validos, sector="limpieza"))
    esperar_envios(2)
    filas = sqlite3.connect(db_ruta).execute("SELECT sector FROM solicitudes").fetchall()
    comprobar(code == 200 and filas == [("limpieza",)], f"repetida: actualiza sin duplicar ({filas})")
    comprobar(len(enviados) == 2 and "ya estaba" in enviados[-1][0]["text"], "repetida: aviso de que ya estaba")

    # campo trampa: gracias, sin guardar ni avisar
    code, _h, b = post("/empresas/piloto", **dict(validos, empresa="Robot SL", web="http://spam.example.com"))
    time.sleep(0.3)
    n = sqlite3.connect(db_ruta).execute("SELECT count(*) FROM solicitudes").fetchone()[0]
    comprobar(code == 200 and n == 1 and len(enviados) == 2, "trampa: ni se guarda ni se avisa")

    # sin Resend configurado: se guarda igual y queda registrado que no salió
    os.environ.pop("RESEND_API_KEY")
    code, _h, _b = post("/empresas/piloto", **dict(validos, empresa="Limpiezas de Prueba SL", sector="limpieza"))
    time.sleep(0.3)
    n = sqlite3.connect(db_ruta).execute("SELECT count(*) FROM solicitudes").fetchone()[0]
    comprobar(code == 200 and n == 2 and len(enviados) == 2, "sin RESEND_API_KEY: se guarda y no se intenta enviar")
    comprobar(any(a["tipo"] == "lista-espera" and not a["enviado"] for a in app._avisos_ultimos(5)),
              "sin RESEND_API_KEY: queda registrado el aviso no enviado")
    os.environ["RESEND_API_KEY"] = "re_prueba_sin_red"

    # tope por hora: no guarda ni avisa
    alm = app._lista_espera_almacen()
    tope_antes, LESP.ALTAS_MAX_HORA = LESP.ALTAS_MAX_HORA, len(alm._altas)
    code, _h, _b = post("/empresas/piloto", **dict(validos, empresa="Otra de Prueba SL"))
    time.sleep(0.3)
    n = sqlite3.connect(db_ruta).execute("SELECT count(*) FROM solicitudes").fetchone()[0]
    comprobar(code == 200 and n == 2 and len(enviados) == 2, "tope por hora: ni se guarda ni se avisa")
    LESP.ALTAS_MAX_HORA = tope_antes

    # ── almacén: piloto y limpieza ───────────────────────────────────────────────────────────────────────────────
    a = LESP.Almacen(os.path.join(data_dir, "solo_almacen.db"))
    ahora = time.time()
    d1, _ = LESP.validar({"empresa": "Vieja SL", "sector": "obras", "provincia": "Murcia",
                          "correo": "vieja@example.com", "consentimiento": "si"})
    d2, _ = LESP.validar({"empresa": "Piloto SL", "sector": "informatica", "provincia": "Murcia",
                          "correo": "piloto@example.com", "consentimiento": "si"})
    i1, _ = a.apuntar(d1, ahora=ahora - 400 * 86400)
    i2, _ = a.apuntar(d2, ahora=ahora - 400 * 86400)
    comprobar(not a.es_piloto("piloto@example.com"), "al apuntarse no es piloto")
    comprobar(a.poner_estado(i2, "piloto") and a.es_piloto("PILOTO@example.com"), "pasar a piloto")
    comprobar(a.correos_piloto() == frozenset({"piloto@example.com"}), "lista de correos piloto")
    comprobar(not a.poner_estado(i1, "cualquiera"), "estado que no existe: no cambia")
    comprobar(a.limpiar(ahora) == 1 and a.solicitud(i1) is None and a.solicitud(i2), "limpieza: borra la vieja en espera, no la piloto")
    comprobar(a.borrar(i2) and not a.es_piloto("piloto@example.com"), "borrar")
    comprobar(a.resumen() == {}, "resumen vacío tras borrar")

    print(f"{bien[0]} comprobaciones bien, {len(mal)} mal")
    for m in mal[:60]:
        print("  MAL:", m)
    return 1 if mal else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
