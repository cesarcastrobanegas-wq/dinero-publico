# encoding: utf-8
"""Prueba SIN RED del filtro de cero duplicados de los formales del sector público (06-12-2026, decisión de César):
nada de lo que está o va a ir en una ficha de municipio o de entidad local entra en el sector público.

ZIP, órganos, empresas y base INVENTADOS en una carpeta temporal (los municipios son reales porque hacen falta para el
patrón por nombre). Importa la web (proceso pesado: de uno en uno).    python backend/prueba_sp_sin_duplicados.py"""
import gzip
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import zipfile

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
URL = "https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&amp;idEvl=SPDUP{n}"
fallos = []


def ok(cond, que):
    print(("  bien  " if cond else "  MAL   ") + que)
    if not cond:
        fallos.append(que)


def padres(*nombres):
    xml = ""
    for n in reversed(nombres):
        xml = (f"<cac-place-ext:ParentLocatedParty><cac:PartyName><cbc:Name>{n}</cbc:Name></cac:PartyName>"
               f"{xml}</cac-place-ext:ParentLocatedParty>")
    return xml


def entrada(n, organo, jerarquia, cp="28001", tipo_poder="1"):
    return f"""<entry>
<id>https://contrataciondelestado.es/sindicacion/licitacionesPerfilContratante/880000{n}</id>
<link href="{URL.format(n=n)}"/>
<title>Contrato inventado {n}</title>
<updated>2026-11-20T10:00:00.000+01:00</updated>
<cac-place-ext:ContractFolderStatus>
<cbc:ContractFolderID>SPD{n}</cbc:ContractFolderID>
<cbc-place-ext:ContractFolderStatusCode>RES</cbc-place-ext:ContractFolderStatusCode>
<cac-place-ext:LocatedContractingParty>
<cbc:ContractingPartyTypeCode>{tipo_poder}</cbc:ContractingPartyTypeCode>
<cac:Party><cac:PartyName><cbc:Name>{organo}</cbc:Name></cac:PartyName>
<cac:PostalAddress><cbc:CityName>X</cbc:CityName><cbc:PostalZone>{cp}</cbc:PostalZone></cac:PostalAddress></cac:Party>
{padres(*jerarquia)}
</cac-place-ext:LocatedContractingParty>
<cac:ProcurementProject><cbc:Name>Contrato inventado {n}</cbc:Name><cbc:TypeCode>2</cbc:TypeCode></cac:ProcurementProject>
<cac:TenderResult><cbc:ResultCode>9</cbc:ResultCode><cbc:AwardDate>2026-10-21</cbc:AwardDate>
<cac:WinningParty><cac:PartyIdentification><cbc:ID schemeName="NIF">B00000011</cbc:ID></cac:PartyIdentification>
<cac:PartyName><cbc:Name>PRUEBAS OBRAS EJEMPLO, S.L.</cbc:Name></cac:PartyName></cac:WinningParty>
<cac:AwardedTenderedProject><cac:LegalMonetaryTotal><cbc:TaxExclusiveAmount currencyID="EUR">9000.00</cbc:TaxExclusiveAmount>
<cbc:PayableAmount currencyID="EUR">10890.00</cbc:PayableAmount></cac:LegalMonetaryTotal></cac:AwardedTenderedProject>
</cac:TenderResult>
</cac-place-ext:ContractFolderStatus>
</entry>"""


ESTADO = ("Ministerio de Pruebas", "ADMINISTRACIÓN GENERAL DEL ESTADO", "Sector Público")
OTRAS = ("OTRAS ENTIDADES DEL SECTOR PÚBLICO", "Sector Público")
ENTRADAS = [
    entrada(1, "Subdirección Inventada de Pruebas", ESTADO),                                  # entra
    entrada(2, "Subdirección Inventada de Pruebas", ESTADO),                                  # el asignador la tiene
    entrada(3, "Patronato de Pruebas del Ayuntamiento de Xirivella", OTRAS, cp="46950", tipo_poder="3"),  # nombre
    entrada(4, "Subdirección Inventada de Pruebas", ESTADO),                                  # ya en la ficha de Madrid
    entrada(5, "Consejería Inventada de la Región de Murcia", ESTADO, cp="30001"),            # en ficha especial: entra
    entrada(6, "Centro Asociado de la UNED inventado", ESTADO, cp="30201"),                   # el #100 la saca: entra
]


def main():
    tmp = tempfile.mkdtemp(prefix="prueba_sp_dup_")
    try:
        z643 = os.path.join(tmp, "place_202611.zip")
        with zipfile.ZipFile(z643, "w") as z:
            z.writestr("licitacionesPerfilesContratanteCompleto3.atom", "<feed>" + "\n".join(ENTRADAS) + "</feed>")
        asig = os.path.join(tmp, "asignacion")
        os.makedirs(os.path.join(asig, "reg"))
        with gzip.open(os.path.join(asig, "reg", "202611.json.gz"), "wt", encoding="utf-8") as f:
            json.dump([{"id": "8800002"}], f)
        base = os.path.join(tmp, "base.db")
        con = sqlite3.connect(base)
        con.execute("CREATE TABLE municipios (municipio TEXT PRIMARY KEY, data TEXT, ts REAL, provincia TEXT)")
        u = lambda n: URL.format(n=n)                # en la base, con &amp; (como la web)
        fichas = [("Madrid", "madrid", [{"url": u(4), "fuente": "PLACE", "organo": "Subdirección Inventada de Pruebas"}]),
                  ("Región de Murcia", "murcia", [{"url": u(5), "fuente": "PLACE", "organo": "Consejería Inventada"}]),
                  ("Cartagena", "murcia", [{"url": u(6), "fuente": "PLACE", "organo": "Centro Asociado de la UNED inventado"}])]
        for nombre, prov, cs in fichas:
            con.execute("INSERT INTO municipios VALUES (?,?,?,?)",
                        (nombre, json.dumps({"municipio": nombre, "contratos": cs}), 0, prov))
        con.commit()
        con.close()

        import generar_sector_publico_place as G
        filtro = G.FiltroFichas(asig, base)
        st = G.staging(os.path.join(tmp, "salida"))
        G.pasada(st, [z643], "formal", filtro)
        dentro = {r[0] for r in st.execute("SELECT url FROM filas WHERE clase = 'formal'")}
        dentro = {x.replace("&", "&amp;") for x in dentro}     # sector_publico la guarda sin escapar
        ok(u(1) in dentro, "un ministerio entra en el sector público")
        ok(u(2) not in dentro, "lo que el asignador manda a un municipio o entidad local NO entra")
        ok(u(3) not in dentro, "lo que la web asigna por el nombre del órgano («Ayuntamiento de Xirivella») NO entra")
        ok(u(4) not in dentro, "lo que ya está en una ficha de municipio NO entra")
        ok(u(5) in dentro, "lo de las fichas especiales (Región de Murcia) entra: el #100 lo deja solo aquí")
        ok(u(6) in dentro, "un órgano no municipal dentro de una ficha de municipio (UNED) entra: el #100 lo saca de allí")
        # repetir no cambia nada (el filtro relee todo)
        G.pasada(st, [z643], "formal", filtro)
        ok(st.execute("SELECT count(*) FROM filas WHERE clase = 'formal'").fetchone()[0] == len(dentro),
           "repetir la pasada no duplica ni pierde nada")
        st.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("TODO BIEN" if not fallos else f"FALLAN {len(fallos)}")
    return 1 if fallos else 0


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    os._exit(code)
