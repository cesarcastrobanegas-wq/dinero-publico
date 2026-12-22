# encoding: utf-8
"""Prueba SIN RED del filtro de spam de los comentarios (29-11-2026): filtro_spam.py solo y, después, el formulario
/comentario y el panel de moderación con la web montada en una carpeta temporal (base vacía). Textos inventados.

    python backend/prueba_filtro_spam.py              (proceso pesado: importa la web; de uno en uno)
    python backend/prueba_filtro_spam.py --solo-modulo
"""
import io
import os
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
from urllib.parse import urlencode

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
import filtro_spam as FS  # noqa: E402

mal, bien = [], [0]


def comprobar(cond, texto):
    if cond:
        bien[0] += 1
    else:
        mal.append(texto)


SPAM = [
    ("Hello, your website is not in the Google Search Index. Fix it here: https://ejemplo-seo.xyz/oferta", ""),
    ("We offer cheap backlinks for your site, visit seoexpertos.top", ""),
    ("Increase your traffic now! Our marketing team can help: www.promo-inventada.com", "Marketing Team"),
    ("Posicionamiento SEO para ayuntamientos, primera página de Google: agencia-inventada.es", ""),
    ("Great content, visit our website https://tienda-inventada.shop for more", ""),
    ("Check this https://a-inventado.com and https://b-inventado.net and https://c-inventado.org for your site", ""),
]
NO_SPAM = [
    # revisión del 30-11: comentarios normales que el filtro primero daba por spam
    ("El alcalde socialista adjudicó estos contratos a dedo.", ""),
    ("Lo firmó un especialista en contratación; hay un servicio de escort de seguridad en el pliego.", ""),
    ("Solo se presentó una oferta, lo podéis ver en https://www.contratacion.euskadi.eus/expediente/123", ""),
    ("Es una promoción de viviendas, está en www.madrid.org/contratos-publicos", ""),
    ("Sale en el ranking de transparencia que publicó https://www.laverdad.es/murcia/noticia.html", ""),
    ("Lo dijeron en el pleno.Me parece bien que el servicio sea gratis para los vecinos.", ""),
    ("Ver https://www.bocm.es/a y https://sede.villaprueba.es/b y https://www.xunta.gal/c", ""),
    ("Mira esto https://a-inventado.com y https://b-inventado.net y https://c-inventado.org", ""),
    ("Hubo un descuento del 10 % en la oferta ganadora, según contrataciondelestado.es", ""),
    ("El contrato 384/2025 está en https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion", ""),
    ("Según el BOE (https://www.boe.es/buscar/doc.php?id=BOE-A-2017-12902) el límite es de 15.000 euros.", ""),
    ("Lo publicó el ayuntamiento en su sede: https://sede.villaprueba.gob.es/transparencia", ""),
    ("Muy buen trabajo, gracias por publicar estos datos de mi pueblo.", "Vecino"),
    ("Deseo saber si el paseo marítimo entra en estos contratos.", ""),
    ("Ver la noticia en https://elpais.com/espana/2026-11-01/noticia.html sobre el tema.", ""),
    ("Sería interesante comparar con miayuntamiento.es, que también publica datos.", ""),
]


def modulo():
    for texto, nombre in SPAM:
        es, motivo = FS.es_spam(texto, nombre)
        comprobar(es and motivo, f"debería ser spam: {texto[:50]}")
        comprobar(texto[:30] not in motivo, "el motivo no copia el texto")
    for texto, nombre in NO_SPAM:
        es, motivo = FS.es_spam(texto, nombre)
        comprobar(not es, f"NO debería ser spam ({motivo}): {texto[:50]}")


def web():
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="spam_web_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", ADMIN_TOKEN="clave-de-prueba-" + "0" * 40)
    os.environ.pop("EXCLUSION_CLAVE", None)
    import app
    avisos = []
    app._avisar_comentario_por_correo = lambda *a, **k: avisos.append(a)

    def comentar(texto, nombre=""):
        return app._route_post("/comentario", {"tipo": ["municipio"], "clave": ["Villaprueba"], "nombre": [nombre],
                                               "texto": [texto], "redirect": ["/?muni=Villaprueba"]})
    r1 = comentar(SPAM[0][0])
    r2 = comentar(NO_SPAM[3][0], NO_SPAM[3][1])
    comprobar(r1[1].get("Location", "").endswith("#comentario-recibido") and r1[1] == r2[1],
              f"al spam se le contesta igual: {r1[1]} / {r2[1]}")
    comprobar(len(avisos) == 1, f"solo el comentario normal avisa por correo: {len(avisos)}")
    spam = app._db_comentarios_moderacion("spam")
    pend = app._db_comentarios_moderacion("pendiente")
    comprobar(len(spam) == 1 and len(pend) == 1, f"uno en spam y otro pendiente: {len(spam)} {len(pend)}")
    comprobar(app._db_comentarios_publicos("municipio", "Villaprueba") == [] if hasattr(app, "_db_comentarios_publicos")
              else True, "nada publicado")
    cookie = app._revision_cookie_nueva()
    env = lambda **k: dict({"HTTP_COOKIE": f"dp_rev={cookie}", "wsgi.url_scheme": "https"}, **k)
    pagina = app._revision_wsgi("GET", "/admin/revision/comentarios", {}, env())[2].decode("utf-8")
    comprobar("Spam (1)" in pagina and "No es spam" in pagina and "Pendientes de aprobar (1)" in pagina,
              "el panel enseña la sección de spam")
    comprobar(pagina.count('<div class="c" style="padding:10px 12px">') == 1, "la tarjeta de spam lleva otra clase")
    cola = app._revision_wsgi("GET", "/admin/revision", {}, env())[2].decode("utf-8")
    comprobar("(en spam: 1)" in cola, "la cabecera de la cola dice cuántos hay en spam")
    csrf = app._revision_csrf(cookie)

    def post(ruta, datos):
        cuerpo = urlencode(datos).encode()
        return app._revision_wsgi("POST", ruta, {}, env(CONTENT_LENGTH=str(len(cuerpo)),
                                                        **{"wsgi.input": io.BytesIO(cuerpo)}))
    code, h, _ = post("/admin/revision/comentario", {"csrf": csrf, "id": spam[0]["id"], "accion": "no_spam"})
    comprobar(code == 303 and h["Location"].endswith("hecho=no_spam"), f"no es spam: {code} {h}")
    comprobar(len(app._db_comentarios_moderacion("pendiente")) == 2, "vuelve a pendientes")
    code, h, _ = post("/admin/revision/comentarios/filtrar", {"csrf": csrf})
    comprobar(h.get("Location", "").endswith("hecho=filtrados-1"), f"filtrar pendientes: {h}")
    comprobar(len(app._db_comentarios_moderacion("spam")) == 1, "el filtro lo vuelve a apartar")
    code, h, _ = post("/admin/revision/comentarios/filtrar", {"csrf": "malo"})
    comprobar(code == 403, "filtrar sin csrf: 403")
    with app._db_lock:
        registro = app._db.execute("SELECT detalle FROM revision_registro WHERE accion='comentario-spam'").fetchall()
    comprobar(len(registro) == 2 and registro[0][0].startswith("frase de spam") and SPAM[0][0][:25] not in registro[0][0],
              f"registro con el motivo y sin el texto: {registro}")


modulo()
if "--solo-modulo" not in sys.argv:
    web()
print(f"{bien[0]} bien, {len(mal)} mal")
for m in mal:
    print("  MAL:", m)
print("TODO BIEN" if not mal else "HAY FALLOS")
sys.exit(1 if mal else 0)
