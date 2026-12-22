# encoding: utf-8
"""Prueba sin red del informe para empresas que van a licitar (21-12-2026), con datos INVENTADOS en un fichero temporal.

Comprueba: el lector de PLACE saca garantías, criterios de adjudicación (también los de los lotes) y fondos europeos
(no en las invitaciones de un SDA) y los guarda en el JSON de requisitos; los textos de plazo, solvencia, garantías y
criterios (porcentajes solo si los pesos suman 100); la baja de adjudicación (solo PLACE, sin lotes, una adjudicataria,
0-70 %); los fondos como /fondos-ue; en cada organismo la baja mediana y la sociedad que más gana; el historial de
cada licitación abierta por su organismo; las subvenciones de la tabla (con la marca del Plan de Recuperación); el PDF
con la ficha «Antes de presentarse» y el apartado de fondos; y el informe gratis con subvenciones.
Uso: python backend/prueba_informe_licitar.py   (necesita reportlab y pypdf o pypdfium2)
"""
import json
import os
import sqlite3
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import filtro_licitaciones as FLIC  # noqa: E402
import informe_gratis_auto as IGAUTO  # noqa: E402
import informe_mercado as I  # noqa: E402
import licitaciones_place as LIC  # noqa: E402
from informe_mercado_prueba import texto_pdf  # noqa: E402

FALLOS = []
OBRAS = "Construcción y obra civil"
ORG = "Ayuntamiento de Villaprueba"
AHORA = datetime(2026, 12, 21, 19, 0)


def ok(cond, txt):
    print(("OK   " if cond else "FALLO") + " " + txt)
    if not cond:
        FALLOS.append(txt)


def entrada(titulo="Obras de pavimentación de la calle Mayor", criterios_en_lote=False):
    crit = ("<cac:AwardingTerms>"
            "<cac:AwardingCriteria><cbc:AwardingCriteriaTypeCode>OBJ</cbc:AwardingCriteriaTypeCode>"
            "<cbc:Description>Oferta económica</cbc:Description><cbc:WeightNumeric>60</cbc:WeightNumeric>"
            "</cac:AwardingCriteria>"
            "<cac:AwardingCriteria><cbc:AwardingCriteriaTypeCode>OBJ</cbc:AwardingCriteriaTypeCode>"
            "<cbc:Description>Ampliación del plazo de garantía</cbc:Description><cbc:WeightNumeric>10</cbc:WeightNumeric>"
            "</cac:AwardingCriteria>"
            "<cac:AwardingCriteria><cbc:AwardingCriteriaTypeCode>SUBJ</cbc:AwardingCriteriaTypeCode>"
            "<cbc:Description>Memoria técnica</cbc:Description><cbc:WeightNumeric>30</cbc:WeightNumeric>"
            "</cac:AwardingCriteria></cac:AwardingTerms>")
    garantias = ("<cac:RequiredFinancialGuarantee><cbc:GuaranteeTypeCode>2</cbc:GuaranteeTypeCode>"
                 "<cbc:AmountRate>5</cbc:AmountRate></cac:RequiredFinancialGuarantee>"
                 "<cac:RequiredFinancialGuarantee><cbc:GuaranteeTypeCode>1</cbc:GuaranteeTypeCode>"
                 "<cbc:LiabilityAmount currencyID=\"EUR\">3000</cbc:LiabilityAmount></cac:RequiredFinancialGuarantee>")
    lote = ""
    if criterios_en_lote:
        lote = ("<cac:ProcurementProjectLot><cbc:ID>1</cbc:ID><cac:TenderingTerms>" + crit + "</cac:TenderingTerms>"
                "<cac:ProcurementProject><cbc:Name>Lote 1</cbc:Name></cac:ProcurementProject>"
                "</cac:ProcurementProjectLot>")
    return ("<entry><id>https://contrataciondelestado.es/sindicacion/licitacionesPerfilContratante/1</id>"
            "<link href=\"https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&amp;idEvl=X1\"/>"
            f"<title>{titulo}</title><updated>2026-12-20T10:00:00.000+01:00</updated>"
            "<cac-place-ext:ContractFolderStatus><cbc:ContractFolderID>EXP-1</cbc:ContractFolderID>"
            "<cbc-place-ext:ContractFolderStatusCode>PUB</cbc-place-ext:ContractFolderStatusCode>"
            "<cac-place-ext:LocatedContractingParty><cac:Party><cac:PartyName><cbc:Name>Junta de Gobierno Local del "
            "Ayuntamiento de Villaprueba</cbc:Name></cac:PartyName></cac:Party></cac-place-ext:LocatedContractingParty>"
            "<cac:ProcurementProject><cbc:TypeCode>3</cbc:TypeCode><cac:BudgetAmount>"
            "<cbc:TaxExclusiveAmount currencyID=\"EUR\">200000</cbc:TaxExclusiveAmount></cac:BudgetAmount>"
            "<cac:RequiredCommodityClassification><cbc:ItemClassificationCode>45233222</cbc:ItemClassificationCode>"
            "</cac:RequiredCommodityClassification><cac:RealizedLocation><cbc:CountrySubentityCode>ES514"
            "</cbc:CountrySubentityCode></cac:RealizedLocation></cac:ProcurementProject>"
            "<cac:TenderingTerms>" + garantias + ("" if criterios_en_lote else crit)
            + "<cac:FundingProgramCode>PRTR</cac:FundingProgramCode></cac:TenderingTerms>"
            "<cac:TenderingProcess><cbc:ProcedureCode>1</cbc:ProcedureCode><cac:TenderSubmissionDeadlinePeriod>"
            "<cbc:EndDate>2027-01-15</cbc:EndDate><cbc:EndTime>14:00:00</cbc:EndTime>"
            "</cac:TenderSubmissionDeadlinePeriod></cac:TenderingProcess>" + lote
            + "</cac-place-ext:ContractFolderStatus></entry>")


