"""Textos de los avisos (HTML de Telegram)."""
import os
import re as _re
from html import escape
from datetime import datetime
from zoneinfo import ZoneInfo

from . import firmware, idioma

ICONO = {"fuego": "🔥", "interesante": "⭐", "menor": "📋"}
ANGULO = {
    "firmware_sony": "¿Actualizo o no? Qué pierdes si actualizas a este firmware",
    "repo_nuevo": "Ha aparecido algo nuevo y está pegando fuerte: qué es y a quién le sirve",
    "release": "Qué trae la versión nueva y cómo instalarla",
    "commit": "Cambios recientes en el código: qué significan para tu consola",
    "readme": "Amplía los firmwares compatibles: ¿entra la tuya?",
    "lista_nueva": "Payload nuevo en Payload Manager: qué hace y cómo cargarlo",
    "articulo": "Novedad ya publicada: qué es y cómo probarla",
}




_GENERICO = _re.compile(r"(?i)(initial|first|new|latest|stable|beta|test|pre-?)?\s*(release|version|build|update)\s*[\w.\-+]*")


def _lista(v, castellano=True):
    """Aplana lo que manda la IA: a veces mete dos puntos en un mismo texto («a\\n\\n• b»).
    Quita lo que esté en inglés (notas copiadas tal cual cuando no hubo IA)."""
    out = []
    for e in (v or []):
        for t in str(e or "").split("\n"):
            t = _re.sub(r"^\s*(?:[•\-*·]|\d+[.)])\s*", "", t).strip()
            if t and not (castellano and idioma.es_ingles(t)):
                out.append(t)
    return out


def _es(s):
    """El texto si está en castellano; vacío si está en inglés (a Telegram solo va castellano)."""
    return "" if idioma.es_ingles(s) else (s or "")


def _solo_ingles(v):
    """Había novedades, pero todas en inglés."""
    return bool(_lista(v, castellano=False)) and not _lista(v)


def titulo_bonito(n):
    """«v0.8.4» -> «ps5-webkit-autoloader v0.8.4»: el título solo con la versión no dice nada."""
    t = str(n.get("titulo") or "").strip()
    if (not t or _re.fullmatch(r"(?i)v?\d[\w.\-+]*", t) or t == n.get("tag") or _GENERICO.fullmatch(t)
            or idioma.es_ingles(t)):
        nombre = (n.get("alias") or [None])[0] or nombre_repo(n).split("/")[-1]
        sufijo = n.get("tag") or ("" if idioma.es_ingles(t) else t)
        return f"{nombre} {sufijo}".strip()
    return t


def corta(s, n=240):
    s = str(s or "")
    if len(s) <= n:
        return s
    c = s[:n]
    p = c.rfind(". ")
    return c[:p + 1] if p > n * 0.5 else c[:c.rfind(" ")].rstrip(",;:") + "…"


def nombre_repo(n):
    r = n.get("repo") or ""
    if r == "sony":
        return "Sony"
    return r.split(":", 1)[-1]


MAX_AVISO = 4000          # Telegram corta en 4096: si se pasa, lo rechaza para siempre


def aviso(n, prueba=False):
    """Aviso suelto (🔥). Si es demasiado largo, se recortan primero pasos y luego novedades."""
    texto = _aviso(n, prueba)
    for pasos, nov in ((4, 4), (3, 3), (0, 3), (0, 0)):
        if len(texto) <= MAX_AVISO:
            return texto
        texto = _aviso(n, prueba, max_pasos=pasos, max_nov=nov)
    if len(texto) > MAX_AVISO:              # último recurso: cortar por una línea entera
        texto = texto[:MAX_AVISO].rsplit("\n", 1)[0] + "\n…"
    return texto


