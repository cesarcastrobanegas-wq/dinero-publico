# encoding: utf-8
"""Primera página del informe gratis y contratos que acaban (31-12-2026). Datos INVENTADOS, sin red.

  A. informe_pagina1: ventana de 3-6 meses (y 1-9 si hay pocos), sector, provincia, las tres licitaciones, UNA hoja con
     textos muy largos, sin personas físicas, sin precios nuestros, y qué pasa sin fichero o con el fichero viejo.
  B. El fichero vencimientos_place.jsonl.gz que va en el repositorio: formato y sin DNI, NIF ni correos.
  C. En la web: el enlace del aviso, la página /alertas con «un mes gratis» y la marca que ve César.

    python backend/prueba_informe_pagina1.py        (la parte C importa la web; de uno en uno)
"""
import gzip
import io
import json
import os
import re
import sys
import temporal_pruebas
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
import informe_gratis_auto as G  # noqa: E402
import informe_mercado as IM  # noqa: E402
import informe_pagina1 as P1  # noqa: E402

BIEN, MAL = [0], []
AHORA = datetime(2026, 11, 5, 10, 0)
PERSONA = "NOMBRE DE PERSONA FISICA INVENTADA"
AVISO = "https://dinero-publico.com/alertas?tipo=licitaciones&provincia=murcia&mes=1&sector=90"


def comprobar(cond, texto):
    if cond:
        BIEN[0] += 1
    else:
        MAL.append(texto)
        print("  MAL:", texto, flush=True)


def fila(prov, fin, titulo, importe, cpv="90911200", prorroga=False):
    return [prov, fin, "e", "Ayuntamiento de Villainventada", titulo, importe, cpv, 24, prorroga,
            f"https://contrataciondelestado.es/wps/poc?uri=x&idEvl={fin}{importe}"]


def fichero(ruta, filas, hasta="2027-12-31"):
    with gzip.open(ruta, "wt", encoding="utf-8") as f:
        f.write(json.dumps({"version": 1, "datos": "2026-11-04", "desde": "2026-11-01", "hasta": hasta, "n": len(filas)}) + "\n")
        for x in filas:
            f.write(json.dumps(x, ensure_ascii=False, separators=(",", ":")) + "\n")
    return ruta


def licitacion(i, fin, titulo="Servicio de limpieza de edificios municipales", **k):
    return dict(dict(id=f"L{i}", titulo=f"{titulo} {i}", organo="Ayuntamiento de Villainventada", provincia="murcia",
                     cpv="90911200", cpvs=["90911200"], fin_plazo=fin, presupuesto=50000.0, url=f"https://example.org/{i}",
                     procedimiento="9", req={"umbral_eco": 75000}, gar=[], pliegos={"pcap": f"https://example.org/p{i}"}), **k)


def contratos(largo=""):
    out = [dict(titulo=f"Servicio de limpieza {i}", empresa=f"LIMPIEZAS INVENTADAS {i % 8} {largo} SL", nif=f"B9000000{i % 8}",
                importe=10000.0 + 500 * i, fecha="2026-03-15", organo="Ayuntamiento de Villainventada", presupuesto=0)
           for i in range(40)]
    return out


def texto_pdf(ruta):
    from pypdf import PdfReader
    pags = [" ".join(p.extract_text().split()) for p in PdfReader(ruta).pages]
    return pags


