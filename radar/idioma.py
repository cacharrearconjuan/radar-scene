"""¿Está en inglés? Detector sencillo por palabras vacías: suficiente para que a Telegram
solo lleguen textos en castellano (los nombres de repos y términos como payload o FPKG no cuentan)."""
import re

_EN = set("""the and for with to of is are be was were been this that these those it its from by on in an as at
now added adds fixed fixes fix support supports supported new update updated updates improved improve improves
removed remove when will can could you your use using used into more less all only not no other which while
also has have had should would there their they then than after before about first some any each""".split())
_ES = set("""el la los las de del y que en para con por se un una unos unas es son al lo como más ahora añade
añadido añadidos añadida corrige corregido mejora mejoras soporte nuevo nueva nuevos nuevas cuando puede pueden
sin sobre su sus también ya este esta estos estas ese esa hay muy desde hasta tu tus le les ha han""".split())
# Frases cortas de changelog en inglés («Initial release», «Bug fixes», «Updated README»)
_CORTAS_EN = _EN | set("""initial release bug bugs minor changes changelog cleanup refactor typo typos readme
docs crash crashes""".split())
_PALABRA = re.compile(r"[a-záéíóúüñ']+")
_ACENTOS = re.compile(r"[áéíóúñ¿¡]")


def es_ingles(texto):
    t = str(texto or "").lower()
    palabras = _PALABRA.findall(t)
    if len(palabras) < 3:
        # Dos palabras o menos: inglés solo si no hay nada de castellano y alguna es típica de changelog
        return (bool(palabras) and not _ACENTOS.search(t) and not any(w in _ES for w in palabras)
                and any(w in _CORTAS_EN for w in palabras))
    en = sum(w in _EN for w in palabras)
    es = sum(w in _ES for w in palabras)
    if _ACENTOS.search(t):
        es += 1
    if es == 0:
        return en >= 1
    return en >= 2 and en > es * 1.5


def textos(obj, minimo=4):
    """Todas las cadenas de un JSON con al menos `minimo` palabras."""
    if isinstance(obj, str):
        return [obj] if len(_PALABRA.findall(obj.lower())) >= minimo else []
    if isinstance(obj, dict):
        return [t for v in obj.values() for t in textos(v, minimo)]
    if isinstance(obj, list):
        return [t for v in obj for t in textos(v, minimo)]
    return []


def respuesta_en_ingles(obj):
    """True si al menos un tercio de los textos de la respuesta de la IA está en inglés."""
    ts = textos(obj)
    if not ts:
        return False
    malos = sum(es_ingles(t) for t in ts)
    return malos >= max(1, len(ts) / 3)


def solo_castellano(lista):
    return [x for x in (lista or []) if x and not es_ingles(x)]
