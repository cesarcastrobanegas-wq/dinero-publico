# encoding: utf-8
"""Plazos privados de Dinero Público (29-11-2026): un registro con fecha de inicio y fecha límite, y avisos a César
cuando un plazo vence (o unos días antes, según el tipo).

Vive en su propia base, DATA_DIR/plazos.db, en el disco de Render: NO en cache.db (que se copia fuera cada semana) ni
en el repositorio (que es público). Solo se lee y se escribe desde /admin/revision/plazos (con la sesión del panel) y
desde POST /admin/plazos/revisar (con la clave), que lanza cada día el flujo plazos-diario.yml.

Tipos (cada uno con sus días de aviso antes del límite; 0 = el mismo día del vencimiento):
  peticion   petición de versión a un ayuntamiento antes de publicar un caso (bloque 2): aviso al vencer sin respuesta.
  rgpd       solicitud de un derecho del RGPD (supresión, acceso...) (bloque 4): plazo de 1 mes (art. 12.3 RGPD),
             aviso 7 días antes y el día que vence. El acuse y la respuesta los manda César.
  caducidad  fecha en que caduca un token, una clave o el dominio (bloque 5): aviso 30 y 7 días antes y el mismo día
             (si se pasan los dos primeros, no caduca en silencio). Llega desde el
             fichero privado del PC (~/dinero_publico_privado/caducidades.txt, subir_caducidades.py): solo nombre y
             fecha, nunca el valor del secreto.

Nada de aquí envía correos a terceros: los textos de petición se PREPARAN para que César los copie y los mande él.
Sin dependencias: sqlite3 y la biblioteca estándar.
"""
import calendar
import hashlib
import re
import sqlite3
import threading
import time
from datetime import date, timedelta

TIPOS = {
    "peticion": {"nombre": "Petición de versión a un ayuntamiento", "avisos_dias": (0,), "plazo_defecto": 11,
                 "respondido": "Ha respondido", "abierto": "Esperando respuesta"},
    "rgpd": {"nombre": "Solicitud RGPD", "avisos_dias": (7, 0), "plazo_meses": 1, "respondido": "Contestada",
             "abierto": "Por contestar"},
    "caducidad": {"nombre": "Caducidad", "avisos_dias": (30, 7, 0), "plazo_meses": 12, "respondido": "Renovada",
                  "abierto": "Vigente"},
}
# Lo que parece el VALOR de un secreto (no su nombre): prefijos de tokens conocidos o 24+ caracteres seguidos de letras,
# cifras y signos de token. Una línea así no se sube nunca.
_RE_PREFIJO_SECRETO = re.compile(r"\b(?:ghp|gho|ghs|ghu|github_pat|re|sk|pk|rk|xox[abp]|AKIA)_[A-Za-z0-9_\-]{8,}")
_RE_TRAMO_LARGO = re.compile(r"[A-Za-z0-9+/_\-]{24,}={0,2}")


def parece_secreto(texto):
    """True si `texto` parece llevar el VALOR de un token o una clave: un prefijo conocido (ghp_, re_, sk_...) o un
    tramo de 24+ caracteres sin espacios que mezcla letras y cifras (un nombre largo con guiones no cuenta)."""
    if _RE_PREFIJO_SECRETO.search(texto or ""):
        return True
    return any(re.search(r"\d", m) and re.search(r"[A-Za-z]", m) and len(re.findall(r"\d", m)) >= 4
               for m in _RE_TRAMO_LARGO.findall(texto or ""))
