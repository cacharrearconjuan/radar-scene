#!/usr/bin/env python3
"""Chat con FreeLLMAPI desde el grupo de Telegram del radar.

Corre en la LXC 118 (Docker, red del host) con un bot PROPIO, distinto del del radar
(si compartieran bot, el radar podría tomar las respuestas del chat por suyas al comprobar
un envío y repetir un aviso).

Cuándo contesta:
  · /ia <pregunta>  (o /ia@bot) en el grupo
  · al responder a cualquier mensaje de este bot
  · con /ia al responder a un aviso del radar (el aviso va como contexto: «/ia explícamelo»)
  · al mencionar al bot (solo si Telegram se lo entrega: privacidad desactivada o bot admin)
  · en privado, siempre (solo a las personas autorizadas)
/nuevo borra la memoria de la conversación; /ayuda explica el uso.

Solo biblioteca estándar. Configuración en /data/config.env (la crea --configurar).
"""
import getpass
import html
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict, deque

TG = "https://api.telegram.org/bot{}/{}"
DATOS = os.environ.get("DATOS", "/data")
CONF = os.path.join(DATOS, "config.env")
MAX_HISTORIAL = 12            # mensajes (pregunta + respuesta) que recuerda por conversación
MAX_CONVERSACIONES = 100      # tope LRU de conversaciones en memoria
LIMITE_TG = 3500            # margen: al pasar de Markdown a HTML el texto crece

SISTEMA = (
    "Eres el asistente del grupo de Telegram de Cacharrear con Juan, un canal de YouTube "
    "sobre la scene de PS5 (exploits, homebrew, payloads, jailbreak) e informática práctica "
    "(Windows, redes, Android, Fire TV, Kodi, IA gratis, servidores caseros). "
    "Responde siempre en español de España, con tono cercano, directo y con chispa, "
    "pensado para leer en el móvil: breve salvo que pidan detalle, con pasos numerados cuando "
    "expliques cómo hacer algo. No tienes acceso a internet: lo que sabes puede estar desfasado. "
    "Si te pasan un texto (por ejemplo, un aviso del radar), apóyate en él. No te inventes "
    "versiones, firmwares, enlaces ni comandos: si no lo sabes seguro, dilo y di cómo comprobarlo."
)

AYUDA = (
    "🤖 Chat con FreeLLMAPI\n\n"
    "• /ia tu pregunta → te contesto aquí\n"
    "• Responde a cualquier mensaje mío y pregúntame sobre él\n"
    "• Para un aviso del radar: respóndele con /ia y tu pregunta (p. ej. /ia explícamelo)\n"
    "• En privado puedes escribirme directamente\n"
    "• /nuevo → olvido la conversación y empezamos de cero\n\n"
    "Recuerdo los últimos mensajes de cada conversación hasta que me reinician."
)


# ---------------------------------------------------------------- utilidades

def _sin_urls(texto):
    s = re.sub(r"https?://(?:[^/\s?#@]+@)?(\[[0-9A-Fa-f:]+\]|[^/\s?#:]+)(?::\d+)?(?:[/?#][^\s<>\"'\)\]]*)?", r"\1", str(texto or ""), flags=re.I)
    s = re.sub(r"/bot\d+:[A-Za-z0-9_-]+", "/bot***", s)
    return re.sub(r"(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?![\d.])", "[ip]", s)


def cargar_conf(ruta=CONF):
    conf = {}
    try:
        with open(ruta, encoding="utf-8") as f:
            for linea in f:
                linea = linea.strip()
                if linea and not linea.startswith("#") and "=" in linea:
                    k, v = linea.split("=", 1)
                    conf[k.strip()] = v.strip()
    except FileNotFoundError:
        pass
    for k in ("TELEGRAM_TOKEN", "FREELLM_KEY", "FREELLM_URL", "MODELO", "CHATS", "USUARIOS"):
        if os.environ.get(k):
            conf[k] = os.environ[k]
    conf.setdefault("FREELLM_URL", "http://127.0.0.1:3001/v1")   # network_mode: host; no depende de la IP
    conf.setdefault("MODELO", "auto")
    return conf


