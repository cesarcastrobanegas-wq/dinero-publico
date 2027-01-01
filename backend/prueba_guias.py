# encoding: utf-8
"""Prueba SIN RED de las guías cortas del punto (g) del INFORME ADSENSE (05-12-2026): /guias/contrato-menor,
/guias/como-leer-ficha-municipio y /guias/derecho-de-acceso. Desde el 31-12-2026, también /guias/primera-licitacion y sus dos PDF.

  Parte A, los textos (sin la web): descripción, un <h1>, 600-950 palabras (el objetivo es 600-900; 950 como tope, decisión de César); enlaces al BOE solo a anclas comprobadas a
  mano el 05-12-2026 en las páginas consolidadas; enlaces de fuera solo al BOE y al Consejo de Transparencia; cada guía
  enlaza a las otras dos; ningún DNI, NIF ni correo.
  Parte B, con la web (2-3 min, DATA_DIR temporal, sin hilos de fondo): cada guía responde, lleva el bloque de anuncio
  y el script de AdSense, su canonical, «index», la lista «Otras guías» (con la de licitaciones); la guía de
  licitaciones enlaza a las tres; van al sitemap; en /gl/ llevan canonical al castellano y noindex; un slug que no
  existe da 404. Las fichas de municipio enlazan a la guía del contrato menor (sección de contratos menores) y a la del
  derecho de acceso (sin contratos licitados o sin contratos menores).

    python backend/prueba_guias.py      (proceso pesado: importa la web; de uno en uno)
"""
import html as H
import os
import re
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
DIR = os.path.join(BASE_DIR, "guias")
mal, bien = [], [0]

SLUGS = ("primera-licitacion", "contrato-menor", "como-leer-ficha-municipio", "derecho-de-acceso")
SOLO_LICITACION = "primera-licitacion"     # habla a empresas: no enlaza desde el texto a las otras tres (van al final)
LCSP = "https://www.boe.es/buscar/act.php?id=BOE-A-2017-12902#"
TRANSPARENCIA = "https://www.boe.es/buscar/act.php?id=BOE-A-2013-12887#"
LPAC = "https://www.boe.es/buscar/act.php?id=BOE-A-2015-10565#"
# Anclas comprobadas a mano el 05-12-2026 en las páginas consolidadas del BOE (cada una lleva al artículo que se cita)
ANCLAS = {LCSP + "a2-11": "art. 29", LCSP + "a6-5": "art. 63", LCSP + "a9-11": "art. 99", LCSP + "a1-13": "art. 101",
          LCSP + "a1-30": "art. 118", LCSP + "a1-43": "art. 131", LCSP + "a3-58": "art. 346",
          TRANSPARENCIA + "a8": "art. 8", TRANSPARENCIA + "a12": "art. 12", TRANSPARENCIA + "a13": "art. 13",
          TRANSPARENCIA + "a14": "art. 14", TRANSPARENCIA + "a15": "art. 15", TRANSPARENCIA + "a16": "art. 16",
          TRANSPARENCIA + "a17": "art. 17", TRANSPARENCIA + "a18": "art. 18", TRANSPARENCIA + "a20": "art. 20",
          TRANSPARENCIA + "a22": "art. 22", TRANSPARENCIA + "a24": "art. 24", TRANSPARENCIA + "dacuaa": "DA 4ª",
          LPAC + "a14": "art. 14", LPAC + "a16": "art. 16"}
# Leídas en el BOE el 31-12-2026 para la guía de la primera licitación
ANCLAS.update({LCSP + a: t for a, t in (
    ("da-15", "DA 15ª"), ("da-16", "DA 16ª"), ("a1-71", "art. 159"), ("a8-9", "art. 87"), ("a9-2", "art. 90"), ("a7-7", "art. 75"),
    ("a1-52", "art. 140"), ("a1-53", "art. 141"), ("a1-69", "art. 157"), ("a1-51", "art. 139"), ("a1-18", "art. 106"),
    ("a1-19", "art. 107"), ("a1-57", "art. 145"), ("a1-58", "art. 146"), ("a1-61", "art. 149"), ("a1-62", "art. 150"))})