def parte_a():
    d = temporal_pruebas.mkdtemp(prefix="pagina1_")
    hoy = AHORA.date()
    LIMP = ["Limpieza"]
    ruta = fichero(os.path.join(d, "v.gz"), [
        fila("murcia", "2027-01-10", "Limpieza que acaba pronto", 90000), fila("murcia", "2027-02-20", "Limpieza del polideportivo", 80000),
        fila("murcia", "2027-03-20", "Limpieza de colegios", 500000, prorroga=True), fila("murcia", "2027-04-20", "Limpieza de oficinas", 70000),
        fila("murcia", "2027-04-21", "Suministro de ordenadores", 70000, cpv="30200000"),
        fila("murcia", "2027-08-20", "Limpieza que acaba tarde", 70000), fila("alicante", "2027-03-20", "Limpieza de otra provincia", 70000)])
    v = P1.datos_vencen("murcia", LIMP, hoy, ruta=ruta)
    comprobar([x["titulo"] for x in v["lista"]] == ["Limpieza del polideportivo", "Limpieza de colegios", "Limpieza de oficinas"]
              and v["meses"] == (3, 6), f"ventana 3-6 meses, sector y provincia ({v})")
    pocos = fichero(os.path.join(d, "p.gz"), [fila("murcia", "2027-01-10", "Limpieza A", 90000), fila("murcia", "2027-07-20", "Limpieza B", 80000)])
    v2 = P1.datos_vencen("murcia", LIMP, hoy, ruta=pocos)
    comprobar(v2["meses"] == (1, 9) and len(v2["lista"]) == 2, "con pocos, la ventana se abre a 1-9 meses")
    comprobar(P1.datos_vencen("murcia", LIMP, hoy, ruta=os.path.join(d, "no.gz")) is None, "sin fichero: sin apartado")
    viejo = fichero(os.path.join(d, "o.gz"), [fila("murcia", "2027-03-01", "Limpieza", 9)], hasta="2027-04-01")
    comprobar(P1.datos_vencen("murcia", LIMP, hoy, ruta=viejo) is None, "fichero que ya no cubre 6 meses: sin apartado")

    lic = [licitacion(1, "2026-11-08 14:00"), licitacion(2, "2026-11-30 14:00"), licitacion(3, "2026-11-20 23:59"),
           licitacion(4, "2026-11-14 12:00", titulo="Servicio de captación de inversores en aplicación de los artículos 36 y 39 de la Ley"), licitacion(5, "2026-12-01 10:00")]
    tres = [x["id"] for x in P1.tres_abiertas(lic, AHORA, LIMP)]
    comprobar(tres == ["L3", "L2", "L5"], f"las tres: con tiempo, que encajen por el título y por fecha ({tres})")
    comprobar([x["id"] for x in P1.tres_abiertas(lic[:2], AHORA, LIMP)] == ["L1", "L2"], "con dos, las dos, la que cierra antes primero")
    comprobar("75.000" in P1.que_pide(lic[0]) and "ROLECE" in P1.que_pide(lic[0]), "lo que pide el anuncio")
    comprobar(P1.que_pide(dict(procedimiento="1")) == "", "sin requisitos en el anuncio no se inventa nada")

    # la web entera del informe, con la base cambiada por contratos inventados
    original = IM.cargar_contratos
    largo = "DE NOMBRE LARGUISIMO PARA COMPROBAR QUE LA HOJA NO SE DESBORDA"
    try:
        for caso, extra, vv, abiertas in (("normal", "", ruta, lic), ("largo", largo, None, None), ("vacio", "", os.path.join(d, "no.gz"), [])):
            if caso == "largo":
                vv = fichero(os.path.join(d, "l.gz"), [fila("murcia", f"2027-03-{i + 1:02d}", "Servicio de limpieza " + largo * 3, 10 ** 6 + i) for i in range(28)])
                abiertas = [licitacion(i, f"2026-11-{15 + i} 14:00", titulo="Limpieza " + largo * 3, organo=largo * 3) for i in range(12)]
            base = contratos(extra)
            base.append(dict(base[0], empresa=PERSONA, nif="", importe=9e6))
            IM.cargar_contratos = lambda *a, **k: [IM_fila(x) for x in base]
            sal = os.path.join(d, caso + ".pdf")
            r = G.generar(dict(provincia="Murcia", sector="limpieza", empresa="Empresa <Rara> & Cía, S.L."), "", abiertas, AHORA, sal,
                          aviso_url=AVISO if caso != "vacio" else "", vencimientos=vv)
            pags = texto_pdf(sal)
            p1 = pags[0]
            comprobar(r["pdf"] == sal and "3. Quién gana" in p1 and "INFORME GRATIS" in p1, f"{caso}: primera página ({r['nota']})")
            comprobar("INFORME GRATIS" not in " ".join(pags[1:]) and "3. Quién gana en tu sector" not in " ".join(pags[1:]), f"{caso}: la primera página es UNA")
            comprobar(len(pags) <= 7, f"{caso}: {len(pags)} páginas")
            comprobar(PERSONA not in " ".join(pags), f"{caso}: ninguna persona física")
            comprobar(("Un mes gratis" in p1) == (caso != "vacio"), f"{caso}: el recuadro del aviso solo con enlace")
            comprobar(not re.search(r"€\s*(al mes|/\s*mes)|tarifa|suscripci", p1, re.I), f"{caso}: sin precios nuestros")
            if caso == "normal":
                comprobar("Empresa <Rara> & Cía, S.L." in p1, "el nombre de la empresa, escapado")
                comprobar("CIERRA" in p1 and "20/11/2026" in p1 and "hora: en el anuncio" in p1, "fecha límite a la vista")
                comprobar("Limpieza de colegios" in p1 and "Posible" in p1 and "estimación" in p1 and "04/11/2026" in p1,
                          "contratos que acaban, con el aviso de que la fecha es estimada")
                comprobar("Limpieza que acaba tarde" not in p1, "los de fuera de la ventana no salen")
                from pypdf import PdfReader
                urls = [str(a.get_object().get("/A", {}).get("/URI", "")) for a in PdfReader(sal).pages[0].get("/Annots", [])]
                comprobar(AVISO in urls and P1.GUIA in urls and P1.LISTA in urls and "https://example.org/p3" in urls, f"enlaces ({urls})")
            if caso == "vacio":
                comprobar("no hay ninguna abierta" in p1 and "Contratos que acaban" not in p1, "sin datos: lo dice y no inventa")
    finally:
        IM.cargar_contratos = original


