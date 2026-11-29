# encoding: utf-8
"""Filtro de spam de los comentarios (29-11-2026). Ejemplo real: el comentario del 28-11 en la ficha de Talamanca,
que ofrecía meter la web en el «Google Search Index» con un enlace de publicidad.

es_spam(texto, nombre) -> (True/False, motivo corto). Criterio, de más seguro a menos:
  1. frases típicas de venta de SEO o de publicidad («google search index», «backlinks», «seo services»...): spam;
  2. un enlace a un dominio que no es oficial ni de prensa conocida, junto con palabras de venta («promote», «traffic»,
     «ranking», «oferta», «visítanos»...) o con el texto casi todo en inglés: spam;
  3. tres o más enlaces a dominios no oficiales: spam.
Un comentario normal que cita la Plataforma de Contratación, el BOE o un .gob.es NO es spam por llevar enlaces.

No borra nada: la web guarda el comentario con estado «spam», no avisa por correo y lo deja en /admin para revisarlo.
Sin dependencias.
"""
import re

# Frases que por sí solas delatan el spam de SEO o de publicidad (en minúsculas, sin tildes).
_FRASES = (
    "google search index", "search index", "search engine index", "backlink", "seo service", "seo services",
    "seo agency", "seo expert", "guest post", "link building", "rank your website", "rank your site",
    "submit your site", "submit your website", "index your site", "index your website", "website traffic",
    "boost your traffic", "increase your traffic", "first page of google", "top of google", "buy followers",
    "casino online", "online casino", "crypto investment", "viagra", "cialis", "porn", "escort",
    "posicionamiento seo", "posicionamiento web", "agencia seo", "servicios seo", "enlaces de calidad",
    "primera pagina de google", "aparecer en google", "trafico a tu web", "trafico web",
)
# Palabras de venta que, junto a un enlace no oficial, bastan.
_VENTA = re.compile(r"\b(promote|promotion|traffic|ranking|rankings|marketing|discount|offer|cheap|buy|"
                    r"click here|visit (?:our|my)|our website|my website|free trial|subscribe|seo|"
                    r"oferta|descuento|promocion|visitanos|visita nuestra|nuestra web|haz clic|gratis|"
                    r"posicionamiento|seguidores)\b")
_RE_ENLACE = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>\"']+|\b[a-z0-9][a-z0-9-]{1,62}\.(?:com|net|org|info|biz|"
                        r"xyz|top|site|online|shop|store|io|co|me|ru|cn|click|link|live|pro|app)\b(?:/[^\s<>\"']*)?")
# Dominios que se citan de buena fe en una web de contratación pública: oficiales y prensa conocida.
_DOMINIOS_BUENOS = re.compile(
    r"(?i)(?:^|\.)(?:gob\.es|gov\.es|boe\.es|europa\.eu|contrataciondelestado\.es|dinero-publico\.com|"
    r"[a-z0-9-]+\.(?:gob|gov)\.[a-z]{2,3}|"
    r"elpais\.com|elmundo\.es|abc\.es|lavanguardia\.com|eldiario\.es|rtve\.es|europapress\.es|efe\.com|"
    r"20minutos\.es|elconfidencial\.com|publico\.es|infolibre\.es|civio\.es|newtral\.es|maldita\.es)$")
_INGLES = re.compile(r"\b(the|and|your|you|our|we|with|for|this|that|website|site|business|please|get|is|are)\b")


def _sin_tildes(s):
    return s.lower().translate(str.maketrans("áéíóúüñàèìòùç", "aeiouunaeiouc"))


def _dominio(enlace):
    d = re.sub(r"(?i)^(?:https?://)?(?:www\.)?", "", enlace).split("/")[0].split("?")[0].split(":")[0]
    return d.lower().strip(".,;)")


def es_spam(texto, nombre=""):
    """(es_spam, motivo). El motivo es corto y no copia el texto del comentario."""
    t = _sin_tildes(f"{nombre or ''} {texto or ''}")
    for frase in _FRASES:
        if frase in t:
            return True, f"frase de spam («{frase}»)"
    malos = sorted({d for d in (_dominio(e) for e in _RE_ENLACE.findall(texto or "") + _RE_ENLACE.findall(nombre or ""))
                    if d and not _DOMINIOS_BUENOS.search(d)})
    if not malos:
        return False, ""
    if _VENTA.search(t):
        return True, f"enlace a {malos[0]} con palabras de venta"
    palabras = re.findall(r"[a-z]+", t)
    if len(palabras) >= 6 and len(_INGLES.findall(t)) >= max(3, len(palabras) // 6):
        return True, f"enlace a {malos[0]} en un texto en inglés"
    if len(malos) >= 3:
        return True, f"{len(malos)} enlaces a dominios no oficiales"
    return False, ""
