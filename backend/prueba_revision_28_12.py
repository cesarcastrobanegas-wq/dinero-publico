# encoding: utf-8
"""Revisión del 28-12-2026. Sin red: base vacía en una carpeta temporal. Nombres y NIF inventados.

1. Bloque «Ingresos del ayuntamiento por ventas y cesiones»: el particular que arrienda una dehesa sale sin nombre, con
   la nota de los inmuebles; quien explota el bar municipal, con su nombre.
2. «Autónomo / Persona física»: nunca con forma jurídica en el nombre (S.L.L., «S L», «SL Unipersonal»...) ni en una fila
   sin NIF cuyo nombre lleva NIF de entidad en otra; una persona de verdad la conserva.

    python backend/prueba_revision_28_12.py      (proceso pesado: importa la web; de uno en uno)
"""
import os
import sys
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="revision_28_12_"), HTTP_PROXY="http://127.0.0.1:9",
                  HTTPS_PROXY="http://127.0.0.1:9", DINERO_HILOS_EN_POST_FORK="1")
os.environ.pop("EXCLUSION_CLAVE", None)
import app  # noqa: E402

mal, bien = [], [0]


def comprobar(cond, texto):
    if cond:
        bien[0] += 1
    else:
        mal.append(texto)


# ── 1 ──
def contrato(titulo, empresa):
    return {"titulo": titulo, "empresa": empresa, "nif": "", "importe": "9,00 €", "importe_num": 9.0, "tipo_place": "50",
            "fuente": "PLACE", "url": "https://ejemplo.test/" + str(len(titulo))}


ficha = {"contratos": [contrato("Arrendamiento del Ejido y de la Dehesa Boyal", "Persona Inventada Ejemplo"),
                       contrato("Arrendamiento del bar municipal", "Otra Persona Ficticia")]}
app._db_set_municipio("Pueblo Ficticio", ficha, provincia="zaragoza")
with app._db_lock:
    crudo = app._db.execute("SELECT data FROM municipios WHERE municipio='pueblo ficticio'").fetchone()[0]
comprobar("Inventada" not in crudo, "el nombre del particular se guarda en la base")
comprobar("Otra Persona Ficticia" in crudo, "se borra el nombre de quien explota el bar")
for lang in ("es", "gl", "ca", "eu"):
    tok = app._I18N_IDIOMA.set(lang)
    try:
        h = app._reglas_bloques_html({app.RIMP.VENTAS_CESIONES: [
            dict(contrato("Arrendamiento de la Dehesa", app.PINM.ETIQUETA)), ficha["contratos"][1]]}, "el ayuntamiento")
        nota = app._t("Contrato sobre un inmueble: no publicamos el nombre del particular.")
    finally:
        app._I18N_IDIOMA.reset(tok)
    comprobar(h.count(nota) == 1 and "Otra Persona Ficticia" in h, f"bloque de ingresos en {lang}")

# ── 2 ──
PF = app._CARGO_PERSONA_FISICA
for n in ("SUMINISTROS PRUEBA SLL", "PRUEBAS FICTICIAS S L", "Prueba SL Unipersonal", "PRUEBA FICTICIA S.L.L.",
          "PRUEBA S COOP GALEGA", "PRUEBAS SAL", "CRUZ ROJA"):
    comprobar(app._parece_sociedad(n), f"{n}: no se reconoce como entidad")
for n in ("Persona Inventada Ejemplo", "SAL PRUEBA INVENTADA", "SA PRUEBA FICTICIA", "Inventado Seco Prueba"):
    comprobar(not app._parece_sociedad(n), f"{n}: se toma por una entidad")

filas = [("e1", "madrid", "CENTRAL INVENTADA", "Q0000001A"), ("e2", "murcia", "CENTRAL INVENTADA", ""),
         ("e3", "madrid", "Persona Inventada Ejemplo", ""), ("e4", "madrid", "HERENCIA PRUEBA", "E00000001"),
         ("e5", "murcia", "HERENCIA PRUEBA", ""), ("e6", "madrid", "AMBOS CASOS", "B00000001"),
         ("e7", "murcia", "AMBOS CASOS", "***4567**"), ("e8", "murcia", "AMBOS CASOS", "")]
with app._db_lock:
    for i, prov, adj, nif in filas:
        app._db.execute("INSERT INTO contratos_menors_locales (id, municipio, provincia, fuente, adjudicatari, nif, import_num, "
                        "descripcio, ts) VALUES (?,?,?,?,?,?,?,?,?)", (i, "Pueblo", prov, "prueba", adj, nif, 1.0, "x", 1.0))
    app._db.commit()
for adj in {f[2] for f in filas}:
    app._dir_cache_set(adj, "", adj, PF)
app._construir_pf_nombres()
# La web carga además los ficheros de menores del repositorio: se miran solo los nombres inventados
entidades = app._PF_NOMBRES["entidades"]
comprobar([a for a in sorted({f[2] for f in filas}) if app._nombre_clave_pf(a) in entidades] == ["CENTRAL INVENTADA"],
          "nombres de entidad sin NIF")
comprobar(app._directivo_menor("CENTRAL INVENTADA", "") == ("", ""), "entidad sin NIF: sigue saliendo como autónomo")
for adj in ("Persona Inventada Ejemplo", "HERENCIA PRUEBA", "AMBOS CASOS"):
    comprobar(app._directivo_menor(adj, "")[1] == PF, f"{adj}: pierde la etiqueta")
h = app._render_fila_contrato_menor({"id": "e2", "adjudicatari": "CENTRAL INVENTADA", "nif": "", "descripcio": "x",
                                     "import_num": 1.0, "fuente": "prueba", "municipio": "Pueblo", "provincia": "murcia"})
comprobar("ersona física" not in h, "la fila de la entidad sin NIF enseña la etiqueta")

print(f"{bien[0]} bien, {len(mal)} mal")
for m in mal:
    print("  MAL:", m)
sys.exit(1 if mal else 0)
