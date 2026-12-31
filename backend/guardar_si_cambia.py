# encoding: utf-8
"""Guarda un JSON solo si ha cambiado algo más que su fecha de generación (31-12-2026).

actualizar_poblacion.py y actualizar_deuda_y_liquidaciones.py corren cada mañana y sus datos cambian una vez al año,
pero siempre escribían la hora en «generado». El flujo nocturno veía el fichero distinto, lo guardaba en main y Render
volvía a desplegar: dos reinicios seguidos cada mañana, con la web sin responder 3-5 minutos hacia las 8:30.
"""
import json


def guardar_si_cambia(ruta, salida, ignorar=("generado",)):
    """Escribe `salida` en `ruta` y devuelve True; si lo guardado solo se distingue en las claves de `ignorar`, no toca
    el fichero y devuelve False. Un fichero que no existe o no se puede leer cuenta como distinto."""
    def sin_fecha(d):
        return {k: v for k, v in d.items() if k not in ignorar} if isinstance(d, dict) else d
    try:
        with open(ruta, encoding="utf-8") as f:
            antes = json.load(f)
    except (OSError, ValueError):
        antes = None
    if antes is not None and sin_fecha(antes) == sin_fecha(json.loads(json.dumps(salida))):
        return False
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(salida, f, ensure_ascii=False, indent=1)
    return True
