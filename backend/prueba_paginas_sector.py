# encoding: utf-8
"""Prueba SIN RED de las páginas por sector y provincia (/licitaciones/<sector>/<provincia>, 21-12-2026): título,
licitaciones abiertas del sector, últimas adjudicaciones (solo personas jurídicas), organismos, recuadro del informe
gratis, noindex con pocos datos y mapa del sitio solo con las que tienen datos.

Web montada en una carpeta temporal con empresas, NIF y licitaciones INVENTADOS.

    python backend/prueba_paginas_sector.py      (proceso pesado: importa la web; de uno en uno)
"""
import os
import re
import sqlite3
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)
import time
from datetime import timedelta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
mal, bien = [], [0]


def comprobar(cond, texto):
    if cond:
        bien[0] += 1
    else:
        mal.append(texto)


def main():
    os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="paginas_sector_"), HTTP_PROXY="http://127.0.0.1:9",
                      HTTPS_PROXY="http://127.0.0.1:9", DINERO_HILOS_EN_POST_FORK="1", INFORME_GRATIS_ACTIVO="1")
    import app
    LSEC = app.LSEC
    app.INFORME_GRATIS_ACTIVO = True

    def get(ruta):
        ruta_sin_q, _, query = ruta.partition("?")
        code, h, body = app._route_get_i18n(ruta_sin_q, app.parse_qs(query), gzip_ok=False, query_string=query)
        return code, dict(h), body.decode("utf-8") if isinstance(body, bytes) else body

    def robots(t):
        m = re.search(r'<meta name="robots" content="([^"]+)">', t)
        return m.group(1) if m else ""

    # ── reglas sueltas ─────────────────────────────────────────────────────────────────────────────────────────
    comprobar("limpieza" in LSEC.sectores_de_contrato("Servicio de limpieza de colegios"), "contrato de limpieza")
    comprobar("obras" in LSEC.sectores_de_contrato("Obras de pavimentación de la calle Mayor"), "contrato de obras")
    comprobar(LSEC.licitacion_en_sector("limpieza", "90910000", "Limpieza de edificios"), "licitación de limpieza por CPV")
    comprobar(not LSEC.licitacion_en_sector("limpieza", "45233000", "Limpieza y obras"), "manda el CPV")
    comprobar(LSEC.persona_juridica("B00000021") and not LSEC.persona_juridica("00000000T")
              and not LSEC.persona_juridica("n:pepe"), "solo personas jurídicas")
    comprobar(app._lsec_prov_txt("pais_vasco") == "País Vasco" and app._lsec_prov_txt("murcia") == "Murcia",
              "nombres de provincia (País Vasco, no pais_vasco)")
    comprobar(LSEC.ruta("medio_ambiente", "santa_cruz_tenerife") == "/licitaciones/medio-ambiente/santa-cruz-tenerife",
              "dirección con guiones")
    comprobar(len(LSEC.SECTORES) == 10, f"10 sectores ({len(LSEC.SECTORES)})")

    # ── datos inventados: índice de empresas y licitaciones abiertas ───────────────────────────────────────────
    real = sqlite3.connect(app.DB_FILE)
    esquemas = [sql for (sql,) in real.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name IN ('municipios', 'contratos_menors_locales')")]
    real.close()
    db_real, app.DB_FILE = app.DB_FILE, os.path.join(os.environ["DATA_DIR"], "solo_inventadas.db")
    con = sqlite3.connect(app.DB_FILE)
    for sql in esquemas:
        con.execute(sql)
    hoy = app._ahora_madrid()
    filas = []
    for i in range(25):     # 25 de limpieza en Murcia: indexable
        filas.append((f"l-{i}", "Villaprueba", "murcia", "rpc-girona", "Ayuntamiento de Villaprueba",
                      "Limpiezas Inventadas, S.L.", "B00000021", 1000.0 + i,
                      (hoy - timedelta(days=10 + i)).strftime("%Y-%m-%d"), "Servicios",
                      f"Servicio de limpieza de edificios municipales {i}", time.time()))
    for i in range(3):      # persona física: no sale
        filas.append((f"pf-{i}", "Villaprueba", "murcia", "rpc-girona", "Ayuntamiento de Villaprueba",
                      "Persona Inventada", "00000000T", 900.0, (hoy - timedelta(days=5)).strftime("%Y-%m-%d"),
                      "Servicios", "Limpieza de cristales del ayuntamiento", time.time()))
    filas.append(("viejo", "Villaprueba", "murcia", "rpc-girona", "Ayuntamiento de Villaprueba",
                  "Limpiezas Antiguas, S.L.", "B00000032", 5000.0, (hoy - timedelta(days=900)).strftime("%Y-%m-%d"),
                  "Servicios", "Limpieza de hace tres años", time.time()))
    for i in range(2):      # obras en Burgos: pocas, noindex
        filas.append((f"o-{i}", "Villaprueba", "burgos", "rpc-girona", "Ayuntamiento de Villaprueba",
                      "Obras Inventadas, S.A.", "A00000043", 30000.0, (hoy - timedelta(days=20)).strftime("%Y-%m-%d"),
                      "Obras", "Obras de pavimentación de la calle Mayor", time.time()))
    con.executemany("INSERT INTO contratos_menors_locales (id, municipio, provincia, fuente, organisme, adjudicatari,"
                    " nif, import_num, data_adjudicacio, tipus_contracte, descripcio, ts)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", filas)
    con.commit()
    con.close()
    app._empresas_construir()
    app.DB_FILE = db_real
    comprobar(app._lsec_asegurar() is None, "en una petición no se calcula el resumen")
    t0 = time.time()
    resumen = app._lsec_asegurar(calcular=True)
    comprobar(resumen and "limpieza|murcia" in resumen["datos"], f"resumen calculado ({time.time() - t0:.1f} s)")
    ficheros = [f for f in os.listdir(os.environ["DATA_DIR"]) if f.startswith("licitaciones_sector_")]
    comprobar(len(ficheros) == 1, f"resumen guardado en el disco ({ficheros})")
    d = resumen["datos"]["limpieza|murcia"]
    comprobar(d["n"] == 25 and d["empresas"] == 1, f"25 contratos de 1 empresa ({d['n']}, {d['empresas']})")
    comprobar(all(u["nif"] == "B00000021" for u in d["ultimas"]) and len(d["ultimas"]) == 10, "las 10 últimas, sin la persona física")
    comprobar(d["ultimas"][0]["fecha"] >= d["ultimas"][-1]["fecha"], "de la más reciente a la más antigua")
    # se vuelve a leer del disco tras un «reinicio»
    app._LSEC.update(indice=None, resumen=None)
    comprobar(app._lsec_asegurar() is not None, "tras un reinicio se lee del disco sin recalcular")

    fin = (hoy + timedelta(days=15)).strftime("%Y-%m-%d 14:00")
    with app._db_lock:
        app._db.executemany(
            "INSERT OR REPLACE INTO licitaciones (id, estado, fin_plazo, titulo, url, organo, provincia, comunidad, cpv, "
            "cpv2, tipo, presupuesto, fuente) VALUES (?, 'PUB', ?, ?, ?, ?, ?, ?, ?, ?, '2', ?, '643')",
            [("lic-1", fin, "Servicio de limpieza del polideportivo", "https://contrataciondelestado.es/x1",
              "Ayuntamiento de Villaprueba", "murcia", "murcia", "90910000", "90", 50000.0),
             ("lic-2", fin, "Limpieza de colegios", "https://contrataciondelestado.es/x2", "Ayuntamiento de Villaprueba",
              "murcia", "murcia", "90919200", "90", 80000.0),
             ("lic-4", fin, "Limpieza viaria", "https://contrataciondelestado.es/x4", "Ayuntamiento de Villaprueba",
              "murcia", "murcia", "90610000", "90", 80000.0),
             ("lic-3", fin, "Obras de la piscina", "https://contrataciondelestado.es/x3", "Ayuntamiento de Villaprueba",
              "murcia", "murcia", "45212000", "45", 300000.0)])
        app._db.commit()
    app._LSEC["abiertas"] = None

    # ── página con datos ───────────────────────────────────────────────────────────────────────────────────────
    code, h, t = get("/licitaciones/limpieza/murcia")
    comprobar(code == 200, f"limpieza/murcia: 200 ({code})")
    comprobar("<h1>Licitaciones de limpieza en Murcia</h1>" in t, "título claro")
    comprobar("Servicio de limpieza del polideportivo" in t and "Limpieza de colegios" in t, "sus licitaciones abiertas")
    comprobar("Obras de la piscina" not in t, "sin las de otro sector")
    comprobar("Limpieza viaria" not in t, "la limpieza viaria (CPV 9061) va con medio ambiente, como en el informe")
    comprobar("Licitaciones abiertas (2)" in t, "cuenta 2 abiertas")
    comprobar("Limpiezas Inventadas, S.L." in t and 'href="/empresa/B00000021"' in t, "adjudicataria con su ficha")
    comprobar("Persona Inventada" not in t and "00000000T" not in t, "nunca personas físicas")
    comprobar("Limpiezas Antiguas" not in t, "solo los dos últimos años")
    comprobar("Organismos que más contratan" in t and "Ayuntamiento de Villaprueba" in t, "organismos")
    comprobar('href="/informe-gratis?provincia=murcia&amp;sector=limpieza"' in t, "recuadro del informe gratis")
    comprobar(robots(t) == "index, follow" and "X-Robots-Tag" not in h, f"indexable ({robots(t)})")
    propio = t[t.index("<h1>"):t.index('class="cm-base-nota"')].lower()      # lo de la página, sin la plantilla
    for palabra in ("fraude", "corrupc", "escándalo", "sospech"):
        comprobar(palabra not in propio, f"tono neutral: sin «{palabra}»")

    # ── pocos datos: noindex y fuera del mapa ──────────────────────────────────────────────────────────────────
    code, h, t = get("/licitaciones/obras/burgos")
    comprobar(code == 200 and robots(t) == "noindex, follow" and h.get("X-Robots-Tag") == "noindex",
              f"obras/burgos con 2 contratos: noindex ({code}, {robots(t)})")
    comprobar("Obras Inventadas, S.A." in t, "aunque se ve con sus datos")
    code, h, t = get("/licitaciones/transporte/burgos")
    comprobar(code == 200 and robots(t) == "noindex, follow" and "no hay licitaciones abiertas" in t,
              "sin nada: página con noindex y el aviso")
    _c, _h, mapa = get("/sitemap.xml")
    comprobar(f"{app.SITE_URL}/licitaciones/limpieza/murcia</loc>" in mapa, "limpieza/murcia en el mapa del sitio")
    comprobar("/licitaciones/obras/burgos" not in mapa and "/licitaciones/transporte/burgos" not in mapa,
              "las de pocos datos, fuera del mapa")
    comprobar("/gl/licitaciones/limpieza/murcia" not in mapa, "en el mapa solo en castellano")

    # ── direcciones ────────────────────────────────────────────────────────────────────────────────────────────
    code, h, _t = get("/licitaciones/limpieza/murcia/")
    comprobar(code == 301 and h.get("Location") == "/licitaciones/limpieza/murcia", f"barra final: 301 ({code})")
    for mala in ("/licitaciones/otros/murcia", "/licitaciones/limpieza/atlantida", "/licitaciones/limpieza"):
        code, _h, _t = get(mala)
        comprobar(code == 404, f"{mala}: 404 ({code})")
    code, _h, t = get("/licitaciones/como-presentarse")
    comprobar(code == 200, f"la guía sigue en su sitio ({code})")
    code, _h, t = get("/gl/licitaciones/limpieza/murcia")
    comprobar(code == 200 and robots(t).startswith("noindex"), f"/gl/: se ve, con noindex ({code}, {robots(t)})")

    print(f"{bien[0]} comprobaciones bien, {len(mal)} mal")
    for m in mal:
        print("  MAL:", m)
    sys.exit(1 if mal else 0)


if __name__ == "__main__":
    main()
