# encoding: utf-8
"""Prueba de «formales de órganos no municipales: solo en el sector público» (decisión de César del 03-12-2026).
Sin red: base vacía en una carpeta temporal.

- Con SECTOR_PUBLICO_ACTIVO apagado no cambia nada.
- Encendido: los formales de PLACE de las fichas especiales (Región de Murcia, AGE, universidades) y los de órganos
  claramente no municipales en fichas de municipios (UNED, federación de municipios) salen de la ficha y van al
  archivo con motivo «sector_publico»; se quedan los del ayuntamiento, los de áreas municipales que se llaman
  «Consejería ... del Ayuntamiento» (Zaragoza), los de otras fuentes (BORM) y TODO lo de Ceuta y Melilla.
- La depuración de arranque hace lo mismo con lo ya guardado (todas las fichas una vez; luego solo Murcia).
- La ficha especial enlaza a /sector-publico (y en catalán, traducido).

Empresas y NIF de la prueba: inventados (ninguna persona real).

    python backend/prueba_formales_sector_publico.py      (proceso pesado: importa la web; de uno en uno)
"""
import json
import os
import sys
import tempfile
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)


def contrato(organo, n, fuente="PLACE"):
    return {"titulo": f"Contrato de prueba {n}", "organo": organo, "empresa": "PRUEBAS OBRAS SA", "nif": "A00000001",
            "importe": "1.000,00 €", "importe_num": 1000.0 + n, "fuente": fuente,
            "url": f"https://contrataciondelsectorpublico.gob.es/prueba/{fuente}/{n}", "fecha": "2026-06-01"}


def ficha(nombre, contratos):
    return {"municipio": nombre, "organismo": nombre, "contratos": list(contratos),
            "total_contratos": len(contratos), "alertas": [], "timestamp": time.time()}


