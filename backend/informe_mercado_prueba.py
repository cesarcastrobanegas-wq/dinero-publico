# encoding: utf-8
"""Prueba sin red del informe de mercado (informe_mercado.py) con una base INVENTADA en un fichero temporal.

Comprueba: personas físicas nunca con nombre ni NIF en el PDF, NIF de persona física rechazado, menores repetidos
entre fuentes contados una vez, importe repetido de un acuerdo marco repartido, adjudicatario «No localizada» aparte,
alias de organismos, sector fijado con --sector en modo empresa, licitaciones que encajan por CPV y PDF de 3-5 páginas.
Uso: python backend/informe_mercado_prueba.py   (necesita reportlab y pypdf o pypdfium2 para contar páginas)
"""
import json
import os
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import informe_mercado as I  # noqa: E402

FALLOS = []


def ok(cond, txt):
    print(("OK   " if cond else "FALLO") + " " + txt)
    if not cond:
        FALLOS.append(txt)


def base(ruta):
    db = sqlite3.connect(ruta)
    db.execute("CREATE TABLE municipios (municipio TEXT, provincia TEXT, data TEXT)")
    db.execute("CREATE TABLE contratos_menors_locales (id TEXT, municipio TEXT, organisme TEXT, adjudicatari TEXT, "
               "import_num REAL, data_adjudicacio TEXT, tipus_contracte TEXT, descripcio TEXT, codi_cpv TEXT, "
               "exercici TEXT, ts TEXT, provincia TEXT, fuente TEXT, nif TEXT)")
    formales = []
    for i in range(30):
        formales.append(dict(titulo=f"Servicio de limpieza de colegios lote {i}", empresa="LIMPIEZAS PRUEBA SL",
                             nif="B00000001", importe_num=20000 + i * 1000, fecha=f"2025-{1 + i % 12:02d}-15",
                             organo="Junta de Gobierno Local del Ayuntamiento de Villaprueba", licitacion_id=f"E{i}",
                             cargo="Administrador único", directivo="NOMBRE DE ADMINISTRADOR QUE NO DEBE SALIR"))
    for i in range(12):
        formales.append(dict(titulo="Limpieza de dependencias municipales", empresa="BRILLO COMPETIDOR SA",
                             nif="A00000002", importe_num=50000, fecha=f"2025-{1 + i % 12:02d}-10",
                             organo="Pleno del Ayuntamiento de Villaprueba", licitacion_id=f"F{i}", cargo=""))
    # acuerdo marco: mismo expediente e importe para tres empresas
    for emp, nif in (("UNA SL", "B00000003"), ("OTRA SL", "B00000004"), ("TERCERA SL", "B00000005")):
        formales.append(dict(titulo="Acuerdo marco de limpieza viaria", empresa=emp, nif=nif, importe_num=900000,
                             fecha="2025-06-01", organo="Ayuntamiento de Villaprueba", licitacion_id="AM1", cargo=""))
    formales.append(dict(titulo="Concesión de limpieza de playas", empresa="No localizada", nif="",
                         importe_num=5000000, fecha="2025-07-01", organo="Ayuntamiento de Villaprueba",
                         licitacion_id="X1", cargo=""))
    formales.append(dict(titulo="Limpieza de un local", empresa="PERSONA FISICA DE PRUEBA", nif="00000000T",
                         importe_num=9000, fecha="2025-03-01", organo="Ayuntamiento de Villaprueba",
                         licitacion_id="P1", cargo="Persona física"))
    formales.append(dict(titulo="Obras de pavimentación", empresa="OBRAS AJENAS SL", nif="B00000006",
                         importe_num=300000, fecha="2025-04-01",
                         organo="Gerencia de la Empresa Municipal de Aguas y Saneamiento de Murcia S.A.",
                         licitacion_id="O1", cargo=""))
    # 06-12-2026: licitaciones sin contrato (desistida y desierta), un contrato repetido y una consejería renombrada
    formales.append(dict(titulo="Concesión del servicio de limpieza viaria y alcantarillado", empresa="No localizada",
                         nif="", importe_num=200000000, fecha="2025-10-31", organo="Pleno del Ayuntamiento de Villaprueba",
                         licitacion_id="D1", cargo="", resultado_code="4", importe_tipo="presupuesto"))
    formales.append(dict(titulo="Limpieza de la piscina municipal", empresa="No localizada", nif="", importe_num=10000,
                         fecha="2025-09-01", organo="Ayuntamiento de Villaprueba", licitacion_id="D2", cargo="",
                         resultado_code="3", importe_tipo="presupuesto"))
    for f, url in (("2025-08-01", "https://ejemplo.test/l?id=1"), ("2025-08-05", "https://ejemplo.test/l?id=1#adj-2")):
        formales.append(dict(titulo="Limpieza de edificios, lote 2", empresa="DUPLICADA SA", nif="A00000007",
                             importe_num=70000, fecha=f, organo="Ayuntamiento de Villaprueba", licitacion_id="DUP1",
                             cargo="", lotes=["2"], resultado_code="9", url=url))
    for org, exp in (("Consejería de Fomento e Infraestructuras de la Región de Murcia", "C1"),
                     ("Consejería de Infraestructuras y Desarrollo Territorial de la Región de Murcia", "C2")):
        formales.append(dict(titulo="Limpieza de oficinas", empresa="BRILLO COMPETIDOR SA", nif="A00000002",
                             importe_num=25000, fecha="2025-11-11", organo=org, licitacion_id=exp, cargo=""))
    # 06-12-2026 (decisión f): adjudicado, pero la fuente solo da el presupuesto de licitación
    formales.append(dict(titulo="Limpieza del mercado de abastos", empresa="LIMPIEZAS PRUEBA SL", nif="B00000001",
                         importe_num=400000, fecha="2025-05-20", organo="Ayuntamiento de Villaprueba",
                         licitacion_id="PR1", cargo="", resultado_code="8", importe_tipo="presupuesto"))
    db.execute("INSERT INTO municipios VALUES (?,?,?)", ("villaprueba", "murcia", json.dumps({"contratos": formales})))
    menores = [("m1", "PERSONA AUTONOMA", 3000, "2025-02-02", "90910000", "00000001R", "propia"),
               ("m2", "LIMPIEZAS PRUEBA SL", 4000, "2025-05-05", "90911200", "B00000001", "propia"),
               ("m3", "LIMPIEZAS PRUEBA S.L.", 4000, "2025-05-05", "90911200", "B00000001", "place")]   # repetido
    for i, nombre, imp, f, cpv, nif, fuente in menores:
        db.execute("INSERT INTO contratos_menors_locales (id, municipio, organisme, adjudicatari, import_num, "
                   "data_adjudicacio, descripcio, codi_cpv, provincia, fuente, nif) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                   (i, "villaprueba", "Ayuntamiento de Villaprueba", nombre, imp, f, "Limpieza", cpv, "murcia",
                    fuente, nif))
    db.commit()
    db.close()


