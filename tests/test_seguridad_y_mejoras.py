"""Pruebas unitarias de seguridad, arquitectura y ampliación de cobertura (sin red)."""
import gzip
import importlib.util
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from collections import OrderedDict
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from radar import formato, fuentes, ia, informatica as inf, red, telegram  # noqa: E402

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("chat_ia_sec", os.path.join(RAIZ, "chat", "chat_ia.py"))
chat = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(chat)


class TestRedYFuentes(unittest.TestCase):
    def test_resp_cabecera_insensible(self):
        r = red.Resp(429, b"", cabeceras={"Retry-After": "22"})
        self.assertEqual(r.cabecera("retry-after"), "22")
        self.assertEqual(r.cabecera("RETRY-AFTER"), "22")
        self.assertEqual(r.cabecera("inexistente", "x"), "x")

    def test_github_token_solo_en_prefijo_estricto(self):
        with mock.patch.dict(os.environ, {"GH_TOKEN": "SECRETO"}):
            c_ok = red._cabeceras_github("https://api.github.com/repos/a/b")
            c_bad = red._cabeceras_github("https://evil.example/?next=https://api.github.com/")
        self.assertIn("Authorization", c_ok)
        self.assertNotIn("Authorization", c_bad)

    def test_tope_lectura_y_bomba_gzip(self):
        grande = io.BytesIO(b"a" * 200)
        with self.assertRaises(ValueError):
            red._leer_respuesta(grande, {}, max_bytes=100)

        bomba = gzip.compress(b"x" * 1000)
        self.assertLess(len(bomba), 100)
        with self.assertRaises(ValueError):
            red._leer_respuesta(io.BytesIO(bomba), {"Content-Encoding": "gzip"}, max_bytes=100)

    def test_sin_urls(self):
        s = "Fallo en https://user:pass@127.0.0.1:8080/bot123456:ABC_def/getUpdates y [2001:db8::1] 12:34:56"
        out = red.sin_urls(s)
        self.assertNotIn("user:pass", out)
        self.assertNotIn("123456:ABC_def", out)
        self.assertNotIn("127.0.0.1", out)
        self.assertNotIn("2001:db8::1", out)
        self.assertIn("12:34:56", out)
        self.assertIn("/bot***", red.sin_urls("truncada /bot9999:SECRET_TOKEN_XYZ/send"))

    def test_clave_de_url_codeberg_y_validacion_estricta(self):
        self.assertEqual(fuentes.clave_de_url("https://codeberg.org/user/repo/releases"), "codeberg.org:user/repo")
        self.assertEqual(fuentes.clave_de_url("https://github.com/a/b."), "github.com:a/b")
        self.assertEqual(fuentes.clave_de_url("https://github.com/a/b.git"), "github.com:a/b")
        self.assertIsNotNone(fuentes.RE_ENLACE_LARGO.search("https://codeberg.org/u/r/releases"))
        for mala in (
            "https://github.com/../repo",
            "https://github.com/owner/..",
            "https://github.com/owner/re..po",
            "https://github.com/.owner/repo",
            "https://github.com/owner./repo",
            "https://github.com/owner/.",
            "https://github.com/./repo",
        ):
            self.assertIsNone(fuentes.clave_de_url(mala), mala)

    def test_urls_no_http_en_formato_y_telegram(self):
        self.assertIsNone(telegram.boton("javascript:alert(1)"))
        self.assertIsNone(telegram.boton("file:///etc/passwd"))
        self.assertIsNotNone(telegram.boton("https://github.com/a/b"))
        txt = formato.resumen(
            [{"titulo": "Raro", "repo": "github.com:a/b", "url": "javascript:alert(1)", "nota": 7, "nivel": "interesante"}],
            "Europe/Madrid",
        )
        self.assertNotIn("href=", txt)
        self.assertIn("Raro", txt)


