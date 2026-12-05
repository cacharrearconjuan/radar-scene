import importlib.util
import os
import unittest
from unittest import mock

_RUTA = os.path.join(os.path.dirname(__file__), "..", "chat", "chat_ia.py")
_spec = importlib.util.spec_from_file_location("chat_ia", _RUTA)
chat = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(chat)

BOT = {"id": 99, "username": "RadarSceneBot", "is_bot": True}
GRUPO = {"id": -100123, "type": "supergroup", "title": "Radar"}


def msg(texto, chat_=GRUPO, **extra):
    return {"message_id": 7, "chat": chat_, "from": {"id": 5, "first_name": "Saga"}, "text": texto, **extra}


class TestDisparo(unittest.TestCase):
    def test_ordenes(self):
        self.assertEqual(chat.disparo(msg("/ia qué es kstuff"), BOT), ("ia", "qué es kstuff"))
        self.assertEqual(chat.disparo(msg("/ia@RadarSceneBot hola"), BOT), ("ia", "hola"))
        self.assertIsNone(chat.disparo(msg("/ia@OtroBot hola"), BOT), "orden para otro bot")
        self.assertEqual(chat.disparo(msg("/nuevo"), BOT), ("nuevo", ""))
        self.assertEqual(chat.disparo(msg("/ayuda"), BOT), ("ayuda", ""))
        self.assertIsNone(chat.disparo(msg("/otra cosa"), BOT))

    def test_conversacion_normal_del_grupo_no_contesta(self):
        self.assertIsNone(chat.disparo(msg("qué tal el directo de ayer"), BOT))

    def test_respuesta_al_bot_y_mencion(self):
        r = msg("explícamelo", reply_to_message={"from": {"id": 99}, "text": "⭐ etaHEN 3.0"})
        self.assertEqual(chat.disparo(r, BOT), ("ia", "explícamelo"))
        self.assertEqual(chat.disparo(msg("@radarscenebot qué es lapse"), BOT), ("ia", "qué es lapse"))

    def test_privado_siempre(self):
        self.assertEqual(chat.disparo(msg("hola", chat_={"id": 5, "type": "private"}), BOT), ("ia", "hola"))


class TestFormato(unittest.TestCase):
    def test_markdown_a_html(self):
        t = chat.a_html("## Pasos\n**Ojo** con `nc` y <esto>\n- uno\n```\nnc ip 9021 < a.elf\n```")
        self.assertIn("<b>Pasos</b>", t)
        self.assertIn("<b>Ojo</b>", t)
        self.assertIn("<code>nc</code>", t)
        self.assertIn("&lt;esto&gt;", t)
        self.assertIn("• uno", t)
        self.assertIn("<pre>nc ip 9021 &lt; a.elf</pre>", t)

    def test_trocear(self):
        partes = chat.trocear(("párrafo " * 50 + "\n\n") * 30, 1000)
        self.assertTrue(all(len(p) <= 1000 for p in partes))
        self.assertGreater(len(partes), 3)


class TestAtender(unittest.TestCase):
    def setUp(self):
        self.enviados, self.peticiones = [], []

        def tg(token, metodo, datos=None, timeout=30):
            if metodo == "getMe":
                return 200, {"result": BOT}
            if metodo == "sendMessage":
                self.enviados.append(datos)
            return 200, {"ok": True}

        def preguntar(conf, mensajes):
            self.peticiones.append(mensajes)
            return "**Kstuff** es un payload.", "qwen/qwen3.8-27b"

        mock.patch.object(chat, "tg", tg).start()
        mock.patch.object(chat, "preguntar", preguntar).start()
        self.addCleanup(mock.patch.stopall)
        self.c = chat.Chat({"TELEGRAM_TOKEN": "t", "CHATS": "-100123", "USUARIOS": "5",
                            "FREELLM_URL": "http://x/v1", "MODELO": "auto"})

    def test_contesta_con_cita_y_recuerda(self):
        m = msg("/ia y esto qué es", reply_to_message={"from": {"id": 99}, "text": "⭐ Kstuff-ng v1.01"})
        self.c.atender(m, "ia", "y esto qué es")
        self.assertIn("Kstuff-ng v1.01", self.peticiones[-1][-1]["content"])
        self.assertIn("<b>Kstuff</b>", self.enviados[-1]["text"])
        self.assertIn("qwen3.8-27b", self.enviados[-1]["text"])
        self.c.atender(msg("/ia ¿y para qué firmware?"), "ia", "¿y para qué firmware?")
        self.assertEqual(len(self.peticiones[-1]), 4, "sistema + pregunta y respuesta anteriores + nueva")
        self.c.atender(msg("/nuevo"), "nuevo", "")
        self.c.atender(msg("/ia hola"), "ia", "hola")
        self.assertEqual(len(self.peticiones[-1]), 2)

    def test_permisos(self):
        self.assertTrue(self.c.permitido(msg("x")))
        self.assertFalse(self.c.permitido(msg("x", chat_={"id": -1999, "type": "group"})))
        self.assertTrue(self.c.permitido(msg("x", chat_={"id": 5, "type": "private"})))
        otro = msg("x", chat_={"id": 8, "type": "private"})
        otro["from"] = {"id": 8}
        self.assertFalse(self.c.permitido(otro))

    def test_fallo_de_la_ia_se_avisa(self):
        def falla(conf, mensajes):
            raise RuntimeError("HTTP 503 sin modelos")
        with mock.patch.object(chat, "preguntar", falla):
            self.c.atender(msg("/ia hola"), "ia", "hola")
        self.assertIn("FreeLLMAPI no ha contestado", self.enviados[-1]["text"])


if __name__ == "__main__":
    unittest.main()