def lector():
    r = LIC.analizar_entrada(entrada())
    ok(r["gar"] == [["2", 5.0, None], ["1", None, 3000.0]], f"garantías definitiva 5 % y provisional 3.000 € ({r['gar']})")
    ok([c[:2] for c in r["crit"]] == [["OBJ", 60.0], ["OBJ", 10.0], ["SUBJ", 30.0]], "tres criterios con su peso")
    ok(r["fondos"] == ["PRTR"], "fondos: Plan de Recuperación")
    d = FLIC.desde_fila({"requisitos": LIC.requisitos_json(r)})
    ok(d.get("gar") == r["gar"] and d.get("crit") == r["crit"] and d.get("fondos") == ["PRTR"],
       "garantías, criterios y fondos pasan por el JSON de la tabla")
    r2 = LIC.analizar_entrada(entrada(criterios_en_lote=True))
    ok(len(r2["crit"]) == 3 and r2.get("crit_lote") is True, "criterios solo en el lote: se toman los del primero")
    r3 = LIC.analizar_entrada(entrada(titulo="SDA de suministro de material de obra: invitación 4"))
    ok(r3["fondos"] == [], "las invitaciones de un SDA no llevan fondos (como /fondos-ue)")


def textos():
    lic = {"crit": [["OBJ", 60.0, "Oferta económica"], ["OBJ", 10.0, "Plazo"], ["SUBJ", 30.0, "Memoria"]]}
    ok(I.criterios_txt(lic) == "Criterios: precio 60 %, otros automáticos 10 %, juicio de valor 30 %",
       f"criterios en % ({I.criterios_txt(lic)})")
    ok(I.criterios_txt({"crit": [["OBJ", 100.0, "Precio"]]}) == "Criterio: solo el precio", "solo el precio")
    pts = I.criterios_txt({"crit": [["OBJ", 25.0, "Criterio 2"], ["OBJ", 26.0, "Criterio 3"], ["SUBJ", 10.0, "M"]]})
    ok("pesos en puntos" in pts and "%" not in pts, f"pesos que no suman 100: sin porcentajes ({pts})")
    ok(I.criterios_txt({}) == "", "sin criterios, nada")
    ok(I.garantias_txt({"gar": [["2", 5.0, None], ["1", None, 3000.0]]})
       == "Garantía definitiva del 5 % del importe de adjudicación; provisional de 3.000 €", "garantías en llano")
    ok(I.plazo_txt({"fin_plazo": "2027-01-15 14:00"}, AHORA) == "15/01/2027 a las 14:00 (quedan 25 días)",
       f"plazo con días ({I.plazo_txt({'fin_plazo': '2027-01-15 14:00'}, AHORA)})")
    ok(I.plazo_txt({"fin_plazo": "2027-01-15 23:59", "plazo_sin_hora": True}, AHORA) == "15/01/2027 (quedan 25 días)",
       "sin hora publicada no se inventa las 23:59")
    s = I.solvencia_txt({"tipo": "3", "req": {"clas": ["C2-3"], "umbral_eco": 150000}, "duracion_meses": 6})
    ok(s[0].startswith("Clasificación: grupo C, subgrupo 2, categoría 3") and "150.000 €" in s[1]
       and s[2] == "Duración 6 meses", f"solvencia en llano ({s})")
    ok(I.num_dec(5.0) == "5" and I.num_dec(2.5) == "2,5", "números con coma")
    ok("Garantía def. 5 %" in I.requisitos_txt({"gar": [["2", 5.0, None]]}), "la tabla dice la garantía definitiva")