def _aviso(n, prueba=False, max_pasos=7, max_nov=6):
    ic = ICONO.get(n.get("nivel"), "📋")
    tit = escape(titulo_bonito(n))
    rep = escape(nombre_repo(n))
    cab = f"{ic} <b>{n['nota']}/10 · {tit}</b>"
    if rep and rep.lower() not in tit.lower() and n["tipo"] != "firmware_sony":
        cab += f"\n<i>{rep}</i>"
    if n.get("tag") and n["tipo"] == "release" and escape(n["tag"]) not in tit:
        cab += f" <code>{escape(n['tag'])}</code>"
    lin = [("🧪 <b>PRUEBA</b>\n" if prueba else "") + cab, ""]
    para, que = _es(n.get("para_que")), _es(n.get("resumen"))
    if para:
        lin.append(f"🛠️ <b>Para qué sirve:</b> {escape(para)}")
    if que and que != para:
        lin.append(f"📝 <b>Qué es:</b> {escape(que)}")
    if para or (que and que != para):
        lin.append("")
    lin.append(f"📌 Estado: {escape(n.get('estado_txt', ''))}"
               + (" · ⚠️ sin verificar" if n.get("sin_verificar") else ""))
    fw = firmware.Fw(n.get("fw") or [])
    if n["tipo"] == "firmware_sony":
        lin.append(f"🎯 Firmware: {firmware.fmt(n['fw_nuevo'])} (antes {firmware.fmt(n['fw_previo'])})")
    elif fw.lista:
        lin.append(f"🎯 Firmware: {fw.texto()}")
    elif n.get("fw_ia"):
        lin.append(f"🎯 Firmware: {escape(n['fw_ia'])} (según la IA)")
    if n.get("confirmado_por"):
        lin.append("📰 Lo confirma: " + escape(", ".join(n["confirmado_por"])))
    lin.append(f"📺 Competencia: {escape(n.get('competencia', 'sin datos'))}")
    nov = _lista(n.get("novedades"))[:max_nov]
    if nov and n["tipo"] == "release":
        lin += ["", _cab_novedades(n)] + [f"• {escape(corta(v, 140))}" for v in nov]
    elif _solo_ingles(n.get("novedades")) and n["tipo"] == "release":
        lin += ["", "🆕 <i>Las notas de esta versión solo están en inglés: míralas en el enlace.</i>"]
    if _es(n.get("idea_titulo")):
        lin += ["", f"🎬 <b>Idea de vídeo:</b> «{escape(n['idea_titulo'])}»"]
        if _es(n.get("angulo")):
            lin.append(f"🎙️ Gancho: {escape(n['angulo'])}")
    else:
        angulo = _es(n.get("angulo")) or ANGULO.get(n["tipo"], "")
        lin.append(f"💡 Ángulo: {escape(angulo)}")
    pasos = _lista(n.get("pasos"))[:max_pasos]
    if pasos:
        lin += ["", "👣 <b>Paso a paso</b> <i>(sacado del README por IA: compruébalo antes de grabar)</i>"]
        lin += [f"{i}. {escape(p)}" for i, p in enumerate(pasos, 1)]
    if n.get("razones"):
        lin.append("<i>Por qué: " + escape("; ".join(n["razones"][:3])) + "</i>")
    if n.get("sin_ia"):
        lin.append(f"<i>(sin IA: {escape(n['ia_motivo'])})</i>" if n.get("ia_motivo") else "<i>(sin IA)</i>")
    return "\n".join(lin)


def _fw_texto(x):
    fw = firmware.Fw(x.get("fw") or [])
    if fw.lista:
        return fw.texto()
    return x.get("fw_ia") or ""


def vacio(titulo, zona, desde_txt=""):
    """Mensaje fijo cuando no ha salido nada: así se sabe que el radar sigue vivo."""
    hoy = datetime.now(ZoneInfo(zona)).strftime("%d/%m")
    lin = [f"🗞️ <b>{escape(titulo)} · {hoy}</b>",
           "😴 Sin novedades" + (f" desde {escape(desde_txt)}" if desde_txt else "") + ". El radar sigue vigilando."]
    return "\n".join(lin)


