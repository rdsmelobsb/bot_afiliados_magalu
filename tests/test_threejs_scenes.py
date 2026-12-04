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
import threejs_scenes  # noqa: E402


class TestThreeJsScenes(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.build_dir = os.path.join(self.tmp_dir.name, "three_build")
        os.makedirs(self.build_dir, exist_ok=True)
        self.core_path = os.path.join(self.build_dir, "three.core.js")
        with open(self.core_path, "w", encoding="utf-8") as f:
            f.write("// mock three.core.js\nexport const REVISION = '186';\n")
        self.bundle_path = os.path.join(self.build_dir, "three.module.js")
        with open(self.bundle_path, "w", encoding="utf-8") as f:
            f.write("export * from './three.core.js';\nexport const WebGLRenderer = function(){};\n")

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _criar_jpeg_bytes(self, size=(400, 400)):
        im = Image.new("RGB", size, (30, 120, 220))
        buf = BytesIO()
        im.save(buf, format="JPEG")
        return buf.getvalue()

    def test_descoberta_e_copia_bundle_threejs(self):
        with patch.dict(os.environ, {"THREEJS_MODULE_PATH": self.bundle_path}, clear=False):
            encontrado = threejs_scenes.localizar_bundle_threejs()
            self.assertEqual(encontrado, os.path.abspath(self.bundle_path))

            assets_dir = os.path.join(self.tmp_dir.name, "hf_assets")
            rel = threejs_scenes.preparar_asset_threejs(assets_dir)
            self.assertEqual(rel, "./assets/three.module.js")
            self.assertTrue(os.path.isfile(os.path.join(assets_dir, "three.module.js")))
            self.assertTrue(os.path.isfile(os.path.join(assets_dir, "three.core.js")))

        # Sem three.core.js quando o módulo o importa -> retorna None para fallback seguro
        incompleto_dir = os.path.join(self.tmp_dir.name, "incompleto")
        os.makedirs(incompleto_dir, exist_ok=True)
        bundle_sem_core = os.path.join(incompleto_dir, "three.module.js")
        with open(bundle_sem_core, "w", encoding="utf-8") as f:
            f.write("export * from './three.core.js';\n")
        with patch.dict(os.environ, {"THREEJS_MODULE_PATH": bundle_sem_core}, clear=False):
            assets_incompleto = os.path.join(self.tmp_dir.name, "hf_assets_incompleto")
            self.assertIsNone(threejs_scenes.preparar_asset_threejs(assets_incompleto))

        with patch.dict(os.environ, {"THREEJS_MODULE_PATH": ""}, clear=False):
            ausente = threejs_scenes.localizar_bundle_threejs(
                search_paths=[os.path.join(self.tmp_dir.name, "nao_existe.js")]
            )
            self.assertIsNone(ausente)

    def test_contrato_deterministico_oferta_e_editorial(self):
        tema = {"bg_top_hex": "#0E1A38", "bg_bot_hex": "#182D5C", "accent_hex": "#FFE600"}
        bloco_of = threejs_scenes.gerar_bloco_threejs_oferta(tema, duracao_total=12.0, is_min_hist=True)
        bloco_ed = threejs_scenes.gerar_bloco_threejs_editorial("#00D4FF", "HARDWARE", duracao_total=14.0)

        for bloco in (bloco_of, bloco_ed):
            self.assertIn('<canvas id="three-bg"', bloco["html"])
            js = bloco["script"]
            self.assertIn('import * as THREE from "./assets/three.module.js"', js)
            self.assertIn('addEventListener("hf-seek"', js)
            self.assertIn(".setTime(", js)
            self.assertIn("ACESFilmicToneMapping", js)
            self.assertIn("setPixelRatio(1)", js)
            self.assertIn("window.__hf.buildReady.threejs", js)
            self.assertNotIn("requestAnimationFrame", js)
            self.assertNotIn("Math.random(", js)
            self.assertNotIn("Date.now(", js)
            self.assertNotIn("shadowMap.enabled = true", js)

    def test_variante_light_nao_injeta_threejs_e_dark_injeta(self):
        op = {
            "nome_produto": "Controle DualSense PS5",
            "loja": "Mercado Livre",
            "preco_atual": 349.90,
            "percentual_desconto": 20.0,
            "menor_preco_historico": True,
            "url_afiliado": "https://mercadolivre.com/sec/teste",
        }
        mp4_out = os.path.join(self.tmp_dir.name, "reel_teste.mp4")

        def fake_hf_run(cmd, cwd=None, capture_output=True, text=True, timeout=240):
            with open(mp4_out, "wb") as f_out:
                f_out.write(b"0" * 60000)

            class Res:
                returncode = 0
                stdout = "ok"
                stderr = ""

            return Res()

        empty_outro = os.path.join(self.tmp_dir.name, "empty_outro")
        os.makedirs(empty_outro, exist_ok=True)

        with patch.object(media_generator, "OUTPUT_DIR", self.tmp_dir.name):
            with patch.object(media_generator, "ASSETS_OUTROS_DIR", empty_outro):
                with patch.dict(
                    os.environ,
                    {"THREEJS_MODULE_PATH": self.bundle_path, "REEL_THREEJS_ENABLED": "true"},
                    clear=False,
                ):
                    with patch.object(media_generator.shutil, "which", side_effect=lambda b: "hyperframes" if "hyperframes" in b else None):
                        with patch.object(media_generator.subprocess, "run", side_effect=fake_hf_run):
                            # 1. Variante light -> NÃO injeta Three.js
                            media_generator.gerar_video_reel_hyperframes(
                                op, img_bytes=self._criar_jpeg_bytes(), arquivo_saida=mp4_out, variante="light"
                            )
                            with open(os.path.join(self.tmp_dir.name, "hf_job", "index.html"), "r", encoding="utf-8") as f_l:
                                html_light = f_l.read()
                            self.assertNotIn('id="three-bg"', html_light)

                            # 2. Variante dark -> injeta Three.js e pula B-Roll
                            media_generator.gerar_video_reel_hyperframes(
                                op, img_bytes=self._criar_jpeg_bytes(), arquivo_saida=mp4_out, variante="dark"
                            )
                            with open(os.path.join(self.tmp_dir.name, "hf_job", "index.html"), "r", encoding="utf-8") as f_d:
                                html_dark = f_d.read()
                            self.assertIn('id="three-bg"', html_dark)
                            self.assertIn('id="stage" class="clip"', html_dark)
                            self.assertNotIn('id="broll-bg"', html_dark)

    def test_retry_automatico_sem_threejs_quando_render_falha(self):
        op = {
            "nome_produto": "SSD NVMe 1TB",
            "loja": "Magalu",
            "preco_atual": 399.00,
            "percentual_desconto": 15.0,
            "menor_preco_historico": False,
            "url_afiliado": "https://magalu.com/ssd",
        }
        mp4_out = os.path.join(self.tmp_dir.name, "reel_retry.mp4")
        chamadas = []

        def fake_hf_retry(cmd, cwd=None, capture_output=True, text=True, timeout=240):
            with open(os.path.join(cwd, "index.html"), "r", encoding="utf-8") as f_h:
                chamadas.append('id="three-bg"' in f_h.read())

            class Res:
                returncode = 1 if len(chamadas) == 1 else 0
                stdout = ""
                stderr = "WebGL context lost" if len(chamadas) == 1 else ""

            if res_ok := (len(chamadas) > 1):
                with open(mp4_out, "wb") as f_out:
                    f_out.write(b"0" * 60000)
            return Res()

        empty_outro = os.path.join(self.tmp_dir.name, "empty_outro")
        os.makedirs(empty_outro, exist_ok=True)

        with patch.object(media_generator, "OUTPUT_DIR", self.tmp_dir.name):
            with patch.object(media_generator, "ASSETS_OUTROS_DIR", empty_outro):
                with patch.dict(
                    os.environ,
                    {"THREEJS_MODULE_PATH": self.bundle_path, "REEL_THREEJS_ENABLED": "true"},
                    clear=False,
                ):
                    with patch.object(media_generator.shutil, "which", side_effect=lambda b: "hyperframes" if "hyperframes" in b else None):
                        with patch.object(media_generator.subprocess, "run", side_effect=fake_hf_retry):
                            res = media_generator.gerar_video_reel_hyperframes(
                                op, img_bytes=self._criar_jpeg_bytes(), arquivo_saida=mp4_out, variante="dark"
                            )

        self.assertEqual(res, mp4_out)
        self.assertEqual(chamadas, [True, False])

    def test_workflow_yml_configurado_para_threejs(self):
        wf_path = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "alpha-profit-bot.yml"
        conteudo = wf_path.read_text(encoding="utf-8")
        self.assertIn("three@0.186.0", conteudo)
        self.assertIn(".three_vendor", conteudo)
        self.assertIn("three.module.js", conteudo)
        self.assertIn("three.core.js", conteudo)
        self.assertNotIn("three.module.min.js", conteudo)
        self.assertIn("REEL_THREEJS_ENABLED: 'true'", conteudo)
        self.assertIn("env.DB_BASELINE != ''", conteudo)