def baja_y_fondos():
    base = dict(fuente="PLACE", importe_tipo="adjudicado", presupuesto_num=100000, importe_num=80000)
    ok(I.baja_de(base) == 0.2, "baja del 20 %")
    ok(I.baja_de(dict(base, lotes=["1"])) is None, "con lotes, sin baja")
    ok(I.baja_de(dict(base, url="https://x/y#adj-B1")) is None, "varias adjudicatarias, sin baja")
    ok(I.baja_de(dict(base, fuente="PSCP")) is None, "fuera de PLACE, sin baja")
    ok(I.baja_de(dict(base, importe_num=20000)) is None, "baja del 80 %: error de la fuente, fuera")
    ok(I.baja_de(dict(base, importe_tipo="presupuesto")) is None, "importe = presupuesto: sin baja")
    ok(I.baja_de(dict(fuente="PLACE", presupuesto_sin_iva_num=50000, adjudicado_sin_iva_num=45000)) == 0.1,
       "con los campos sin IVA del 19-12")
    ok(I.fondos_de({"fondos_ue": ["PRTR"], "fecha": "2019-05-01"}) == ["EU"], "Plan de Recuperación antes de 2020")
    ok(I.fondos_de({"fondos_ue": ["EU", "FEDER"], "fecha": "2025-05-01"}) == ["FEDER"], "el genérico, solo si no hay otro")
    ok(I.mediana([0.3, 0.1, 0.2]) == 0.2 and I.mediana([0.1, 0.3]) == 0.2, "mediana")


