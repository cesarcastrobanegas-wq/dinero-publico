"""Prueba SIN RED de la carga de formales municipales nuevos de los ZIP de PLACE (06-12-2026, decisiones de César):
desiertas/desistidas de ayuntamientos dentro (bloque aparte), Ceuta y Melilla en su ficha, nada que ya esté en la base
(cero duplicados), solo lo adjudicado dentro de la ventana de 5 años, y las fallidas nunca a las entidades propias.

Monta un ZIP de PLACE INVENTADO (órganos y empresas de mentira; los municipios son reales porque hacen falta para
asignar) y una copia de cache.db mínima, y lanza generar_asignacion_place.py con --solo-local y la red cortada.
Tarda ~2-3 min (importa app.py).  Uso (desde backend/):  python prueba_formales_64.py"""
import gzip
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import zipfile

AQUI = os.path.dirname(os.path.abspath(__file__))
URL = "https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&amp;idEvl=PRUEBA{n}"
fallos = []


def ok(cond, que):
    print(("  bien  " if cond else "  MAL   ") + que)
    if not cond:
        fallos.append(que)


def padres(*nombres):
    """<ParentLocatedParty> anidados, de dentro afuera, como los publica PLACE."""
    xml = ""
    for n in reversed(nombres):
        xml = (f"<cac-place-ext:ParentLocatedParty><cac:PartyName><cbc:Name>{n}</cbc:Name></cac:PartyName>"
               f"{xml}</cac-place-ext:ParentLocatedParty>")
    return xml


def entrada(n, organo, jerarquia, dir3="", ciudad="", cp="", resultado="9", ganador=True, fecha="2026-10-21",
            estado="RES", tipo_poder="3"):
    ident = f'<cac:PartyIdentification><cbc:ID schemeName="DIR3">{dir3}</cbc:ID></cac:PartyIdentification>' if dir3 else ""
    wp = ("<cac:WinningParty><cac:PartyIdentification><cbc:ID schemeName=\"NIF\">B00000000</cbc:ID>"
          "</cac:PartyIdentification><cac:PartyName><cbc:Name>EMPRESA INVENTADA DE PRUEBAS SL</cbc:Name></cac:PartyName>"
          "</cac:WinningParty>") if ganador else ""
    return f"""<entry>
<id>https://contrataciondelestado.es/sindicacion/licitacionesPerfilContratante/990000{n}</id>
<link href="{URL.format(n=n)}"/>
<summary type="text">Id licitación: PRU{n}; Órgano de Contratación: {organo}; Importe: 10000.00 EUR; Estado: {estado}</summary>
<title>Contrato inventado número {n}</title>
<updated>2026-11-20T10:00:00.000+01:00</updated>
<cac-place-ext:ContractFolderStatus>
<cbc:ContractFolderID>PRU{n}</cbc:ContractFolderID>
<cbc-place-ext:ContractFolderStatusCode>{estado}</cbc-place-ext:ContractFolderStatusCode>
<cac-place-ext:LocatedContractingParty>
<cbc:ContractingPartyTypeCode>{tipo_poder}</cbc:ContractingPartyTypeCode>
<cac:Party>{ident}<cac:PartyName><cbc:Name>{organo}</cbc:Name></cac:PartyName>
<cac:PostalAddress><cbc:CityName>{ciudad}</cbc:CityName><cbc:PostalZone>{cp}</cbc:PostalZone></cac:PostalAddress></cac:Party>
{padres(*jerarquia)}
</cac-place-ext:LocatedContractingParty>
<cac:ProcurementProject><cbc:Name>Contrato inventado número {n}</cbc:Name><cbc:TypeCode>2</cbc:TypeCode>
<cac:BudgetAmount><cbc:TaxExclusiveAmount currencyID="EUR">10000.00</cbc:TaxExclusiveAmount></cac:BudgetAmount>
</cac:ProcurementProject>
<cac:TenderResult><cbc:ResultCode>{resultado}</cbc:ResultCode><cbc:AwardDate>{fecha}</cbc:AwardDate>{wp}
<cac:AwardedTenderedProject><cac:LegalMonetaryTotal><cbc:TaxExclusiveAmount currencyID="EUR">9000.00</cbc:TaxExclusiveAmount>
</cac:LegalMonetaryTotal></cac:AwardedTenderedProject></cac:TenderResult>
</cac-place-ext:ContractFolderStatus>
</entry>"""


