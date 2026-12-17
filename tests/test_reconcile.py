import unittest
from datetime import datetime, timedelta, timezone

from af.core import now_iso
from af.pipeline import Runner


class Reg:
    def __init__(self, items):
        self.items = items
        self.folders = {}
        self.skipped = {}
        self.guardados = 0

    def save(self):
        self.guardados += 1


class FL:
    def __init__(self):
        self.borrados = []

    def delete_file(self, file_id):
        self.borrados.append(file_id)


class S:
    def __init__(self, key, message_id, anime, filename, caption, doc_id=9):
        self.key = key
        self.chat = -1004381765218
        self.topic_id = None
        self.message_id = message_id
        self.anime = anime
        self.filename = filename
        self.caption = caption
        self.size = 100
        self.date = "2026-12-17T00:00:00Z"
        self.doc_id = doc_id


def runner(items, sources):
    r = object.__new__(Runner)
    r.dry_run = False
    r.reg = Reg(items)
    r.fl = FL()
    r.mensajes = []
    r.log = r.mensajes.append
    r._sources_cache = sources
    r._reconciled = False
    return r


def apunte(chat=-1004381765218, msg=10, anime="Full Metal Panic? Fumoffu"):
    return {
        "anime": anime,
        "filename": "[AySDO] 06 - Full metal panic Fumoffu [BD 1080p HVEC].mkv",
        "fireload": {"file_id": "10204779"},
        "telegram": {"chat": chat, "message_id": msg, "doc_id": 1},
    }


class TestReconciliacion(unittest.TestCase):
    def test_adopta_el_mensaje_nuevo_sin_perder_fireload(self):
        r = runner(
            {"tg:-1004381765218:10": apunte()},
            [S("tg:-1004381765218:5000", 5000, "Full Metal Panic? Fumoffu",
               "[AySDO] 06 - Full metal panic Fumoffu [BD 1080p].mkv",
               "Full Metal Panic? Fumoffu · Cap 6")],
        )
        import asyncio
        asyncio.run(r._reconcile())
        self.assertNotIn("tg:-1004381765218:10", r.reg.items)
        nuevo = r.reg.items["tg:-1004381765218:5000"]
        self.assertEqual(nuevo["fireload"]["file_id"], "10204779")
        self.assertEqual(nuevo["fireload"]["pendiente"], "reemplazo en Telegram")
        self.assertEqual(nuevo["telegram"]["message_id"], 5000)
        self.assertEqual(nuevo["telegram"]["doc_id"], 9)
        self.assertEqual(nuevo["filename"], "[AySDO] 06 - Full metal panic Fumoffu [BD 1080p].mkv")
        self.assertEqual(r.fl.borrados, [])

    def test_si_el_canal_esta_vacio_no_toca_nada(self):
        r = runner({"tg:-1004381765218:10": apunte()}, [])
        import asyncio
        asyncio.run(r._reconcile())
        self.assertIn("tg:-1004381765218:10", r.reg.items)
        self.assertEqual(r.fl.borrados, [])

    def test_sigue_el_cambio_de_titulo_y_reutiliza_la_carpeta(self):
        r = runner(
            {"tg:-1004381765218:10": apunte(anime="Nombre Viejo")},
            [S("tg:-1004381765218:10", 10, "Nombre Nuevo",
               "[AySDO] 06 - Full metal panic Fumoffu [BD 1080p HVEC].mkv",
               "Nombre Nuevo · Cap 6 · #mkv")],
        )
        r.reg.folders["Nombre Viejo"] = {"id": "55", "url": "u"}
        import asyncio
        asyncio.run(r._reconcile())
        it = r.reg.items["tg:-1004381765218:10"]
        self.assertEqual(it["anime"], "Nombre Nuevo")
        self.assertEqual(r.reg.folders["Nombre Nuevo"]["id"], "55")
        self.assertEqual(r.fl.borrados, [])

    def test_retirada_con_espera_para_no_pisar_un_reemplazo(self):
        r = runner(
            {"tg:-1004381765218:10": apunte()},
            [S("tg:-1004381765218:77", 77, "Otra Serie", "01 - Otra Serie.mkv", "Otra Serie · Cap 1")],
        )
        import asyncio
        asyncio.run(r._reconcile())
        # primera vez: solo apunta que desaparecio, no borra de Fireload
        it = r.reg.items["tg:-1004381765218:10"]
        self.assertIn("desaparecido_desde", it["telegram"])
        self.assertEqual(r.fl.borrados, [])
        # segunda vez, pasados 8 dias: ahora si se retira
        it["telegram"]["desaparecido_desde"] = (
            (datetime.now(timezone.utc) - timedelta(days=8)).strftime("%Y-%m-%dT%H:%M:%SZ")
        )
        r._reconciled = False
        asyncio.run(r._reconcile())
        self.assertNotIn("tg:-1004381765218:10", r.reg.items)
        self.assertEqual(r.fl.borrados, ["10204779"])


if __name__ == "__main__":
    unittest.main()