def base_datos(ruta):
    db = sqlite3.connect(ruta)
    db.execute("CREATE TABLE municipios (municipio TEXT, provincia TEXT, data TEXT)")
    db.execute("CREATE TABLE contratos_menors_locales (id TEXT, municipio TEXT, organisme TEXT, adjudicatari TEXT, "
               "import_num REAL, data_adjudicacio TEXT, tipus_contracte TEXT, descripcio TEXT, codi_cpv TEXT, "
               "exercici TEXT, ts TEXT, provincia TEXT, fuente TEXT, nif TEXT)")
    db.execute("CREATE TABLE licitaciones (id TEXT PRIMARY KEY, actualizado TEXT, estado TEXT, fin_plazo TEXT, "
               "titulo TEXT, url TEXT, expediente TEXT, organo TEXT, nif_organo TEXT, dir3 TEXT, ambito TEXT, "
               "provincia TEXT, comunidad TEXT, municipio TEXT, cpv TEXT, cpv2 TEXT, tipo TEXT, procedimiento TEXT, "
               "presupuesto REAL, valor_estimado REAL, lotes INTEGER, busqueda TEXT, visto REAL, requisitos TEXT, "
               "fuente TEXT, clave_dup TEXT)")
    db.execute("CREATE TABLE subvenciones (bdns TEXT PRIMARY KEY, registrada TEXT, titulo TEXT, titulo_cooficial TEXT, "
               "nivel1 TEXT, nivel2 TEXT, organo TEXT, nuts TEXT, provincia TEXT, comunidad TEXT, municipio TEXT, "
               "presupuesto REAL, beneficiarios TEXT, sector TEXT, finalidad TEXT, instrumento TEXT, inicio TEXT, "
               "fin TEXT, texto_fin TEXT, url_bases TEXT, mrr INTEGER, busqueda TEXT, cnae TEXT DEFAULT '', "
               "sectores TEXT)")
    formales = []
    for i, (pres, adj) in enumerate([(100000, 90000), (100000, 80000), (100000, 70000), (200000, 160000),
                                     (50000, 45000)]):
        formales.append(dict(titulo=f"Obras de pavimentación de la calle {i}", empresa="OBRAS INVENTADAS SL",
                             nif="B00000021", importe_num=adj, importe_tipo="adjudicado", presupuesto_num=pres,
                             fecha=f"2025-{2 + i:02d}-10", organo=ORG, licitacion_id=f"E{i}", fuente="PLACE",
                             cargo="", url=f"https://contrataciondelestado.es/x?idEvl=E{i}",
                             fondos_ue=["FEDER"] if i < 2 else []))
    formales.append(dict(titulo="Obras de urbanización del parque", empresa="CONSTRUCTORA FICTICIA SA",
                         nif="A00000022", importe_num=300000, importe_tipo="adjudicado", presupuesto_num=320000,
                         fecha="2025-09-01", organo=ORG, licitacion_id="E9", fuente="PLACE", cargo="",
                         url="https://contrataciondelestado.es/x?idEvl=E9", fondos_ue=["PRTR"]))
    formales.append(dict(titulo="Reparación de la cubierta del almacén", empresa="PERSONA FISICA INVENTADA",
                         nif="00000000T", importe_num=9000, fecha="2025-03-01", organo=ORG, licitacion_id="P1",
                         fuente="PLACE", cargo="Persona física"))
    db.execute("INSERT INTO municipios VALUES (?,?,?)",
               ("villaprueba", "tarragona", json.dumps({"contratos": formales}, ensure_ascii=False)))
    req = {"cpvs": ["45233222"], "req": {"clas": ["G6-2"], "umbral_eco": 150000},
           "gar": [["2", 5.0, None]],
           "crit": [["OBJ", 60.0, "Oferta económica"], ["OBJ", 10.0, "Plazo"], ["SUBJ", 30.0, "Memoria"]],
           "pliegos": {"pcap": "https://contrataciondelestado.es/pcap1", "ppt": "https://contrataciondelestado.es/ppt1"},
           "fondos": ["PRTR"], "duracion_meses": 4}
    db.execute("INSERT INTO licitaciones (id, actualizado, estado, fin_plazo, titulo, url, organo, provincia, cpv, tipo, "
               "procedimiento, presupuesto, lotes, requisitos, fuente) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               ("L1", "2026-12-20T10:00:00", "PUB", "2027-01-15 14:00", "Obras de pavimentación de la calle Mayor",
                "https://contrataciondelestado.es/anuncio1", "Junta de Gobierno Local del " + ORG, "tarragona",
                "45233222", "3", "1", 200000, 0, json.dumps(req, ensure_ascii=False), "643"))
    db.execute("INSERT INTO licitaciones (id, actualizado, estado, fin_plazo, titulo, url, organo, provincia, cpv, tipo, "
               "procedimiento, presupuesto, lotes, requisitos, fuente) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               ("L2", "2026-12-20T10:00:00", "PUB", "2027-01-20 14:00", "Obras de reforma del mercado",
                "https://contrataciondelestado.es/anuncio2", "Consell Comarcal Inventat", "tarragona",
                "45000000", "3", "1", 90000, 0, json.dumps({"cpvs": ["45000000"]}), "643"))
    pymes = "PYME Y PERSONAS FÍSICAS QUE DESARROLLAN ACTIVIDAD ECONÓMICA"
    subv = [("1001", "2026-12-01", "Ayudas a la eficiencia energética de pymes", "AUTONOMICA", "CATALUÑA",
             "tarragona", 500000, pymes, "2027-01-31", 1, " 45 "),
            ("1002", "2026-12-01", "Ayudas cerradas", "AUTONOMICA", "CATALUÑA", "tarragona", 100000, pymes,
             "2026-12-01", 0, " 45 "),
            ("1003", "2026-12-01", "Ayudas de otra provincia", "LOCAL", "GIRONA", "girona", 100000, pymes,
             "2027-01-31", 0, " 45 "),
            ("1004", "2026-12-01", "Ayudas solo a particulares", "LOCAL", "TARRAGONA", "tarragona", 100000,
             "PERSONAS FÍSICAS QUE NO DESARROLLAN ACTIVIDAD ECONÓMICA", "2027-01-31", 0, " 45 ")]
    for b, reg, tit, n1, n2, prov, pres, ben, fin, mrr, sec in subv:
        db.execute("INSERT INTO subvenciones (bdns, registrada, titulo, nivel1, nivel2, organo, provincia, presupuesto, "
                   "beneficiarios, inicio, fin, mrr, sectores) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (b, reg, tit, n1, n2, "Departament Inventat", prov, pres, ben, "", fin, mrr, sec))
    db.commit()
    db.close()


def informe(tmp):
    ruta = os.path.join(tmp, "copia.db")
    base_datos(ruta)
    lic = I.cargar_licitaciones_db(ruta, "tarragona", AHORA, margen_dias=2)
    k = I.cargar_contratos(ruta, "tarragona", "2024-12-21", "2026-12-21")
    A = I.analizar(k, lic, sector=OBRAS)
    o = next(o for o in A["organismos"] if o["nombre"] == ORG)
    ok(o["n_bajas"] == 6 and abs(o["baja_med"] - 0.1 * 1.5) < 1e-9, f"baja mediana del organismo ({o['baja_med']})")
    ok(o["ganador"] and o["ganador"][1] == "B00000021" and o["ganador"][2] == 5, "la que más le gana: 5 contratos")
    ids = [x["id"] for x in A["abiertas"]]
    hist = dict(zip(ids, A["historial"]))
    ok(hist.get("L1") is o, "la licitación de la Junta de Gobierno casa con el ayuntamiento")
    ok(hist.get("L2") is None, "organismo sin contratos: sin historial")
    fu = A["fondos_ue"]
    ok(fu["n"] == 3 and dict(fu["por_fondo"])["FEDER"]["n"] == 2 and dict(fu["por_fondo"])["PRTR"]["n"] == 1,
       "fondos: 2 FEDER y 1 Plan de Recuperación")
    ok([x["id"] for x in fu["abiertas"]] == ["L1"], "licitación abierta con fondos europeos")
    ok(A["baja_sector"] is not None, "baja mediana del sector")
    sv = I.cargar_subvenciones_db(ruta, "tarragona", "45", "2026-12-21")
    ok([x["titulo"] for x in sv] == ["Ayudas a la eficiencia energética de pymes"] and sv[0]["mrr"],
       "subvenciones: abierta, de la provincia, para pymes, con la marca del Plan")
    ok(sv[0]["url"].endswith("/convocatorias/1001"), "enlace a la convocatoria de la BDNS")
    ok(I.cargar_subvenciones_db(os.path.join(tmp, "vacia.db"), "tarragona", "45") == [], "sin tabla: lista vacía")
    A["subvenciones"] = sv
    pdf = os.path.join(tmp, "informe.pdf")
    paginas, _ = I.informe_pdf(pdf, A, "tarragona", "2024-12-21", "2026-12-21", AHORA)
    t = " ".join(texto_pdf(pdf).split())
    for frase, que in (("Antes de presentarse", "apartado de la ficha"),
                       ("15/01/2027 a las 14:00 (quedan 25 días)", "plazo con los días que quedan"),
                       ("Clasificación: grupo G, subgrupo 6, categoría 2", "clasificación en llano"),
                       ("Garantía definitiva del 5 %", "garantía"),
                       ("precio 60 %, otros automáticos 10 %, juicio de valor 30 %", "criterios"),
                       ("el que más gana: OBRAS INVENTADAS SL (5 contratos)", "quién gana en ese organismo"),
                       ("baja mediana 15 %", "baja del organismo"),
                       ("pliego administrativo", "enlace al pliego"),
                       ("Fondos europeos y Plan de Recuperación", "apartado de fondos"),
                       ("Financiada con Plan de Recuperación", "la licitación con fondos"),
                       ("Plan de Recuperación (marca de la BDNS)", "subvención del Plan"),
                       ("Baja mediana en el sector", "baja en lo más importante"),
                       ("Sin contratos del sector de este organismo", "organismo sin historial")):
        ok(frase in t, f"PDF: {que}")
    ok("PERSONA FISICA" not in t and "00000000T" not in t, "PDF: ni la persona física ni su NIF")
    ok(paginas <= 6, f"PDF de {paginas} páginas (máximo 6)")

    abiertas = [FLIC.desde_fila(dict(zip(("id", "fin_plazo", "titulo", "url", "organo", "provincia", "cpv", "tipo",
                                          "procedimiento", "presupuesto", "requisitos"), f)))
                for f in sqlite3.connect(ruta).execute("SELECT id, fin_plazo, titulo, url, organo, provincia, cpv, "
                                                       "tipo, procedimiento, presupuesto, requisitos FROM licitaciones")]
    sol = {"provincia": "Tarragona", "sector": "obras", "cpv": ""}
    for con in (True, False):
        salida = os.path.join(tmp, f"gratis_{con}.pdf")
        r = IGAUTO.generar(sol, ruta, abiertas, AHORA, salida, subvenciones=con)
        t = " ".join(texto_pdf(r["pdf"]).split()) if r.get("pdf") else ""
        ok(("Subvenciones abiertas para pymes" in t) == con and "Antes de presentarse" in t,
           f"informe gratis {'con' if con else 'sin'} subvenciones y con la ficha ({r.get('nota')})")


def main():
    lector()
    textos()
    baja_y_fondos()
    tmp = temporal_pruebas.mkdtemp(prefix="informe_licitar_")
    informe(tmp)
    print()
    print("TODO BIEN" if not FALLOS else f"{len(FALLOS)} FALLOS: " + "; ".join(FALLOS))
    sys.exit(1 if FALLOS else 0)


if __name__ == "__main__":
    main()
