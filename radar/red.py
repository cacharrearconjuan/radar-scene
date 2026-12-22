"""Peticiones HTTP con la librería estándar (sin dependencias).

`pedir()` devuelve siempre un `Resp`; nunca lanza excepciones de red (status 0 =
no hubo respuesta). En las pruebas se sustituye `FALSO` por un diccionario
url -> Resp o por una función.
"""
import gzip
import io
import ipaddress
import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
MAX_BYTES = 5 * 1024 * 1024
FALSO = None          # pruebas: dict o función(url, cabeceras, datos) -> Resp
LOG = []              # (url, status) de esta ronda, para el modo diagnóstico

_RE_URL_LOG = re.compile(
    r"https?://(?:[^/\s?#@]+@)?(\[[0-9A-Fa-f:]+\]|[^/\s?#:]+)(?::\d+)?(?:[/?#][^\s<>\"'\)\]]*)?",
    re.I,
)
_RE_BOT_TOKEN = re.compile(r"/bot\d+:[A-Za-z0-9_-]+")
_RE_IPV4 = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3})(?![\d.])")
_RE_IPV6 = re.compile(r"(?<![0-9A-Fa-f:])(\[?[0-9A-Fa-f:]{2,39}(?:%[A-Za-z0-9_.-]+)?\]?)(?![0-9A-Fa-f:])")


def _enmascarar_ipv4(m):
    try:
        ipaddress.IPv4Address(m.group(1))
        return "[ip]"
    except ValueError:
        return m.group(0)


def _enmascarar_ipv6(m):
    bruto = m.group(1)
    if ":" not in bruto:
        return bruto
    limpio = bruto.strip("[]").split("%", 1)[0]
    try:
        ipaddress.IPv6Address(limpio)
        return "[ip]"
    except ValueError:
        return bruto


def sin_urls(texto):
    """Oculta URLs completas (deja solo el host), IPv4, IPv6 y tokens /bot<id>:<secreto>."""
    s = str(texto or "")
    s = _RE_URL_LOG.sub(r"\1", s)
    s = _RE_BOT_TOKEN.sub("/bot***", s)
    s = _RE_IPV6.sub(_enmascarar_ipv6, s)
    s = _RE_IPV4.sub(_enmascarar_ipv4, s)
    return s


@dataclass
class Resp:
    status: int = 0
    cuerpo: bytes = b""
    etag: str = ""
    url: str = ""
    error: str = ""
    cabeceras: dict = field(default_factory=dict)

    @property
    def texto(self):
        return self.cuerpo.decode("utf-8", "replace")

    def json(self):
        return json.loads(self.cuerpo.decode("utf-8", "replace"))

    def cabecera(self, nombre, defecto=""):
        buscada = str(nombre or "").lower()
        for k, v in (self.cabeceras or {}).items():
            if str(k).lower() == buscada:
                return v
        return defecto

    @property
    def ok(self):
        return 200 <= self.status < 300


def _cabeceras_github(url):
    tok = os.environ.get("GH_TOKEN", "")
    c = {"Accept": "application/vnd.github+json",
         "X-GitHub-Api-Version": "2022-11-28"}
    if tok and url.startswith("https://api.github.com/"):
        c["Authorization"] = "Bearer " + tok
    return c


def _leer_respuesta(f, headers, max_bytes):
    b = f.read(max_bytes + 1)
    if len(b) > max_bytes:
        raise ValueError("respuesta demasiado grande")
    if str((headers or {}).get("Content-Encoding") or "").lower() == "gzip":
        with gzip.GzipFile(fileobj=io.BytesIO(b)) as gz:
            b = gz.read(max_bytes + 1)
        if len(b) > max_bytes:
            raise ValueError("respuesta gzip demasiado grande")
    return b


def pedir(url, etag=None, timeout=15, cabeceras=None, datos=None, metodo=None, max_bytes=MAX_BYTES):
    c = {"User-Agent": UA, "Accept-Encoding": "gzip",
         "Accept-Language": "es-ES,es;q=0.9,en;q=0.8"}
    if url.startswith("https://api.github.com/"):
        c.update(_cabeceras_github(url))
    if cabeceras:
        c.update(cabeceras)
    if etag:
        c["If-None-Match"] = etag
    if FALSO is not None:
        r = FALSO(url, c, datos) if callable(FALSO) else FALSO.get(url, Resp(404, url=url))
        LOG.append((url, r.status))
        return r
    try:
        cuerpo = None
        if datos is not None:
            cuerpo = datos if isinstance(datos, bytes) else json.dumps(datos).encode()
            c.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(url, data=cuerpo, headers=c, method=metodo)
        with urllib.request.urlopen(req, timeout=timeout) as f:
            b = _leer_respuesta(f, f.headers, max_bytes)
            r = Resp(f.status, b, f.headers.get("ETag", ""), f.geturl(),
                     cabeceras=dict(f.headers))
    except urllib.error.HTTPError as e:
        b = b""
        try:
            b = _leer_respuesta(e, e.headers, max_bytes)
        except Exception:
            pass
        r = Resp(e.code, b, e.headers.get("ETag", "") if e.headers else "", url,
                 f"HTTP {e.code}", dict(e.headers or {}))
    except urllib.error.URLError as e:          # no llegó a conectar
        r = Resp(0, b"", "", url, f"URLError: {type(e.reason).__name__}")
    except Exception as e:  # tiempo agotado leyendo, conexión cortada, URL mal formada...
        r = Resp(0, b"", "", url, f"{type(e).__name__}")
    LOG.append((url, r.status))
    return r
