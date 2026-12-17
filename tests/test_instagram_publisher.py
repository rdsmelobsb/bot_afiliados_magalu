import os
import unittest
from unittest.mock import MagicMock, patch

import instagram_publisher


class TestInstagramPublisher(unittest.TestCase):
    def test_obter_url_publica_foto_e_video_com_backoff(self):
        resp_foto = MagicMock(status_code=200)
        resp_foto.json.return_value = {
            "images": [
                {"height": 1920, "width": 1080, "source": "https://scontent.fbcdn.net/foto_hd.jpg"},
                {"height": 720, "width": 405, "source": "https://scontent.fbcdn.net/foto_sd.jpg"},
            ]
        }
        url_foto = instagram_publisher.obter_url_publica_foto_fb(
            "photo_123", "tok_fb", http_get=MagicMock(return_value=resp_foto)
        )
        self.assertEqual(url_foto, "https://scontent.fbcdn.net/foto_hd.jpg")

        resp_v1 = MagicMock(status_code=200)
        resp_v1.json.return_value = {"id": "vid_123"}
        resp_v2 = MagicMock(status_code=200)
        resp_v2.json.return_value = {"id": "vid_123", "source": "https://video.fbcdn.net/reel.mp4"}
        mock_get_vid = MagicMock(side_effect=[resp_v1, resp_v2])

        url_vid = instagram_publisher.obter_url_publica_video_fb(
            "vid_123", "tok_fb", max_tentativas=3, intervalo=0, http_get=mock_get_vid
        )
        self.assertEqual(url_vid, "https://video.fbcdn.net/reel.mp4")
        self.assertEqual(mock_get_vid.call_count, 2)

    def test_publicar_reel_ig_fluxo_completo_e_polling(self):
        resp_create = MagicMock(status_code=200)
        resp_create.json.return_value = {"id": "creation_99"}
        resp_publish = MagicMock(status_code=200)
        resp_publish.json.return_value = {"id": "ig_media_777"}
        mock_post = MagicMock(side_effect=[resp_create, resp_publish])

        resp_s1 = MagicMock(status_code=200)
        resp_s1.json.return_value = {"status_code": "IN_PROGRESS"}
        resp_s2 = MagicMock(status_code=200)
        resp_s2.json.return_value = {"status_code": "FINISHED"}
        mock_get = MagicMock(side_effect=[resp_s1, resp_s2])

        media_id = instagram_publisher.publicar_reel_ig(
            ig_user_id="178414000001",
            page_token="tok_fb",
            video_url="https://video.fbcdn.net/reel.mp4",
            caption="Oferta testada no radar! Link na Bio.",
            timeout_segundos=10,
            intervalo=0,
            http_get=mock_get,
            http_post=mock_post,
        )
        self.assertEqual(media_id, "ig_media_777")
        self.assertEqual(mock_post.call_count, 2)
        self.assertEqual(mock_get.call_count, 2)

    def test_aguardar_container_ig_aborta_em_error_e_timeout(self):
        resp_err = MagicMock(status_code=200)
        resp_err.json.return_value = {"status_code": "ERROR"}
        mock_get_err = MagicMock(return_value=resp_err)
        self.assertFalse(
            instagram_publisher.aguardar_container_ig(
                "c_err", "tok", timeout_segundos=10, intervalo=0, http_get=mock_get_err
            )
        )
        self.assertEqual(mock_get_err.call_count, 1)

        resp_prog = MagicMock(status_code=200)
        resp_prog.json.return_value = {"status_code": "IN_PROGRESS"}
        self.assertFalse(
            instagram_publisher.aguardar_container_ig(
                "c_slow", "tok", timeout_segundos=0, intervalo=0, http_get=MagicMock(return_value=resp_prog)
            )
        )

    def test_publicar_story_e_feed_ig_e_erro_permissao_isolado(self):
        resp_ok_c = MagicMock(status_code=200)
        resp_ok_c.json.return_value = {"id": "c_story"}
        resp_ok_p = MagicMock(status_code=200)
        resp_ok_p.json.return_value = {"id": "ig_story_1"}
        resp_st1 = MagicMock(status_code=200)
        resp_st1.json.return_value = {"status_code": "IN_PROGRESS"}
        resp_st2 = MagicMock(status_code=200)
        resp_st2.json.return_value = {"status_code": "FINISHED"}
        mock_get_story = MagicMock(side_effect=[resp_st1, resp_st2])
        mid = instagram_publisher.publicar_story_ig(
            "178414000001",
            "tok_fb",
            "https://scontent.fbcdn.net/story.jpg",
            intervalo=0,
            http_get=mock_get_story,
            http_post=MagicMock(side_effect=[resp_ok_c, resp_ok_p]),
        )
        self.assertEqual(mid, "ig_story_1")
        self.assertEqual(mock_get_story.call_count, 2)

        resp_403 = MagicMock(status_code=403, text='{"error":{"message":"Missing instagram_content_publish"}}')
        mid_fail = instagram_publisher.publicar_foto_feed_ig(
            "178414000001",
            "tok_fb",
            "https://scontent.fbcdn.net/feed.jpg",
            "Legenda limpa",
            http_post=MagicMock(return_value=resp_403),
        )
        self.assertIsNone(mid_fail)

    def test_formatar_legenda_ig_sem_urls_e_com_cta_bio_telegram(self):
        op = {
            "sku_selecionado": "AMZ_B0HC8SHWS3",
            "nome_produto": "Controle DualSense PS5",
            "loja": "Amazon Brasil",
            "preco_atual": 349.9,
            "percentual_desconto": 20.0,
            "menor_preco_historico": True,
            "preco_medio_historico": 420.0,
            "url_afiliado": "https://www.amazon.com.br/dp/B0HC8SHWS3?tag=rdsmelobsb-20",
            "copy_venda": {
                "titulo": "Controle DualSense PS5",
                "corpo": "Veja em https://www.amazon.com.br/dp/B0HC8SHWS3 — queda real.",
                "cta": "Garanta agora!",
            },
        }
        legenda = instagram_publisher.formatar_legenda_ig(op, preco_antigo=439.9)
        self.assertNotIn("https://", legenda)
        self.assertNotIn("http://", legenda)
        self.assertIn("Link na Bio", legenda)
        self.assertIn("@promosgeektech", legenda)
        self.assertIn("MENOR PREÇO", legenda)
        primeira_linha = legenda.splitlines()[0]
        self.assertTrue(primeira_linha.startswith("📉 MENOR PREÇO REGISTRADO: Controle DualSense PS5"))
        self.assertIn("#SetupGamer", legenda)

        op_eco = {
            "nome_produto": "Mouse Gamer G305",
            "loja": "Mercado Livre",
            "preco_atual": 199.90,
            "percentual_desconto": 28.0,
            "menor_preco_historico": False,
            "preco_medio_historico": 279.90,
            "copy_venda": {"titulo": "Mouse Gamer G305", "corpo": "Sensor HERO.", "cta": "Garanta agora!"},
        }
        legenda_eco = instagram_publisher.formatar_legenda_ig(op_eco, preco_antigo=279.90)
        self.assertTrue(legenda_eco.splitlines()[0].startswith("🔥 Economize R$ 80: Mouse Gamer G305"))
        self.assertNotIn("MENOR PREÇO", legenda_eco)

    def test_workflow_expoe_ig_user_id_e_flags(self):
        from pathlib import Path
        wf_path = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "alpha-profit-bot.yml"
        conteudo = wf_path.read_text(encoding="utf-8")
        self.assertIn("IG_ENABLED: 'true'", conteudo)
        self.assertIn("IG_USER_ID: ${{ secrets.IG_USER_ID }}", conteudo)
        self.assertIn("IG_REELS_ENABLED: 'true'", conteudo)
        self.assertIn("IG_STORIES_ENABLED: 'true'", conteudo)
        self.assertIn("IG_CAROUSEL_ENABLED: 'true'", conteudo)
        self.assertIn("IG_EDITORIAL_REEL_SHARE_TO_FEED: 'false'", conteudo)
        self.assertIn("REEL_LIGHT_ALTERNATION: 'true'", conteudo)

    def test_publicar_reel_ig_resumable_envia_binario_e_publica(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            mp4_path = os.path.join(tmp, "reel.mp4")
            with open(mp4_path, "wb") as f:
                f.write(b"\x00\x00\x00\x18ftypmp42FAKEVIDEO")

            r_init = MagicMock(status_code=200)
            r_init.json.return_value = {
                "id": "179123456",
                "uri": "https://rupload.facebook.com/ig-api-upload/v21.0/179123456",
            }
            r_up = MagicMock(status_code=200)
            r_pub = MagicMock(status_code=200)
            r_pub.json.return_value = {"id": "ig_reel_resumable_1"}
            mock_post = MagicMock(side_effect=[r_init, r_up, r_pub])

            r_st = MagicMock(status_code=200)
            r_st.json.return_value = {"status_code": "FINISHED", "status": "Finished"}
            mock_get = MagicMock(return_value=r_st)

            mid = instagram_publisher.publicar_reel_ig_resumable(
                ig_user_id="178414000001",
                page_token="tok_fb",
                mp4_path=mp4_path,
                caption="Reel teste sem URL!",
                intervalo=0,
                http_get=mock_get,
                http_post=mock_post,
            )
            self.assertEqual(mid, "ig_reel_resumable_1")
            self.assertEqual(mock_post.call_count, 3)
            self.assertEqual(
                mock_post.call_args_list[1].args[0],
                "https://rupload.facebook.com/ig-api-upload/v21.0/179123456",
            )
            headers_up = mock_post.call_args_list[1].kwargs.get("headers") or {}
            self.assertEqual(headers_up.get("Authorization"), "OAuth tok_fb")
            self.assertEqual(headers_up.get("offset"), "0")
            self.assertEqual(headers_up.get("file_size"), str(os.path.getsize(mp4_path)))
            self.assertNotIn("Content-Type", headers_up)

    def test_publicar_reel_ig_resumable_faz_retry_apos_processing_failed_error(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            mp4_path = os.path.join(tmp, "reel.mp4")
            with open(mp4_path, "wb") as f:
                f.write(b"\x00\x00\x00\x18ftypmp42FAKEVIDEO")

            r_init1 = MagicMock(status_code=200)
            r_init1.json.return_value = {
                "id": "179000001",
                "uri": "https://rupload.facebook.com/ig-api-upload/v21.0/179000001",
            }
            r_up_fail = MagicMock(
                status_code=400,
                text='{"debug_info":{"retriable":false,"type":"ProcessingFailedError","message":"Request processing failed"}}',
            )
            r_init2 = MagicMock(status_code=200)
            r_init2.json.return_value = {
                "id": "179000002",
                "uri": "https://rupload.facebook.com/ig-api-upload/v21.0/179000002",
            }
            r_up_ok = MagicMock(status_code=200)
            r_pub_ok = MagicMock(status_code=200)
            r_pub_ok.json.return_value = {"id": "ig_reel_retry_ok"}
            mock_post = MagicMock(side_effect=[r_init1, r_up_fail, r_init2, r_up_ok, r_pub_ok])

            r_st = MagicMock(status_code=200)
            r_st.json.return_value = {"status_code": "FINISHED", "status": "Finished"}
            mock_get = MagicMock(return_value=r_st)

            mid = instagram_publisher.publicar_reel_ig_resumable(
                ig_user_id="178414000001",
                page_token="tok_fb",
                mp4_path=mp4_path,
                caption="Reel com retry após ProcessingFailedError",
                intervalo=0,
                intervalo_retry=0,
                max_tentativas=2,
                http_get=mock_get,
                http_post=mock_post,
            )
            self.assertEqual(mid, "ig_reel_retry_ok")
            self.assertEqual(mock_post.call_count, 5)

    def test_reel_envia_thumb_offset_cover_url_e_share_to_feed_false(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            mp4_path = os.path.join(tmp, "reel_ed.mp4")
            with open(mp4_path, "wb") as f:
                f.write(b"\x00\x00\x00\x18ftypmp42FAKEVIDEO")

            r_init = MagicMock(status_code=200)
            r_init.json.return_value = {"id": "179555", "uri": "https://rupload.facebook.com/ig-api-upload/v21.0/179555"}
            r_up = MagicMock(status_code=200)
            r_pub = MagicMock(status_code=200)
            r_pub.json.return_value = {"id": "ig_reel_ed_1"}
            mock_post = MagicMock(side_effect=[r_init, r_up, r_pub])
            r_st = MagicMock(status_code=200)
            r_st.json.return_value = {"status_code": "FINISHED"}

            mid = instagram_publisher.publicar_reel_ig_resumable(
                ig_user_id="178414000001",
                page_token="tok_fb",
                mp4_path=mp4_path,
                caption="Giro Gamestore editorial",
                intervalo=0,
                thumb_offset=1200,
                share_to_feed=False,
                http_get=MagicMock(return_value=r_st),
                http_post=mock_post,
            )
            self.assertEqual(mid, "ig_reel_ed_1")
            init_data = mock_post.call_args_list[0].kwargs.get("data") or {}
            self.assertEqual(init_data.get("thumb_offset"), "1200")
            self.assertEqual(init_data.get("share_to_feed"), "false")
            self.assertNotIn("cover_url", init_data)

    def test_publicar_carrossel_ig_e_legenda_limpa(self):
        ofertas = [
            ({"nome_produto": "SSD NVMe 1TB", "loja": "Mercado Livre", "preco_atual": 349.9, "menor_preco_historico": True}, b"x", 489.9, "https://ml.test/1"),
            ({"nome_produto": "Headset Gamer", "loja": "Magalu", "preco_atual": 289.9, "menor_preco_historico": False}, b"x", 369.9, "https://magalu.test/2"),
            ({"nome_produto": "DualSense PS5", "loja": "Amazon Brasil", "preco_atual": 369.0, "menor_preco_historico": True}, b"x", 459.0, "https://amz.test/3"),
        ]
        legenda = instagram_publisher.formatar_legenda_carrossel_ig(ofertas)
        self.assertNotIn("https://", legenda)
        self.assertIn("RADAR DE PREÇOS", legenda)
        self.assertIn("Link na Bio", legenda)
        self.assertIn("@promosgeektech", legenda)

        r_c1 = MagicMock(status_code=200)
        r_c1.json.return_value = {"id": "child_1"}
        r_c2 = MagicMock(status_code=200)
        r_c2.json.return_value = {"id": "child_2"}
        r_par = MagicMock(status_code=200)
        r_par.json.return_value = {"id": "parent_car_1"}
        r_pub = MagicMock(status_code=200)
        r_pub.json.return_value = {"id": "ig_car_published_1"}
        mock_post = MagicMock(side_effect=[r_c1, r_c2, r_par, r_pub])

        r_ok = MagicMock(status_code=200)
        r_ok.json.return_value = {"status_code": "FINISHED"}

        cid = instagram_publisher.publicar_carrossel_ig(
            ig_user_id="178414000001",
            page_token="tok_fb",
            image_urls=["https://cdn.meta/s1.jpg", "https://cdn.meta/s2.jpg"],
            caption=legenda,
            intervalo=0,
            http_get=MagicMock(return_value=r_ok),
            http_post=mock_post,
        )
        self.assertEqual(cid, "ig_car_published_1")
        parent_data = mock_post.call_args_list[2].kwargs.get("data") or {}
        self.assertEqual(parent_data.get("media_type"), "CAROUSEL")
        self.assertEqual(parent_data.get("children"), "child_1,child_2")

    def test_legendas_ig_bloqueiam_economia_irrisoria_abaixo_de_5_porcento(self):
        op_irrisoria = {
            "nome_produto": "iPhone 17 256GB",
            "loja": "Amazon Brasil",
            "preco_atual": 6221.00,
            "preco_medio_historico": 6266.90,
            "percentual_desconto": 0.0,
            "menor_preco_historico": False,
            "copy_venda": {"titulo": "iPhone 17 256GB", "corpo": "Estoque verificado.", "cta": "Link na bio"},
        }
        leg_reel = instagram_publisher.formatar_legenda_ig(op_irrisoria, preco_antigo=6266.90)
        self.assertNotIn("Economize R$ 4", leg_reel)
        self.assertNotIn("De: R$ 6266.90", leg_reel)

        op_real = {
            "nome_produto": "SSD NVMe 1TB",
            "loja": "Mercado Livre",
            "preco_atual": 349.90,
            "preco_medio_historico": 489.90,
            "percentual_desconto": 28.6,
            "menor_preco_historico": False,
            "copy_venda": {"titulo": "SSD NVMe 1TB 28% OFF", "corpo": "Queda real.", "cta": "Link na bio"},
        }
        leg_real = instagram_publisher.formatar_legenda_ig(op_real, preco_antigo=489.90)
        self.assertIn("Economize R$ 140", leg_real)

        leg_car = instagram_publisher.formatar_legenda_carrossel_ig([
            (op_irrisoria, b"x", 6266.90, "https://amz.test/ip17"),
            (op_real, b"x", 489.90, "https://ml.test/ssd"),
        ])
        self.assertNotIn("economia de R$ 4", leg_car)
        self.assertIn("economia de R$ 140", leg_car)


if __name__ == "__main__":
    unittest.main()