def paginas(ruta):
    try:
        import pypdfium2
        return len(pypdfium2.PdfDocument(ruta))
    except ImportError:
        from pypdf import PdfReader
        return len(PdfReader(ruta).pages)


def texto_pdf(ruta):
    try:
        import pypdfium2
        return "\n".join(p.get_textpage().get_text_range() for p in pypdfium2.PdfDocument(ruta))
    except ImportError:
        from pypdf import PdfReader
        return "\n".join(p.extract_text() for p in PdfReader(ruta).pages)


def main():
    d = tempfile.mkdtemp(prefix="informe_mercado_")
    ruta_db = os.path.join(d, "copia.db")
    base(ruta_db)
    cs = I.cargar_contratos(ruta_db, "murcia", "2024-10-10", "2026-10-10")
    ok(len([r for r in cs if r["tipo"] == "menor"]) == 2, "menor repetido entre fuentes contado una vez")
    am = [r for r in cs if r["texto"].startswith("Acuerdo marco")]
    ok(all(abs(r["importe"] - 300000) < 0.01 for r in am), "acuerdo marco repartido entre sus 3 adjudicatarias")
    ok(any(r["organismo"] == "Aguas de Murcia (EMUASA)" for r in cs), "alias de EMUASA")
    ok(any(r["organismo"] == "Ayuntamiento de Villaprueba" and r["texto"].startswith("Servicio de limpieza de")
           for r in cs), "«Junta de Gobierno Local del Ayuntamiento de X» -> «Ayuntamiento de X»")
    ahora = datetime(2026, 11, 4, 10, 0)
    lic = [dict(id="L1", titulo="Servicio de limpieza del polideportivo", organo="Ayuntamiento de Villaprueba",
                fin_plazo="2026-11-20 14:00", presupuesto="40000", cpvs=["90911200"], cpv="90911200",
                url="https://ejemplo.test/a?b=1&c=2", req={}, provincia="murcia"),
           dict(id="L2", titulo="Suministro de ordenadores", organo="Ayuntamiento de Villaprueba",
                fin_plazo="2026-11-21 14:00", presupuesto="30000", cpvs=["30213000"], cpv="30213000", req={},
                provincia="murcia")]
    A = I.analizar(cs, lic, sector="Limpieza")
    ok([x["id"] for x in A["abiertas"]] == ["L1"], "solo encaja la licitación de limpieza (por CPV)")
    ok(A["sin_adj"]["n"] == 1 and A["sin_adj"]["importe"] == 5000000, "«No localizada» va aparte")
    ok(all(a["nif"][0] in I.LETRAS_SOCIEDAD for a in A["ranking"]), "el ranking solo tiene sociedades")
    ok(A["otros"]["n"] == 2, "persona física y autónomo sumados sin nombre")
    pdf = os.path.join(d, "sector.pdf")
    n, _ = I.informe_pdf(pdf, A, "murcia", "2024-10-10", "2026-10-10", ahora)
    ok(1 <= paginas(pdf) <= 5, f"PDF de sector con {paginas(pdf)} páginas (máx. 5)")
    t = texto_pdf(pdf)
    ok("PERSONA FISICA" not in t.upper() and "PERSONA AUTONOMA" not in t.upper(), "ninguna persona física con nombre")
    ok("00000000T" not in t and "00000001R" not in t, "ningún NIF de persona física")
    ok("NOMBRE DE ADMINISTRADOR" not in t.upper(), "nunca el administrador (campo directivo)")
    ok("LIMPIEZAS PRUEBA SL" in t.upper() and "BRILLO COMPETIDOR" in t.upper(), "las sociedades salen con nombre")
    try:
        I.analizar(cs, lic, nif="00000000T")
        ok(False, "NIF de persona física rechazado")
    except SystemExit:
        ok(True, "NIF de persona física rechazado")
    E = I.analizar(cs, lic, nif="B00000001", sector="Limpieza")
    ok(E["sectores"] == ["Limpieza"] and E["empresa"]["nombre"] == "LIMPIEZAS PRUEBA SL", "modo empresa con --sector")
    pdf2 = os.path.join(d, "empresa.pdf")
    I.informe_pdf(pdf2, E, "murcia", "2024-10-10", "2026-10-10", ahora)
    t2 = texto_pdf(pdf2)
    ok("Contratos ganados por LIMPIEZAS PRUEBA SL" in t2, "modo empresa: apartado de sus contratos")
    ok(1 <= paginas(pdf2) <= 5, f"PDF de empresa con {paginas(pdf2)} páginas (máx. 5)")
    # recuadro final de contacto: por defecto correo y web, sin teléfono (no está en el repo); sin precios
    ok("¿Quiere este informe para su empresa?" in t and "contacto@dinero-publico.com" in t
       and "dinero-publico.com" in t, "recuadro de contacto con correo y web por defecto")
    ok("Teléfono" not in t, "sin teléfono si no se pasa --contacto-tel")
    ok("€/mes" not in t and "precio" not in t.lower(), "el recuadro no lleva precios")
    pdf3 = os.path.join(d, "contacto.pdf")
    I.informe_pdf(pdf3, A, "murcia", "2024-10-10", "2026-10-10", ahora,
                  contacto={"tel": "600 000 000", "email": "x@ejemplo.test", "web": "ejemplo.test"})
    t3 = texto_pdf(pdf3)
    ok("600 000 000" in t3 and "x@ejemplo.test" in t3, "con --contacto-tel sale el teléfono")
    pdf4 = os.path.join(d, "sin_contacto.pdf")
    I.informe_pdf(pdf4, A, "murcia", "2024-10-10", "2026-10-10", ahora, contacto={})
    ok("¿Quiere este informe" not in texto_pdf(pdf4), "sin datos de contacto no hay recuadro")
    ok("620" not in open(I.__file__, encoding="utf-8").read(), "ningún teléfono escrito en el código")
    tt = " ".join(t.split())
    ok("Organismo que más importe adjudica:" in tt and "adjudica es " not in tt,
       "«Organismo que más importe adjudica: …» (sin «es Ayuntamiento de…», que se comía el artículo)")
    # 02-12-2026: subvenciones abiertas (leídas de la página pública, aquí de un trozo de HTML inventado) y --cpv
    html_subv = (
        '<table><tr><th>Convocatoria</th></tr>'
        '<tr><td><a class="conv-tit" href="https://www.infosubvenciones.es/bdnstrans/GE/es/convocatorias/1" '
        'target="_blank" rel="noopener">Ayudas a la digitalizaci&oacute;n de pymes</a><div class="lid">CONSEJER&Iacute;A '
        'DE PRUEBA · Industria · Pymes y autónomos · BDNS 1</div></td><td class="fue-importe">250.000,00 €</td>'
        '<td style="white-space:nowrap">15/01/2027<div class="lid">quedan 44 días</div></td></tr>'
        '<tr><td><a class="conv-tit" href="https://www.infosubvenciones.es/bdnstrans/GE/es/convocatorias/2" '
        'target="_blank" rel="noopener">Ayudas ya cerradas</a><div class="lid">AYUNTAMIENTO DE PRUEBA · BDNS 2</div></td>'
        '<td class="fue-importe">1.000,00 €</td><td style="white-space:nowrap">01/01/2020</td></tr></table>')
    sv = I.leer_subvenciones_html(html_subv)
    ok(len(sv) == 2 and sv[0]["titulo"] == "Ayudas a la digitalización de pymes" and sv[0]["importe"] == 250000
       and sv[0]["fin"] == "2027-01-15" and sv[0]["url"].endswith("/1"), "subvenciones: se leen de la página")
    import urllib.request as _ur
    original = _ur.urlopen

    class _Resp:
        def __init__(self, b):
            self.b = b

        def read(self):
            return self.b

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    pedidas = []
    _ur.urlopen = lambda req, timeout=0: pedidas.append(req.full_url) or _Resp(html_subv.encode("utf-8"))
    try:
        sv = I.cargar_subvenciones("murcia", "90", base="https://ejemplo.test/convocatorias")
    finally:
        _ur.urlopen = original
    ok([x["titulo"] for x in sv] == ["Ayudas a la digitalización de pymes"], "subvenciones: fuera las ya cerradas")
    ok(pedidas and "tab=subvenciones" in pedidas[0] and "provincia=murcia" in pedidas[0] and "benef=pymes" in pedidas[0]
       and "sector=90" in pedidas[0] and "@" not in pedidas[0], "subvenciones: la dirección pedida (sin datos de nadie)")
    _ur.urlopen = lambda *a, **k: (_ for _ in ()).throw(OSError("sin red"))
    try:
        ok(I.cargar_subvenciones("murcia", "90") == [], "subvenciones: sin red, lista vacía y el informe sigue")
    finally:
        _ur.urlopen = original
    A["subvenciones"] = sv
    pdf5 = os.path.join(d, "subvenciones.pdf")
    I.informe_pdf(pdf5, A, "murcia", "2024-10-10", "2026-10-10", ahora)
    t5 = " ".join(texto_pdf(pdf5).split())
    ok("Subvenciones abiertas para pymes y autónomos" in t5 and "Ayudas a la digitalización de pymes" in t5
       and "250.000" in t5, "subvenciones: apartado en el PDF")
    ok("1 subvención abierta" in t5, "subvenciones: línea en «Lo más importante»")
    ok(1 <= paginas(pdf5) <= 5, f"PDF con subvenciones con {paginas(pdf5)} páginas (máx. 5)")
    A["subvenciones"] = []
    I.informe_pdf(pdf5, A, "murcia", "2024-10-10", "2026-10-10", ahora)
    ok("Hoy no hay subvenciones abiertas" in " ".join(texto_pdf(pdf5).split()), "subvenciones: sin ninguna, lo dice")
    del A["subvenciones"]
    ok(I.titulo_subvencion("Resolución de 6 de mayo de 2026, del Director del Instituto de Prueba, por delegación, de "
                           "convocatoria de ayudas a la exportación") == "Convocatoria de ayudas a la exportación"
       and I.titulo_subvencion("Ayudas al comercio") == "Ayudas al comercio",
       "subvenciones: el título va a lo que importa (sin «Resolución de … del Director …»)")
    ok(I.corto("uno dos tres cuatro", 12) == "uno dos…", "subvenciones: el detalle se corta por palabra entera")
    ok(I.sector_por_cpv("45") =="Construcción y obra civil" and I.sector_por_cpv("9091") == "Limpieza"
       and I.sector_por_cpv("72") == "Informática y telecomunicaciones", "--cpv: sector por código CPV")
    try:
        I.main(["--db", ruta_db, "--cpv", "99", "--salida", os.path.join(d, "x.pdf"), "--sin-subvenciones"])
        ok(False, "--cpv sin sector: error")
    except SystemExit as e:
        ok(e.code == 2, "--cpv sin sector: error")
    # ── 06-12-2026: revisión de las muestras de Murcia ──
    # 2 y 3) desiertas/desistidas fuera de los contratos (San Javier: 224 M€ de una concesión desistida)
    ok(not any(r["exp"] in ("D1", "D2") for r in A["contratos"]), "desistida y desierta no cuentan como contratos")
    ok(A["fallidas"]["n"] == 2 and A["fallidas"]["presupuesto"] == 200010000
       and A["fallidas"]["motivos"] == {"desistida": 1, "desierta": 1}, "desistida y desierta, contadas aparte")
    ok(A["sin_adj"]["n"] == 1, "«Adjudicatario no publicado» solo con el que sí se adjudicó (X1)")
    vp = next(o for o in A["organismos"] if o["nombre"] == "Ayuntamiento de Villaprueba")
    ok(vp["importe"] < 10000000, "el presupuesto de la desistida no infla el importe del organismo")
    ok("1 desierta y 1 desistida" in tt or "1 desistida y 1 desierta" in tt,
       "el PDF explica las licitaciones que quedaron sin contrato")
    ok("no hubo adjudicatario porque no hubo contrato" in tt and "sin decir a quién" in tt,
       "el PDF explica «Adjudicatario no publicado» y las que no están en la tabla")
    ok(I.motivos_txt(__import__("collections").Counter({"desierta": 3, "desistida": 1, "renuncia": 1}))
       == "3 desiertas, 1 desistida y 1 con renuncia", "motivos en texto")
    # contrato repetido (fila por licitación y fila por adjudicación, mismo lote): una vez
    ok(len([r for r in cs if r["exp"] == "DUP1"]) == 1, "contrato repetido (mismo expediente, lote e importe) una vez")
    # 5) consejería renombrada: un solo organismo, con el nombre actual
    cons = {r["organismo"] for r in cs if r["exp"] in ("C1", "C2")}
    ok(cons == {"Consejería de Infraestructuras y Desarrollo Territorial de la Región de Murcia"},
       "consejería renombrada agrupada con el nombre actual")
    ok("Consejería de Fomento" not in tt, "el nombre antiguo de la consejería no sale")
    # 4) limpieza = CPV 909 (el 90900000 a secas también)
    ok(all(I.sector_por_cpv(c) == "Limpieza" for c in ("909", "90900000", "9091", "90919200", "90920000"))
       and I.sector_por_cpv("90500000") == "Medio ambiente y residuos", "limpieza = CPV 909; 905 sigue en residuos")
    # «Alcantarilla» (municipio) no es obra; «alcantarillado» sí
    ok(I.sector_por_texto("Suministro de material de oficina para el Ayuntamiento de Alcantarilla")
       != "Construcción y obra civil" and I.sector_por_texto("Renovación de la red de alcantarillado")
       == "Construcción y obra civil", "«Alcantarilla» no hace obra a un contrato; «alcantarillado» sí")
    # 1) licitaciones: margen de días y fecha de los datos
    zips_falsos = {"a.zip": {
        "V1": dict(id="V1", actualizado="2026-12-02T20:00:00", estado="PUB", provincia="murcia",
                   fin_plazo="2026-12-02 10:00"),
        "V2": dict(id="V2", actualizado="2026-12-01T09:00:00", estado="PUB", provincia="murcia",
                   fin_plazo="2026-12-02 23:59"),
        "V3": dict(id="V3", actualizado="2026-12-01T09:00:00", estado="PUB", provincia="murcia",
                   fin_plazo="2026-12-03 14:00"),
        "V4": dict(id="V4", actualizado="2026-11-20T09:00:00", estado="PUB", provincia="murcia",
                   fin_plazo="2026-12-10 23:59"),
        "V5": dict(id="V5", actualizado="2026-11-20T09:00:00", estado="ADJ", provincia="murcia",
                   fin_plazo="2026-12-20 23:59")}}
    leer_original = I._leer_zip
    I._leer_zip = lambda ruta: zips_falsos[os.path.basename(ruta)]
    try:
        ahora2 = datetime(2026, 12, 2, 23, 55)
        info = {}
        sin_margen = I.cargar_licitaciones(["a.zip"], "murcia", ahora2, cache=False)
        con_margen = I.cargar_licitaciones(["a.zip"], "murcia", ahora2, cache=False, margen_dias=2, info=info)
    finally:
        I._leer_zip = leer_original
    ok(sorted(x["id"] for x in sin_margen) == ["V2", "V3", "V4"], "licitaciones: fuera las ya cerradas y las no PUB")
    ok([x["id"] for x in con_margen] == ["V4"], "licitaciones: con margen de 2 días, fuera las que cierran ya")
    ok(info["datos_hasta"][:10] == "2026-12-02" and info["cierran_ya"] == 2, "licitaciones: fecha de los datos")
    A["lic_info"] = {"datos_hasta": "2026-11-01T10:00:00", "corte": "2026-11-06 10:00"}
    pdf6 = os.path.join(d, "datos_lic.pdf")
    I.informe_pdf(pdf6, A, "murcia", "2024-10-10", "2026-10-10", ahora)
    t6 = " ".join(texto_pdf(pdf6).split())
    ok("(datos de PLACE del 01/11/2026)" in t6 and "Solo las que cierran a partir del 06/11/2026" in t6,
       "el PDF dice de qué día son los datos de PLACE y desde cuándo cierran las que enseña")
    ok(t6.count("todos sus años (no importe anual)") >= 2 and "Cada importe es el total del contrato, todos sus años" in t6,
       "el PDF avisa de que los importes son el total de todos los años del contrato")
    del A["lic_info"]
    # f) contratos adjudicados cuyo importe es el presupuesto de licitación: en el método y marcados en las tablas
    ok(A["presupuesto"] == {"n": 1, "importe": 400000}, "1 contrato por su presupuesto (la desistida no cuenta)")
    lp = next(a for a in A["ranking"] if a["nif"] == "B00000001")
    vp = next(o for o in A["organismos"] if o["nombre"] == "Ayuntamiento de Villaprueba")
    ok(lp["n_pres"] == 1 and vp["n_pres"] == 1 and not any(a["n_pres"] for a in A["ranking"] if a is not lp),
       "solo la empresa y el organismo de ese contrato llevan la marca")
    ok("En 1 contrato (400.000 €) el importe es el presupuesto de licitación, porque la fuente no publica lo "
       "adjudicado; en las tablas van marcados con *" in t6, "el método dice cuántos contratos van por su presupuesto")
    ok(I.eur(lp["importe"]) + "*" in t6 and I.eur(vp["importe"]) + "*" in t6
       and t6.count("* Incluye contratos cuyo importe es el presupuesto de licitación") == 2,
       "marca * en adjudicatarias y organismos, con su nota bajo cada tabla")
    ok(I.eur(next(a for a in A["ranking"] if a["nif"] == "A00000002")["importe"]) + "*" not in t6,
       "sin marca en la empresa que no tiene ninguno")
    pdf7 = os.path.join(d, "empresa_pres.pdf")
    I.informe_pdf(pdf7, E, "murcia", "2024-10-10", "2026-10-10", ahora)
    t7 = " ".join(texto_pdf(pdf7).split())
    ok("400.000 €*" in t7 and "Importe = presupuesto de licitación: la fuente no publica lo adjudicado" in t7,
       "modo empresa: el contrato marcado en su tabla")
    A0 = I.analizar([r for r in cs if r["exp"] != "PR1"], lic, sector="Limpieza")
    pdf8 = os.path.join(d, "sin_pres.pdf")
    I.informe_pdf(pdf8, A0, "murcia", "2024-10-10", "2026-10-10", ahora)
    t8 = " ".join(texto_pdf(pdf8).split())
    ok("presupuesto de licitación" not in t8, "sin ninguno, ni frase en el método ni nota")

    # 06-12-2026: licitaciones abiertas desde nuestra web (/convocatorias) o desde una copia, en vez de los ZIP
    def fila_web(url, titulo, organo, importe, fin):
        return (f'<tr><td><a class="conv-tit" href="{url}" target="_blank" rel="noopener">{titulo}</a>'
                f'<div class="lid">{organo} · Murcia · Servicios · Servicios de alcantarillado y limpieza</div></td>'
                f'<td class="fue-importe">{importe}<div class="lid">sin IVA</div></td>'
                f'<td style="white-space:nowrap">{fin}<div class="lid">quedan días</div></td></tr>')
    f1 = (ahora + timedelta(days=1)).strftime("%d/%m/%Y 14:00")
    f10 = (ahora + timedelta(days=10)).strftime("%d/%m/%Y 14:00")
    f12 = (ahora + timedelta(days=12)).strftime("%d/%m/%Y")
    paginas_web = {
        1: "<table>" + fila_web("https://x/l1", "Limpieza de colegios inventada", "Ayuntamiento de Villaprueba",
                                "12.345,67 €", f10)
           + fila_web("https://x/l2", "Limpieza que cierra mañana", "Ayuntamiento de Villaprueba", "1.000,00 €", f1)
           + '</table><a href="/convocatorias?provincia=murcia&amp;sector=90&amp;pag=2">siguiente</a>',
        2: "<table>" + fila_web("https://x/l3", "Recogida de residuos inventada", "Ayuntamiento de Otroprueba",
                                "—", f12) + "</table>"}
    pedidas = []

    def abrir_falso(url):
        pedidas.append(url)
        return paginas_web[2 if "pag=2" in url else 1]
    info_w = {}
    lw = I.cargar_licitaciones_web("murcia", ["90"], ahora, margen_dias=2, base="https://web-de-prueba/convocatorias",
                                   info=info_w, abrir=abrir_falso)
    ok(len(pedidas) == 2 and all("provincia=murcia" in u and "sector=90" in u for u in pedidas),
       "web: pide la provincia y la división CPV, y pasa de página")
    ok(sorted(x["url"] for x in lw) == ["https://x/l1", "https://x/l3"] and info_w["cierran_ya"] == 1,
       "web: la que cierra antes del margen no sale")
    l1 = next(x for x in lw if x["url"] == "https://x/l1")
    l3 = next(x for x in lw if x["url"] == "https://x/l3")
    ok(abs(l1["presupuesto"] - 12345.67) < 0.001 and l3["presupuesto"] == 0 and l3["fin_plazo"].endswith("23:59"),
       "web: importe y fin de plazo bien leídos («—» = sin importe; sin hora = 23:59)")
    ok(I.encaja(l1, ["Limpieza"]) and not I.encaja(l3, ["Limpieza"]) and I.encaja(l3, ["Medio ambiente y residuos"]),
       "web: en la división 90 decide el objeto entre limpieza y residuos")
    Aw = I.analizar(cs, lw, sector="Limpieza")
    Aw["lic_info"] = info_w
    pdf9 = os.path.join(d, "web.pdf")
    I.informe_pdf(pdf9, Aw, "murcia", "2024-10-10", "2026-10-10", ahora)
    t9 = " ".join(texto_pdf(pdf9).split())
    ok("dinero-publico.com/convocatorias" in t9 and "datos de PLACE del" not in t9,
       "web: el método dice de dónde salen las licitaciones")
    copia = os.path.join(d, "lic.db")
    con = sqlite3.connect(copia)
    con.execute("CREATE TABLE licitaciones (id TEXT, actualizado TEXT, estado TEXT, fin_plazo TEXT, titulo TEXT, url TEXT, "
                "organo TEXT, provincia TEXT, cpv TEXT, cpv2 TEXT, tipo TEXT, procedimiento TEXT, presupuesto REAL, "
                "lotes INTEGER, requisitos TEXT)")
    fin_db = (ahora + timedelta(days=9)).strftime("%Y-%m-%d 14:00")
    con.executemany("INSERT INTO licitaciones VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [
        ("D1", "2026-12-05T10:00", "PUB", fin_db, "Limpieza de dependencias", "u1", "Org", "murcia", "90910000", "90",
         "2", "1", 5000, 0, '{"clasificacion": "U-1"}'),
        ("D2", "2026-12-05T11:00", "PUB", fin_db, "Limpieza en otra provincia", "u2", "Org", "alicante", "90910000",
         "90", "2", "1", 5000, 0, None),
        ("D3", "2026-12-05T12:00", "EV", fin_db, "Limpieza ya cerrada", "u3", "Org", "murcia", "90910000", "90", "2",
         "1", 5000, 0, None)])
    con.commit()
    con.close()
    info_d = {}
    ld = I.cargar_licitaciones_db(copia, "murcia", ahora, margen_dias=2, info=info_d)
    ok([x["id"] for x in ld] == ["D1"] and ld[0]["req"] == {"clasificacion": "U-1"} and info_d["datos_hasta"] == "2026-12-05",
       "copia: solo las abiertas de la provincia, con sus requisitos")
    print(f"\n{'TODO BIEN' if not FALLOS else str(len(FALLOS)) + ' FALLOS'} (ficheros en {d})")
    sys.exit(1 if FALLOS else 0)


if __name__ == "__main__":
    main()
