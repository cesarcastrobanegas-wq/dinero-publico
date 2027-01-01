# encoding: utf-8
"""Rectificaciones (1-01-2027): quitar de la base un administrador mal atribuido a una empresa, y los contratos que se
quedaron en la ficha de un municipio cuyo nombre es el comienzo del de otro.

`quitar_administrador` recibe el nombre y la clave de la empresa (su NIF) por POST /admin/quitar-administrador, con la
clave de administración: el nombre no se escribe nunca en el código, en el registro ni en la respuesta, solo recuentos.
Solo toca los campos directivo y cargo de ESA empresa con ESE nombre; lo demás del contrato queda igual."""
import json

TABLAS = ("municipios", "entidades_locales", "contratos_formales_archivo", "contratos_sin_ficha",
          "municipios_archivo_homonimos")


def _contratos(d):
    if not isinstance(d, dict):
        return []
    return [c for c in d["contratos"] if isinstance(c, dict)] if isinstance(d.get("contratos"), list) else [d]


def _filas_con(con, tabla, nombre):
    """rowid de las filas que llevan el nombre tal cual (o con los acentos escritos como \\uXXXX)."""
    return [r[0] for r in con.execute(f"SELECT rowid FROM {tabla} WHERE instr(data,?)>0 OR instr(data,?)>0",
                                      (json.dumps(nombre, ensure_ascii=False)[1:-1], json.dumps(nombre)[1:-1]))]


def quitar_administrador(leer, con, cerrojo, nombre, clave, clave_de, intentos_max, hacer=False):
    """leer: conexión para buscar; con + cerrojo: la de escribir. clave_de(contrato) da la clave de su empresa.
    Sin `hacer`, solo cuenta. Devuelve {sitio: {"de_la_empresa": n, "de_otras": n}}; lo de otras empresas no se toca."""
    res = {}
    claves = [r[0] for r in leer.execute("SELECT clave FROM directores WHERE nombre=?", (nombre,))]
    res["directores"] = {"de_la_empresa": claves.count(clave), "de_otras": len(claves) - claves.count(clave)}
    if hacer and clave in claves:
        with cerrojo:
            # intentos al máximo: «ya se buscó y no hay dato», para que no vuelva a la cola de pendientes
            con.execute("UPDATE directores SET nombre='', cargo='', intentos=? WHERE clave=? AND nombre=?",
                        (intentos_max, clave, nombre))
            con.commit()
    existen = {r[0] for r in leer.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for tabla in TABLAS:
        if tabla not in existen:
            continue
        suyos = otras = 0
        for rowid in _filas_con(leer, tabla, nombre):
            with cerrojo:                     # se lee y se escribe con el cerrojo: nadie cambia la fila en medio
                fila = con.execute(f"SELECT data FROM {tabla} WHERE rowid=?", (rowid,)).fetchone()
                try:
                    d = json.loads(fila[0]) if fila else None
                except (TypeError, ValueError):
                    continue
                mios = []
                for c in _contratos(d):
                    if c.get("directivo") == nombre:
                        if clave_de(c) == clave:
                            mios.append(c)
                        else:
                            otras += 1
                suyos += len(mios)
                if hacer and mios:
                    for c in mios:
                        c["directivo"] = c["cargo"] = ""
                    con.execute(f"UPDATE {tabla} SET data=? WHERE rowid=?", (json.dumps(d, ensure_ascii=False), rowid))
                    con.commit()
        res[tabla] = {"de_la_empresa": suyos, "de_otras": otras}
    return res


def separar_colados(contratos, del_dueno, es_del_dueno):
    """(los que se quedan, los que se van): se van los que firma el otro municipio Y ya están en la ficha de ese."""
    urls = {c.get("url") for c in del_dueno if c.get("url")}
    fuera = [c for c in contratos if c.get("url") in urls and es_del_dueno(c.get("organo") or "")]
    ids = {id(c) for c in fuera}
    return [c for c in contratos if id(c) not in ids], fuera