def resumen(items, zona, extra=0, repetido=False, tarde=False, desde="", titulo=None, desde_txt=""):
    hoy = datetime.now(ZoneInfo(zona)).strftime("%d/%m")
    cab = titulo or ("Actualización de la tarde" if tarde else "Resumen de la scene")
    if repetido:
        ia = os.environ.get("RADAR_IA", "").strip()
        nota = f"(repetido, prueba con IA: {escape(ia)})" if ia else "(repetido, con la IA ajustada)"
    lin = [f"🗞️ <b>{escape(cab)} · {hoy}</b>" + (f" <i>{nota}</i>" if repetido else "")]
    if desde_txt:
        lin.append(f"<i>Lo nuevo desde {escape(desde_txt)}</i>")
    elif tarde and desde:
        lin.append(f"<i>Lo nuevo desde el resumen de las {escape(desde)}</i>")
    for niv, titulo in (("interesante", "⭐ Interesante"), ("menor", "📋 Menor")):
        grupo = [x for x in items if x.get("nivel") == niv]
        if not grupo:
            continue
        while lin and lin[-1] == "":
            lin.pop()
        lin += ["", f"<b>{titulo}</b>"]
        for x in grupo:
            t = escape(titulo_bonito(x))
            r = escape(nombre_repo(x))
            url_x = str(x.get("url") or "")
            if url_x.startswith(("https://", "http://")):
                linea = f"• <a href=\"{escape(url_x, quote=True)}\">{t}</a>"
            else:
                linea = f"• {t}"
            if r and r.split("/")[-1].lower() not in t.lower() and r.lower() not in t.lower():
                linea += f" — <i>{r}</i>"
            linea += f" ({x['nota']}/10)"
            if len(x.get("versiones") or []) > 1:
                linea += f" · {len(x['versiones'])} versiones: {escape(', '.join(x['versiones'][-4:]))}"
            if niv == "interesante":
                linea += _detalle(x)
            else:
                if x.get("competencia") and x["competencia"].startswith("ya lo sacó"):
                    linea += " · 📺 " + escape(x["competencia"])
                texto = _es(x.get("frase")) or _es(x.get("para_que")) or _es(x.get("resumen"))
                if texto:
                    linea += f"\n  {escape(corta(texto, 240))}"
                nov = _lista(x.get("novedades"))[:3]
                if nov and x.get("tipo") == "release":
                    linea += "\n  🆕 " + escape(corta("; ".join(nov), 260))
                elif _solo_ingles(x.get("novedades")) and x.get("tipo") == "release":
                    linea += "\n  🆕 <i>Notas solo en inglés: en el enlace.</i>"
            lin.append(linea)
            if niv == "interesante":
                lin.append("")                 # aire entre los ⭐, que ahora son más largos
    while lin and lin[-1] == "":
        lin.pop()
    sin = [x for x in items if x.get("sin_ia")]
    if sin and len(sin) == len(items):
        motivo = next((x.get("ia_motivo") for x in sin if x.get("ia_motivo")), "")
        lin += ["", "⚠️ <i>Todo ha salido sin IA" + (f": {escape(motivo)}" if motivo else "") + "</i>"]
    if extra:
        lin += ["", f"… y {extra} más."]
    return "\n".join(lin)


def _cab_novedades(x):
    tags = x.get("versiones") or []
    if len(tags) > 1:
        return f"🆕 <b>Novedades</b> ({escape(tags[0])} → {escape(tags[-1])}):"
    if x.get("tag_anterior") and x.get("tag"):
        return f"🆕 <b>Novedades</b> (desde {escape(x['tag_anterior'])}):"
    return "🆕 <b>Novedades de esta versión</b>:"


def _detalle(x):
    """Bloque largo de un ⭐: para qué sirve, qué es, novedades, idea de vídeo, firmware, competencia y pasos."""
    out = []
    para = _es(x.get("para_que"))
    que = _es(x.get("resumen")) or _es(x.get("frase"))
    if para:
        out.append(f"🛠️ <b>Para qué sirve:</b> {escape(corta(para, 400))}")
    if que and que != para:
        out.append(f"📝 <b>Qué es:</b> {escape(corta(que, 400))}")
    nov = _lista(x.get("novedades"))[:6]
    if nov and x.get("tipo") == "release":
        out.append(_cab_novedades(x))
        out += [f"   • {escape(corta(v, 140))}" for v in nov]
    elif _solo_ingles(x.get("novedades")) and x.get("tipo") == "release":
        out.append("🆕 <i>Las notas de esta versión solo están en inglés: míralas en el enlace.</i>")
    if _es(x.get("idea_titulo")):
        out.append(f"🎬 <b>Vídeo:</b> «{escape(x['idea_titulo'])}»")
        if _es(x.get("angulo")):
            out.append(f"🎙️ Gancho: {escape(corta(x['angulo'], 200))}")
    fw = _fw_texto(x)
    if fw:
        out.append(f"🎯 Firmware: {escape(fw)}")
    if x.get("estado_txt"):
        out.append(f"📌 {escape(x['estado_txt'])}" + (" · ⚠️ sin verificar" if x.get("sin_verificar") else ""))
    if x.get("competencia"):
        out.append(f"📺 Competencia: {escape(x['competencia'])}")
    pasos = _lista(x.get("pasos"))[:4]
    if pasos:
        out.append("👣 <b>Pasos</b> <i>(según el README, compruébalo)</i>:")
        out += [f"   {i}. {escape(corta(p, 160))}" for i, p in enumerate(pasos, 1)]
    if x.get("sin_ia"):
        out.append("<i>(sin IA)</i>")
    return "".join("\n  " + o for o in out)


def trocear(texto, limite=3500):
    """Por bloques separados por una línea en blanco (un ⭐ no se parte); un bloque enorme, por líneas."""
    if len(texto) <= limite:
        return [texto]
    partes, actual = [], ""
    for bloque in texto.split("\n\n"):
        trozos = [bloque] if len(bloque) <= limite else bloque.split("\n")
        sep = "\n\n" if len(trozos) == 1 else "\n"
        for t in trozos:
            if actual and len(actual) + len(t) + 2 > limite:
                partes.append(actual)
                actual = ""
            actual += (sep if actual else "") + t
    if actual:
        partes.append(actual)
    return partes
