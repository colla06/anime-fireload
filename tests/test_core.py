import unittest
from datetime import datetime, timedelta, timezone

from af.core import (
    anime_from_caption,
    anime_from_filename,
    clave_de_identidad,
    episodio_de,
    is_new_version,
    is_video,
    item_key,
    link_is_dead,
    needs_check,
    needs_renew,
    plan_publish,
    plan_reconciliacion,
)


class S:
    def __init__(self, key, size=10, date="2026-12-01T00:00:00Z", message_id=1, doc_id=0):
        self.key = key
        self.size = size
        self.date = date
        self.message_id = message_id
        self.doc_id = doc_id
        self.anime = ""
        self.filename = "x.mkv"
        self.caption = ""
        self.chat = "me"
        self.topic_id = None


class TestPublicar(unittest.TestCase):
    def test_omite_hechos_y_pone_primero_los_empezados(self):
        src = [S("tg:me:1"), S("tg:me:2"), S("tg:me:3", date="2026-12-02T00:00:00Z", message_id=3)]
        items = {"tg:me:1": {"fireload": {"file_id": "x"}}, "tg:me:2": {"telegram": {}}}
        todo, pending, skipped = plan_publish(src, items, limit=1)
        self.assertEqual([s.key for s in todo], ["tg:me:2"])
        self.assertEqual(pending, 2)
        self.assertEqual(skipped, {})

    def test_salta_los_grandes_sin_ocupar_hueco(self):
        src = [S("tg:me:9", size=10 ** 12), S("tg:me:5", message_id=5)]
        todo, pending, skipped = plan_publish(src, {}, limit=1, max_size=2 ** 31, skipped={})
        self.assertEqual([s.key for s in todo], ["tg:me:5"])
        self.assertEqual(skipped, {"tg:me:9": "grande"})
        self.assertEqual(pending, 1)

    def test_grandes_ya_apuntados_no_se_repiten(self):
        src = [S("tg:me:9", size=10 ** 12)]
        todo, pending, skipped = plan_publish(src, {}, 5, 2 ** 31, {"tg:me:9": "grande"})
        self.assertEqual((todo, pending, skipped), ([], 0, {}))

    def test_clave(self):
        self.assertEqual(item_key(-100123, 7), "tg:-100123:7")
        self.assertEqual(item_key("me", 7), "tg:me:7")

    def test_solo_mkv_de_fhd(self):
        from af.core import es_de_fireload
        self.assertTrue(es_de_fireload("a.mkv", "Anime · Cap 1 · #mkv"))
        self.assertTrue(es_de_fireload("a.mkv", "Anime · Cap 1"))  # viejo sin marca
        self.assertFalse(es_de_fireload("a.mkv", "Anime · Cap 1 · #hdl"))
        self.assertFalse(es_de_fireload("a.mp4", "Anime · Cap 1 · #mkv"))
        self.assertEqual(anime_from_caption("Anime · Cap 1 · #mkv"), "Anime")
        self.assertEqual(anime_from_caption("Anime · #mkv"), "Anime")

    def test_publicar_ignora_lo_que_no_es_fhd_mkv(self):
        s1 = S("tg:me:1")
        s1.filename, s1.caption = "x.mp4", "Anime · Cap 1 · #mkv"
        s2 = S("tg:me:2")
        s2.filename, s2.caption = "x.mkv", "Anime · Cap 1 · #hdl"
        s3 = S("tg:me:3")
        s3.filename, s3.caption = "x.mkv", "Anime · Cap 1 · #mkv"
        todo, pending, _ = plan_publish([s1, s2, s3], {}, 5)
        self.assertEqual([s.key for s in todo], ["tg:me:3"])
        self.assertEqual(pending, 1)

    def test_retitulado_por_pie_nuevo(self):
        from af.core import retitulados
        items = {"tg:me:1": {"anime": "Nombre Viejo", "fireload": {"file_id": "x"}}}
        s = S("tg:me:1")
        s.filename, s.caption = "x.mkv", "Nombre Nuevo · Cap 1 · #mkv"
        self.assertEqual(retitulados(items, [s]), {"tg:me:1": ("Nombre Viejo", "Nombre Nuevo")})
        s.caption = "Nombre viejo · Cap 1 · #mkv"
        self.assertEqual(retitulados(items, [s]), {})


