# encoding: utf-8
"""Prueba del sector público no municipal (bloque a, 03-12-2026). Sin red: ZIP y base inventados en una carpeta
temporal. Órganos, empresas y NIF inventados; el «DNI» de la prueba tiene la letra MAL a propósito (no es de nadie).

Comprueba: qué entra (fuera los ayuntamientos, también los antiguos sin jerarquía; dentro Estado, comunidades,
entidades locales no municipales y otras), nivel y lugar de cada órgano, personas físicas (ni nombre ni NIF en los
ficheros ni en la base ni en las páginas), última versión de cada expediente, lotes de los formales, ventana de 5
años, carga en sector_publico.db (aparte de cache.db), páginas /sector-publico y de órgano (también en catalán),
interruptor apagado = 404, y que las tablas municipales no se tocan.

    python backend/prueba_sector_publico.py      (proceso pesado: importa la web; de uno en uno)
"""
import contextvars
import glob
import gzip
import json
import os
import shutil
import sys
import tempfile
import time
import zipfile

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

DNI_FALSO = "00000000A"            # forma de DNI con la letra mal: no es un DNI real
TOKEN = "clave-de-prueba-" + "0" * 40
PERSONA_FALSA = "Nombre Inventado Prueba"
EMPRESA = "PRUEBAS OBRAS EJEMPLO, S.L."
NIF_EMPRESA = "B00000011"


def padres_xml(nombres, dir3_comunidad=""):
    """Jerarquía de dentro afuera -> ParentLocatedParty anidados."""
    xml = ""
    for i, n in reversed(list(enumerate(nombres))):
        ident = (f"<cac:PartyIdentification><cbc:ID schemeName=\"DIR3\">{dir3_comunidad}</cbc:ID></cac:PartyIdentification>"
                 if dir3_comunidad and i == 1 else "")
        xml = f"<cac-place-ext:ParentLocatedParty>{ident}<cac:PartyName><cbc:Name>{n}</cbc:Name></cac:PartyName>{xml}</cac-place-ext:ParentLocatedParty>"
    return xml


def entrada(id_, updated, organo, dir3, nif_org, cp, padres, resultados, tipo_poder="1", estado="RES",
            titulo="Objeto de prueba", cpv="45000000"):
    trs = "".join(
        f"""<cac:TenderResult><cbc:AwardDate>{f}</cbc:AwardDate>
<cac:WinningParty><cac:PartyIdentification><cbc:ID schemeName="NIF">{nif}</cbc:ID></cac:PartyIdentification>
<cac:PartyName><cbc:Name>{adj}</cbc:Name></cac:PartyName></cac:WinningParty>
<cac:AwardedTenderedProject>{f'<cbc:ProcurementProjectLotID>{lote}</cbc:ProcurementProjectLotID>' if lote else ''}
<cac:LegalMonetaryTotal><cbc:TaxExclusiveAmount currencyID="EUR">{imp}</cbc:TaxExclusiveAmount>
<cbc:PayableAmount currencyID="EUR">{round(imp * 1.21, 2)}</cbc:PayableAmount></cac:LegalMonetaryTotal></cac:AwardedTenderedProject>
</cac:TenderResult>""" for f, adj, nif, imp, lote in resultados)
    return f"""<entry><id>https://contrataciondelestado.es/sindicacion/datosAbiertosMenores/{id_}</id>
<link href="https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&amp;idEvl=prueba{id_}"/>
<title>{titulo}</title><updated>{updated}</updated>
<cac-place-ext:ContractFolderStatus><cbc:ContractFolderID>EXP-{id_}</cbc:ContractFolderID>
<cbc-place-ext:ContractFolderStatusCode>{estado}</cbc-place-ext:ContractFolderStatusCode>
<cac-place-ext:LocatedContractingParty><cbc:ContractingPartyTypeCode>{tipo_poder}</cbc:ContractingPartyTypeCode>
<cac:Party>{f'<cac:PartyIdentification><cbc:ID schemeName="DIR3">{dir3}</cbc:ID></cac:PartyIdentification>' if dir3 else ''}
<cac:PartyIdentification><cbc:ID schemeName="NIF">{nif_org}</cbc:ID></cac:PartyIdentification>
<cac:PartyName><cbc:Name>{organo}</cbc:Name></cac:PartyName>
<cac:PostalAddress><cbc:CityName>Ciudad Prueba</cbc:CityName><cbc:PostalZone>{cp}</cbc:PostalZone></cac:PostalAddress></cac:Party>
{padres_xml(padres)}</cac-place-ext:LocatedContractingParty>
<cac:ProcurementProject><cbc:TypeCode>3</cbc:TypeCode><cac:RequiredCommodityClassification>
<cbc:ItemClassificationCode>{cpv}</cbc:ItemClassificationCode></cac:RequiredCommodityClassification></cac:ProcurementProject>
{trs}</cac-place-ext:ContractFolderStatus></entry>"""