# Derechos del RGPD que se reconocen en un correo (asunto + texto), de más concreto a más general. Sin tildes.
DERECHOS_RGPD = (
    ("Supresión", r"supresion|suprimir|suprima|derecho al olvido|(?:borr|elimin|retir|quit)(?:ar|en|e)\s+(?:mis|sus|los)?\s*datos|"
                  r"(?:borr|elimin|retir|quit)(?:ar|en|e)\s+mi\s+nombre"),
    ("Acceso", r"derecho de acceso|acceso a mis datos"),
    ("Rectificación", r"derecho de rectificacion|rectific\w*\s+(?:de\s+)?(?:mis datos|mi nombre)"),
    ("Oposición", r"derecho de oposicion|me opongo al tratamiento|me opongo a que"),
    ("Limitación", r"limitacion del tratamiento"),
    ("Portabilidad", r"portabilidad"),
    ("Sin concretar", r"\brgpd\b|\bgdpr\b|\blopd(?:gdd)?\b|proteccion de datos|datos personales|"
                      r"reglamento general de proteccion"),
)
# En el TEXTO (no en el asunto) solo cuenta si alguien lo pide en primera persona. Revisión del 30-11: el pie legal de
# casi todos los correos municipales («puede ejercer sus derechos de acceso, rectificación, supresión...») contaba.
_RE_PIDE = re.compile(r"\b(?:solicito|solicitamos|pido|pedimos|quiero|queremos|exijo|ruego|deseo|me gustaria|ejerzo|"
                      r"ejercer mi|ejercito|ejercicio del? derecho|retiren|borren|eliminen|quiten|supriman|me opongo)\b")
# Donde empieza lo que NO es del remitente: una cita, la firma o el pie legal.
_RE_CORTE = re.compile(r"(?m)^\s*(?:>|--|_{3,}|-{3,}|aviso legal|de conformidad|en cumplimiento|este mensaje|"
                       r"este correo|confidencial|clausula|informacion basica sobre proteccion|proteccion de datos:|"
                       r"el .{0,80} escribio:|on .{0,80} wrote:|enviado desde|de:\s|from:\s)")
ESTADOS = ("abierto", "respondido", "cerrado")
_MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
          "noviembre", "diciembre")


def fecha_larga(iso):
    """'2026-11-27' -> '27 de noviembre de 2026'."""
    d = date.fromisoformat(iso)
    return f"{d.day} de {_MESES[d.month - 1]} de {d.year}"


def fecha_corta(iso):
    """'2026-11-27' -> '27-11-2026'."""
    d = date.fromisoformat(iso)
    return f"{d.day:02d}-{d.month:02d}-{d.year}"


def sumar_dias(iso, dias):
    return (date.fromisoformat(iso) + timedelta(days=int(dias))).isoformat()


def sumar_meses(iso, meses):
    """El mismo día `meses` después (si no existe, el último del mes): 31-01 + 1 mes = 28-02 o 29-02."""
    d = date.fromisoformat(iso)
    m = d.month - 1 + int(meses)
    a, m = d.year + m // 12, m % 12 + 1
    return date(a, m, min(d.day, calendar.monthrange(a, m)[1])).isoformat()


def limite_por_defecto(tipo, inicio):
    """Fecha límite de un plazo de ese tipo que empieza en `inicio`, o None si el tipo no existe."""
    t = TIPOS.get(tipo)
    if not t or not fecha_valida(inicio):
        return None
    if t.get("plazo_meses"):
        return sumar_meses(inicio, t["plazo_meses"])
    return sumar_dias(inicio, t.get("plazo_defecto", 30))


def _normalizar(s):
    return (s or "").lower().translate(str.maketrans("áéíóúüñ", "aeiouun"))


def detectar_rgpd(asunto, texto=""):
    """El derecho del RGPD que pide un correo («Supresión», «Acceso»... o «Sin concretar»), o None si no lo parece.
    Lo que diga el ASUNTO cuenta siempre. Del TEXTO solo cuenta lo que va antes de citas, firma o pie legal, y solo si
    ahí se pide algo en primera persona («solicito», «quiero», «retiren»...)."""
    a = _normalizar(asunto)
    for derecho, patron in DERECHOS_RGPD:
        if re.search(patron, a):
            return derecho
    propio = _normalizar(texto)
    corte = _RE_CORTE.search(propio)
    propio = propio[:corte.start()] if corte else propio
    if not _RE_PIDE.search(propio):
        return None
    for derecho, patron in DERECHOS_RGPD:
        if re.search(patron, propio):
            return derecho
    return None


def clave_correo(asunto, fecha, remitente=""):
    """Clave estable de un correo para no apuntarlo dos veces, sin guardar ni el asunto ni el remitente."""
    return "correo-" + hashlib.sha256(f"{fecha}|{asunto}|{remitente}".encode("utf-8")).hexdigest()[:20]