def IM_fila(x):
    """Un contrato como los que devuelve cargar_contratos, sacado de una base de verdad con lo mínimo."""
    return dict(PLANTILLA, **{k: v for k, v in dict(
        titulo=x["titulo"], empresa=x["empresa"], nif=x["nif"], importe=x["importe"], fecha=x["fecha"], organo=x["organo"]).items() if k in PLANTILLA})


def plantilla():
    """Las claves de un contrato las pone cargar_contratos: se lee uno de una base inventada, como en la otra prueba."""
    import prueba_informe_gratis_auto as PA
    d = temporal_pruebas.mkdtemp(prefix="pagina1_db_")
    ruta = os.path.join(d, "c.db")
    PA.base_sola(ruta)
    return IM.cargar_contratos(ruta, "murcia", "2024-11-05", "2026-11-05", reglas=True)[0]


def parte_b():
    if not os.path.exists(P1.VENCIMIENTOS):
        comprobar(False, "falta vencimientos_place.jsonl.gz")
        return
    n, malas, raros = 0, 0, []
    with gzip.open(P1.VENCIMIENTOS, "rt", encoding="utf-8") as f:
        cab = json.loads(f.readline())
        for linea in f:
            x = json.loads(linea)
            n += 1
            malas += not (len(x) == len(P1.CAMPOS) and cab["desde"] <= x[1] <= cab["hasta"] and x[5] > 0 and x[9].startswith("https://"))
            if re.search(r"\b\d{8}[A-Z]\b|\b[XYZ]\d{7}[A-Z]\b|\S+@\S+\.\w", " ".join((x[3], x[4]))):
                raros.append(n)
    comprobar(n == cab["n"] and n > 1000 and not malas, f"fichero: {n} filas, {malas} mal")
    comprobar(not raros, f"fichero: ningún DNI, NIE ni correo ({len(raros)} filas)")