class TestIA429YGemini(unittest.TestCase):
    def test_retry_after_solo_directos(self):
        llamadas, esperas = [], []

        def fake_pedir(url, datos=None, **k):
            llamadas.append(datos["model"])
            if len(llamadas) == 1:
                return red.Resp(429, b"", cabeceras={"Retry-After": "20"})
            return red.Resp(200, json.dumps({"choices": [{"message": {"content": '{"bruto": true, "ok": 1}'}}]}).encode())

        conf = {"fw_semilla": {}, "ia": {"activa": True, "segundos_ronda": 200, "proveedores": [
            {"nombre": "groq-directo", "url": "https://api.groq.com/openai/v1", "key_env": "GROQ_API_KEY",
             "modelo": "m", "timeout": 30, "max_tokens": 2500}]}}
        ctx = {"ia_contenido": "hola", "ia_limite": 200}
        e = {"ia": {"fallos": 0}, "ronda": 1}
        with mock.patch.dict(os.environ, {"GROQ_API_KEY": "k"}), \
                mock.patch.object(ia.red, "pedir", fake_pedir), \
                mock.patch.object(ia.time, "sleep", esperas.append):
            res = ia.enriquecer({"tipo": "informatica", "repo": "lote"}, e, conf, ctx)
        self.assertEqual(llamadas, ["m", "m"])
        self.assertEqual(esperas, [20])
        self.assertGreaterEqual(ctx["ia_segundos"], 20)
        self.assertEqual(res, {"bruto": {"bruto": True, "ok": 1}})
        self.assertEqual(ctx["ia_bruto"], {"bruto": True, "ok": 1})

    def test_orden_gemini_y_groq_separacion(self):
        conf = json.load(open(os.path.join(RAIZ, "config.json"), encoding="utf-8"))
        groq = next(p for p in conf["ia"]["proveedores"] if p["nombre"] == "groq-directo")
        self.assertEqual(groq["separacion"], 15)
        with mock.patch.dict(os.environ, {"SUPER_IA_URL": "", "SUPER_IA_KEY": "",
                                          "GROQ_API_KEY": "g", "GEMINI_API_KEY": "gm", "OPENROUTER_API_KEY": "or"}):
            nombres = [p["nombre"] for p in ia.proveedores(conf)]
        self.assertEqual(nombres, ["groq-directo", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "openrouter"])


