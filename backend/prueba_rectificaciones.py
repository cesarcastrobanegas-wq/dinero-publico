# encoding: utf-8
"""Prueba de rectificaciones.py (1-01-2027): quitar un administrador mal atribuido y archivar los contratos colados en la
ficha de nombre corto. Sin red, base vacía en una carpeta temporal y nombres, empresas y NIF inventados.

    python backend/prueba_rectificaciones.py      (proceso pesado: importa la web; de uno en uno)
"""
import io
import json
import os
import sys
import tempfile
import threading

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
TOKEN = "token-de-prueba-0123456789abcdef"
NOMBRE, NIF, OTRO = "Inventada Ñúñez Persona", "A00000000", "B00000001"
PF = "Autónomo / Persona física"


def main():
    os.environ.update(DATA_DIR=tempfile.mkdtemp(prefix="rectif_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", ADMIN_TOKEN=TOKEN)
    import app
    for hilo in threading.enumerate():
        if hilo.name == "carga-place-menores":
            hilo.join(timeout=1800)
    mal, bien = [], [0]

    def comprobar(cond, texto):
        bien[0] += bool(cond)
        if not cond:
            mal.append(texto)

    def contrato(url, organo="", nombre="", nif=NIF, cargo="Administrador Único"):
        return dict(url=url, organo=organo, titulo=f"Obra {url}", fuente="PLACE", empresa="Inventada S.A.", nif=nif,
                    importe_num=10.5, directivo=nombre, cargo=cargo if nombre else "")

    def poner(muni, prov, contratos, **kw):
        d = dict(municipio=muni, provincia=prov, contratos=contratos, total_contratos=len(contratos), alertas=[])
        with app._db_lock:
            app._db.execute("INSERT OR REPLACE INTO municipios (municipio, data, ts, provincia) VALUES (?,?,?,?)",
                            (app.clave_municipio(muni, prov), json.dumps(d, **kw), 7.0, prov))
            app._db.commit()

    def leer(muni, prov):
        with app._db_lock:
            r = app._db.execute("SELECT data FROM municipios WHERE municipio=?", (app.clave_municipio(muni, prov),)).fetchone()
        return json.loads(r[0])

    def pedir(cuerpo, query="", token=TOKEN):
        res, b = {}, cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo).encode("utf-8")
        e = {"REQUEST_METHOD": "POST", "PATH_INFO": "/admin/quitar-administrador", "QUERY_STRING": query,
             "HTTP_USER_AGENT": "prueba", "HTTP_X_FORWARDED_FOR": "192.0.2.1", "wsgi.input": io.BytesIO(b),
             "CONTENT_LENGTH": str(len(b)), "CONTENT_TYPE": "application/json"}
        if token:
            e["HTTP_X_ADMIN_TOKEN"] = token
        sal = b"".join(app.app(e, lambda est, cab, exc=None: res.update(estado=est[:3]))).decode("utf-8")
        comprobar(NOMBRE not in sal, "la respuesta repite el nombre")
        return res["estado"], json.loads(sal)

    # ── Quitar un administrador ──────────────────────────────────────────────────────────────────────────────────
    poner("Ulea", "murcia", [contrato("1", nombre=NOMBRE), contrato("2", nombre=NOMBRE, nif=OTRO), contrato("3", nombre="Otra Persona Distinta"),
                             contrato("4", nombre=NOMBRE, nif="", cargo=PF)], ensure_ascii=False)
    poner("Ojós", "murcia", [contrato("5", nombre=NOMBRE)])                  # acentos escritos como \u00d1
    with app._db_lock:
        app._db.executemany("INSERT INTO directores (clave, nombre, cargo, ts, intentos) VALUES (?,?,?,?,?)",
                            [(NIF, NOMBRE, "Administrador Único", 5.0, 0), (OTRO, NOMBRE, "Administrador Único", 5.0, 0)])
        app._db.commit()
    app._archivar_contratos_formales("Ulea", "murcia", [contrato("6", nombre=NOMBRE)])
    buena = {"nombre": NOMBRE, "clave": NIF}
    for tok in ("", "otro"):
        comprobar(pedir(buena, "hacer=si", token=tok)[0] == "403", f"sin la clave buena ({tok!r}) no da 403")
    for malo in (b"", b"{", b"[]", {"nombre": NOMBRE}, {"nombre": "Ana", "clave": NIF}, {"nombre": 5, "clave": NIF}):
        comprobar(pedir(malo, "hacer=si")[0] == "400", f"petición mal hecha aceptada: {malo!r}")
    comprobar(pedir(b"x" * 5000)[0] == "413", "petición enorme aceptada")
    espera = {"directores": (1, 1), "municipios": (2, 2), "contratos_formales_archivo": (1, 0)}

    def cuentas(r):
        return {k: (v["de_la_empresa"], v["de_otras"]) for k, v in r["recuentos"].items() if any(v.values())}
    est, r = pedir(buena)
    comprobar(est == "200" and r["hecho"] is False and cuentas(r) == espera, f"solo contar: {est} {r}")
    comprobar(leer("Ulea", "murcia")["contratos"][0]["directivo"] == NOMBRE, "contar ha cambiado la base")
    est, r = pedir(buena, "hacer=si")
    comprobar(est == "200" and r["hecho"] is True and cuentas(r) == espera, f"quitar: {est} {r}")
    est, r = pedir(buena)
    comprobar(cuentas(r) == {"directores": (0, 1), "municipios": (0, 2)}, f"tras quitar quedan {r}")
    comprobar(leer("Ulea", "murcia")["contratos"] == [contrato("1"), contrato("2", nombre=NOMBRE, nif=OTRO), contrato("3", nombre="Otra Persona Distinta"),
                                                      contrato("4", nombre=NOMBRE, nif="", cargo=PF)], "ha cambiado algo más de la ficha")
    comprobar(leer("Ojós", "murcia")["contratos"] == [contrato("5")], "la ficha con acentos codificados no se ha limpiado")
    with app._db_lock:
        fila = app._db.execute("SELECT nombre, cargo, intentos FROM directores WHERE clave=?", (NIF,)).fetchone()
    comprobar(fila == ("", "", app.DIR_INTENTOS_MAX), f"directores: {fila}")

    # ── Contratos colados por un nombre que empieza igual ────────────────────────────────────────────────────────
    for corto, prov, largo, prov_largo in app._COLADOS_POR_NOMBRE:
        suyo, ajeno = f"Alcaldía del Ayuntamiento de {corto}", f"Alcaldía del Ayuntamiento de {largo}"
        poner(corto, prov, [contrato("a", suyo), contrato("b", ajeno), contrato("c", ajeno), contrato("d", suyo)], ensure_ascii=False)
        poner(largo, prov_largo, [contrato("b", ajeno), contrato("d", ajeno)], ensure_ascii=False)
        app._DISCO_CONFIABLE = False                   # sin el disco comprobado (base recién creada) no toca nada
        app._archivar_colados_por_nombre()
        comprobar(len(leer(corto, prov)["contratos"]) == 4, f"{corto}: archiva sin el disco comprobado")
        app._DISCO_CONFIABLE = True
        for _vez in (1, 2):                            # repetirla no cambia nada
            app._archivar_colados_por_nombre()
            d = leer(corto, prov)
            comprobar([c["url"] for c in d["contratos"]] == ["a", "c", "d"] and d["total_contratos"] == 3, f"{corto}: {d['contratos']}")
        comprobar(len(leer(largo, prov_largo)["contratos"]) == 2, f"{largo}: ha cambiado")
        with app._db_lock:
            n = app._db.execute("SELECT COUNT(*) FROM contratos_formales_archivo WHERE municipio=?", (corto,)).fetchone()[0]
        comprobar(n == 1, f"{corto}: {n} archivados, esperaba 1")

    # ── La regla general no deja que entren otra vez ─────────────────────────────────────────────────────────────
    for corto, largo in (("Castelló", "Castelló de Rugat"), ("Herrera", "Herrera de los Navarros"), ("Santa Fe", "Santa Fe del Penedès"),
                         ("Ledesma", "Ledesma de la Cogolla")):
        for quien in ("Alcaldía del Ayuntamiento de ", "Pleno del Ayuntamiento de "):
            casa = lambda m, o: bool(app._regex_anclado(m).search(app.normalizar(quien + o)))
            comprobar(casa(corto, corto) and casa(largo, largo), f"{corto} / {largo}: no reconoce lo suyo")
            comprobar(not casa(corto, largo) and not casa(largo, corto), f"{corto} / {largo}: se confunden")

    print(f"{bien[0]} bien, {len(mal)} mal")
    for m in mal:
        print("  MAL:", m)
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
