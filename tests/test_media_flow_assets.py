from io import BytesIO
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import media_generator  # noqa: E402


class TestMediaFlowAssets(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.bg_dir = os.path.join(self.tmp_dir.name, "backgrounds")
        self.outro_dir = os.path.join(self.tmp_dir.name, "outros")
        os.makedirs(self.bg_dir, exist_ok=True)
        os.makedirs(self.outro_dir, exist_ok=True)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _criar_jpeg_bytes(self, size=(400, 400)):
        im = Image.new("RGB", size, (25, 140, 210))
        buf = BytesIO()
        im.save(buf, format="JPEG")
        return buf.getvalue()

    def test_pastas_vazias_e_feature_flags_desligadas_fazem_fallback_limpo(self):
        # 1. Apenas .gitkeep nas pastas -> retorna None sem erros
        with open(os.path.join(self.bg_dir, ".gitkeep"), "w", encoding="utf-8") as f:
            f.write("")
        with open(os.path.join(self.outro_dir, ".gitkeep"), "w", encoding="utf-8") as f:
            f.write("")

        self.assertIsNone(media_generator.selecionar_broll_fundo(self.bg_dir))
        self.assertIsNone(media_generator.selecionar_outro_gamestore(self.outro_dir))

        reel_in = os.path.join(self.tmp_dir.name, "reel_sem_outro.mp4")
        with open(reel_in, "wb") as f_mp4:
            f_mp4.write(b"0" * 60000)

        with patch.object(media_generator, "ASSETS_OUTROS_DIR", self.outro_dir):
            with patch.object(media_generator.subprocess, "run", side_effect=AssertionError("Não deveria chamar FFmpeg")):
                res = media_generator.anexar_outro_gamestore(reel_in)
        self.assertEqual(res, reel_in)

        # 2. Com .mp4 presente mas flags desligadas -> também ignora
        with open(os.path.join(self.bg_dir, "bg_cyber_01.mp4"), "wb") as f:
            f.write(b"1" * 1024)
        with open(os.path.join(self.outro_dir, "outro_gamestore.mp4"), "wb") as f:
            f.write(b"1" * 1024)

        with patch.dict(os.environ, {"REEL_BROLL_ENABLED": "false", "REEL_OUTRO_ENABLED": "false"}, clear=False):
            self.assertIsNone(media_generator.selecionar_broll_fundo(self.bg_dir))
            self.assertIsNone(media_generator.selecionar_outro_gamestore(self.outro_dir))

        # 3. HyperFrames com pastas vazias não injeta <video id="broll-bg">
        op = {
            "nome_produto": "Headset Gamer Sem Fio",
            "loja": "Magalu",
            "preco_atual": 299.90,
            "percentual_desconto": 25.0,
            "menor_preco_historico": True,
            "url_afiliado": "https://magalu.test/headset",
        }
        mp4_out = os.path.join(self.tmp_dir.name, "reel_vazio.mp4")

        def fake_hf_run(cmd, cwd=None, capture_output=True, text=True, timeout=240):
            with open(mp4_out, "wb") as f_out:
                f_out.write(b"0" * 60000)

            class Res:
                returncode = 0
                stdout = "ok"
                stderr = ""

            return Res()

        empty_bg = os.path.join(self.tmp_dir.name, "empty_bg")
        empty_outro = os.path.join(self.tmp_dir.name, "empty_outro")
        os.makedirs(empty_bg, exist_ok=True)
        os.makedirs(empty_outro, exist_ok=True)

        with patch.object(media_generator, "OUTPUT_DIR", self.tmp_dir.name):
            with patch.object(media_generator, "ASSETS_BACKGROUNDS_DIR", empty_bg):
                with patch.object(media_generator, "ASSETS_OUTROS_DIR", empty_outro):
                    with patch.dict(os.environ, {"REEL_BROLL_ENABLED": "true", "REEL_OUTRO_ENABLED": "true"}, clear=False):
                        with patch.object(media_generator.shutil, "which", side_effect=lambda b: "hyperframes" if "hyperframes" in b else None):
                            with patch.object(media_generator.subprocess, "run", side_effect=fake_hf_run):
                                res_hf = media_generator.gerar_video_reel_hyperframes(
                                    op, img_bytes=self._criar_jpeg_bytes(), arquivo_saida=mp4_out
                                )

        self.assertEqual(res_hf, mp4_out)
        with open(os.path.join(self.tmp_dir.name, "hf_job", "index.html"), "r", encoding="utf-8") as f_html:
            html_txt = f_html.read()
        self.assertNotIn('id="broll-bg"', html_txt)
        self.assertIn("MENOR PREÇO REGISTRADO", html_txt)

    def test_descoberta_broll_outro_e_flags_ffmpeg_scrim_concat(self):
        bg_file = os.path.join(self.bg_dir, "bg_cyber_01.mp4")
        outro_pref = os.path.join(self.outro_dir, "outro_gamestore.mp4")
        outro_sec = os.path.join(self.outro_dir, "aaa_outro_extra.mp4")
        for p in (bg_file, outro_pref, outro_sec):
            with open(p, "wb") as f:
                f.write(b"mp4data" * 500)

        with patch.dict(os.environ, {"REEL_BROLL_ENABLED": "true", "REEL_OUTRO_ENABLED": "true"}, clear=False):
            self.assertEqual(media_generator.selecionar_broll_fundo(self.bg_dir), bg_file)
            # Prioriza outro_gamestore.mp4 mesmo havendo aaa_outro_extra.mp4 antes na ordem alfabética
            self.assertEqual(media_generator.selecionar_outro_gamestore(self.outro_dir), outro_pref)

        # 1. preparar_broll_fundo_mp4 valida loop, 1080x1920, 30fps, scrim 0.60 e -an
        broll_norm = os.path.join(self.tmp_dir.name, "broll_norm.mp4")
        cmds_broll = []

        def fake_ffmpeg_broll(cmd, capture_output=True, text=True, timeout=120):
            cmds_broll.append(cmd)
            with open(cmd[-1], "wb") as f_out:
                f_out.write(b"0" * 20000)

            class Res:
                returncode = 0
                stderr = ""

            return Res()

        with patch.object(media_generator.shutil, "which", return_value="ffmpeg"):
            with patch.object(media_generator.subprocess, "run", side_effect=fake_ffmpeg_broll):
                out_b = media_generator.preparar_broll_fundo_mp4(bg_file, 11.5, broll_norm)

        self.assertEqual(out_b, broll_norm)
        cmd_b = " ".join(cmds_broll[0])
        self.assertIn("-stream_loop -1", cmd_b)
        self.assertIn("-t 11.50", cmd_b)
        self.assertIn("scale=1080:1920", cmd_b)
        self.assertIn("crop=1080:1920", cmd_b)
        self.assertIn("fps=30", cmd_b)
        self.assertIn("black@0.28", cmd_b)
        self.assertIn("yuv420p", cmd_b)
        self.assertIn("-an", cmd_b)

        # 2. anexar_outro_gamestore com áudio ausente no Outro -> injeta anullsrc + concat + drawtext CTA
        reel_in = os.path.join(self.tmp_dir.name, "reel_principal.mp4")
        with open(reel_in, "wb") as f:
            f.write(b"reel" * 5000)

        cmds_concat = []

        def fake_ffmpeg_concat(cmd, capture_output=True, text=True, timeout=180):
            cmds_concat.append(cmd)
            with open(cmd[-1], "wb") as f_out:
                f_out.write(b"concat" * 5000)

            class Res:
                returncode = 0
                stderr = ""

            return Res()

        with patch.object(media_generator.shutil, "which", return_value="ffmpeg"):
            with patch.object(media_generator, "_video_tem_audio", side_effect=[True, False]):
                with patch.object(media_generator, "_obter_duracao_audio", side_effect=[10.0, 2.0]):
                    with patch.object(media_generator.subprocess, "run", side_effect=fake_ffmpeg_concat):
                        res_sem_audio = media_generator.anexar_outro_gamestore(reel_in, outro_path=outro_pref)

        self.assertEqual(res_sem_audio, reel_in)
        cmd_c1 = " ".join(cmds_concat[0])
        self.assertIn("anullsrc=channel_layout=stereo:sample_rate=48000", cmd_c1)
        self.assertIn("concat=n=2:v=1:a=1[vout][aout]", cmd_c1)
        self.assertIn("-use_editlist 0", cmd_c1)
        self.assertIn("-flags +cgop", cmd_c1)
        self.assertIn("-b:a 160k", cmd_c1)
        self.assertIn("-shortest", cmd_c1)
        self.assertIn("y=1290", cmd_c1)
        self.assertIn("SIGA @PROMOSGEEKTECH", cmd_c1)

        # 3. anexar_outro_gamestore com áudio presente em ambos -> NÃO injeta anullsrc
        cmds_concat.clear()
        with patch.object(media_generator.shutil, "which", return_value="ffmpeg"):
            with patch.object(media_generator, "_video_tem_audio", side_effect=[True, True]):
                with patch.object(media_generator, "_obter_duracao_audio", side_effect=[10.0, 2.0]):
                    with patch.object(media_generator.subprocess, "run", side_effect=fake_ffmpeg_concat):
                        res_com_audio = media_generator.anexar_outro_gamestore(reel_in, outro_path=outro_pref)

        self.assertEqual(res_com_audio, reel_in)
        cmd_c2 = " ".join(cmds_concat[0])
        self.assertNotIn("anullsrc", cmd_c2)
        self.assertIn("concat=n=2:v=1:a=1[vout][aout]", cmd_c2)

    def test_hyperframes_oferta_com_broll_outro_e_workflow_flags(self):
        bg_file = os.path.join(self.bg_dir, "bg_cyber_01.mp4")
        outro_file = os.path.join(self.outro_dir, "outro_gamestore.mp4")
        for p in (bg_file, outro_file):
            with open(p, "wb") as f:
                f.write(b"mp4data" * 500)

        op = {
            "nome_produto": "SSD NVMe 1TB",
            "loja": "Mercado Livre",
            "preco_atual": 349.90,
            "percentual_desconto": 30.0,
            "menor_preco_historico": False,
            "url_afiliado": "https://mercadolivre.com.br/p/MLB1",
        }
        mp4_out = os.path.join(self.tmp_dir.name, "reel_com_broll.mp4")
        chamadas_outro = []

        def fake_hf_run(cmd, cwd=None, capture_output=True, text=True, timeout=240):
            with open(mp4_out, "wb") as f_out:
                f_out.write(b"0" * 60000)

            class Res:
                returncode = 0
                stdout = "ok"
                stderr = ""

            return Res()

        def _fake_prep(src, dur, dst):
            Path(dst).write_bytes(b"broll")
            return dst

        with patch.object(media_generator, "OUTPUT_DIR", self.tmp_dir.name):
            with patch.object(media_generator, "ASSETS_BACKGROUNDS_DIR", self.bg_dir):
                with patch.object(media_generator, "ASSETS_OUTROS_DIR", self.outro_dir):
                    with patch.object(media_generator, "preparar_broll_fundo_mp4", side_effect=_fake_prep):
                        with patch.object(
                            media_generator,
                            "anexar_outro_gamestore",
                            side_effect=lambda p: chamadas_outro.append(p) or p,
                        ):
                            with patch.object(
                                media_generator.shutil,
                                "which",
                                side_effect=lambda b: "hyperframes" if "hyperframes" in b else None,
                            ):
                                with patch.object(media_generator.subprocess, "run", side_effect=fake_hf_run):
                                    res_hf = media_generator.gerar_video_reel_hyperframes(
                                        op, img_bytes=self._criar_jpeg_bytes(), arquivo_saida=mp4_out
                                    )

                                    mp4_ed = os.path.join(self.tmp_dir.name, "reel_editorial_outro.mp4")

                                    def fake_hf_ed(cmd, cwd=None, capture_output=True, text=True, timeout=240):
                                        Path(mp4_ed).write_bytes(b"0" * 60000)

                                        class ResEd:
                                            returncode = 0
                                            stdout = "ok"
                                            stderr = ""

                                        return ResEd()

                                    with patch.object(media_generator.subprocess, "run", side_effect=fake_hf_ed):
                                        with patch.object(media_generator, "gerar_locucao_texto_ptbr", return_value=None):
                                            res_ed = media_generator.gerar_reel_editorial_rss(
                                                headline_card="RTX 5070 entra em queda real no Brasil",
                                                destaque_card="RTX 5070",
                                                tag_categoria="HARDWARE",
                                                fonte="Adrenaline",
                                                roteiro_reel="Placa de vídeo cai de preço nesta semana.",
                                                img_bytes=self._criar_jpeg_bytes(),
                                                arquivo_saida=mp4_ed,
                                            )

        self.assertEqual(res_hf, mp4_out)
        self.assertEqual(res_ed, mp4_ed)
        self.assertEqual(chamadas_outro, [mp4_out, mp4_ed])
        with open(os.path.join(self.tmp_dir.name, "hf_job", "index.html"), "r", encoding="utf-8") as f_html:
            html_txt = f_html.read()
        self.assertIn('id="broll-bg"', html_txt)
        self.assertIn("./assets/broll_bg.mp4", html_txt)

        # Verifica env vars no workflow e arquivos .gitkeep/.md em assets/
        root_dir = Path(__file__).resolve().parent.parent
        wf_txt = (root_dir / ".github" / "workflows" / "alpha-profit-bot.yml").read_text(encoding="utf-8")
        self.assertIn("REEL_BROLL_ENABLED: 'true'", wf_txt)
        self.assertIn("REEL_OUTRO_ENABLED: 'true'", wf_txt)
        self.assertTrue((root_dir / "assets" / "backgrounds" / ".gitkeep").exists())
        self.assertTrue((root_dir / "assets" / "outros" / ".gitkeep").exists())
        self.assertTrue((root_dir / "assets" / "PROMPTS_GOOGLE_FLOW.md").exists())

    def test_reels_2_0_roteiro_conciso_veracidade_e_cta_universal(self):
        op_min = {
            "nome_produto": "Headset Gamer Sem Fio HyperX Cloud Alpha Wireless Edição Especial",
            "preco_atual": 499.90,
            "preco_medio_historico": 699.90,
            "percentual_desconto": 29.0,
            "menor_preco_historico": True,
        }
        roteiro_min = media_generator.montar_roteiro_locucao_oferta(op_min, preco_antigo=699.90)
        self.assertTrue(roteiro_min.startswith("Menor preço registrado!"))
        self.assertIn("Economia de 200 reais!", roteiro_min)
        self.assertIn("Link na bio ou no primeiro comentário.", roteiro_min)
        self.assertIn("@promosgeektech".replace("@", ""), roteiro_min.lower())
        self.assertNotIn("Edição Especial", roteiro_min)  # limitado a 42 chars

        op_sem_min = {
            "nome_produto": "Mouse Gamer Logitech G305",
            "preco_atual": 199.90,
            "preco_medio_historico": 279.90,
            "percentual_desconto": 28.0,
            "menor_preco_historico": False,
        }
        roteiro_eco = media_generator.montar_roteiro_locucao_oferta(op_sem_min, preco_antigo=279.90)
        self.assertTrue(roteiro_eco.startswith("Economize 80 reais agora!"))
        self.assertNotIn("menor preço", roteiro_eco.lower())
        self.assertNotIn("mínima", roteiro_eco.lower())

        # Verifica CTA universal no HTML HyperFrames
        mp4_out = os.path.join(self.tmp_dir.name, "reel_cta.mp4")

        def fake_hf(cmd, cwd=None, capture_output=True, text=True, timeout=240):
            Path(mp4_out).write_bytes(b"0" * 60000)

            class Res:
                returncode = 0
                stdout = "ok"
                stderr = ""

            return Res()

        with patch.object(media_generator, "OUTPUT_DIR", self.tmp_dir.name):
            with patch.object(media_generator, "ASSETS_BACKGROUNDS_DIR", self.bg_dir):
                with patch.object(media_generator, "ASSETS_OUTROS_DIR", self.outro_dir):
                    with patch.object(
                        media_generator.shutil,
                        "which",
                        side_effect=lambda b: "hyperframes" if "hyperframes" in b else None,
                    ):
                        with patch.object(media_generator.subprocess, "run", side_effect=fake_hf):
                            media_generator.gerar_video_reel_hyperframes(
                                op_min, img_bytes=self._criar_jpeg_bytes(), arquivo_saida=mp4_out
                            )
        html_txt = Path(os.path.join(self.tmp_dir.name, "hf_job", "index.html")).read_text(encoding="utf-8")
        self.assertIn("LINK NA BIO OU 1º COMENTÁRIO", html_txt)
        # Frame 0 deve nascer 100% visível (sem opacity: 0 em #product-stage ou #headline)
        self.assertNotIn("opacity: 0", html_txt)

    def test_grid_multissuperficie_light_carrossel_e_destaques(self):
        # 1. Paletas distintas por loja + variante light + mínima 180D
        t_ml = media_generator._resolver_tema_loja({"loja": "Mercado Livre"})
        t_mag = media_generator._resolver_tema_loja({"loja": "Magalu"})
        t_amz = media_generator._resolver_tema_loja({"loja": "Amazon Brasil"})
        t_min = media_generator._resolver_tema_loja({"loja": "Mercado Livre", "menor_preco_historico": True})
        t_light = media_generator._resolver_tema_loja({"loja": "Magalu"}, variante="light")

        self.assertNotEqual(t_ml["bg_top_hex"], t_mag["bg_top_hex"])
        self.assertNotEqual(t_ml["bg_top_hex"], t_amz["bg_top_hex"])
        self.assertNotEqual(t_ml["bg_top_hex"], t_min["bg_top_hex"])
        self.assertTrue(t_light["is_light"])
        self.assertEqual(t_light["bg_top_hex"], "#F4F6FA")

        # 2. Alternância por horário (10h BRT -> light; 15h/20h -> dark)
        from datetime import datetime, timedelta, timezone
        tz_brt = timezone(timedelta(hours=-3))
        with patch.dict(os.environ, {"REEL_LIGHT_ALTERNATION": "true"}, clear=False):
            self.assertEqual(
                media_generator.escolher_variante_visual_rodada(datetime(2026, 12, 3, 10, 0, tzinfo=tz_brt)),
                "light",
            )
            self.assertEqual(
                media_generator.escolher_variante_visual_rodada(datetime(2026, 12, 3, 15, 0, tzinfo=tz_brt)),
                "dark",
            )

        # 3. Carrossel Light 4:5 (Capa + 3 ofertas + CTA = 5 slides 1080x1350)
        img_b = self._criar_jpeg_bytes((500, 500))
        itens = [
            ({"nome_produto": "SSD NVMe 1TB Kingston", "loja": "Mercado Livre", "preco_atual": 349.9, "percentual_desconto": 28, "menor_preco_historico": True}, img_b, 489.9, "https://ml.test/1"),
            ({"nome_produto": "Headset Gamer Sem Fio", "loja": "Magalu", "preco_atual": 289.9, "percentual_desconto": 22, "menor_preco_historico": False}, img_b, 379.9, "https://magalu.test/2"),
            ({"nome_produto": "Controle DualSense PS5", "loja": "Amazon Brasil", "preco_atual": 369.0, "percentual_desconto": 19, "menor_preco_historico": True}, img_b, 459.0, "https://amz.test/3"),
        ]
        car_dir = os.path.join(self.tmp_dir.name, "carrossel")
        slides = media_generator.gerar_carrossel_radar_dia(itens, data_label="03/12", output_dir=car_dir)
        self.assertEqual(len(slides), 5)
        for sp in slides:
            self.assertTrue(os.path.exists(sp))
            with Image.open(sp) as im_s:
                self.assertEqual(im_s.size, (1080, 1350))

        # Valida que o fundo da capa e do slide 2 são claros (pixel de canto superior-esquerdo abaixo da barra)
        with Image.open(slides[0]) as im_capa:
            r, g, b = im_capa.getpixel((20, 40))
            self.assertGreater((r + g + b) / 3.0, 220.0)
        with Image.open(slides[1]) as im_o1:
            r, g, b = im_o1.getpixel((20, 40))
            self.assertGreater((r + g + b) / 3.0, 220.0)

        # 4. Capas de Destaques (4 imagens 1080x1920)
        dest_dir = os.path.join(self.tmp_dir.name, "destaques")
        destaques = media_generator.gerar_capas_destaques_perfil(output_dir=dest_dir)
        self.assertEqual(len(destaques), 4)
        for dp in destaques:
            with Image.open(dp) as im_d:
                self.assertEqual(im_d.size, (1080, 1920))

        # 5. Fallback ffmpeg não injeta fade-in preto no frame 0
        card_9x16 = media_generator.gerar_card_vertical_9x16(
            itens[0][0], img_bytes=img_b, preco_antigo=489.9, modo="reel",
            arquivo_saida=os.path.join(self.tmp_dir.name, "card_light.jpg"),
            variante="light",
        )
        self.assertTrue(os.path.exists(card_9x16))
        cmds_fb = []

        def fake_ff_reel(cmd, capture_output=True, text=True, timeout=120):
            cmds_fb.append(" ".join(cmd))
            Path(cmd[-1]).write_bytes(b"0" * 20000)

            class Res:
                returncode = 0
                stderr = ""

            return Res()

        with patch.object(media_generator.shutil, "which", return_value="ffmpeg"):
            with patch.object(media_generator.subprocess, "run", side_effect=fake_ff_reel):
                media_generator.gerar_video_reel_mp4(
                    card_9x16,
                    arquivo_saida=os.path.join(self.tmp_dir.name, "reel_fb.mp4"),
                    aplicar_outro=False,
                )
        self.assertTrue(cmds_fb)
        self.assertNotIn("fade=t=in:st=0", cmds_fb[0])

    def test_carrossel_autofit_sem_vazamento_e_economia_irrisoria(self):
        from PIL import ImageDraw

        # 1. Helper de economia relevante barra 0,73% em produto de R$ 6k e libera descontos reais
        ok_irrisorio, eco_i, pct_i = media_generator.economia_eh_relevante(6221.0, 6266.90)
        self.assertFalse(ok_irrisorio)
        self.assertAlmostEqual(eco_i, 45.90, places=2)
        self.assertLess(pct_i, 1.0)

        ok_real, eco_r, pct_r = media_generator.economia_eh_relevante(120.0, 250.0)
        self.assertTrue(ok_real)
        self.assertGreaterEqual(pct_r, 50.0)

        ok_barato, _, pct_b = media_generator.economia_eh_relevante(98.0, 110.0)
        self.assertTrue(ok_barato)
        self.assertGreaterEqual(pct_b, 10.0)

        # 2. Auto-fit garante largura <= max_width mesmo simulando fonte Linux 1.25x mais larga
        probe_img = Image.new("RGB", (1080, 1350), (244, 246, 250))
        probe_draw = ImageDraw.Draw(probe_img)
        orig_textbbox = probe_draw.textbbox

        def wide_textbbox(xy, text, font=None, *args, **kwargs):
            bb = orig_textbbox(xy, text, font=font, *args, **kwargs)
            w_orig = bb[2] - bb[0]
            return (bb[0], bb[1], bb[0] + int(w_orig * 1.25), bb[3])

        probe_draw.textbbox = wide_textbbox
        f_fit, tw_fit, _ = media_generator._ajustar_fonte_para_largura(
            probe_draw,
            "LINKS OFICIAIS NA BIO  •  @GAMESTORE.AFILIADO",
            tam_max=30,
            max_width=880,
            bold=True,
            tam_min=16,
        )
        self.assertLessEqual(tw_fit, 880)
        self.assertIsNotNone(f_fit)

        # 3. Renderiza carrossel real com texto longo + economia irrisória (0,73%)
        img_b = self._criar_jpeg_bytes((500, 500))
        op_iphone_irrisorio = {
            "nome_produto": "IPHONE 17 256GB TITÂNIO PRETO COM TELA SUPER RETINA XDR",
            "loja": "Amazon Brasil",
            "preco_atual": 6221.00,
            "preco_medio_historico": 6266.90,
            "percentual_desconto": 0.0,
            "queda_real_percent": 0.7,
            "menor_preco_historico": False,
        }
        op_ps5_real = {
            "nome_produto": "RAINBOW SIX SIEGE X PLAYSTATION 5 MÍDIA FÍSICA",
            "loja": "Mercado Livre",
            "preco_atual": 120.00,
            "preco_antigo": 250.00,
            "percentual_desconto": 52.0,
            "queda_real_percent": 20.0,
            "menor_preco_historico": False,
        }
        car_dir = os.path.join(self.tmp_dir.name, "carrossel_fit")
        slides = media_generator.gerar_carrossel_radar_dia(
            [
                (op_iphone_irrisorio, img_b, 6266.90, "https://amz.test/ip17"),
                (op_ps5_real, img_b, 250.00, "https://ml.test/r6"),
            ],
            data_label="04/12",
            output_dir=car_dir,
        )
        self.assertEqual(len(slides), 4)

        # Inspeciona margens externas da pílula CTA no slide de oferta (x < 64 e x > 1016):
        # não pode haver pixels claros de texto branco sobre escuro nem vazamento fora de [68, 1012]
        with Image.open(slides[1]) as im_of:
            # Localiza a faixa vertical da pílula preta CTA (linha com pixel central escuro < 40)
            ys_pill = [
                y for y in range(1100, 1290)
                if sum(im_of.getpixel((540, y))) / 3.0 < 40.0
            ]
            self.assertGreater(len(ys_pill), 40)
            y_mid = ys_pill[len(ys_pill) // 2]
            # Fora da pílula (x em [10..62] e [1018..1070]) o fundo editorial claro deve permanecer intacto (> 200)
            for x_out in list(range(12, 62, 4)) + list(range(1018, 1068, 4)):
                r, g, b = im_of.getpixel((x_out, y_mid))
                self.assertGreater((r + g + b) / 3.0, 200.0, f"Possível vazamento fora da pílula em x={x_out}")

        # 4. Roteiro de voz também não anuncia economia de 0,73% (R$ 45 em R$ 6.266)
        roteiro_ip = media_generator.montar_roteiro_locucao_oferta(op_iphone_irrisorio, preco_antigo=6266.90)
        self.assertNotIn("Economize 4", roteiro_ip)
        self.assertTrue(roteiro_ip.startswith("Achado verificado no radar!"))


if __name__ == "__main__":
    unittest.main()