def ids(texto):
    return {int(x) for x in re.findall(r"-?\d+", texto or "")}


def http_json(url, datos=None, cabeceras=None, timeout=30):
    cuerpo = json.dumps(datos).encode() if datos is not None else None
    req = urllib.request.Request(url, data=cuerpo, method="POST" if cuerpo else "GET",
                                 headers={"Content-Type": "application/json", **(cabeceras or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}


def tg(token, metodo, datos=None, timeout=30):
    return http_json(TG.format(token, metodo), datos or {}, timeout=timeout)


def a_html(texto):
    """Markdown sencillo de la IA → HTML de Telegram (lo demás, escapado)."""
    bloques = re.split(r"```[\w+-]*\n?(.*?)```", texto, flags=re.S)
    out = []
    for i, b in enumerate(bloques):
        if i % 2:
            out.append("<pre>" + html.escape(b.strip("\n")) + "</pre>")
            continue
        b = html.escape(b, quote=False)
        codigos = []

        def _guardar_codigo(m):
            codigos.append(m.group(1))
            return f"\x00CODE{len(codigos) - 1}\x00"

        b = re.sub(r"`([^`\n]+)`", _guardar_codigo, b)
        b = re.sub(r"(?m)^#{1,6}\s*(.+)$", r"<b>\1</b>", b)
        b = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", b)
        b = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", b)
        b = re.sub(r"(?m)^(\s*)[-*]\s+", r"\1• ", b)
        for idx, c in enumerate(codigos):
            b = b.replace(f"\x00CODE{idx}\x00", f"<code>{c}</code>")
        out.append(b)
    return "".join(out).strip()


def trocear(texto, limite=LIMITE_TG):
    partes = []
    while len(texto) > limite:
        corte = texto.rfind("\n\n", 0, limite)
        if corte < limite // 2:
            corte = texto.rfind("\n", 0, limite)
        if corte < limite // 2:
            corte = limite
        parte, texto = texto[:corte], texto[corte:].lstrip("\n")
        if parte.count("```") % 2:              # cortado dentro de un bloque de código: cerrarlo y reabrirlo
            parte, texto = parte + "\n```", "```\n" + texto
        partes.append(parte)
    return partes + [texto] if texto else partes


def disparo(msg, bot):
    """Devuelve (orden, texto) si hay que contestar; None si no va con el bot.
    orden: 'ia' | 'nuevo' | 'ayuda'."""
    texto = (msg.get("text") or msg.get("caption") or "").strip()
    privado = msg.get("chat", {}).get("type") == "private"
    m = re.match(r"^/(\w+)(?:@(\w+))?(?:\s+|$)(.*)", texto, flags=re.S)
    if m:
        orden, destino, resto = m.group(1).lower(), m.group(2), m.group(3).strip()
        if destino and destino.lower() != bot["username"].lower():
            return None
        if orden in ("nuevo", "reset", "olvida"):
            return "nuevo", ""
        if orden in ("ayuda", "help", "start"):
            return "ayuda", ""
        if orden in ("ia", "pregunta", "p"):
            return "ia", resto
        return None if not privado else ("ia", texto)
    responde_al_bot = (msg.get("reply_to_message") or {}).get("from", {}).get("id") == bot["id"]
    mencion = "@" + bot["username"].lower()
    if mencion in texto.lower():
        return "ia", re.sub(re.escape(mencion), "", texto, flags=re.I).strip()
    if privado or responde_al_bot:
        return "ia", texto
    return None


def clave(msg):
    return (msg["chat"]["id"], msg.get("message_thread_id") if msg.get("is_topic_message") else 0)


# ---------------------------------------------------------------- IA

def preguntar(conf, mensajes):
    url = conf["FREELLM_URL"].rstrip("/") + "/chat/completions"
    est, j = http_json(url, {"model": conf["MODELO"], "messages": mensajes, "max_tokens": 3000,
                             "temperature": 0.5},
                       {"Authorization": "Bearer " + conf.get("FREELLM_KEY", "")}, timeout=180)
    if est != 200:
        err = (j.get("error") or {}) if isinstance(j, dict) else {}
        raise RuntimeError(f"HTTP {est} {err.get('message', '') if isinstance(err, dict) else err}"[:200])
    elec = (j.get("choices") or [{}])[0]
    m = elec.get("message") or {}
    texto = (m.get("content") or "").strip()      # 7-dic: nunca el razonamiento interno (suele ir en inglés)
    texto = re.sub(r"<think>.*?</think>", "", texto, flags=re.S).strip()
    if not texto:
        raise RuntimeError(f"respuesta vacía (fin: {elec.get('finish_reason')})")
    return texto, str(j.get("model") or "")


# ---------------------------------------------------------------- servicio

class Chat:
    def __init__(self, conf):
        self.conf = conf
        self.token = conf["TELEGRAM_TOKEN"]
        self.chats = ids(conf.get("CHATS"))
        self.usuarios = ids(conf.get("USUARIOS"))
        self.hist = OrderedDict()
        self.cerrojo = threading.Lock()
        self.cupo = threading.Semaphore(3)
        est, j = tg(self.token, "getMe")
        if est != 200:
            sys.exit(f"[chat] el token no vale (HTTP {est})")
        self.bot = j["result"]

    def permitido(self, msg):
        chat = msg["chat"]
        if chat["type"] == "private":
            return msg.get("from", {}).get("id") in self.usuarios
        return chat["id"] in self.chats

    def enviar(self, msg, texto):
        base = {"chat_id": msg["chat"]["id"],
                "reply_parameters": {"message_id": msg["message_id"], "allow_sending_without_reply": True}}
        if msg.get("message_thread_id") and msg.get("is_topic_message"):
            base["message_thread_id"] = msg["message_thread_id"]
        for parte in trocear(texto):
            est, j = tg(self.token, "sendMessage", {**base, "text": a_html(parte), "parse_mode": "HTML",
                                                    "link_preview_options": {"is_disabled": True}})
            if est == 400:          # HTML que Telegram no traga: va en texto plano
                tg(self.token, "sendMessage", {**base, "text": parte})
            base.pop("reply_parameters", None)

    def escribiendo(self, msg, parar):
        datos = {"chat_id": msg["chat"]["id"], "action": "typing"}
        if msg.get("message_thread_id") and msg.get("is_topic_message"):
            datos["message_thread_id"] = msg["message_thread_id"]
        while not parar.is_set():
            tg(self.token, "sendChatAction", datos, timeout=10)
            parar.wait(4.5)

    def atender(self, msg, orden, texto):
        k = clave(msg)
        if orden == "nuevo":
            with self.cerrojo:
                self.hist.pop(k, None)
            return self.enviar(msg, "🧹 Hecho: empezamos de cero.")
        if orden == "ayuda":
            return self.enviar(msg, AYUDA)
        citado = msg.get("reply_to_message") or {}
        cita = (citado.get("text") or citado.get("caption") or "").strip()
        if not texto and not cita:
            return self.enviar(msg, "Dime qué quieres saber, por ejemplo: /ia qué es kstuff")
        contenido = texto or "Explícame este mensaje."
        if cita:
            quien = "tú (el bot)" if citado.get("from", {}).get("id") == self.bot["id"] else "otra persona"
            contenido = f"Mensaje citado (lo escribió {quien}):\n<<<\n{cita[:3500]}\n>>>\n\n{contenido}"
        nombre = (msg.get("from") or {}).get("first_name") or "alguien"
        with self.cerrojo:
            if k in self.hist:
                self.hist.move_to_end(k)
            previo = list(self.hist.get(k, []))
        mensajes = [{"role": "system", "content": SISTEMA}] + previo + \
                   [{"role": "user", "content": f"[{nombre}] {contenido}"}]
        parar = threading.Event()
        threading.Thread(target=self.escribiendo, args=(msg, parar), daemon=True).start()
        t0 = time.time()
        try:
            respuesta, modelo = preguntar(self.conf, mensajes)
        except Exception as ex:                                  # noqa: BLE001 — se informa en el grupo
            err = _sin_urls(ex)[:120]
            print(f"[chat] fallo de la IA: {err}", flush=True)
            return self.enviar(msg, f"⚠️ FreeLLMAPI no ha contestado ({err}). Prueba otra vez en un rato.")
        finally:
            parar.set()
        with self.cerrojo:
            h = self.hist.get(k)
            if h is None:
                h = deque(maxlen=MAX_HISTORIAL)
                self.hist[k] = h
            else:
                self.hist.move_to_end(k)
            while len(self.hist) > MAX_CONVERSACIONES:
                self.hist.popitem(last=False)
            h.append({"role": "user", "content": f"[{nombre}] {contenido}"})
            h.append({"role": "assistant", "content": respuesta})
        pie = f"\n\n— {modelo.split('/')[-1]} · {int(time.time() - t0)} s" if modelo else ""
        print(f"[chat] respondido con {modelo or '?'} en {time.time() - t0:.0f} s", flush=True)
        self.enviar(msg, respuesta + pie)

    def _hilo(self, msg, orden, texto):
        with self.cupo:
            try:
                self.atender(msg, orden, texto)
            except Exception as ex:                              # noqa: BLE001
                print(f"[chat] error atendiendo: {ex}", flush=True)

    def bucle(self):
        tg(self.token, "setMyCommands", {"commands": [
            {"command": "ia", "description": "Pregunta a la IA (FreeLLMAPI)"},
            {"command": "nuevo", "description": "Olvidar la conversación"},
            {"command": "ayuda", "description": "Cómo usarme"}]})
        print(f"[chat] escuchando como @{self.bot['username']} "
              f"(privacidad de grupo {'desactivada' if self.bot.get('can_read_all_group_messages') else 'activada'})",
              flush=True)
        offset, espera = None, 1
        while True:
            datos = {"timeout": 50, "allowed_updates": ["message"]}
            if offset:
                datos["offset"] = offset
            try:
                est, j = tg(self.token, "getUpdates", datos, timeout=65)
            except Exception as ex:                              # noqa: BLE001 — red caída: reintento
                print(f"[chat] sin conexión con Telegram: {ex}", flush=True)
                time.sleep(espera)
                espera = min(espera * 2, 60)
                continue
            if est == 409:
                print("[chat] ⚠️ otro programa está leyendo este bot (409). Reintento en 60 s.", flush=True)
                time.sleep(60)
                continue
            if est != 200:
                print(f"[chat] getUpdates HTTP {est}", flush=True)
                time.sleep(espera)
                espera = min(espera * 2, 60)
                continue
            espera = 1
            for u in j.get("result", []):
                offset = u["update_id"] + 1
                msg = u.get("message")
                if not msg:
                    continue
                anonimo = str((msg.get("sender_chat") or {}).get("id")) == str((msg.get("chat") or {}).get("id"))
                if (msg.get("from") or {}).get("is_bot") and not anonimo:   # admin anónimo del grupo, sí
                    continue
                d = disparo(msg, self.bot)
                if not d:
                    continue
                if not self.permitido(msg):
                    print(f"[chat] ignorado: chat {msg['chat'].get('type')} no autorizado", flush=True)
                    continue
                threading.Thread(target=self._hilo, args=(msg, *d), daemon=True).start()


# ---------------------------------------------------------------- configuración

def buscar_clave_freellm():
    for ruta in ("/uniapi/api.yaml", "/opt/super-ia/uniapi/api.yaml"):
        try:
            m = re.search(r"freellmapi-[A-Za-z0-9_\-]+", open(ruta, encoding="utf-8").read())
            if m:
                return m.group(0)
        except OSError:
            pass
    return ""


def configurar():
    conf = cargar_conf()
    print("\n== Chat con FreeLLMAPI en Telegram: configuración ==\n")
    token = conf.get("TELEGRAM_TOKEN")
    if token and input("Ya hay un token guardado. ¿Lo mantengo? [S/n] ").strip().lower() in ("", "s", "si", "sí"):
        pass
    else:
        token = getpass.getpass("Pega el token de un bot NUEVO solo para el chat (BotFather → /newbot), no el del radar. "
                                "No se verá al pegarlo: ").strip()
    est, j = tg(token, "getMe")
    if est != 200:
        sys.exit("❌ Telegram no acepta ese token. Cópialo otra vez de BotFather y repite.")
    bot = j["result"]
    print(f"✅ Bot: @{bot['username']}")
    est, w = tg(token, "getWebhookInfo")
    if (w.get("result") or {}).get("url"):
        sys.exit("❌ Este bot tiene un webhook puesto (otro programa lo usa). No sigo para no romperlo.")

    clave_ia = conf.get("FREELLM_KEY") or buscar_clave_freellm()
    if not clave_ia:
        clave_ia = getpass.getpass("No encuentro la clave de FreeLLMAPI. Pégala (empieza por freellmapi-): ").strip()
    est, j = http_json(conf["FREELLM_URL"].rstrip("/") + "/models",
                       cabeceras={"Authorization": "Bearer " + clave_ia}, timeout=15)
    if est != 200:
        sys.exit(f"❌ FreeLLMAPI no responde bien en {conf['FREELLM_URL']} (HTTP {est}).")
    print("✅ FreeLLMAPI responde")

    tg(token, "getUpdates", {"offset": -1, "timeout": 0})          # descarta lo antiguo
    print(f"\nAhora, en el grupo del radar, escribe exactamente:\n\n    /ia@{bot['username']} hola\n")
    print("Espero hasta 3 minutos…")
    chat = usuario = None
    fin, offset = time.time() + 180, None
    while time.time() < fin and not chat:
        datos = {"timeout": 25, "allowed_updates": ["message"]}
        if offset:
            datos["offset"] = offset
        est, j = tg(token, "getUpdates", datos, timeout=40)
        for u in j.get("result", []):
            offset = u["update_id"] + 1
            m = u.get("message") or {}
            if m.get("chat", {}).get("type") in ("group", "supergroup"):
                d = disparo(m, bot)
                if d and d[0] == "ia":
                    chat, usuario = m["chat"], m.get("from", {})
    if not chat:
        sys.exit("❌ No me ha llegado el mensaje. Comprueba que el bot sigue en el grupo y repite.")
    tg(token, "getUpdates", {"offset": offset, "timeout": 0})       # lo marco como leído
    print(f"✅ Grupo: «{chat.get('title')}» · tú: {usuario.get('first_name')}")

    os.makedirs(DATOS, exist_ok=True)
    fd = os.open(CONF, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(f"TELEGRAM_TOKEN={token}\nFREELLM_KEY={clave_ia}\nFREELLM_URL={conf['FREELLM_URL']}\n"
                f"MODELO={conf['MODELO']}\nCHATS={chat['id']}\nUSUARIOS={usuario.get('id', '')}\n")
    os.chmod(CONF, 0o600)
    print("✅ Configuración guardada.")
    if not bot.get("can_read_all_group_messages"):
        print("ℹ️  En el grupo te contesto con /ia o si respondes a un mensaje mío. Si quieres que "
              "también funcione con solo @mencionarme: BotFather → /setprivacy → Disable.")


if __name__ == "__main__":
    if "--configurar" in sys.argv:
        configurar()
    else:
        c = cargar_conf()
        if not c.get("TELEGRAM_TOKEN") or not c.get("CHATS"):
            sys.exit("[chat] falta configuración: ejecuta el instalador")
        Chat(c).bucle()
