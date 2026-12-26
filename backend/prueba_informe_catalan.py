# encoding: utf-8
"""Prueba sin red de los cambios del 20-12-2026 en informe_mercado.py, con una base INVENTADA en un fichero temporal.

Comprueba: objetos en catalán clasificados en obras solo cuando el castellano no da sector (y no los que no son obra),
textos en castellano sin cambios, UTE y asociaciones en su propia línea sin nombre ni NIF, «en Alicante» y no «en la
Alicante», fuente autonómica de la nota de método (Cataluña, Murcia, otras), concordancia de «1 organismo» y
«1 licitación», y licitaciones abiertas leídas de la tabla de una copia de cache.db (sin las repetidas ni las cerradas).
Uso: python backend/prueba_informe_catalan.py   (necesita reportlab y pypdf o pypdfium2)
"""
import json
import os
import re
import sqlite3
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import informe_mercado as I  # noqa: E402
from informe_mercado_prueba import texto_pdf  # noqa: E402

FALLOS = []
OBRAS = "Construcción y obra civil"


def ok(cond, txt):
    print(("OK   " if cond else "FALLO") + " " + txt)
    if not cond:
        FALLOS.append(txt)


def clasificacion():
    for t in ("Obres de millora de voreres i passos de vianants", "Projecte d'urbanització del sector IV",
              "Renovació de la xarxa d'abastament d'aigua del carrer Major", "Reparació del clavegueram municipal",
              "Arranjament de camins municipals", "Enderroc i consolidació del tram de muralla",
              "Impermeabilització de la coberta del pavelló"):
        ok(I.sector_por_texto(t) == OBRAS, f"catalán, obra: «{t}»")
    for t in ("Direcció de les obres i coordinació de seguretat i salut", "Redacció del projecte bàsic i d'execució",
              "Funció de teatre amb dues obres curtes al Teatre Principal", "Servei de neteja de les escoles",
              "Concessió del servei públic d'abastament d'aigua potable", "Vestuari d'estiu de la brigada d'obres",
              "Retolació de les plaques de llicències d'obres", "Trasllat d'obres de la col·lecció del museu",
              "Ampliació de la despesa de l'expedient 334/2025", "Llum carretera Tortosa, semàfors",
              "Contrato menor de suministros de camisetas para Camí dels Bandolers"):
        ok(I.sector_por_texto(t) != OBRAS, f"catalán, no es obra: «{t}»")
    # el castellano manda: lo que ya tenía sector lo conserva (con «obra» en singular, también la dirección de obra: así
    # estaba antes y este cambio no lo toca)
    ok(I.sector_por_texto("Mantenimiento de las obres del alumbrado") == "Mantenimiento e instalaciones",
       "lo que el castellano ya clasifica no cambia de sector")
    ok(I.sector_por_texto("Servicio de limpieza de colegios") == "Limpieza", "castellano sin cambios (limpieza)")
    ok(I.sector_por_texto("Obras de pavimentación") == OBRAS, "castellano sin cambios (obras)")
    ok(I.sector_por_texto("Paleta catalana y llana para el polideportivo") != OBRAS,
       "«paleta» (herramienta en castellano) no es obra")


def base(ruta):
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
    org = "Ajuntament de Vilaprova"
    formales = []
    for i in range(25):
        formales.append(dict(titulo=f"Obres de millora de voreres del carrer {i}", empresa="CONSTRUCCIONS PROVA SL",
                             nif="B00000011", importe_num=40000 + i, fecha=f"2025-{1 + i % 12:02d}-12", organo=org,
                             licitacion_id=f"V{i}", fuente="PSCP", cargo=""))
    for i in range(6):
        formales.append(dict(titulo=f"Urbanització del sector {i}", empresa="UTE COGNOM U COGNOM DOS",
                             nif="U00000012", importe_num=500000, fecha=f"2025-{2 + i:02d}-03", organo=org,
                             licitacion_id=f"U{i}", fuente="PSCP", cargo=""))
    formales.append(dict(titulo="Arranjament de camins rurals", empresa="ASSOCIACIO DE PROVA", nif="G00000013",
                         importe_num=30000, fecha="2025-05-05", organo=org, licitacion_id="G1", fuente="PSCP",
                         cargo=""))
    formales.append(dict(titulo="Reparació de la coberta del casal", empresa="PERSONA FISICA DE PROVA",
                         nif="00000000T", importe_num=9000, fecha="2025-03-01", organo=org, licitacion_id="P1",
                         fuente="PSCP", cargo="Persona física"))
    db.execute("INSERT INTO municipios VALUES (?,?,?)",
               ("vilaprova", "tarragona", json.dumps({"contratos": formales}, ensure_ascii=False)))
    lic = [
        ("L1", "PUB", "2027-01-15 14:00", "Obres de pavimentació del carrer Nou", "45233222", "1044", 120000),
        ("L2", "PUB", "2027-01-20 23:59", "Obras de urbanización de la plaza", "45000000", "643", 300000),
        ("L3", "DUP", "2027-01-20 23:59", "Obras de urbanización de la plaza", "45000000", "1044", 300000),
        ("L4", "PUB", "2026-12-01 14:00", "Obres ja tancades", "45000000", "1044", 50000),
        ("L5", "PUB", "2027-01-10 14:00", "Servei de neteja", "90910000", "1044", 80000),
        ("L6", "PUB", "2027-01-10 14:00", "Obres en una altra província", "45000000", "1044", 80000),
    ]
    for i, est, fin, tit, cpv, fue, pres in lic:
        db.execute("INSERT INTO licitaciones (id, actualizado, estado, fin_plazo, titulo, url, organo, provincia, cpv, "
                   "procedimiento, presupuesto, lotes, requisitos, fuente) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (i, "2026-12-20T10:00:00", est, fin, tit, "https://exemple.cat/" + i, org,
                    "lleida" if i == "L6" else "tarragona", cpv, "9", pres, 0,
                    json.dumps({"cpvs": [cpv], "req": {"clas": ["C2-3"]}}), fue))
    db.commit()
    db.close()