def parte_c():
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="pagina1_web_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", I18N_PUBLICADOS="gl,ca,eu", DINERO_HILOS_EN_POST_FORK="1",
                      ALERTAS_ACTIVAS="1", INFORME_GRATIS_ACTIVO="1")
    import app
    app.ALERTAS_PUBLICAS = True
    from urllib.parse import parse_qs, urlsplit
    u = app._informe_gratis_aviso_url(dict(provincia="Murcia", sector="obras", cpv=""))
    q = parse_qs(urlsplit(u).query)
    comprobar(q == {"tipo": ["licitaciones"], "provincia": ["murcia"], "mes": ["1"], "sector": ["45"]}, f"enlace del aviso ({u})")
    comprobar("sector" not in parse_qs(urlsplit(app._informe_gratis_aviso_url(dict(provincia="Murcia", sector="suministros", cpv=""))).query),
              "un sector con varias divisiones va sin sector")
    comprobar(app._informe_gratis_aviso_url(dict(provincia="Toda España", sector="obras")) == "", "toda España: sin enlace")
    abierto, app.ALERTAS_PUBLICAS, app.ALERTAS_MES_ABIERTO = app.ALERTAS_MES_ABIERTO, False, False
    comprobar(app._informe_gratis_aviso_url(dict(provincia="Murcia", sector="obras")) == "", "alertas apagadas: sin enlace")
    app.ALERTAS_PUBLICAS, app.ALERTAS_MES_ABIERTO = True, abierto

    def get(ruta):
        p, _, qs = ruta.partition("?")
        c, h, b = app._route_get_i18n(p, app.parse_qs(qs), gzip_ok=False, query_string=qs)
        return c, b.decode("utf-8") if isinstance(b, bytes) else b
    c, t = get("/alertas?" + urlsplit(u).query)
    comprobar(c == 200 and "Un mes gratis de aviso diario" in t and 'name="mes" value="1"' in t, f"/alertas con el mes gratis ({c})")
    c, t = get("/alertas?tipo=licitaciones&provincia=murcia")
    comprobar(c == 200 and "Un mes gratis" not in t and 'name="mes"' not in t, "/alertas de siempre: igual que antes")
    # informe de prueba tras publicar: solo con la clave, sin solicitud ni correo, y el PDF con la página nueva
    ruta = "/admin/informe-gratis-prueba"
    comprobar(app._route_get(ruta, {"hacer": ["1"]})[0] == 403 and app._INFORME_GRATIS_PRUEBA["estado"] == "sin pedir", "prueba sin clave: 403 y no hace nada")
    os.environ["ADMIN_TOKEN"] = "clave-inventada"
    app._TOKEN_CABECERA.set("clave-inventada")
    from unittest import mock
    import time
    with mock.patch.object(app, "_aviso_comentarios_enviar", side_effect=AssertionError("no debe enviar nada")):
        r = app._route_get(ruta, {"hacer": ["1"]})
        for _ in range(120):
            if app._INFORME_GRATIS_PRUEBA["estado"] != "generando":
                break
            time.sleep(0.5)
        c, h, b = app._route_get(ruta, {})[:3]
    comprobar(r[0] == 200 and c == 200 and b[:5] == b"%PDF-", f"informe de prueba con clave ({app._INFORME_GRATIS_PRUEBA['estado']})")
    from pypdf import PdfReader
    comprobar(b[:5] == b"%PDF-" and "INFORME GRATIS" in PdfReader(io.BytesIO(b)).pages[0].extract_text(), "informe de prueba: la página nueva")
    comprobar(not os.path.exists(app._informe_gratis_ruta_db()), "informe de prueba: no crea ninguna solicitud")
    f = dict(tipo="licitaciones", filtros={"provincia": "murcia"}, idioma="es")
    app._alertas_almacen().alta("uno@example.org", etiqueta=app.ALERTAS_MES_MARCA + "x", mes=True, **f)
    app._alertas_almacen().alta("dos@example.org", etiqueta="x", **f)
    app._INFORME_GRATIS_PRUEBA.update(pdf=None)
    b = app._route_get(ruta, {})[2]
    b = b.decode("utf-8") if isinstance(b, bytes) else b
    comprobar(json.loads(b)["mes_gratis"] == {"pedido": 1, "activo": 0, "terminado": 0} and "example" not in b, f"contador del mes gratis, sin correos ({b})")
    app._TOKEN_CABECERA.set("")

    pedidas = []

    class Falso:
        def mes_hay_sitio(self, tope):
            return True

        def alta(self, correo, idioma, tipo, filtros, etiqueta, mes=False):
            pedidas.append(etiqueta)
            return {"resultado": "espera"}
    app._alertas_almacen = lambda: Falso()
    app._alertas_correo_permitido = lambda c: True
    for extra in ({"mes": "1"}, {}):
        app._alertas_post("/alertas/alta", {k: [v] for k, v in dict(
            {"tipo": "licitaciones", "provincia": "murcia", "correo": "prueba@example.org"}, **extra).items()})
    comprobar(len(pedidas) == 2 and pedidas[0] == app.ALERTAS_MES_MARCA + pedidas[1], f"la marca para César ({pedidas})")


if __name__ == "__main__":
    PLANTILLA = plantilla()
    for letra, parte in (("a", parte_a), ("b", parte_b), ("c", parte_c)):      # «... a» pasa solo esa parte
        if not sys.argv[1:] or letra in sys.argv[1:]:
            parte()
    print(f"{BIEN[0]} comprobaciones bien, {len(MAL)} mal")
    sys.exit(1 if MAL else 0)