def leer_caducidades(texto):
    """([(clave, nombre, fecha, nota)], [errores]) del fichero privado de caducidades. Una línea por cosa:
        AAAA-MM-DD | nombre | nota opcional
    Las líneas que empiezan por # y las vacías no cuentan. Si una línea parece llevar el valor de un secreto, va a
    errores (y no se sube nada). Los errores dicen la línea, nunca su contenido."""
    items, errores, vistas = [], [], set()
    for n, linea in enumerate((texto or "").lstrip("\ufeff").splitlines(), 1):    # sin el BOM de «UTF-8 con BOM»
        s = linea.strip()
        if not s or s.startswith("#"):
            continue
        if parece_secreto(s):
            errores.append(f"línea {n}: parece llevar el valor de un secreto; pon solo su nombre y la fecha")
            continue
        partes = [p.strip() for p in s.split("|")]
        fecha = fecha_valida(partes[0])
        nombre = partes[1][:150] if len(partes) > 1 else ""
        if not fecha or not nombre:
            errores.append(f"línea {n}: tiene que ser «AAAA-MM-DD | nombre | nota»")
            continue
        clave = "cad-" + re.sub(r"[^a-z0-9]+", "-", nombre.lower().translate(str.maketrans("áéíóúüñ", "aeiouun"))
                                ).strip("-")[:80]
        if clave in vistas:
            errores.append(f"línea {n}: nombre repetido")
            continue
        vistas.add(clave)
        items.append((clave, nombre, fecha, partes[2][:300] if len(partes) > 2 else ""))
    return items, errores


def fecha_valida(texto):
    """La fecha en ISO si `texto` es AAAA-MM-DD válida, si no None."""
    try:
        return date.fromisoformat((texto or "").strip()).isoformat()
    except ValueError:
        return None