class TestNombreAnime(unittest.TestCase):
    def test_release(self):
        self.assertEqual(
            anime_from_filename("[Ozz30] Isekai Meikyuu de Harem wo - 01 [BD 1080p].mkv"),
            "Isekai Meikyuu de Harem wo",
        )
        self.assertEqual(anime_from_filename("[AySDO]01-Boku no Kokoro no Yabai Yatsu s2[BD 1080 AV1].mkv"), "Boku no Kokoro no Yabai Yatsu s2")
        self.assertEqual(anime_from_filename("01 - El Héroe Del Escudo.mkv"), "El Héroe Del Escudo")
        self.assertEqual(anime_from_filename("Solo.Leveling.S01E05.1080p.mkv"), "Solo Leveling")
        self.assertEqual(anime_from_filename("Dandadan - 01v2.mkv"), "Dandadan")
        self.assertEqual(
            anime_from_filename("[AySDO] 001 - Eyeshield 21 [1080p AV1 - Nookcir DOM] [Dual][AMZN.WEB-DL].mkv"),
            "Eyeshield 21",
        )
        self.assertEqual(anime_from_filename("[TK] Eyeshield 21 - 003 [WEB-DL-1080p].mkv"), "Eyeshield 21")
        self.assertEqual(anime_from_filename("[AySDO] 001 - Mob Psycho 100 [BD 1080].mkv"), "Mob Psycho 100")

    def test_sin_nombre(self):
        self.assertEqual(anime_from_filename("01.mkv"), "Sin clasificar")
        self.assertEqual(anime_from_filename("video.mkv"), "video")

    def test_pie(self):
        self.assertEqual(anime_from_caption("Anime:: Dandadan", "01.mkv"), "Dandadan")
        self.assertEqual(anime_from_caption("Boku no Kokoro no Yabai Yatsu 2 · Cap 13", "x.mkv"), "Boku no Kokoro no Yabai Yatsu 2")
        self.assertEqual(anime_from_caption("Full Metal Panic? Fumoffu\n2003 · 12 capitulos · 24 min", "x.mkv"), "Full Metal Panic? Fumoffu")
        self.assertEqual(anime_from_caption("", "[AySDO]01-Boku no Kokoro no Yabai Yatsu [BD 1080 HVEC].mkv"), "Boku no Kokoro no Yabai Yatsu")
        self.assertEqual(anime_from_caption("https://drive.google.com/xxx", "01.mkv"), "Sin clasificar")
        self.assertEqual(anime_from_caption("[Ozz30] Isekai Meikyuu - 01 [BD].mkv", "x.mkv"), "Isekai Meikyuu")
        self.assertEqual(
            anime_from_caption(
                "[AySDO] 001 - Eyeshield 21 [1080p AV1 - Nookcir DOM] [Dual][AMZN.WEB-DL] · Cap 1 · #mkv",
                "[AySDO] 001 - Eyeshield 21 [1080p AV1 - Nookcir DOM] [Dual][AMZN.WEB-DL].mkv",
            ),
            "Eyeshield 21",
        )

    def test_es_video(self):
        self.assertTrue(is_video("a.MKV"))
        self.assertTrue(is_video("a.mp4"))
        self.assertFalse(is_video("a.avi"))
        self.assertFalse(is_video("T-Drive_FileSystem.db"))


class TestNuevaVersion(unittest.TestCase):
    def setUp(self):
        self.item = {"fireload": {"file_id": "x"}, "telegram": {"doc_id": 111}}

    def test_mismo_doc_id(self):
        self.assertFalse(is_new_version(self.item, S("tg:me:1", doc_id=111)))

    def test_doc_id_distinto_es_version_nueva_aunque_pese_igual(self):
        self.assertTrue(is_new_version(self.item, S("tg:me:1", size=10, doc_id=222)))

    def test_registro_viejo_sin_doc_id_no_dispara(self):
        viejo = {"fireload": {"file_id": "x"}, "telegram": {"message_id": 1}}
        self.assertFalse(is_new_version(viejo, S("tg:me:1", doc_id=222)))

    def test_sin_fireload_no_aplica(self):
        self.assertFalse(is_new_version({"telegram": {"doc_id": 111}}, S("tg:me:1", doc_id=222)))


