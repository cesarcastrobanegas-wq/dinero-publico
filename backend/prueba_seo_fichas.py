# encoding: utf-8
"""Prueba SIN RED de lo que ve Google en las fichas (26-12-2026): título y descripción propios de cada municipio
(también los que se llaman igual en dos provincias), canonical, datos estructurados válidos, y enlaces en los dos
sentidos entre municipios, empresas y licitaciones abiertas. Municipios reales (los nombres), contratos INVENTADOS.

    python backend/prueba_seo_fichas.py      (proceso pesado: importa la web; de uno en uno)
"""
import json
import os
import re
import sys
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
    data = temporal_pruebas.mkdtemp(prefix="seo_fichas_")
    open(os.path.join(data, ".disco_inicializado"), "w").close()        # sin la espera de 60 s del disco vacío
    os.environ.update(DATA_DIR=data, HTTP_PROXY="http://127.0.0.1:9", HTTPS_PROXY="http://127.0.0.1:9",
                      DINERO_HILOS_EN_POST_FORK="1", I18N_PUBLICADOS="gl,ca,eu")
    import app

    def get(ruta):
        ruta_sin_q, _, query = ruta.partition("?")
        code, h, body = app._route_get_i18n(ruta_sin_q, app.parse_qs(query), gzip_ok=False, query_string=query)
        return code, dict(h), body.decode("utf-8") if isinstance(body, bytes) else body

    def uno(rx, t):
        m = re.search(rx, t, re.S)
        return app.html.unescape(m.group(1)) if m else ""
    titulo = lambda t: uno(r"<title>(.*?)</title>", t)
    descripcion = lambda t: uno(r'<meta name="description" content="([^"]*)">', t)
    canonical = lambda t: uno(r'<link rel="canonical" href="([^"]+)">', t)
    datos = lambda t: {d["@type"]: d for d in
                       (json.loads(x) for x in re.findall(r'<script type="application/ld\+json">(.*?)</script>', t, re.S))}

    # un nombre repetido en dos provincias, y uno normal
    homonimo, provs = next((n, sorted(p)) for n, p in sorted(app._nombres_homonimos().items()) if len(p) == 2)
    fichas = [(next(m for m in app.MUNICIPIOS_POR_PROVINCIA[pv] if app.normalizar(m) == homonimo), pv) for pv in provs]
    fichas += [("Archena", "murcia"), ("Murcia", "murcia"), ("Lerma", "burgos")]
    contrato = {"titulo": "Contrato inventado", "empresa": "Empresa Inventada SL", "nif": "B00000021", "importe": "1000",
                "fecha": "2026-01-10", "estado": "RES", "url": "https://ejemplo.test/1", "fuente": "PLACE"}
    for m, pv in fichas:
        app._db_set_municipio(m, {"municipio": m, "provincia": pv, "total_contratos": 1, "contratos": [contrato]}, pv)
    app._INDICE_TRANSPARENCIA_CACHE.update(ts=time.time(), filas=[
        {"municipio": m, "provincia": pv, "n_contratos": 30, "indice": None, "en_ranking": False, "componentes": {},
         "comunidad_autonoma": "", "habitantes": 100} for m, pv in fichas])
    fin = (app._ahora_madrid() + timedelta(days=20)).strftime("%Y-%m-%d %H:%M")
    cols = [c[1] for c in app._db.execute("PRAGMA table_info(licitaciones)")]
    for i in range(4):
        fila = dict(id=f"L{i}", titulo=f"Obras inventadas {i}", url="https://ejemplo.test/lic", organo="Alcaldía",
                    provincia="murcia", municipio="archena", tipo="", cpv2="45", cpv="45000000", presupuesto=1000,
                    fin_plazo=fin, estado="PUB", lotes=0, procedimiento="")
        obl = {c[1]: "" for c in app._db.execute("PRAGMA table_info(licitaciones)") if c[3] and c[4] is None}
        fila = {k: v for k, v in {**obl, **fila}.items() if k in cols}
        app._db.execute(f"INSERT INTO licitaciones ({','.join(fila)}) VALUES ({','.join('?' * len(fila))})", list(fila.values()))
    app._db.commit()
    app._LSEC.update(abiertas=None, abiertas_ts=0.0)

    paginas = {}
    for m, pv in fichas:
        code, _h, t = get(f"/?muni={app.quote_plus(m)}{app._q_prov(pv)}")
        comprobar(code == 200, f"{m} ({pv}): {code}")
        paginas[(m, pv)] = t
        comprobar(canonical(t) == f"{app.SITE_URL}/?muni={app.quote_plus(m)}{app._q_prov(pv)}", f"{m}: canonical {canonical(t)}")
        d = datos(t)
        comprobar({"Organization", "Dataset", "BreadcrumbList"} <= set(d), f"{m}: datos estructurados {sorted(d)}")
        ds = d.get("Dataset", {})
        comprobar(ds.get("url") == canonical(t) and 50 <= len(ds.get("description", "")) <= 5000 and
                  ds.get("description") == descripcion(t), f"{m}: Dataset con la URL y la descripción de la página")
        lic = ds.get("license", {})                            # 30-12-2026: aviso de Search Console (campos de Google)
        comprobar(lic.get("@type") == "CreativeWork" and
                  lic.get("url") == f"{app.SITE_URL.rstrip('/')}/aviso-legal#propiedad-intelectual" and
                  "creativecommons" not in json.dumps(ds), f"{m}: license lleva al aviso legal, sin licencia abierta")
        comprobar(bool(ds.get("name")) and bool(ds.get("creator", {}).get("name")) and "distribution" not in ds,
                  f"{m}: nombre y creador; sin descarga que no existe")
        pasos = d.get("BreadcrumbList", {}).get("itemListElement", [])
        comprobar([p["position"] for p in pasos] == [1, 2, 3] and pasos[-1]["item"] == canonical(t), f"{m}: migas")
        comprobar('href="/empresa/B00000021"' in t, f"{m}: enlace a la empresa")
    comprobar(len({titulo(t) for t in paginas.values()}) == len(fichas), f"títulos distintos {[titulo(t) for t in paginas.values()]}")
    comprobar(len({descripcion(t) for t in paginas.values()}) == len(fichas), "descripciones distintas")
    comprobar(titulo(paginas[("Archena", "murcia")]).startswith("Contratos públicos de Archena (Murcia)"), "título con provincia")
    comprobar(titulo(paginas[("Murcia", "murcia")]).startswith("Contratos públicos de Murcia |"), "sin repetir el nombre")

    # municipio -> licitaciones de su provincia (dirección abierta a los buscadores) y vuelta
    lsec = app.LSEC.ruta("obras", "murcia")
    comprobar(f'href="{lsec}"' in paginas[("Archena", "murcia")], "Archena enlaza las licitaciones de obras en Murcia")
    comprobar("/licitaciones/" not in paginas[("Lerma", "burgos")].split('class="conv-muni"')[-1].split("</div></div>")[0],
              "Lerma: sin enlaces a páginas de sector sin datos")
    code, _h, t = get(lsec)
    comprobar(code == 200 and '<a href="/?muni=Archena">Archena</a>' in t, f"la licitación enlaza a la ficha de Archena ({code})")
    comprobar("BreadcrumbList" in datos(t) and datos(t)["BreadcrumbList"]["itemListElement"][-1]["item"] == canonical(t),
              "página de sector: migas")
    _c, _h, t = get("/convocatorias")
    comprobar('<a href="/?muni=Archena">Archena</a>' in t, "/convocatorias enlaza a la ficha de Archena")
    comprobar(app._conv_muni_html("") == "" and app._conv_muni_html("no existe") == "", "sin municipio: sin enlace")

    code, _h, t = get("/aviso-legal")
    comprobar(code == 200 and t.count('id="propiedad-intelectual"') == 1, "el aviso legal tiene el apartado de license")

    # las copias en otros idiomas (noindex) no llevan Dataset
    _c, _h, t = get("/gl/?muni=Archena")
    comprobar("Dataset" not in datos(t) and "noindex" in t.split("</head>")[0], "gl: sin Dataset")

    # sitemap: la segunda vez no vuelve a leer las fichas, y un municipio nuevo entra enseguida
    _c, _h, uno = get("/sitemap.xml")
    leer, app._db_iter_municipios = app._db_iter_municipios, None     # si las leyera, fallaría
    try:
        _c, _h, dos = get("/sitemap.xml")
    finally:
        app._db_iter_municipios = leer
    comprobar(uno == dos and "?muni=Archena<" in uno, "sitemap: igual sin volver a leer las fichas")
    with app._db_lock:
        app._db.execute("INSERT INTO municipios (municipio, data, ts, provincia) VALUES (?,?,?,?)",
                        ("ulea", json.dumps({"municipio": "Ulea", "provincia": "murcia", "contratos": []}), 0, "murcia"))
        app._db.commit()
    _c, _h, tres = get("/sitemap.xml")
    comprobar("?muni=Ulea<" in tres and "?muni=Ulea<" not in uno, "sitemap: el municipio nuevo entra")

    print(f"{bien[0]} comprobaciones bien, {len(mal)} mal")
    for m in mal:
        print("  MAL:", m)
    sys.exit(1 if mal else 0)


if __name__ == "__main__":
    main()