class Almacen:
    def __init__(self, ruta):
        self._lock = threading.Lock()
        self._db = sqlite3.connect(ruta, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        with self._lock:
            self._db.executescript("""
                CREATE TABLE IF NOT EXISTS plazos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tipo TEXT NOT NULL, clave TEXT NOT NULL DEFAULT '', titulo TEXT NOT NULL,
                    inicio TEXT NOT NULL, limite TEXT NOT NULL, estado TEXT NOT NULL DEFAULT 'abierto',
                    nota TEXT NOT NULL DEFAULT '', creado REAL NOT NULL, actualizado REAL NOT NULL);
                CREATE INDEX IF NOT EXISTS plazos_tipo_clave ON plazos (tipo, clave);
                CREATE TABLE IF NOT EXISTS plazos_avisos (
                    plazo_id INTEGER NOT NULL, dias INTEGER NOT NULL, fecha TEXT NOT NULL,
                    PRIMARY KEY (plazo_id, dias));
            """)
            self._db.commit()

    def nuevo(self, tipo, titulo, inicio, limite, clave="", nota=""):
        """Id del plazo nuevo, o None si los datos no valen o ya hay uno abierto del mismo tipo con la misma clave."""
        inicio, limite = fecha_valida(inicio), fecha_valida(limite)
        titulo = (titulo or "").strip()[:200]
        if tipo not in TIPOS or not titulo or not inicio or not limite or limite < inicio:
            return None
        clave = (clave or "").strip()[:100]
        ahora = time.time()
        with self._lock:
            if clave and self._db.execute("SELECT 1 FROM plazos WHERE tipo=? AND clave=? AND estado='abierto'",
                                          (tipo, clave)).fetchone():
                return None
            cur = self._db.execute("INSERT INTO plazos (tipo, clave, titulo, inicio, limite, nota, creado, actualizado)"
                                   " VALUES (?,?,?,?,?,?,?,?)",
                                   (tipo, clave, titulo, inicio, limite, (nota or "").strip()[:1000], ahora, ahora))
            self._db.commit()
            return cur.lastrowid

    def cambiar_estado(self, id_plazo, estado):
        if estado not in ESTADOS:
            return False
        with self._lock:
            n = self._db.execute("UPDATE plazos SET estado=?, actualizado=? WHERE id=?",
                                 (estado, time.time(), int(id_plazo))).rowcount
            if estado == "abierto":
                self._db.execute("DELETE FROM plazos_avisos WHERE plazo_id=?", (int(id_plazo),))
            self._db.commit()
        return n == 1

    def borrar(self, id_plazo):
        with self._lock:
            n = self._db.execute("DELETE FROM plazos WHERE id=?", (int(id_plazo),)).rowcount
            self._db.execute("DELETE FROM plazos_avisos WHERE plazo_id=?", (int(id_plazo),))
            self._db.commit()
        return n == 1

    def lista(self, tipo=None, estados=("abierto",), limite_filas=200):
        sql, args = "SELECT * FROM plazos WHERE 1=1", []
        if tipo:
            sql += " AND tipo=?"
            args.append(tipo)
        if estados:
            sql += f" AND estado IN ({','.join('?' * len(estados))})"
            args += list(estados)
        sql += " ORDER BY limite ASC, id ASC LIMIT ?"
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, args + [limite_filas]).fetchall()]

    def claves(self, tipo):
        """Claves de todos los plazos de ese tipo, en cualquier estado."""
        with self._lock:
            return {r[0] for r in self._db.execute("SELECT clave FROM plazos WHERE tipo=? AND clave<>''", (tipo,))}

    def sincronizar(self, tipo, items, hoy):
        """Deja los plazos de `tipo` como dice la lista [(clave, título, límite, nota)]: crea los nuevos, cambia la
        fecha o la nota de los que ya estaban (si cambia la fecha, se vuelven a avisar) y borra los que ya no están.
        Solo toca los que vienen del fichero (clave «cad-...»): los apuntados a mano en el panel se quedan.
        Devuelve {"nuevos", "cambiados", "borrados", "iguales"}."""
        cuenta = {"nuevos": 0, "cambiados": 0, "borrados": 0, "iguales": 0}
        ahora = time.time()
        with self._lock:
            actuales = {r["clave"]: dict(r) for r in self._db.execute(
                "SELECT * FROM plazos WHERE tipo=? AND clave LIKE 'cad-%'", (tipo,))}
            for clave, titulo, limite, nota in items:
                x = actuales.pop(clave, None)
                if x is None:
                    self._db.execute("INSERT INTO plazos (tipo, clave, titulo, inicio, limite, nota, creado, actualizado)"
                                     " VALUES (?,?,?,?,?,?,?,?)", (tipo, clave, titulo, min(hoy, limite), limite, nota,
                                                                    ahora, ahora))
                    cuenta["nuevos"] += 1
                elif (x["limite"], x["titulo"], x["nota"], x["estado"]) != (limite, titulo, nota, "abierto"):
                    self._db.execute("UPDATE plazos SET titulo=?, limite=?, nota=?, estado='abierto', inicio=?, "
                                     "actualizado=? WHERE id=?", (titulo, limite, nota, min(x["inicio"], limite),
                                                                  ahora, x["id"]))
                    if x["limite"] != limite:
                        self._db.execute("DELETE FROM plazos_avisos WHERE plazo_id=?", (x["id"],))
                    cuenta["cambiados"] += 1
                else:
                    cuenta["iguales"] += 1
            for x in actuales.values():
                self._db.execute("DELETE FROM plazos WHERE id=?", (x["id"],))
                self._db.execute("DELETE FROM plazos_avisos WHERE plazo_id=?", (x["id"],))
                cuenta["borrados"] += 1
            self._db.commit()
        return cuenta

    def pendientes_de_aviso(self, hoy):
        """[(plazo, días antes del límite)] de los plazos abiertos que ya tocan avisar y no se han avisado."""
        out = []
        for p in self.lista(estados=("abierto",), limite_filas=10000):
            for dias in TIPOS.get(p["tipo"], {}).get("avisos_dias", ()):
                if hoy >= sumar_dias(p["limite"], -dias):
                    with self._lock:
                        ya = self._db.execute("SELECT 1 FROM plazos_avisos WHERE plazo_id=? AND dias=?",
                                              (p["id"], dias)).fetchone()
                    if not ya:
                        out.append((p, dias))
        return out

    def marcar_avisados(self, pendientes, hoy):
        with self._lock:
            self._db.executemany("INSERT OR IGNORE INTO plazos_avisos (plazo_id, dias, fecha) VALUES (?,?,?)",
                                 [(p["id"], dias, hoy) for p, dias in pendientes])
            self._db.commit()