class TestEnlaces(unittest.TestCase):
    def test_link_is_dead(self):
        self.assertTrue(link_is_dead(404))
        self.assertTrue(link_is_dead(410))
        self.assertFalse(link_is_dead(200))
        self.assertFalse(link_is_dead(302))

    def test_edad(self):
        now = datetime(2026, 12, 15, tzinfo=timezone.utc)
        viejo = (now - timedelta(days=51)).strftime("%Y-%m-%dT%H:%M:%SZ")
        nuevo = (now - timedelta(days=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.assertTrue(needs_renew(viejo, now, 50))
        self.assertFalse(needs_renew(nuevo, now, 50))
        self.assertTrue(needs_renew(None, now, 50))

    def test_revision_diaria(self):
        now = datetime(2026, 12, 15, 12, tzinfo=timezone.utc)
        self.assertTrue(needs_check(None, now))
        self.assertTrue(needs_check("2026-12-14T00:00:00Z", now))
        self.assertFalse(needs_check("2026-12-15T11:00:00Z", now))


class TestCambioDeMensaje(unittest.TestCase):
    """El bot de AySDO reemplaza un archivo borrando su mensaje del canal y subiendo otro."""

    def setUp(self):
        self.viejo = {
            "tg:-1004381765218:10": {
                "anime": "Full Metal Panic? Fumoffu",
                "filename": "[AySDO] 06 - Full metal panic Fumoffu [BD 1080p HVEC].mkv",
                "fireload": {"file_id": "10204779"},
                "telegram": {"chat": -1004381765218, "message_id": 10, "doc_id": 1},
            }
        }

    def test_episodio_en_el_pie_o_en_el_nombre(self):
        self.assertEqual(episodio_de("Boku no Kokoro · Cap 13", "x.mkv"), 13)
        self.assertEqual(episodio_de("", "[AySDO] 06 - Full metal panic Fumoffu [BD].mkv"), 6)
        self.assertEqual(episodio_de("", "Dandadan - 01v2.mkv"), 1)
        self.assertIsNone(episodio_de("Una pelicula", "Pelicula.mkv"))

    def test_clave_identidad_aguanta_otro_nombre_de_archivo(self):
        a = clave_de_identidad("Dandadan", "Dandadan · Cap 5", "[AySDO] 05 - Dandadan [WEBRip].mkv")
        b = clave_de_identidad("Dandadan", "Dandadan · Cap 5", "[AySDO] 05 - Dandadan [BD 1080p].mkv")
        self.assertEqual(a, b)

    def test_el_apunte_pasa_al_mensaje_nuevo(self):
        nuevo = S("tg:-1004381765218:5000", message_id=5000, doc_id=999)
        nuevo.anime = "Full Metal Panic? Fumoffu"
        nuevo.filename = "[AySDO] 06 - Full metal panic Fumoffu [BD 1080p].mkv"
        nuevo.caption = "Full Metal Panic? Fumoffu · Cap 6"
        cambios, retirados = plan_reconciliacion(self.viejo, [nuevo])
        self.assertEqual([c[0] for c in cambios], ["tg:-1004381765218:10"])
        self.assertEqual(cambios[0][1].key, "tg:-1004381765218:5000")
        self.assertEqual(retirados, [])

    def test_si_ya_no_esta_en_el_canal_se_retira(self):
        otro = S("tg:-1004381765218:77", message_id=77, doc_id=7)
        otro.anime = "Otra Serie"
        otro.filename = "01 - Otra Serie.mkv"
        otro.caption = "Otra Serie · Cap 1"
        cambios, retirados = plan_reconciliacion(self.viejo, [otro])
        self.assertEqual(cambios, [])
        self.assertEqual(retirados, ["tg:-1004381765218:10"])

    def test_no_retira_si_hay_duda_con_la_misma_anime(self):
        # Dos mensajes nuevos del mismo capitulo: no se sabe cual es el bueno y no se borra nada.
        uno = S("tg:-1004381765218:5000", message_id=5000, doc_id=1)
        dos = S("tg:-1004381765218:5001", message_id=5001, doc_id=2)
        for s in (uno, dos):
            s.anime = "Full Metal Panic? Fumoffu"
            s.filename = "[AySDO] 06 - Full metal panic Fumoffu.mkv"
            s.caption = "Full Metal Panic? Fumoffu · Cap 6"
        cambios, retirados = plan_reconciliacion(self.viejo, [uno, dos])
        self.assertEqual(cambios, [])
        self.assertEqual(retirados, [])


if __name__ == "__main__":
    unittest.main()