ANCLAS["https://www.boe.es/buscar/act.php?id=BOE-A-2001-19995#a84"] = "RGLCAP art. 84"
FUERA = ("https://www.boe.es/", "https://www.consejodetransparencia.es/", "https://www.sede.fnmt.gob.es/",
         "https://www.contrataciondelestado.es/")
PDF = {"/static/guia-primera-licitacion.pdf": "ERRORES QUE DEJAN FUERA", "/static/lista-antes-de-presentar.pdf": "FIRMA Y ENVÍO"}
CORREO = "contacto@dinero-publico.com"      # el único correo que puede salir: el de contacto de la web
INTERNOS = {"/casos", "/metodologia", "/politica-editorial", "/convocatorias",
            "/licitaciones/como-presentarse"} | set(PDF) | {f"/guias/{s}" for s in SLUGS}


def comprobar(cond, texto):
    if cond:
        bien[0] += 1
    else:
        mal.append(texto)


def leer(slug):
    with open(os.path.join(DIR, f"{slug}.html"), encoding="utf-8") as f:
        return f.read()


def texto(h):
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<!--.*?-->", "", h, flags=re.S)))).strip()


def parte_a():
    for slug in SLUGS:
        s = leer(slug)
        comprobar(re.match(r"<!-- description: .{80,300} -->\n<h1>", s), f"{slug}: descripción y <h1> al principio")
        comprobar(s.count("<h1>") == 1, f"{slug}: un solo <h1>")
        n = len(texto(s).split())
        comprobar(600 <= n <= 950, f"{slug}: {n} palabras (600-950)")
        enlaces = re.findall(r'href="([^"]+)"', s)
        boe = [e for e in enlaces if e.startswith("https://www.boe.es/")]
        comprobar(boe, f"{slug}: enlaza a la ley en el BOE")
        for e in boe:
            comprobar(e in ANCLAS, f"{slug}: ancla del BOE sin comprobar: {e}")
        for e in enlaces:
            if e.startswith("http"):
                comprobar(e.startswith(FUERA), f"{slug}: enlace de fuera no permitido: {e}")
            elif e.startswith("mailto:"):
                comprobar(e == f"mailto:{CORREO}", f"{slug}: correo no permitido: {e}")
            elif not e.startswith("#"):
                comprobar(e in INTERNOS, f"{slug}: enlace interno desconocido: {e}")
            else:
                comprobar(f'id="{e[1:]}"' in s, f"{slug}: el índice apunta a una sección que no existe: {e}")
        for otra in SLUGS:
            if otra != slug and SOLO_LICITACION not in (slug, otra):
                comprobar(f'href="/guias/{otra}"' in s, f"{slug}: enlaza a /guias/{otra}")
        plano = texto(s)
        comprobar(not re.search(r"\b\d{8}[A-Z]\b|\b[XYZ]\d{7}[A-Z]\b|\b[A-HJ-NP-SUVW]\d{7}[0-9A-J]\b", plano),
                  f"{slug}: ningún DNI, NIE ni NIF")
        comprobar(re.findall(r"\S+@\S+", plano.replace(CORREO + ".", CORREO)) in ([], [CORREO]),
                  f"{slug}: ningún correo salvo {CORREO}")
        for palabra in ("fraude", "corrupto", "ilegal", "delito"):
            comprobar(palabra not in plano.lower(), f"{slug}: lenguaje neutral (sin «{palabra}»)")

    # Correcciones de César (05-12-2026) a «Cómo leer una ficha de municipio»
    plano = texto(leer("como-leer-ficha-municipio"))
    for frase in ("quiere decir que no hemos encontrado sus contratos en las fuentes que leemos",
                  "se indica como tal y no se muestra su DNI",
                  "Si la persona ha ejercido sus derechos de protección de datos, aparece como «Nombre no mostrado»",
                  "en la ficha puedes dejar un comentario o escribirnos a contacto@dinero-publico.com",
                  "Si un dato falta, es que no lo hemos encontrado en la fuente oficial, no que sea cero"):
        comprobar(frase in plano, f"ficha: dice «{frase}»")
    for frase in ("no publica sus contratos donde podemos leerlos", "nunca se muestra su DNI"):
        comprobar(frase not in plano, f"ficha: ya no dice «{frase}»")