def texto_aviso(pendientes, hoy):
    """(asunto, cuerpo) del correo a César con los plazos que vencen o están a punto de vencer. Un plazo sale una
    sola vez aunque le toquen dos fechas de aviso a la vez (p. ej. si se apunta cuando ya faltan menos de 7 días)."""
    lineas, vistos = [], set()
    for p, dias in sorted(pendientes, key=lambda x: (x[0]["limite"], x[0]["id"])):
        if p["id"] in vistos:
            continue
        vistos.add(p["id"])
        tipo = TIPOS.get(p["tipo"], {}).get("nombre", p["tipo"])
        if hoy > p["limite"]:
            cuando = f"VENCIDO el {fecha_corta(p['limite'])}"
        elif hoy == p["limite"]:
            cuando = "vence HOY"
        else:
            cuando = f"vence el {fecha_corta(p['limite'])} (dentro de {(date.fromisoformat(p['limite']) - date.fromisoformat(hoy)).days} días)"
        lineas.append(f"- {tipo}: {p['titulo']} · desde el {fecha_corta(p['inicio'])} · {cuando}")
    asunto = f"Plazos: {len(vistos)} " + ("aviso" if len(vistos) == 1 else "avisos")
    cuerpo = (f"Plazos de Dinero Público, {fecha_corta(hoy)}.\n\n" + "\n".join(lineas)
              + "\n\nPara marcar uno como respondido o cerrado: https://dinero-publico.com/admin/revision/plazos\n"
                "Cada plazo se avisa una sola vez por cada fecha de aviso.\n")
    return asunto, cuerpo


def _euros(x):
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " €"


def texto_peticion(c, limite, persona_fisica=False):
    """(asunto, cuerpo) del correo de petición de versión para un candidato de la cola (`c` = sus datos). Solo se
    PREPARA: lo copia y lo envía César. Si el adjudicatario puede ser una persona física, no se pone su nombre."""
    municipio = c.get("municipio") or "?"
    organismo = c.get("organismo") or f"Ayuntamiento de {municipio}"
    adjudicatario = "una persona física (no se cita su nombre)" if persona_fisica else (c.get("adjudicatario") or "?")
    contratos = c.get("contratos") or []
    filas = []
    for k in contratos[:40]:
        fila = f"- {fecha_corta(k['fecha'][:10]) if fecha_valida(k.get('fecha', '')[:10]) else k.get('fecha', '')}"
        fila += f" · {_euros(float(k.get('importe') or 0))} sin impuestos · {k.get('descripcion') or '(sin objeto)'}"
        if k.get("url"):
            fila += f"\n  {k['url']}"
        filas.append(fila)
    if len(contratos) > 40:
        filas.append(f"- (y {len(contratos) - 40} más)")
    asunto = f"Dinero Público: petición de información sobre contratos menores de {organismo}"[:150]
    cuerpo = f"""Buenos días:

Les escribo desde Dinero Público (https://dinero-publico.com), una web que reúne y explica los datos públicos de \
contratación de los ayuntamientos de España.

Estamos preparando una pieza sobre estos contratos menores de {organismo}, tal como figuran en las fuentes oficiales:

{chr(10).join(filas)}

Adjudicatario: {adjudicatario}. En total, {c.get('n_contratos', len(contratos))} contratos por \
{_euros(float(c.get('suma') or 0))} sin impuestos.

Antes de publicar queremos conocer la versión del Ayuntamiento. En particular, nos sería útil saber:

1. Si estos contratos responden a necesidades distintas o a una misma prestación.
2. Si consta el informe del órgano de contratación que justifica la necesidad del contrato y que no se ha alterado su \
objeto para evitar la aplicación de las reglas generales de contratación (artículo 118 de la Ley 9/2017, de Contratos \
del Sector Público), y si es posible que nos lo faciliten.
3. Cualquier otro contexto que consideren relevante.

Si nos responden antes del {fecha_larga(limite)}, incluiremos su versión en la pieza. Si llega después, la añadiremos \
en cuanto la recibamos.

Muchas gracias. Un saludo,

[FIRMA]
Dinero Público · contacto@dinero-publico.com
"""
    return asunto, cuerpo