MADRID = ("Madrid", "Ayuntamientos", "Madrid", "Comunidad de Madrid", "ENTIDADES LOCALES", "Sector Público")
CEUTA = ("Ciudad Autónoma de Ceuta", "COMUNIDADES Y CIUDADES AUTÓNOMAS", "Sector Público")
ESTADO_CEUTA = ("Ministerio de Pruebas", "ADMINISTRACIÓN GENERAL DEL ESTADO", "Sector Público")
DIPUTACION = ("Diputación Provincial de Badajoz", "Badajoz", "Extremadura", "ENTIDADES LOCALES", "Sector Público")
ENTRADAS = [
    entrada(1, "Junta Municipal del Distrito de Pruebas", MADRID, ciudad="Madrid", cp="28001"),              # gana Madrid
    entrada(2, "Junta Municipal del Distrito de Pruebas", MADRID, ciudad="Madrid", cp="28001",
            resultado="4", ganador=False),                                                                     # desistida
    entrada(3, "Instituto Inventado de Pruebas", CEUTA, ciudad="Ceuta", cp="51001", tipo_poder="2"),          # Ceuta
    entrada(4, "Dirección Inventada de Pruebas", ESTADO_CEUTA, ciudad="Ceuta", cp="51001", tipo_poder="1"),   # Estado: fuera
    entrada(5, "Junta Municipal del Distrito de Pruebas", MADRID, ciudad="Madrid", cp="28001"),              # ya en la base
    entrada(6, "Junta Municipal del Distrito de Pruebas", MADRID, ciudad="Madrid", cp="28001", fecha="2019-03-01"),  # vieja
    entrada(7, "Área Inventada de la Diputación", DIPUTACION, dir3="L02000006", ciudad="Badajoz", cp="06001",
            resultado="3", ganador=False),                                                                     # fallida de entidad
    entrada(8, "Área Inventada de la Diputación", DIPUTACION, dir3="L02000006", ciudad="Badajoz", cp="06001"),  # entidad
]


def main():
    tmp = tempfile.mkdtemp(prefix="prueba_formales_64_")
    try:
        zips = os.path.join(tmp, "zips")
        os.makedirs(zips)
        with zipfile.ZipFile(os.path.join(zips, "place_202611.zip"), "w") as z:
            z.writestr("licitacionesPerfilesContratanteCompleto3.atom",
                       '<?xml version="1.0" encoding="UTF-8"?><feed>' + "\n".join(ENTRADAS) + "</feed>")
        base = os.path.join(tmp, "base.db")
        con = sqlite3.connect(base)
        con.execute("CREATE TABLE municipios (municipio TEXT PRIMARY KEY, data TEXT, ts REAL, provincia TEXT)")
        ya = URL.format(n=5)          # la web guarda la URL tal cual la trae PLACE (con &amp;)
        con.execute("INSERT INTO municipios VALUES (?,?,?,?)",
                    ("Madrid", json.dumps({"municipio": "Madrid", "contratos": [{"url": ya, "titulo": "x"}]}), 0, "madrid"))
        con.commit()
        con.close()
        salida = os.path.join(tmp, "salida")
        env = dict(os.environ, HTTP_PROXY="http://127.0.0.1:9", HTTPS_PROXY="http://127.0.0.1:9", PYTHONIOENCODING="utf-8")
        r = subprocess.run([sys.executable, os.path.join(AQUI, "generar_asignacion_place.py"), "202611", "202611",
                            "--solo-local", "--zip-local", zips, "--salida", salida, "--base", base],
                           cwd=AQUI, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
        print(r.stdout[-1500:])
        ok(r.returncode == 0, f"el generador termina bien (código {r.returncode})")
        if r.returncode != 0:
            print(r.stderr[-3000:])
            return 1

        def cargar(ruta):
            with gzip.open(ruta, "rt", encoding="utf-8") as f:
                return json.load(f)

        prov = {f[:-8]: cargar(os.path.join(salida, "prov", f))["municipios"] for f in os.listdir(os.path.join(salida, "prov"))}
        urls = {c["url"].split("#")[0]: (p, m, c) for p, ms in prov.items() for m, cs in ms.items() for c in cs}
        u = lambda n: URL.format(n=n)
        ok(urls.get(u(1), ("",))[:2] == ("madrid", "Madrid"), "un distrito de Madrid nuevo va a la ficha de Madrid")
        ok(u(2) in urls and urls[u(2)][2].get("resultado_code") == "4" and urls[u(2)][2].get("empresa") == "No localizada",
           "la desistida del distrito entra en Madrid (como fallida: la web la enseña aparte)")
        ok(urls.get(u(3), ("",))[:2] == ("ceuta", "Ceuta"), "un organismo de la Ciudad Autónoma va a la ficha de Ceuta")
        ok(u(4) not in urls, "un órgano del Estado en Ceuta NO va a la ficha de Ceuta (es del sector público)")
        ok(u(5) not in urls, "lo que ya está en la base no se repite")
        ok(u(6) not in urls, "lo adjudicado antes de la ventana de 5 años no entra")
        ents = {}
        for f in os.listdir(os.path.join(salida, "ent")):
            for e in cargar(os.path.join(salida, "ent", f))["entidades"].values():
                for c in e["contratos"]:
                    ents[c["url"].split("#")[0]] = e["tipo"]
        ok(ents.get(u(8)) == "diputación", "la diputación sigue yendo a su entidad propia")
        ok(u(7) not in ents and u(7) not in urls, "una desierta de la diputación no va a ningún sitio")
        resumen = open(os.path.join(salida, "asignacion_place_resumen.txt"), encoding="utf-8").read()
        ok("ya en la base (licitaciones)': 1" in resumen, "el resumen cuenta la que ya estaba en la base")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("TODO BIEN" if not fallos else f"FALLAN {len(fallos)}")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
