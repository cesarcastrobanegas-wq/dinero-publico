# encoding: utf-8
"""Prueba SIN RED del arreglo de «Soft 404» (Search Console, 14-12-2026).
  - /?muni=<municipio que no existe> (y /gl/, /ca/, /eu/): 404 de verdad, X-Robots-Tag noindex y meta noindex; la
    página sigue diciendo «Municipio no encontrado» a la persona;
  - un municipio que sí existe sigue con 200 e indexable (si tiene contratos);
  - /?q=: noindex siempre, con o sin resultados (decisión de César del 14-12); sigue dando 200;
  - fichas de entidad con menos de FICHA_MIN_CONTRATOS_INDEXAR contratos: se ven, con noindex y fuera del mapa.
Datos inventados en una base temporal; ningún dato de nadie.

    python backend/prueba_soft_404.py      (proceso pesado: importa la web; de uno en uno)
"""
import io
import os
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
mal, bien = [], [0]
MUNI, PROV = "Villaejemplo de Prueba", "soria"


def comprobar(cond, texto):
    if cond:
        bien[0] += 1
    else:
        mal.append(texto)


def main():
    data_dir = temporal_pruebas.mkdtemp(prefix="soft404_")
    os.environ.update(DATA_DIR=data_dir, HTTP_PROXY="http://127.0.0.1:9", HTTPS_PROXY="http://127.0.0.1:9",
                      I18N_PUBLICADOS="gl,ca,eu")
    real = sys.stdout
    sys.stdout = io.StringIO()                       # app.py habla mucho al importar
    try:
        import app
    finally:
        sys.stdout = real

    contratos = [{"id": f"ej{i}", "empresa": "EMPRESA EJEMPLO SL", "nif": "B00000000", "importe": "1.000,00 €",
                  "importe_num": 1000.0, "fecha": "2025-01-0%d" % (i % 9 + 1), "titulo": "Contrato de ejemplo",
                  "estado": "Adjudicado", "fuente": "PLACE"} for i in range(30)]
    app._db_set_municipio(MUNI, {"municipio": MUNI, "provincia": PROV, "contratos": contratos}, PROV)

    def get(ruta, **qs):
        code, h, body = app._route_get_i18n(ruta, {k: [v] for k, v in qs.items()}, gzip_ok=False)
        return code, h, body.decode("utf-8") if isinstance(body, bytes) else body

    def robots(b):
        i = b.find('<meta name="robots" content="')
        return b[i + 29:b.find('"', i + 29)] if i >= 0 else ""

    for pref in ("", "/gl", "/ca", "/eu"):
        code, h, b = get(pref + "/", muni="Noexistentevilla")
        comprobar(code == 404, f"{pref or 'es'}: municipio inexistente da 404 ({code})")
        comprobar(h.get("X-Robots-Tag") == "noindex", f"{pref or 'es'}: municipio inexistente con X-Robots-Tag noindex")
        comprobar(robots(b).startswith("noindex"), f"{pref or 'es'}: municipio inexistente con meta noindex ({robots(b)})")
    code, h, b = get("/", muni="Noexistentevilla", provincia="murcia")
    comprobar(code == 404 and "Municipio no encontrado" in b, f"con provincia: 404 y el mismo aviso para la persona ({code})")

    code, h, b = get("/", muni=MUNI, provincia=PROV)
    comprobar(code == 200, f"municipio que existe: 200 ({code})")
    comprobar("X-Robots-Tag" not in h, "municipio que existe: sin X-Robots-Tag")
    comprobar("Municipio no encontrado" not in b, "municipio que existe: sin el aviso de no encontrado")

    code, h, b = get("/", q="zzqqxxnadadenada")
    comprobar(code == 200 and robots(b).startswith("noindex"), f"búsqueda sin resultados: noindex ({code}, {robots(b)})")
    code, h, b = get("/", q="EMPRESA EJEMPLO")
    comprobar(code == 200 and "Sin resultados" not in b, f"búsqueda con resultados: sale ({code})")
    comprobar(robots(b).startswith("noindex"), f"búsqueda con resultados: también noindex ({robots(b)})")

    code, h, b = get("/")
    comprobar(code == 200 and robots(b).startswith("index"), f"portada: sin cambios ({code}, {robots(b)})")

    # ── fichas de entidad: con menos de FICHA_MIN_CONTRATOS_INDEXAR contratos, noindex y fuera del mapa ─────────
    import json
    import time
    minimo = app.FICHA_MIN_CONTRATOS_INDEXAR
    contrato = {"empresa": "Pruebas Treinta, S.L.", "nif": "B99000305", "importe": "1.000,00 €", "importe_num": 1000.0,
                "fecha": "2026-01-15", "titulo": "Servicio de prueba", "organo": "Mancomunidad de prueba"}
    entidades = {"prueba-mancomunidad-grande": minimo, "prueba-mancomunidad-pequena": minimo - 1}
    app._entidades_tablas()
    with app._db_lock:
        for clave, n in entidades.items():
            app._db.execute("INSERT INTO entidades_locales (clave, tipo, nombre, provincia, data, n, importe, ts) "
                            "VALUES (?,?,?,?,?,?,?,?)",
                            (clave, "mancomunidad", f"Mancomunidad {clave}", "burgos",
                             json.dumps({"contratos": [dict(contrato, titulo=f"Servicio {i}") for i in range(n)]}),
                             n, 1000.0 * n, time.time()))
        app._db.commit()
    code, h, b = get("/entidad", id="prueba-mancomunidad-grande")
    comprobar(code == 200 and robots(b).startswith("index"), f"entidad con {minimo} contratos: indexable ({code}, {robots(b)})")
    code, h, b = get("/entidad", id="prueba-mancomunidad-pequena")
    comprobar(code == 200 and robots(b).startswith("noindex"),
              f"entidad con {minimo - 1} contratos: se ve (200) con noindex ({code}, {robots(b)})")
    code, h, b = get("/entidad", id="no-existe-esta-entidad")
    comprobar(code == 404, f"entidad que no existe: 404 como antes ({code})")
    code, h, b = get("/sitemap.xml")
    comprobar(code == 200 and "prueba-mancomunidad-grande" in b, "mapa del sitio: la entidad grande está")
    comprobar("prueba-mancomunidad-pequena" not in b, "mapa del sitio: la entidad pequeña no está")
    comprobar("/entidades?provincia=burgos" in b, "mapa del sitio: la lista de la provincia sigue")

    print(f"{bien[0]}/{bien[0] + len(mal)} comprobaciones bien")
    for m in mal:
        print("  MAL:", m)
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