def parte_b():
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="guias_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", I18N_PUBLICADOS="gl,ca,eu", DINERO_HILOS_EN_POST_FORK="1")
    import app

    app.ADSENSE_CLIENT_ID = "ca-pub-de-prueba"     # retirado el 29-12-2026: se rellena solo para esta prueba
    app.ADSENSE_SLOT_ID = "1234567890"     # para que _ad_banner_html pinte el <ins> y se vea dónde sale
    script = "adsbygoogle.js"

    def get(ruta):
        ruta_sin_q, _, query = ruta.partition("?")
        code, h, body = app._route_get_i18n(ruta_sin_q, app.parse_qs(query), gzip_ok=False, query_string=query)
        return code, dict(h), body.decode("utf-8") if isinstance(body, bytes) else body

    def robots(t):
        m = re.search(r'<meta name="robots" content="([^"]+)">', t)
        return m.group(1) if m else ""

    def canonical(t):
        m = re.search(r'<link rel="canonical" href="([^"]+)">', t)
        return m.group(1) if m else ""

    for slug in SLUGS:
        ruta = f"/guias/{slug}"
        code, _, t = get(ruta)
        titulo = dict(app.GUIAS)[slug]
        comprobar(code == 200, f"{ruta}: {code}")
        comprobar(f"<title>{H.escape(titulo, quote=False)} | Dinero Público</title>" in t, f"{ruta}: <title>")
        comprobar(t.count("<h1>") == 1 and H.escape(titulo, quote=False) in t.split("<h1>")[1], f"{ruta}: <h1>")
        comprobar(script not in t, f"{ruta}: sin el script de AdSense")
        comprobar('class="adsbygoogle"' in t, f"{ruta}: bloque de anuncio (página editorial)")
        comprobar(robots(t) == "index, follow", f"{ruta}: robots {robots(t)}")
        comprobar(canonical(t) == f"{app.SITE_URL}{ruta}", f"{ruta}: canonical {canonical(t)}")
        otras = t.split('class="guias-otras')[1].split("</nav>")[0] if 'class="guias-otras' in t else ""
        comprobar(f'href="{app._LIC_GUIA.GUIA_RUTA}"' in otras, f"{ruta}: «Otras guías» enlaza a la de licitaciones")
        comprobar(all((f'href="/guias/{o}"' in otras) == (o != slug) for o in SLUGS),
                  f"{ruta}: «Otras guías» lleva las demás y no a sí misma")
        code, h, gl = get(f"/gl{ruta}")
        comprobar(code == 200 and robots(gl) == "noindex, follow" and canonical(gl) == f"{app.SITE_URL}{ruta}",
                  f"/gl{ruta}: noindex y canonical al castellano ({code}, {robots(gl)}, {canonical(gl)})")
        comprobar(f'href="/gl/guias/' in gl.split('class="guias-otras')[1], f"/gl{ruta}: las otras guías en /gl/")

    from pypdf import PdfReader
    import io
    for ruta, frase in PDF.items():
        code, h, b = app._route_get_i18n(ruta, {}, gzip_ok=False, query_string="")
        h = dict(h)
        comprobar(code == 200 and h.get("Content-Type") == "application/pdf" and h.get("X-Robots-Tag") == "noindex",
                  f"{ruta}: PDF ({code})")
        pdf = PdfReader(io.BytesIO(b))
        t = " ".join(p.extract_text() for p in pdf.pages)
        comprobar(len(pdf.pages) == 2 and frase in t.upper(), f"{ruta}: dos páginas y con su texto")
    # el PDF de la guía es el de este texto: si se cambia el .html hay que volver a pasar guias_pdf.py
    import guias_pdf
    d = temporal_pruebas.mkdtemp(prefix="guias_pdf_")
    guias_pdf.guia_pdf(os.path.join(d, "g.pdf"))
    guias_pdf.lista_pdf(os.path.join(d, "l.pdf"))
    for nuevo, ruta in (("g.pdf", "/static/guia-primera-licitacion.pdf"), ("l.pdf", "/static/lista-antes-de-presentar.pdf")):
        ta, tb = ("".join("".join(p.extract_text() for p in PdfReader(r).pages).split())
                  for r in (os.path.join(d, nuevo), os.path.join(BASE_DIR, ruta.lstrip("/"))))
        comprobar(ta == tb, f"{ruta}: al día con su texto")

    code, _, lic = get(app._LIC_GUIA.GUIA_RUTA)
    otras = lic.split('class="guias-otras')[1].split("</nav>")[0] if 'class="guias-otras' in lic else ""
    comprobar(code == 200 and all(f'href="/guias/{s}"' in otras for s in SLUGS),
              "la guía de licitaciones enlaza a las tres guías")
    comprobar(f'href="{app._LIC_GUIA.GUIA_RUTA}"' not in otras, "la guía de licitaciones no se enlaza a sí misma")

    code, _, mapa = get("/sitemap.xml")
    locs = re.findall(r"<loc>([^<]+)</loc>", mapa)
    for slug in SLUGS:
        comprobar(f"{app.SITE_URL}/guias/{slug}" in locs, f"sitemap: /guias/{slug}")
        comprobar(not any(re.match(rf"{re.escape(app.SITE_URL)}/(gl|ca|eu)/guias/", u) for u in locs),
                  f"sitemap: /guias/{slug} no va en gl/ca/eu")

    # ---------------------------------------------------------------- enlaces desde las fichas de municipio
    # Municipios INVENTADOS: uno con contratos licitados y menores, uno sin nada y uno con licitados pero sin menores.
    contrato = {"empresa": "Pruebas Treinta, S.L.", "nif": "B99000305", "importe": "20.000,00 €",
                "importe_num": 20000.0, "fecha": "2026-01-15", "titulo": "Servicio de prueba", "organo": "Ayuntamiento",
                "fuente": "PLACE", "licitacion_id": "prueba-1"}
    fichas = {"Villaprueba Con Todo": [contrato], "Villaprueba Vacía": [], "Villaprueba Sin Menores": [contrato]}
    for nombre, contratos in fichas.items():
        app._db_set_municipio(nombre, {"municipio": nombre, "total_contratos": len(contratos), "contratos": contratos},
                              "burgos")
    menor = {"id": "prueba-cm-1", "municipio": "Villaprueba Con Todo", "provincia": "burgos",
             "fuente": app.FUENTE_CM_PLACE, "organisme": "Ayuntamiento", "adjudicatari": "Pruebas Cinco, S.L.",
             "nif": "B99000052", "import_num": 900.0, "data_adjudicacio": "2026-02-01", "tipus_contracte": "Servicios",
             "descripcio": "Servicio menor de prueba", "codi_cpv": "", "exercici": "2026", "ts": 0.0}
    original = app._db_contratos_menors_por_municipio
    app._db_contratos_menors_por_municipio = lambda m, p: [dict(menor)] if m == "Villaprueba Con Todo" else []
    try:
        enlace_cm, enlace_acceso = 'href="/guias/contrato-menor"', 'href="/guias/derecho-de-acceso"'
        code, _, t = get(f"/?muni={app.quote_plus('Villaprueba Con Todo')}&provincia=burgos")
        comprobar(code == 200 and "Servicio menor de prueba" in t, f"ficha con menores: se ven los menores ({code})")
        cm = t.split('class="cm-card"')[1].split("</details>")[0] if 'class="cm-card"' in t else ""
        comprobar(enlace_cm in cm, "ficha con menores: la sección de menores enlaza a la guía del contrato menor")
        comprobar(enlace_acceso not in t, "ficha con contratos: sin enlace a la guía del derecho de acceso")
        # lo que la guía promete existe en la ficha: el formulario de comentarios y el texto «Nombre no mostrado»
        comprobar('class="comentarios-card"' in t and 'action="/comentario"' in t,
                  "ficha: tiene el formulario para dejar un comentario (lo dice la guía)")
        with open(os.path.join(BASE_DIR, "app.py"), encoding="utf-8") as f:
            comprobar('_t("Nombre no mostrado")' in f.read(), "la web usa «Nombre no mostrado» (lo dice la guía)")
        code, _, gl = get(f"/gl/?muni={app.quote_plus('Villaprueba Con Todo')}&provincia=burgos")
        comprobar('href="/gl/guias/contrato-menor"' in gl, "ficha en /gl/: el enlace lleva el prefijo del idioma")
        comprobar("Que é un contrato menor e cales son os seus límites (en castelán)" in gl,
                  "ficha en /gl/: el enlace al contrato menor traducido")
        code, _, ca = get(f"/ca/?muni={app.quote_plus('Villaprueba Vacía')}&provincia=burgos")
        comprobar("Com demanar-ne els contractes a l'ajuntament (en castellà)" in H.unescape(ca)
                  and "Com demanar informació al teu ajuntament, pas a pas (en castellà)" in H.unescape(ca),
                  "ficha sin contratos en /ca/: los dos enlaces al derecho de acceso traducidos")
        code, _, ca = get("/ca/guias/contrato-menor")
        comprobar("<b>Altres guies</b>" in ca, "/ca/guias: «Otras guías» traducido")
        code, _, gl = get("/gl/guias/contrato-menor")
        comprobar("<b>Outras guías</b>" in gl, "/gl/guias: «Otras guías» traducido")

        code, _, t = get(f"/?muni={app.quote_plus('Villaprueba Vacía')}&provincia=burgos")
        vacia = t.split("Sin contratos adjudicados encontrados")[1].split("</tr>")[0] if "Sin contratos adjudicados" in t else ""
        comprobar(code == 200 and enlace_acceso in vacia, "ficha sin contratos: la fila vacía enlaza al derecho de acceso")
        aviso = t.split('class="cm-aviso"')[1].split("</div>\n")[0] if 'class="cm-aviso"' in t else ""
        comprobar(enlace_acceso in aviso, "ficha sin menores: el aviso enlaza al derecho de acceso")
        comprobar(enlace_cm not in t, "ficha sin menores: sin sección de menores ni su enlace")

        code, _, t = get(f"/?muni={app.quote_plus('Villaprueba Sin Menores')}&provincia=burgos")
        comprobar(code == 200 and "Sin contratos adjudicados encontrados" not in t, "ficha con licitados: sin fila vacía")
        comprobar(t.count(enlace_acceso) == 1 and enlace_acceso in t.split('class="cm-aviso"')[1],
                  "ficha con licitados y sin menores: un solo enlace, en el aviso de menores")
    finally:
        app._db_contratos_menors_por_municipio = original

    for ruta in ("/guias/no-existe", "/guias/", "/guias/../app"):
        code, _, _t = get(ruta)
        comprobar(code == 404, f"{ruta}: 404 ({code})")


def main():
    parte_a()
    parte_b()
    print(f"{bien[0]} comprobaciones bien, {len(mal)} mal")
    for m in mal:
        print("  MAL:", m)
    sys.exit(1 if mal else 0)


if __name__ == "__main__":
    main()
