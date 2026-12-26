# encoding: utf-8
"""Prueba SIN RED de las solicitudes RGPD en los plazos privados (29-11-2026, bloque 4): el detector, el plazo de un
mes, los avisos 7 días antes y el día que vence, y POST /admin/rgpd/entrada con la web montada en una carpeta temporal.
Correos inventados: ningún nombre real.

    python backend/prueba_plazos_rgpd.py          (proceso pesado: importa la web; de uno en uno)
    python backend/prueba_plazos_rgpd.py --solo-modulo
"""
import io
import os
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
from urllib.parse import urlencode

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
import plazos_privados as PLZ  # noqa: E402

mal, bien = [], [0]


def comprobar(cond, texto):
    if cond:
        bien[0] += 1
    else:
        mal.append(texto)


ASUNTO = "Solicitud de supresión de mis datos personales"
TEXTO = "Buenos días, les pido que retiren mi nombre de la ficha de Villaprueba. Firmado: Persona Inventada"


def modulo():
    casos = {"Solicitud de supresión": "Supresión", "Quiero que borren mis datos": "Supresión",
             "Ejercicio del derecho al olvido": "Supresión", "Derecho de acceso a mis datos": "Acceso",
             "Rectificación de mis datos": "Rectificación", "Rectificación de un dato": None,
             "Me opongo al tratamiento": "Oposición",
             "Consulta sobre el RGPD": "Sin concretar", "LOPDGDD": "Sin concretar",
             "Pregunta sobre un contrato de Fortuna": None, "Les felicito por la web": None,
             "Contratos de suministro de datos": None}
    for asunto, esperado in casos.items():
        comprobar(PLZ.detectar_rgpd(asunto) == esperado, f"{asunto!r}: {PLZ.detectar_rgpd(asunto)} (esperado {esperado})")
    comprobar(PLZ.detectar_rgpd("Hola", "en el cuerpo pido la supresión") == "Supresión", "se mira también el texto")
    # revisión del 30-11: respuestas normales de un ayuntamiento NO son solicitudes RGPD
    pie = ("Adjuntamos el informe de necesidad de los contratos.\n\nUn saludo.\n\n"
           "De conformidad con el RGPD, puede ejercer sus derechos de acceso, rectificación, supresión, oposición, "
           "limitación del tratamiento y portabilidad ante el Ayuntamiento.")
    comprobar(PLZ.detectar_rgpd("RE: petición de información sobre contratos menores", pie) is None,
              "el pie legal de un ayuntamiento no es una solicitud")
    comprobar(PLZ.detectar_rgpd("RE: contrato", "Hay que rectificar el importe del contrato, quiero que lo miréis.")
              is None, "«rectificar el importe» no es el derecho de rectificación")
    citado = "Gracias, lo revisamos.\n\n> El lunes escribió:\n> solicito la supresión de mis datos"
    comprobar(PLZ.detectar_rgpd("RE: consulta", citado) is None, "lo citado de otro correo no cuenta")
    comprobar(PLZ.detectar_rgpd("Consulta", "Buenos días, solicito que retiren mi nombre de su web.") == "Supresión",
              "una petición en el texto, en primera persona, sí")
    comprobar(PLZ.detectar_rgpd("Consulta", "En su web habla de la supresión de una plaza.") is None,
              "la palabra sola sin petición, no")
    comprobar(PLZ.sumar_meses("2026-03-10", 1) == "2026-04-10", "10-03 + 1 mes = 10-04")
    comprobar(PLZ.sumar_meses("2026-01-31", 1) == "2026-02-28", "31-01 + 1 mes = 28-02")
    comprobar(PLZ.sumar_meses("2026-12-15", 1) == "2027-01-15", "cambio de año")
    comprobar(PLZ.limite_por_defecto("rgpd", "2026-03-10") == "2026-04-10", "plazo RGPD por defecto")
    comprobar(PLZ.limite_por_defecto("peticion", "2026-11-16") == "2026-11-27", "la petición sigue con 11 días")
    alm = PLZ.Almacen(os.path.join(temporal_pruebas.mkdtemp(prefix="rgpd_"), "plazos.db"))
    i = alm.nuevo("rgpd", "Supresión · 003", "2026-03-10", "2026-04-10")
    comprobar(alm.pendientes_de_aviso("2026-04-02") == [], "8 días antes: nada")
    p = alm.pendientes_de_aviso("2026-04-03")
    comprobar([d for _, d in p] == [7], f"7 días antes: aviso previo {p}")
    comprobar("dentro de 7 días" in PLZ.texto_aviso(p, "2026-04-03")[1], "texto del aviso previo")
    alm.marcar_avisados(p, "2026-04-03")
    comprobar(alm.pendientes_de_aviso("2026-04-09") == [], "entre medias: nada")
    p = alm.pendientes_de_aviso("2026-04-10")
    comprobar([d for _, d in p] == [0], f"el día que vence: segundo aviso {p}")
    alm.marcar_avisados(p, "2026-04-10")
    comprobar(alm.pendientes_de_aviso("2026-12-03") == [] and i, "y ya no más")
    comprobar(PLZ.clave_correo(ASUNTO, "2026-11-29") == PLZ.clave_correo(ASUNTO, "2026-11-29")
              and ASUNTO not in PLZ.clave_correo(ASUNTO, "2026-11-29"), "clave del correo estable y sin el asunto")


