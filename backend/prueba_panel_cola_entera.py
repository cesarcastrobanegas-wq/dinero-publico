# encoding: utf-8
"""19-12-2026: en el panel se llega a toda la cola de revisión (páginas numeradas, ir a una página, filtro por
puntuación). Datos inventados, sin red. Uso: python backend/prueba_panel_cola_entera.py (pesado: importa la web)."""
import html
import json
import os
import re
import sys
import tempfile
import temporal_pruebas  # noqa: E402  (borra sus carpetas temporales al terminar)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
os.environ.update(DATA_DIR=temporal_pruebas.mkdtemp(prefix="panel_cola_"), HTTP_PROXY="http://127.0.0.1:9",
                  HTTPS_PROXY="http://127.0.0.1:9", ADMIN_TOKEN="solo-para-la-prueba")
import app  # noqa: E402

mal = []
N = {85: 120, 75: 560, 50: 3320}                 # 4.000 pendientes: 80 páginas
with app._db_lock:
    i = 0
    for punt, n in N.items():
        for _ in range(n):
            i += 1
            c = {"huella": f"h{i:05d}", "regla": "fraccionamiento-v2", "municipio": "Prueba", "puntuacion": punt,
                 "suma": 20000.0, "umbral": 15000.0, "tipo": "servicios", "contratos": [], "avisos": []}
            app._db.execute("INSERT INTO revision_candidatos (huella, regla, categoria, puntuacion, municipio, tipo, suma, "
                            "datos, estado, vigente) VALUES (?,?,'',?,?,?,?,?,'pendiente',1)",
                            (c["huella"], c["regla"], punt, "Prueba", "servicios", 20000.0, json.dumps(c)))
    app._db.commit()


def pagina(**q):
    _c, _h, b = app._revision_cola_html({k: [str(v)] for k, v in q.items()}, "cookie")
    return b.decode("utf-8")


def recorrer(**q):
    """Todas las huellas siguiendo solo los enlaces «Siguiente» de la propia página."""
    vistas, t, vueltas = [], pagina(**q), 0
    while True:
        vistas += re.findall(r'name="huella" value="(h\d+)"', t)
        vueltas += 1
        m = re.search(r'<a href="/admin/revision\?([^"]+)">Siguiente →</a>', t)
        if not m or vueltas > 200:
            return vistas
        t = pagina(**dict(p.split("=") for p in html.unescape(m.group(1)).split("&")))


for orden in app.REVISION_ORDENES:
    v = recorrer(orden=orden)
    if len(v) != 4000 or len(set(v)) != 4000:
        mal.append(f"orden {orden}: {len(v)} filas, {len(set(v))} distintas; tienen que ser 4.000")
for tramo, n in (("80", 120), ("70", 560), ("0", 3320)):
    v = recorrer(tramo=tramo)
    if len(set(v)) != n:
        mal.append(f"tramo {tramo}: {len(set(v))}, se esperaban {n}")
t = pagina(pag=40)
for trozo in ('pag=80">80</a>', "<b>40</b>", 'name="pag" min="1" max="80"', "80 o más: <b>120</b>", "De 70 a 79: <b>560</b>",
              "Menos de 70: <b>3320</b>"):
    if trozo not in t:
        mal.append(f"falta «{trozo}» en la página 40")
if "Página 80 de 80" not in pagina(pag=9999):
    mal.append("una página que no existe no lleva a la última")
if "tramo" in pagina(vista="semana").split('class="atajos"')[0] or pagina(vista="semana").count('<details class="c">') != 5:
    mal.append("la vista de la semana ha cambiado")
print("\n".join(["FALLOS:"] + mal) if mal else "TODO BIEN: se llega a toda la cola y salen los totales por puntuación")
sys.stdout.flush()
os._exit(1 if mal else 0)