def main():
    clasificacion()
    ok(I.en_lugar("Alicante") == "en Alicante" and I.en_lugar("Región de Murcia") == "en la Región de Murcia",
       "«en Alicante» y «en la Región de Murcia»")
    ok("Generalitat de Catalunya" in I.fuentes_autonomicas("girona"), "fuente de Cataluña")
    ok("Región de Murcia" in I.fuentes_autonomicas("murcia"), "fuente de Murcia")
    ok(I.fuentes_autonomicas("alicante") == "", "sin fuente autonómica que no tenemos")

    tmp = temporal_pruebas.mkdtemp(prefix="informe_catalan_")
    ruta = os.path.join(tmp, "copia.db")
    base(ruta)
    ahora = datetime(2026, 12, 20, 22, 0)
    info = {}
    lic = I.cargar_licitaciones_db(ruta, "tarragona", ahora, margen_dias=2, info=info)
    ids = sorted(x["id"] for x in lic)
    ok(ids == ["L1", "L2", "L5"], f"de la tabla: en plazo, de la provincia y sin repetidas (salen {ids})")
    ok(info.get("datos_hasta") == "2026-12-20T10:00:00" and "corte" in info, "datos_hasta y corte")
    ok(next(x for x in lic if x["id"] == "L1").get("req", {}).get("clas") == ["C2-3"], "requisitos abiertos del JSON")

    k = I.cargar_contratos(ruta, "tarragona", "2024-12-20", "2026-12-20")
    A = I.analizar(k, lic, sector=OBRAS)
    ok(len(A["contratos"]) == 33, f"los 33 contratos en catalán caen en obras ({len(A['contratos'])})")
    ok(A["entidades"]["n"] == 7 and round(A["entidades"]["importe"]) == 3030000, "UTE y asociación en su línea")
    ok(A["otros"]["n"] == 1 and round(A["otros"]["importe"]) == 9000, "la persona física, sola en la de autónomos")
    ok([a["nif"] for a in A["ranking"]] == ["B00000011"], "en el ranking, solo la sociedad")
    ok(sorted(x["id"] for x in A["abiertas"]) == ["L1", "L2"], "abiertas que encajan: las dos obras")
    pdf = os.path.join(tmp, "tarragona.pdf")
    I.informe_pdf(pdf, A, "tarragona", "2024-12-20", "2026-12-20", ahora)
    t = " ".join(texto_pdf(pdf).split())
    ok("UTE, asociaciones y otras entidades (no se identifican)" in t, "línea de UTE en el PDF")
    ok("COGNOM" not in t and "U00000012" not in t and "ASSOCIACIO DE PROVA" not in t and "G00000013" not in t,
       "ni el nombre ni el NIF de la UTE ni de la asociación")
    ok("PERSONA FISICA" not in t and "00000000T" not in t, "ni la persona física")
    ok("Plataforma de Serveis de Contractació Pública" in t and "Boletín Oficial de la Región de Murcia" not in t,
       "nota de método con la fuente de Cataluña")
    ok("plataformas autonómicas que la Plataforma recoge" in t, "dice que incluye las de la plataforma autonómica")
    ok("en la Tarragona" not in t and "en Tarragona" in t, "«en Tarragona», no «en la Tarragona»")
    ok(re.search(r"\b1 organismo que ha contratado", t) is not None, "«1 organismo que ha contratado»")
    A1 = I.analizar(k, [x for x in lic if x["id"] == "L1"], sector=OBRAS)
    pdf1 = os.path.join(tmp, "una.pdf")
    I.informe_pdf(pdf1, A1, "tarragona", "2024-12-20", "2026-12-20", ahora)
    ok("1 licitación abierta que encaja" in " ".join(texto_pdf(pdf1).split()), "«1 licitación abierta que encaja»")

    print()
    if FALLOS:
        print(f"{len(FALLOS)} FALLOS")
        sys.exit(1)
    print(f"TODO BIEN (ficheros en {tmp})")


if __name__ == "__main__":
    main()