AGE = ["Subdirección de Prueba", "Ministerio de Pruebas", "ADMINISTRACIÓN GENERAL DEL ESTADO", "Sector Público"]
CCAA = ["Consejería de Pruebas", "Región de Murcia", "COMUNIDADES Y CIUDADES AUTÓNOMAS", "Sector Público"]
MUNI = ["Villaprueba", "Ayuntamientos", "Murcia", "ENTIDADES LOCALES", "Sector Público"]
ELM = ["Entidad Local Menor de Prueba", "Ayuntamientos", "Murcia", "ENTIDADES LOCALES", "Sector Público"]
UNIV = ["Universidad de Prueba", "Región de Murcia", "UNIVERSIDADES", "OTRAS ENTIDADES DEL SECTOR PÚBLICO", "Sector Público"]


def main():
    tmp = tempfile.mkdtemp(prefix="sector_publico_prueba_")
    os.environ.update(DATA_DIR=os.path.join(tmp, "datos"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", DINERO_HILOS_EN_POST_FORK="1", SECTOR_PUBLICO_ACTIVO="1",
                      ADMIN_TOKEN=TOKEN)
    os.makedirs(os.environ["DATA_DIR"])
    os.environ.pop("EXCLUSION_CLAVE", None)
    mal, bien = [], [0]

    def comprobar(cond, texto):
        if cond:
            bien[0] += 1
        else:
            mal.append(texto)

    import sector_publico as SP
    import generar_sector_publico_place as G

    # ── reglas sueltas ──────────────────────────────────────────────────────────────────────────────────────────
    comprobar(SP.es_municipal(MUNI, "", "Alcaldía de Villaprueba"), "un ayuntamiento es municipal")
    comprobar(not SP.es_municipal(ELM, "", "Entidad Local Menor de Prueba"), "una ELM no es municipal (entra aquí)")
    comprobar(not SP.es_municipal(MUNI, "L04000001", "Junta vecinal"), "DIR3 L04 no es municipal")
    comprobar(not SP.es_municipal(AGE, "E00000001", "Subdirección de Prueba"), "el Estado no es municipal")
    comprobar(SP.es_municipal([], "L01300001", "Alcaldía de Villaprueba", "P3000100A", "3"),
              "entrada antigua sin jerarquía con DIR3 L01: municipal")
    comprobar(SP.es_municipal([], "", "Junta de Gobierno del Ayuntamiento de Villaprueba", "", "3"),
              "entrada antigua sin jerarquía con nombre de ayuntamiento: municipal")
    comprobar(not SP.es_municipal([], "", "Diputación de Prueba", "P3000000A", "3"),
              "entrada antigua de una diputación: no municipal")
    comprobar(SP.nivel_de(AGE) == "estado" and SP.nivel_de(CCAA) == "comunidad" and SP.nivel_de(UNIV) == "otras"
              and SP.nivel_de(ELM) == "local" and SP.nivel_de([], "2") == "comunidad", "niveles")
    comprobar(SP.lugar_de("28001", AGE, "estado") == ("madrid", "madrid"), "Estado: lugar por el código postal")
    comprobar(SP.lugar_de("28001", CCAA, "comunidad") == ("madrid", "murcia"),
              "comunidad: la de la jerarquía manda sobre el código postal")
    comprobar(SP.lugar_de("", UNIV, "otras") == ("", "murcia"), "universidad: comunidad por la jerarquía")
    comprobar(SP.lugar_de("48001", [], "otras")[0] == "pais_vasco", "Bizkaia va en pais_vasco, como en la web")
    comprobar(SP.adjudicatario_publicable(EMPRESA, NIF_EMPRESA) == (EMPRESA, NIF_EMPRESA, False), "sociedad")
    comprobar(SP.adjudicatario_publicable(PERSONA_FALSA, DNI_FALSO) == ("", "", True), "DNI: nada")
    comprobar(SP.adjudicatario_publicable(PERSONA_FALSA, "X0000000A") == ("", "", True), "NIE: nada")
    comprobar(SP.adjudicatario_publicable(PERSONA_FALSA, "***0000**") == ("", "", True), "enmascarado: nada")
    comprobar(SP.adjudicatario_publicable(PERSONA_FALSA, "") == ("", "", True), "sin NIF y sin forma de entidad: nada")
    comprobar(SP.adjudicatario_publicable("FUNDACIÓN PRUEBA", "")[0] == "FUNDACIÓN PRUEBA", "sin NIF con forma de entidad")
    comprobar(SP.adjudicatario_publicable("Prueba GmbH", "DE000000000")[2] is False, "extranjera con forma de entidad")

    # ── generador ───────────────────────────────────────────────────────────────────────────────────────────────
    zips = os.path.join(tmp, "zips")
    os.makedirs(zips)
    menores = [
        entrada(1, "2026-10-01T10:00:00", "Subdirección de Prueba", "E00000001", "S2800000A", "28001", AGE,
                [("2026-09-20", EMPRESA, NIF_EMPRESA, 1000.0, "")]),
        entrada(1, "2026-09-01T10:00:00", "Subdirección de Prueba", "E00000001", "S2800000A", "28001", AGE,
                [("2026-09-20", EMPRESA, NIF_EMPRESA, 999.0, "")]),                  # versión vieja del mismo
        entrada(2, "2026-10-01T10:00:00", "Consejería de Pruebas", "A14000001", "S3000000A", "30001", CCAA,
                [("2026-09-21", PERSONA_FALSA, DNI_FALSO, 500.0, "")], tipo_poder="2"),
        entrada(3, "2026-10-01T10:00:00", "Alcaldía de Villaprueba", "L01300001", "P3000100A", "30001", MUNI,
                [("2026-09-22", EMPRESA, NIF_EMPRESA, 700.0, "")], tipo_poder="3"),   # municipal: fuera
        entrada(4, "2026-10-01T10:00:00", "Entidad Local Menor de Prueba", "L04300001", "P3000200A", "30001", ELM,
                [("2026-09-23", EMPRESA, NIF_EMPRESA, 300.0, "")], tipo_poder="3"),
        entrada(5, "2026-10-01T10:00:00", "Universidad de Prueba", "U00000001", "Q3000000A", "30001", UNIV,
                [("2015-01-01", EMPRESA, NIF_EMPRESA, 100.0, "")], tipo_poder="5"),   # fuera de la ventana
        entrada(6, "2022-02-01T10:00:00", "Alcaldía del Ayuntamiento de Villaprueba", "L01300002", "P3000300A",
                "30001", [], [("2022-01-20", EMPRESA, NIF_EMPRESA, 800.0, "")], tipo_poder="3"),  # antigua municipal
    ]
    with zipfile.ZipFile(os.path.join(zips, "place_menores_202610.zip"), "w") as z:
        z.writestr("a.atom", "<feed>" + "".join(menores) + "</feed>")
    formal = entrada(7, "2026-11-01T10:00:00", "Universidad de Prueba", "U00000001", "Q3000000A", "30001", UNIV,
                     [("2026-10-10", EMPRESA, NIF_EMPRESA, 50000.0, "1"),
                      ("2026-10-10", PERSONA_FALSA, DNI_FALSO, 20000.0, "2")], tipo_poder="5")
    sin_adjudicar = entrada(8, "2026-11-01T10:00:00", "Universidad de Prueba", "U00000001", "Q3000000A", "30001",
                            UNIV, [], tipo_poder="5", estado="PUB")
    z643 = os.path.join(zips, "place_202611.zip")
    with zipfile.ZipFile(z643, "w") as z:
        z.writestr("b.atom", "<feed>" + formal + sin_adjudicar + "</feed>")
    salida = os.path.join(tmp, "salida")
    con = G.staging(salida)
    G.pasada(con, G._zips_menores(zips), "menor")
    G.pasada(con, [z643], "formal")
    G.pasada(con, [z643], "formal")                       # repetida: se salta
    total, n_org = G.exportar(con, salida)
    comprobar(total == 5, f"filas exportadas: {total} (esperadas 3 menores + 2 lotes)")
    comprobar(n_org == 4, f"órganos exportados: {n_org} (Estado, consejería, ELM, universidad)")
    crudo = b""
    for f in glob.glob(os.path.join(salida, "sector_publico", "*.json.gz")):
        crudo += gzip.open(f).read()
    crudo += open(os.path.join(salida, "sp_staging.db"), "rb").read()
    comprobar(PERSONA_FALSA.encode() not in crudo and DNI_FALSO.encode() not in crudo,
              "ni el nombre ni el DNI de la persona física están en los ficheros ni en la base intermedia")
    comprobar(b"Villaprueba" not in gzip.open(os.path.join(salida, "sector_publico", "sector_publico_organos.json.gz")).read(),
              "ningún ayuntamiento entre los órganos")
    regs = json.load(gzip.open(os.path.join(salida, "sector_publico", "sector_publico_menores_2026-09.json.gz")))["registros"]
    uno = [r for r in regs if r["id"].endswith("::1")]
    comprobar(len(uno) == 1 and uno[0]["sin_iva"] == 1000.0, "se queda la versión más reciente del expediente")
    comprobar(any(r["pf"] and r["adj"] == "" and r["nif_adj"] == "" for r in regs), "persona física marcada sin datos")

    # ── web ─────────────────────────────────────────────────────────────────────────────────────────────────────
    import app
    shutil.copytree(os.path.join(salida, "sector_publico"), app.SECTOR_PUBLICO_DIR)
    tablas_muni = ("contratos_menors_locales", "municipios", "contratos_menors_archivo", "licitaciones")

    def cuentas_muni():
        with app._db_lock:
            return [app._db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in tablas_muni]
    antes = cuentas_muni()
    app._sp_sincronizar()
    comprobar(app._SP_ESTADO.get("estado") == "listo" and app._SP_ESTADO.get("contratos") == 5,
              f"carga en sector_publico.db: {app._SP_ESTADO}")
    app._sp_sincronizar()
    comprobar(app._SP_ESTADO.get("cambiados") == 0, "una segunda carga sin cambios no vuelve a leer nada")
    comprobar(cuentas_muni() == antes, f"las tablas municipales (cache.db) no se tocan: {antes} -> {cuentas_muni()}")
    comprobar(os.path.exists(app.SECTOR_PUBLICO_DB) and app.SECTOR_PUBLICO_DB != app.DB_FILE, "base aparte")

    def pedir(ruta, qs, lang="es"):
        def _una():
            pref = "" if lang == "es" else f"/{lang}"
            return app._route_get_i18n(pref + ruta, qs)
        code, hdrs, cuerpo = contextvars.copy_context().run(_una)
        return code, (cuerpo.decode("utf-8") if isinstance(cuerpo, bytes) else cuerpo)

    code, html = pedir("/sector-publico", {})
    comprobar(code == 200 and "Región de Murcia" in html and "Comunidad de Madrid" in html, "portada por comunidades")
    comprobar('name="robots" content="noindex"' in html, "con noindex mientras es una prueba")
    code, html = pedir("/sector-publico", {"comunidad": ["murcia"]})
    comprobar(code == 200 and "Consejería de Pruebas" in html and "Universidad de Prueba" in html
              and "Entidad Local Menor de Prueba" in html and "Subdirección de Prueba" not in html,
              "Murcia: sus órganos, no los de Madrid")
    code, html = pedir("/sector-publico", {"comunidad": ["murcia"], "nivel": ["otras"]})
    comprobar("Universidad de Prueba" in html and "Consejería de Pruebas" not in html, "filtro por nivel")
    code, html = pedir("/sector-publico", {"q": ["Universidad"]})
    comprobar("Universidad de Prueba" in html, "búsqueda por nombre")
    clave_univ = SP.organo_clave("U00000001", "", "", [])
    code, html = pedir("/sector-publico/organo", {"id": [clave_univ], "clase": ["formal"]})
    comprobar(code == 200 and "OTRAS ENTIDADES DEL SECTOR PÚBLICO" in html and "UNIVERSIDADES" in html,
              "ficha de órgano con su jerarquía oficial")
    comprobar(EMPRESA in html and "Persona física" in html, "adjudicatarios: la empresa y «Persona física»")
    comprobar(PERSONA_FALSA not in html and DNI_FALSO not in html, "ni nombre ni DNI de la persona física en la página")
    comprobar("lote" in html and "70.000" in html, f"los dos lotes del formal (70.000 € en total)")
    code, html = pedir("/sector-publico/organo", {"id": [clave_univ]}, lang="ca")
    comprobar(code == 200 and "Universidad de Prueba" in html, "la ficha también en catalán")
    code, html = pedir("/sector-publico/organo", {"id": ["Dno-existe"]})
    comprobar(code == 404, "órgano que no existe: 404")
    with app._sp_lock:
        pass
    pf_db = app._sp_consulta("SELECT count(*) FROM contratos WHERE pf = 1 AND (adj <> '' OR nif_adj <> '')")[0][0]
    comprobar(pf_db == 0, "en la base, ninguna persona física con nombre o NIF")

    # segunda barrera: un fichero con una persona física sin marcar no la guarda
    malo = {"tipo": "contratos", "registros": [{"id": "x", "clase": "menor", "organo": clave_univ, "fecha": "2026-09-01",
                                                "sin_iva": 1.0, "adj": PERSONA_FALSA, "nif_adj": DNI_FALSO, "pf": False}]}
    c2 = SP.abrir(os.path.join(tmp, "barrera.db"))
    SP.cargar_fichero(c2, "", "malo.json.gz", "1", malo)
    comprobar(c2.execute("SELECT adj, nif_adj, pf FROM contratos").fetchone() == ("", "", 1),
              "al cargar, una persona física sin marcar se guarda sin nombre ni NIF")

    # ── subida al disco (POST /admin/sector-publico) y script del PC ─────────────────────────────────────────────
    import io
    import subir_sector_publico as SUB

    class _Resp:
        def __init__(self, estado, cuerpo):
            self.status_code, self._c = int(estado[:3]), cuerpo

        def json(self):
            return json.loads(self._c.decode("utf-8"))

        @property
        def text(self):
            return self._c.decode("utf-8", "replace")

    class FakeRQ:                                   # «requests» que llama a la web en el mismo proceso
        class RequestException(Exception):
            pass

        @staticmethod
        def post(url, data=b"", timeout=None, headers=None):
            ruta = url.split("dinero-publico.com", 1)[-1]
            path, _, query = ruta.partition("?")
            env = {"REQUEST_METHOD": "POST", "PATH_INFO": path, "QUERY_STRING": query, "HTTP_USER_AGENT": "prueba",
                   "REMOTE_ADDR": "127.0.0.1", "wsgi.input": io.BytesIO(data), "CONTENT_LENGTH": str(len(data))}
            if headers and headers.get("X-Admin-Token"):
                env["HTTP_X_ADMIN_TOKEN"] = headers["X-Admin-Token"]
            res = {}

            def sr(estado, cab, exc=None):
                res["estado"] = estado
            cuerpo = b"".join(app.app(env, sr))
            return _Resp(res["estado"], cuerpo)

    def subir(fichero, datos, token=TOKEN, extra=""):
        r = FakeRQ.post(f"https://dinero-publico.com/admin/sector-publico?fichero={fichero}{extra}", data=datos,
                        headers={"X-Admin-Token": token} if token else {})
        try:
            return r.status_code, r.json()
        except ValueError:
            return r.status_code, {}

    def esperar_carga():
        for _ in range(600):
            if not app._SP_MUTEX.locked() and not app._SP_PENDIENTE.is_set() and app._SP_ESTADO.get("estado") == "listo":
                return True
            time.sleep(0.05)
        return False

    def gz(obj):
        return gzip.compress(json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def contratos_db():
        return app._sp_consulta("SELECT count(*) FROM contratos")[0][0]

    nuevo_mes = {"tipo": "contratos", "clase": "menor", "mes": "2026-11", "registros": [
        {"id": "subida::1", "clase": "menor", "organo": clave_univ, "fecha": "2026-11-03", "sin_iva": 900.0,
         "adj": EMPRESA, "nif_adj": "B00000002", "pf": False},
        {"id": "subida::2", "clase": "menor", "organo": clave_univ, "fecha": "2026-11-04", "sin_iva": 100.0,
         "adj": "", "nif_adj": "", "pf": True}]}
    nombre_nuevo = "sector_publico_menores_2026-11.json.gz"
    en_disco = os.path.join(app.SECTOR_PUBLICO_DIR, nombre_nuevo)
    code, cuerpo = subir(nombre_nuevo, gz(nuevo_mes), token="")
    comprobar(code == 403, f"subida sin token: {code}")
    code, cuerpo = subir(nombre_nuevo, gz(nuevo_mes), token="otra-clave")
    comprobar(code == 403, f"subida con otra clave: {code}")
    code, cuerpo = subir("../cache.db", gz(nuevo_mes))
    comprobar(code == 400, f"nombre con ruta: {code}")
    code, cuerpo = subir(nombre_nuevo, json.dumps(nuevo_mes).encode())
    comprobar(code == 400, f"sin gzip: {code}")
    code, cuerpo = subir("sector_publico_menores_2026-10.json.gz", gz(nuevo_mes))
    comprobar(code == 400 and "otro mes" in cuerpo.get("error", ""), f"registros de otro mes: {code} {cuerpo}")
    con_persona = json.loads(json.dumps(nuevo_mes))
    con_persona["registros"][0].update(adj=PERSONA_FALSA, nif_adj=DNI_FALSO)
    code, cuerpo = subir(nombre_nuevo, gz(con_persona))
    comprobar(code == 400 and "persona física" in cuerpo.get("error", "") and not os.path.exists(en_disco),
              f"fichero con una persona física: rechazado y nada en el disco ({code})")
    con_persona["registros"][0].update(adj="", nif_adj="")
    con_persona["registros"][1].update(adj=PERSONA_FALSA)
    code, cuerpo = subir(nombre_nuevo, gz(con_persona))
    comprobar(code == 400 and not os.path.exists(en_disco), f"marcada como persona física pero con nombre: {code}")
    comprobar(PERSONA_FALSA not in json.dumps(cuerpo, ensure_ascii=False), "la respuesta no repite el nombre")

    n0 = contratos_db()
    code, cuerpo = subir(nombre_nuevo, gz(nuevo_mes))
    comprobar(code == 200 and cuerpo.get("registros") == 2 and os.path.exists(en_disco), f"subida buena: {code} {cuerpo}")
    comprobar(esperar_carga() and contratos_db() == n0 + 2, f"se carga sola: {n0} -> {contratos_db()}")

    # protección: un fichero con muchos menos registros que el que hay no entra (salvo &forzar=si)
    minimo = app.SUBIDA_MINIMO_PARA_COMPARAR
    app.SUBIDA_MINIMO_PARA_COMPARAR = 1
    uno = dict(nuevo_mes, registros=nuevo_mes["registros"][:1])
    code, cuerpo = subir(nombre_nuevo, gz(uno))
    comprobar(code == 409, f"protección: {code} {cuerpo}")
    comprobar(json.load(gzip.open(en_disco))["registros"] == nuevo_mes["registros"], "tras el 409 el fichero no cambia")
    code, cuerpo = subir(nombre_nuevo, gz(uno), extra="&forzar=si")
    comprobar(code == 200 and esperar_carga() and contratos_db() == n0 + 1, f"con forzar=si entra: {code}")
    app.SUBIDA_MINIMO_PARA_COMPARAR = minimo
    code, cuerpo = subir(nombre_nuevo, b"", extra="&borrar=si")
    comprobar(code == 200 and not os.path.exists(en_disco), f"borrar: {code}")
    comprobar(esperar_carga() and contratos_db() == n0, "al borrar, se quitan sus contratos")
    code, cuerpo = subir(nombre_nuevo, b"", extra="&borrar=si")
    comprobar(code == 404, f"borrar lo que no está: {code}")

    # script del PC: sube lo que cambia, una sola vez, y quita lo que ya no se genera
    carpeta = os.path.join(salida, "sector_publico")
    with open(os.path.join(carpeta, nombre_nuevo), "wb") as f:
        f.write(gz(nuevo_mes))
    subir_, quitar_, _r, _h = SUB.plan(carpeta)
    comprobar(subir_[0] == "sector_publico_organos.json.gz" and len(subir_) == len(os.listdir(carpeta)) and not quitar_,
              f"plan: primero los órganos ({subir_[:2]})")
    SUB.main(["--carpeta", carpeta, "--token", TOKEN], requests_mod=FakeRQ)
    comprobar(esperar_carga() and contratos_db() == n0 + 2 and os.path.exists(en_disco), "el script sube el mes nuevo")
    comprobar(SUB.plan(carpeta)[:2] == ([], []), "la segunda vez no hay nada que subir")
    os.remove(os.path.join(carpeta, nombre_nuevo))
    comprobar(SUB.plan(carpeta)[1] == [nombre_nuevo], "un mes que ya no se genera se quita")
    SUB.main(["--carpeta", carpeta, "--token", TOKEN], requests_mod=FakeRQ)
    comprobar(not os.path.exists(en_disco) and esperar_carga() and contratos_db() == n0, "el script lo quita de la web")
    reg = open(os.path.join(carpeta, SUB.REGISTRO), encoding="utf-8").read()
    comprobar(PERSONA_FALSA not in reg and EMPRESA not in reg, "el registro del script solo tiene nombres de fichero")
    comprobar(SUB.problema_token("abc\x16") is not None and SUB.problema_token(TOKEN) is None, "token con Ctrl+V")

    # interruptor apagado: 404 (la subida sigue funcionando: se guarda y se cargará al encenderlo)
    app.SECTOR_PUBLICO_ACTIVO = False
    code, cuerpo = subir(nombre_nuevo, gz(nuevo_mes))
    comprobar(code == 200 and "apagado" in cuerpo.get("carga", "") and os.path.exists(en_disco),
              f"apagado: la subida se guarda sin cargar ({code} {cuerpo})")
    code, html = pedir("/sector-publico", {})
    comprobar(code == 404, f"con SECTOR_PUBLICO_ACTIVO apagado, /sector-publico da 404 ({code})")
    est = app._diagnostico_arranque_publico() if hasattr(app, "_diagnostico_arranque_publico") else None
    if est is not None:
        comprobar(est.get("sector_publico", {}).get("estado") == "apagado", "el diagnóstico dice apagado")

    print(f"{bien[0]} bien, {len(mal)} mal")
    for m in mal:
        print("  MAL:", m)
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