class TestInformaticaAmpliada(unittest.TestCase):
    def test_homelab_sin_solape_con_tele(self):
        self.assertIn("homelab", inf.CATEGORIAS)
        self.assertEqual(inf.categoria_por_reglas({"repo": "jellyfin/jellyfin", "descripcion": "Media server", "temas": []}), "homelab")
        self.assertEqual(inf.categoria_por_reglas({"repo": "foo/bar", "descripcion": "Proxmox backup helper", "temas": []}), "homelab")
        self.assertEqual(inf.categoria_por_reglas({"repo": "foo/tv", "descripcion": "Android TV launcher", "temas": []}), "tele")
        self.assertIn("homelab", inf.SISTEMA_INFO)

    def test_filtrar_trending_pico_y_en_busqueda(self):
        cands = [
            {"repo": "a/bajo", "descripcion": "ok", "temas": [], "estrellas": 300, "estrellas_periodo": 20, "periodo": "hoy", "fuente": "tendencias"},
            {"repo": "a/pico-hoy", "descripcion": "ok", "temas": [], "estrellas": 300, "estrellas_periodo": 150, "periodo": "hoy", "fuente": "tendencias"},
            {"repo": "a/pico-sem", "descripcion": "ok", "temas": [], "estrellas": 300, "estrellas_periodo": 400, "periodo": "esta semana", "fuente": "tendencias"},
            {"repo": "a/en-busq", "descripcion": "ok", "temas": [], "estrellas": 150, "estrellas_periodo": 0, "periodo": "", "fuente": "tendencias", "en_busqueda": True},
        ]
        res = [c["repo"] for c in inf.filtrar(cands, {})]
        self.assertNotIn("a/bajo", res)
        self.assertIn("a/pico-hoy", res)
        self.assertIn("a/pico-sem", res)
        self.assertIn("a/en-busq", res)

    def test_corta_busquedas_en_403_429(self):
        llamadas = []

        def fake_pedir(url, cab, datos):
            if "trending" in url:
                return red.Resp(200, b"<html></html>")
            llamadas.append(url)
            return red.Resp(403, b"")

        with mock.patch.object(red, "FALSO", fake_pedir), mock.patch.object(inf.time, "sleep", lambda *_: None):
            inf.recoger()
        self.assertEqual(len(llamadas), 1)

    def test_hn_show_y_herramientas_clave(self):
        def fake_pedir(url, cab, datos):
            if "hn.algolia.com" in url:
                return red.Resp(200, json.dumps({"hits": [
                    {"url": "https://github.com/org/cool-tool", "title": "Show HN: Cool Tool"},
                    {"url": "https://github.com/org/ya-visto", "title": "Already"},
                    {"url": "https://example.com/no-github", "title": "Not GH"},
                ]}).encode())
            if url.endswith("/repos/org/cool-tool"):
                return red.Resp(200, json.dumps({"full_name": "org/cool-tool", "description": "Homelab dashboard",
                                                 "stargazers_count": 250, "topics": ["homelab"], "fork": False, "archived": False}).encode())
            return red.Resp(404)

        vistos = {"org/ya-visto": {"repo": "org/ya-visto"}}
        with mock.patch.object(red, "FALSO", fake_pedir):
            out = inf.hn_show(vistos)
        self.assertEqual([c["repo"] for c in out], ["org/cool-tool"])
        self.assertTrue(out[0]["en_busqueda"])
        self.assertTrue(vistos["org/ya-visto"]["en_busqueda"])

        # Herramientas clave: 1.ª lectura siembra en silencio; 2.ª avisa solo de la nueva estable
        e = {}
        ronda = [1]

        def fake_rel(url, cab, datos):
            if "yt-dlp/yt-dlp" not in url:
                return red.Resp(200, b"[]")
            rels = [{"id": 1, "tag_name": "2026.01", "html_url": "https://github.com/yt-dlp/yt-dlp/releases/tag/2026.01",
                     "published_at": "2026-01-01T00:00:00Z", "draft": False, "prerelease": False}]
            if ronda[0] == 2:
                rels.append({"id": 2, "tag_name": "2026.02", "html_url": "https://github.com/yt-dlp/yt-dlp/releases/tag/2026.02",
                             "published_at": "2026-02-01T00:00:00Z", "draft": False, "prerelease": False})
                rels.append({"id": 3, "tag_name": "2026.03-beta", "draft": False, "prerelease": True})
            return red.Resp(200, json.dumps(rels).encode(), etag=f'"e{ronda[0]}"')

        with mock.patch.object(red, "FALSO", fake_rel):
            self.assertEqual(inf.revisar_herramientas_clave(e, mutar=True), [])
            ronda[0] = 2
            nuevas = inf.revisar_herramientas_clave(e, mutar=True)
        self.assertEqual([(x["repo"], x["tag"]) for x in nuevas], [("yt-dlp/yt-dlp", "2026.02")])
        self.assertIn("Versiones nuevas de herramientas clave", inf.mensaje([], releases_clave=nuevas))

    def test_recuperar_en_curso_descarta_trozo_entregado(self):
        d = tempfile.mkdtemp()
        ruta = os.path.join(d, "informatica.json")
        hoy = inf.ahora().strftime("%Y-%m-%d")
        estado_inicial = {
            "enviados_repos": {}, "ultimo_dia": hoy,
            "trozos_pendientes": ["trozo 1 ya enviado", "trozo 2 pendiente"],
            "tg": {"ultimo_msg_id": 10, "en_curso": {"clave": f"info:{hoy}:0", "markup": {"inline_keyboard": []}, "ts": 1}},
        }
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(estado_inicial, f)
        mandados = []
        with mock.patch.object(inf.telegram, "recuperar_en_curso", return_value=(f"info:{hoy}:0", 11)), \
                mock.patch.object(inf.telegram, "enviar", lambda e, t, m=None, **k: mandados.append(t) or 12):
            rc = inf.ejecutar("resumen", ruta)
        self.assertEqual(rc, 0)
        self.assertEqual(mandados, ["trozo 2 pendiente"])
        guardado = json.load(open(ruta, encoding="utf-8"))
        self.assertEqual(guardado["trozos_pendientes"], [])
        self.assertIn("herramientas_clave", guardado)
        self.assertIn("tg", guardado)