def main():
    os.environ.update(DATA_DIR=tempfile.mkdtemp(prefix="formales_sp_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", DINERO_HILOS_EN_POST_FORK="1")
    os.environ.pop("SECTOR_PUBLICO_ACTIVO", None)
    import app
    app._DISCO_CONFIABLE = True
    mal, bien = [], [0]

    def comprobar(cond, texto):
        if cond:
            bien[0] += 1
        else:
            mal.append(texto)

    def guardada(nombre, provincia):
        return app._db_get_municipio(nombre, provincia) or {}

    def organos(nombre, provincia):
        return sorted(c["organo"] for c in guardada(nombre, provincia).get("contratos", []))

    def archivados():
        with app._db_lock:
            filas = app._db.execute("SELECT municipio, data FROM contratos_formales_archivo").fetchall()
        return [(m, json.loads(d)) for m, d in filas]

    REGION, AGE = app.MUNICIPIOS_PSEUDO["murcia"], app.NOMBRE_PSEUDO_AGE
    casos = {
        (REGION, "murcia"): [contrato("Consejería de Salud de la Región de Murcia", 1),
                             contrato("Instituto de Fomento de la Región de Murcia (INFO)", 2),
                             contrato("Consejería de Salud de la Región de Murcia", 3, fuente="BORM")],
        (AGE, "murcia"): [contrato("Intendente de Cartagena", 4)],
        ("Cartagena", "murcia"): [contrato("Ayuntamiento de Cartagena", 5),
                                  contrato("Centro Asociado de la UNED en Cartagena", 6)],
        ("Murcia", "murcia"): [contrato("Junta de Gobierno Local del Ayuntamiento de Murcia", 7),
                               contrato("Secretaría General de la Federación de Municipios de la Región de Murcia "
                                        "(FMRM)", 8)],
        ("Mazarrón", "murcia"): [contrato("Dirección de la Universidad Popular de Mazarrón", 9)],
        ("Zaragoza", "zaragoza"): [contrato("Consejería de Urbanismo y Equipamientos del Ayuntamiento de Zaragoza", 10)],
        ("Ceuta", "ceuta"): [contrato("Consejería de Hacienda de la Ciudad Autónoma de Ceuta", 11),
                             contrato("Delegación del Gobierno en la Ciudad Autónoma de Ceuta", 12)],
    }
    se_quedan = {
        (REGION, "murcia"): ["Consejería de Salud de la Región de Murcia"],          # la del BORM
        (AGE, "murcia"): [],
        ("Cartagena", "murcia"): ["Ayuntamiento de Cartagena"],
        ("Murcia", "murcia"): ["Junta de Gobierno Local del Ayuntamiento de Murcia"],
        ("Mazarrón", "murcia"): ["Dirección de la Universidad Popular de Mazarrón"],
        ("Zaragoza", "zaragoza"): ["Consejería de Urbanismo y Equipamientos del Ayuntamiento de Zaragoza"],
        ("Ceuta", "ceuta"): sorted(c["organo"] for c in casos[("Ceuta", "ceuta")]),
    }

    # ── 1. Apagado: no cambia nada ─────────────────────────────────────────────────────────────────────────────────
    comprobar(app.FORMALES_SOLO_SECTOR_PUBLICO is False, "encendido sin la variable")
    for (nombre, prov), cs in casos.items():
        app._db_set_municipio(nombre, ficha(nombre, cs), provincia=prov)
        comprobar(organos(nombre, prov) == sorted(c["organo"] for c in cs), f"apagado: cambió {nombre}")
    comprobar(app._depurar_formales_sector_publico() == {}, "apagado: la depuración hizo algo")
    comprobar(archivados() == [], "apagado: archivó algo")

    # ── 2. Depuración de lo ya guardado, encendido ─────────────────────────────────────────────────────────────────
    app.FORMALES_SOLO_SECTOR_PUBLICO = True
    tocadas = app._depurar_formales_sector_publico()
    comprobar(tocadas == {REGION: 2, AGE: 1, "Cartagena": 1, "Murcia": 1}, f"depuración: {tocadas}")
    for (nombre, prov), quedan in se_quedan.items():
        comprobar(organos(nombre, prov) == quedan, f"depuración: en {nombre} quedan {organos(nombre, prov)}")
    arch = archivados()
    comprobar(len(arch) == 5 and all(d.get("motivo_archivo") == "sector_publico" for _, d in arch),
              f"archivo: {[(m, d.get('organo')) for m, d in arch]}")
    region = guardada(REGION, "murcia")
    comprobar(region.get("total_contratos") == 1, "no recalcula total_contratos")
    with app._db_lock:
        version = app._db.execute("SELECT valor FROM settings WHERE clave=?", (app._FORMALES_SP_CLAVE,)).fetchone()
    comprobar(version and version[0] == app._FORMALES_SP_VERSION, "no guarda la versión")
    # segunda vez: nada que hacer
    comprobar(app._depurar_formales_sector_publico() == {}, "la segunda depuración saca más")

    # ── 3. Refresco que vuelve a traerlos (lo que hace cada noche): no vuelven a entrar ────────────────────────────
    for (nombre, prov), cs in casos.items():
        app._db_set_municipio(nombre, ficha(nombre, cs), provincia=prov)
    for (nombre, prov), quedan in se_quedan.items():
        comprobar(organos(nombre, prov) == quedan, f"refresco: en {nombre} quedan {organos(nombre, prov)}")
    comprobar(len(archivados()) == 5, f"el archivo crece con repetidos: {len(archivados())}")

    # Con la versión ya guardada, una ficha de otra provincia que entre a mano en la base no se mira (solo Murcia)
    with app._db_lock:
        app._db.execute("UPDATE municipios SET data=? WHERE municipio=?",
                        (json.dumps(ficha("Cartagena", casos[("Cartagena", "murcia")]), ensure_ascii=False),
                         app.clave_municipio("Cartagena", "murcia")))
        app._db.commit()
    comprobar(app._depurar_formales_sector_publico() == {"Cartagena": 1}, "no mira Murcia en cada arranque")

    # ── 4. Aviso en la ficha especial ──────────────────────────────────────────────────────────────────────────────
    def pagina(ruta, muni, prov):
        code, _h, cuerpo = app._route_get_i18n(ruta, {"muni": [muni], "provincia": [prov]}, gzip_ok=False,
                                               query_string="")
        return code, cuerpo.decode("utf-8", "replace")

    code, html_region = pagina("/", REGION, "murcia")
    comprobar(code == 200 and 'href="/sector-publico"' in html_region
              and "están en Sector público" in html_region, "la ficha especial no enlaza al sector público")
    code, html_ca = pagina("/ca/", REGION, "murcia")
    comprobar(code == 200 and "són a Sector públic" in html_ca, "el aviso no sale traducido al catalán")
    code, html_cart = pagina("/", "Cartagena", "murcia")
    comprobar(code == 200 and "están en Sector público" not in html_cart, "el aviso sale en una ficha de municipio")
    app.FORMALES_SOLO_SECTOR_PUBLICO = False
    app._paginas_cache.clear() if hasattr(app, "_paginas_cache") else None
    code, html_off = pagina("/", AGE, "murcia")
    comprobar(code == 200 and "están en Sector público" not in html_off, "apagado: sale el aviso")

    print(f"{bien[0]} bien, {len(mal)} mal")
    for m in mal:
        print("  MAL:", m)
    sys.exit(1 if mal else 0)


if __name__ == "__main__":
    main()