def web():
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="rgpd_web_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", ADMIN_TOKEN="clave-de-prueba-" + "0" * 40,
                      RESEND_API_KEY="re_falsa", AVISO_REVISION_EMAIL="destino@example.org")
    os.environ.pop("EXCLUSION_CLAVE", None)
    import app
    enviados = []
    app._aviso_comentarios_enviar = lambda payload, key, tipo="": (enviados.append(payload) or (200, "{}"))
    tok = os.environ["ADMIN_TOKEN"]

    def entrada(**k):
        code, _h, body = app._route_post("/admin/rgpd/entrada", {c: [v] for c, v in k.items()})
        return code, (__import__("json").loads(body) if code == 200 else body)
    code, r = entrada(asunto=ASUNTO, texto=TEXTO, fecha="2026-11-29", remitente="persona@example.org")
    comprobar(code == 403, f"sin clave: 403 ({code})")
    code, r = entrada(token=tok, asunto="Pregunta sobre un contrato", texto="¿De dónde sale este importe?",
                      fecha="2026-11-29")
    comprobar(code == 200 and r == {"rgpd": False} and not enviados, f"correo normal: nada ({r})")
    code, r = entrada(token=tok, asunto=ASUNTO, texto=TEXTO, fecha="2026-11-29", remitente="persona@example.org",
                      referencia="003 P.I. escribe@example.org")
    comprobar(code == 200 and r.get("apuntada") and r.get("limite") == "2026-12-29" and r["derecho"] == "Supresión",
              f"solicitud RGPD apuntada: {r}")
    comprobar(r.get("aviso_correo") == "enviado" and len(enviados) == 1 and "29-12-2026" in enviados[0]["text"],
              f"aviso en el momento: {r}")
    comprobar("Persona Inventada" not in enviados[0]["text"] and "persona@example.org" not in enviados[0]["text"],
              "el aviso no copia el correo")
    comprobar(set(r) == {"rgpd", "derecho", "apuntada", "limite", "aviso_correo"}, f"respuesta sin datos: {r}")
    code, r = entrada(token=tok, asunto=ASUNTO, texto=TEXTO, fecha="2026-11-29", remitente="persona@example.org")
    comprobar(r.get("apuntada") is False and len(enviados) == 1, f"el mismo correo no se apunta dos veces: {r}")
    abiertos = app._plazos_almacen().lista(tipo="rgpd")
    comprobar(len(abiertos) == 1 and abiertos[0]["titulo"] == "Supresión · 003 P.I.", f"título: {abiertos}")
    ruta_db = os.path.join(os.environ["DATA_DIR"], "plazos.db")
    crudo = open(ruta_db, "rb").read()
    for dato in ("Persona Inventada", "persona@example.org", "escribe@example.org", "retiren mi nombre",
                 "Solicitud de supresión"):
        comprobar(dato.encode("utf-8") not in crudo, f"plazos.db no guarda «{dato}»")
    # alta a mano desde el panel: tipo RGPD sin límite = 1 mes
    cookie = app._revision_cookie_nueva()
    cuerpo = urlencode({"csrf": app._revision_csrf(cookie), "accion": "nuevo", "tipo": "rgpd",
                        "titulo": "Acceso · 004", "inicio": "2026-11-30"}).encode()
    code, h, _ = app._revision_wsgi("POST", "/admin/revision/plazos/accion", {},
                                    {"HTTP_COOKIE": f"dp_rev={cookie}", "wsgi.url_scheme": "https",
                                     "CONTENT_LENGTH": str(len(cuerpo)), "wsgi.input": io.BytesIO(cuerpo)})
    nuevos = [x for x in app._plazos_almacen().lista(tipo="rgpd") if x["titulo"] == "Acceso · 004"]
    comprobar(h.get("Location", "").endswith("hecho=apuntado") and nuevos and nuevos[0]["limite"] == "2026-12-30",
              f"a mano: 1 mes ({h}, {nuevos})")
    pagina = app._revision_wsgi("GET", "/admin/revision/plazos", {}, {"HTTP_COOKIE": f"dp_rev={cookie}",
                                                                       "wsgi.url_scheme": "https"})[2].decode("utf-8")
    comprobar("Solicitud RGPD" in pagina and "Acceso · 004" in pagina and "Supresión · 003 P.I." in pagina
              and "Contestada" in pagina, "el panel enseña las solicitudes RGPD con su botón «Contestada»")


modulo()
if "--solo-modulo" not in sys.argv:
    web()
print(f"{bien[0]} bien, {len(mal)} mal")
for m in mal:
    print("  MAL:", m)
print("TODO BIEN" if not mal else "HAY FALLOS")
sys.exit(1 if mal else 0)