class TestHardeningChatYScripts(unittest.TestCase):
    def test_chat_a_html_protege_codigo_inline(self):
        t = chat.a_html("Usa `*no_cursiva*` y `**no_negrita**` y #no_cab")
        self.assertIn("<code>*no_cursiva*</code>", t)
        self.assertIn("<code>**no_negrita**</code>", t)
        self.assertNotIn("<i>no_cursiva</i>", t)
        self.assertNotIn("<b>no_negrita</b>", t)

    def test_chat_lru_y_sin_urls_en_error(self):
        with mock.patch.object(chat, "tg", return_value=(200, {"result": {"id": 1, "username": "bot"}})):
            c = chat.Chat({"TELEGRAM_TOKEN": "t", "CHATS": "-100", "USUARIOS": "1",
                           "FREELLM_URL": "http://127.0.0.1:3001/v1", "MODELO": "auto"})
        self.assertIsInstance(c.hist, OrderedDict)
        sent = []
        with mock.patch.object(chat, "preguntar", side_effect=RuntimeError("fallo https://secret:pw@127.0.0.1:3001/v1/chat")), \
                mock.patch.object(c, "enviar", lambda m, txt: sent.append(txt)):
            c.atender({"chat": {"id": -100}, "message_id": 1, "from": {"first_name": "J"}}, "ia", "hola")
        self.assertNotIn("secret:pw", sent[0])
        self.assertNotIn("127.0.0.1", sent[0])

    def test_scripts_y_workflows_sintaxis_y_hardening(self):
        for sh in ("herramientas/estado.sh", "herramientas/rotar-clave-openhands.sh", "chat/instalar.sh"):
            p = subprocess.run(["sh", "-n", os.path.join(RAIZ, sh)], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)

        dc = open(os.path.join(RAIZ, "chat", "docker-compose.yml"), encoding="utf-8").read()
        for k in ("read_only: true", "cap_drop:", "no-new-privileges:true", "./datos:/data:ro", "/tmp:size=16m"):
            self.assertIn(k, dc)

        for wf in (".github/workflows/radar.yml", ".github/workflows/informatica.yml"):
            txt = open(os.path.join(RAIZ, wf), encoding="utf-8").read()
            self.assertIn("fbc6f3992d24b796d5a048ff273f7fcc4a7b6c09", txt)
            self.assertIn("herramientas/estado.sh", txt)
            self.assertIn("GEMINI_API_KEY", txt)
            self.assertNotIn("ref: radar-informatico", txt)

        rot = open(os.path.join(RAIZ, "herramientas", "rotar-clave-openhands.sh"), encoding="utf-8").read()
        self.assertIn("umask 077", rot)
        self.assertIn("curl -s -o /dev/null -w '%{http_code}' -m 10 -K -", rot)
        self.assertIn("rm -f", rot)

        est_sh = open(os.path.join(RAIZ, "herramientas", "estado.sh"), encoding="utf-8").read()
        self.assertIn("http.https://github.com/.extraheader=", est_sh)
        self.assertNotIn("x-access-token:${GH_TOKEN}@github.com", est_sh)
        st = os.stat(os.path.join(RAIZ, "herramientas", "estado.sh"))
        self.assertTrue(bool(st.st_mode & stat.S_IRUSR))


if __name__ == "__main__":
    unittest.main()
