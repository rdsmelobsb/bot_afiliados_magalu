import logging
import os
import re
import shutil


def _env_bool(nome, default=True):
    val = os.getenv(nome)
    if val is None or str(val).strip() == "":
        return bool(default)
    return str(val).strip().lower() in ("1", "true", "sim", "yes", "on")


def threejs_habilitado(contexto="oferta"):
    """
    Controla a ativação do palco 3D Three.js por feature flags:
      - REEL_THREEJS_ENABLED (master, default true)
      - REEL_THREEJS_OFERTAS_ENABLED (default true)
      - REEL_THREEJS_EDITORIAL_ENABLED (default true)
    """
    if not _env_bool("REEL_THREEJS_ENABLED", default=True):
        return False
    ctx = str(contexto or "oferta").strip().lower()
    if ctx == "editorial":
        return _env_bool("REEL_THREEJS_EDITORIAL_ENABLED", default=True)
    return _env_bool("REEL_THREEJS_OFERTAS_ENABLED", default=True)


def localizar_bundle_threejs(search_paths=None):
    """Localiza o bundle ES module do Three.js (prioriza three.module.js do r186+, com fallback para .min.js)."""
    candidatos = []
    env_path = (os.getenv("THREEJS_MODULE_PATH") or "").strip()
    if env_path:
        candidatos.append(env_path)

    if search_paths:
        candidatos.extend(search_paths)
    else:
        candidatos.extend([
            os.path.join(".three_vendor", "node_modules", "three", "build", "three.module.js"),
            os.path.join(".three_vendor", "node_modules", "three", "build", "three.module.min.js"),
            os.path.join("node_modules", "three", "build", "three.module.js"),
            os.path.join("node_modules", "three", "build", "three.module.min.js"),
            os.path.join("assets", "vendor", "three", "three.module.js"),
            os.path.join("assets", "vendor", "three", "three.module.min.js"),
        ])

    for path in candidatos:
        if path and os.path.isfile(path) and os.path.getsize(path) > 0:
            return os.path.abspath(path)
    return None


def _detectar_dependencias_core_threejs(bundle_path):
    """Retorna nomes de arquivos core relativos (ex.: three.core.js) referenciados pelo módulo."""
    try:
        with open(bundle_path, "r", encoding="utf-8", errors="ignore") as f:
            conteudo = f.read()
    except OSError:
        return []
    encontrados = re.findall(r"""['"]\./(three\.core(?:\.min)?\.js)['"]""", conteudo)
    vistos = []
    for nome in encontrados:
        if nome not in vistos:
            vistos.append(nome)
    return vistos


def preparar_asset_threejs(assets_dir, search_paths=None):
    """
    Copia o bundle Three.js e seu irmão three.core*.js (exigido no Three.js r171+/r186+)
    para <job_dir>/assets/ preservando os nomes originais e retorna o caminho relativo do entry point.
    """
    bundle_src = localizar_bundle_threejs(search_paths=search_paths)
    if not bundle_src:
        return None
    try:
        src_dir = os.path.dirname(bundle_src)
        nome_arquivo = os.path.basename(bundle_src)
        cores_exigidos = _detectar_dependencias_core_threejs(bundle_src)

        cores_para_copiar = []
        for core_nome in cores_exigidos:
            core_src = os.path.join(src_dir, core_nome)
            if not (os.path.isfile(core_src) and os.path.getsize(core_src) > 0):
                logging.warning(
                    f"Bundle Three.js incompleto: {nome_arquivo} referencia ./{core_nome}, "
                    f"mas {core_src} não foi encontrado. Acionando fallback sem Three.js."
                )
                return None
            cores_para_copiar.append((core_src, core_nome))

        for core_fallback in ("three.core.js", "three.core.min.js"):
            if any(nome == core_fallback for _, nome in cores_para_copiar):
                continue
            core_src = os.path.join(src_dir, core_fallback)
            if os.path.isfile(core_src) and os.path.getsize(core_src) > 0:
                cores_para_copiar.append((core_src, core_fallback))

        os.makedirs(assets_dir, exist_ok=True)
        shutil.copy2(bundle_src, os.path.join(assets_dir, nome_arquivo))
        for core_src, core_nome in cores_para_copiar:
            shutil.copy2(core_src, os.path.join(assets_dir, core_nome))
        return f"./assets/{nome_arquivo}"
    except Exception as exc:
        logging.warning(f"Falha ao copiar bundle Three.js para {assets_dir}: {exc}")
        return None


def gerar_bloco_threejs_oferta(tema_loja, duracao_total, is_min_hist=False, seed=42, module_url="./assets/three.module.js"):
    """
    Gera CSS, HTML (<canvas id="three-bg">) e script ESM determinístico (hf-seek + AnimationMixer)
    para a cena 'cyber_grid_stage' dos Reels de oferta Dark/180D.
    """
    bg_top = tema_loja.get("bg_top_hex", "#0E1A38")
    bg_bot = tema_loja.get("bg_bot_hex", "#182D5C")
    accent = "#D9FF00" if is_min_hist else tema_loja.get("accent_hex", "#FFE600")
    rim_hex = "#10B981" if is_min_hist else "#38BDF8"
    dur = max(4.0, float(duracao_total or 10.0))

    css = """
      #three-bg {
        position: absolute;
        inset: 0;
        width: 1080px;
        height: 1920px;
        z-index: 0;
        pointer-events: none;
        display: block;
      }"""

    html_canvas = '<canvas id="three-bg" width="1080" height="1920"></canvas>'

    script = f"""<script type="module">
      import * as THREE from "{module_url}";

      (() => {{
        const canvas = document.getElementById("three-bg");
        if (!canvas) return;

        function mulberry32(a) {{
          return function() {{
            let t = a += 0x6D2B79F5;
            t = Math.imul(t ^ (t >>> 15), t | 1);
            t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
            return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
          }};
        }}

        try {{
          const renderer = new THREE.WebGLRenderer({{
            canvas,
            alpha: true,
            antialias: false,
            powerPreference: "default",
            preserveDrawingBuffer: true,
          }});
          renderer.setPixelRatio(1);
          renderer.setSize(1080, 1920, false);
          renderer.toneMapping = THREE.ACESFilmicToneMapping;
          renderer.toneMappingExposure = 1.15;

          const scene = new THREE.Scene();
          scene.fog = new THREE.FogExp2("{bg_top}", 0.065);

          const camera = new THREE.PerspectiveCamera(46, 1080 / 1920, 0.1, 60);
          camera.position.set(0, 2.6, 10.5);
          camera.lookAt(0, 0.4, 0);

          const hemi = new THREE.HemisphereLight("{accent}", "{bg_bot}", 0.65);
          scene.add(hemi);

          const keyLight = new THREE.DirectionalLight(0xffffff, 1.8);
          keyLight.position.set(3.5, 6.0, 5.0);
          scene.add(keyLight);

          const accentLight = new THREE.PointLight("{accent}", 140, 26, 2);
          accentLight.position.set(0, 2.4, 3.8);
          scene.add(accentLight);

          const rimLight = new THREE.PointLight("{rim_hex}", 90, 22, 2);
          rimLight.position.set(-4.0, 3.2, -2.5);
          scene.add(rimLight);

          const grid = new THREE.GridHelper(28, 28, "{accent}", "{bg_bot}");
          grid.position.y = -3.2;
          if (Array.isArray(grid.material)) {{
            grid.material.forEach((m) => {{ m.transparent = true; m.opacity = 0.28; }});
          }} else {{
            grid.material.transparent = true;
            grid.material.opacity = 0.28;
          }}
          scene.add(grid);

          const rand = mulberry32({int(seed)});
          const count = 32;
          const pillarGeo = new THREE.BoxGeometry(0.32, 1.8, 0.32);
          const pillarMat = new THREE.MeshStandardMaterial({{
            color: "{bg_bot}",
            roughness: 0.48,
            metalness: 0.62,
            emissive: "{accent}",
            emissiveIntensity: 0.12,
          }});
          const pillars = new THREE.InstancedMesh(pillarGeo, pillarMat, count);
          const baseData = [];
          const dummy = new THREE.Object3D();

          for (let i = 0; i < count; i++) {{
            const side = i % 2 === 0 ? -1 : 1;
            const x = side * (2.6 + rand() * 3.4);
            const z = -1.5 - rand() * 14.0;
            const yBase = -2.2 + rand() * 1.4;
            const speed = 0.7 + rand() * 0.9;
            const phase = rand() * Math.PI * 2;
            const scaleY = 0.6 + rand() * 1.6;
            baseData.push({{ x, yBase, z, speed, phase, scaleY }});
          }}
          scene.add(pillars);

          const partCount = 64;
          const partPos = new Float32Array(partCount * 3);
          for (let i = 0; i < partCount; i++) {{
            partPos[i * 3] = (rand() - 0.5) * 10.0;
            partPos[i * 3 + 1] = (rand() - 0.5) * 14.0;
            partPos[i * 3 + 2] = -1.0 - rand() * 10.0;
          }}
          const partGeo = new THREE.BufferGeometry();
          partGeo.setAttribute("position", new THREE.BufferAttribute(partPos, 3));
          const partMat = new THREE.PointsMaterial({{
            color: "{accent}",
            size: 0.09,
            transparent: true,
            opacity: 0.75,
          }});
          const particles = new THREE.Points(partGeo, partMat);
          scene.add(particles);

          const camTrack = new THREE.VectorKeyframeTrack(
            ".position",
            [0, 1.6, {dur:.2f}],
            [0, 2.9, 11.4, 0, 2.2, 9.2, 0, 2.0, 8.6]
          );
          const camClip = new THREE.AnimationClip("cam_dive", {dur:.2f}, [camTrack]);
          const camMixer = new THREE.AnimationMixer(camera);
          camMixer.clipAction(camClip).play();

          const pulseTrack = new THREE.NumberKeyframeTrack(
            ".intensity",
            [0, 0.7, 0.95, 1.4, {dur:.2f}],
            [120, 130, 280, 140, 130]
          );
          const pulseClip = new THREE.AnimationClip("light_pulse", {dur:.2f}, [pulseTrack]);
          const lightMixer = new THREE.AnimationMixer(accentLight);
          lightMixer.clipAction(pulseClip).play();

          const renderAt = (tRaw) => {{
            const t = Math.max(0, Number.isFinite(tRaw) ? tRaw : 0);
            camMixer.setTime(t);
            lightMixer.setTime(t);
            camera.lookAt(0, 0.3, 0);

            accentLight.position.set(
              Math.cos(t * 0.85) * 3.8,
              2.2 + Math.sin(t * 1.1) * 0.6,
              3.5
            );
            particles.rotation.y = t * 0.06;

            for (let i = 0; i < count; i++) {{
              const d = baseData[i];
              dummy.position.set(d.x, d.yBase + Math.sin(t * d.speed + d.phase) * 0.35, d.z);
              dummy.rotation.y = t * 0.25 * (i % 2 === 0 ? 1 : -1);
              dummy.scale.set(1, d.scaleY, 1);
              dummy.updateMatrix();
              pillars.setMatrixAt(i, dummy.matrix);
            }}
            pillars.instanceMatrix.needsUpdate = true;

            renderer.render(scene, camera);
          }};

          window.addEventListener("hf-seek", (e) => {{
            renderAt(e?.detail?.time ?? 0);
          }});

          window.__hf = window.__hf || {{}};
          window.__hf.buildReady = window.__hf.buildReady || {{}};
          window.__hf.buildReady.threejs = Promise.resolve().then(() => {{
            renderer.compile(scene, camera);
            renderAt(0);
          }});
        }} catch (err) {{
          canvas.style.display = "none";
          console.warn("[ThreeJS fallback] WebGL indisponivel:", err);
        }}
      }})();
    </script>"""

    return {"css": css, "html": html_canvas, "script": script}


def gerar_bloco_threejs_editorial(accent_hex, tag_categoria, duracao_total, seed=108, module_url="./assets/three.module.js"):
    """
    Gera CSS, HTML (<canvas id="three-bg">) e script ESM determinístico (hf-seek + AnimationMixer)
    para a cena 'editorial_pulse_stage' do Giro Gamestore (15h BRT).
    """
    accent = str(accent_hex or "#00D4FF")
    dur = max(4.0, float(duracao_total or 12.0))

    css = """
      #three-bg {
        position: absolute;
        inset: 0;
        width: 1080px;
        height: 1920px;
        z-index: 2;
        pointer-events: none;
        display: block;
      }"""

    html_canvas = '<canvas id="three-bg" width="1080" height="1920"></canvas>'

    script = f"""<script type="module">
      import * as THREE from "{module_url}";

      (() => {{
        const canvas = document.getElementById("three-bg");
        if (!canvas) return;

        function mulberry32(a) {{
          return function() {{
            let t = a += 0x6D2B79F5;
            t = Math.imul(t ^ (t >>> 15), t | 1);
            t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
            return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
          }};
        }}

        try {{
          const renderer = new THREE.WebGLRenderer({{
            canvas,
            alpha: true,
            antialias: false,
            powerPreference: "default",
            preserveDrawingBuffer: true,
          }});
          renderer.setPixelRatio(1);
          renderer.setSize(1080, 1920, false);
          renderer.toneMapping = THREE.ACESFilmicToneMapping;
          renderer.toneMappingExposure = 1.1;

          const scene = new THREE.Scene();
          const camera = new THREE.PerspectiveCamera(45, 1080 / 1920, 0.1, 50);
          camera.position.set(0, 0, 9.5);

          const hemi = new THREE.HemisphereLight("{accent}", "#0A0B0E", 0.7);
          scene.add(hemi);

          const sweepLight = new THREE.PointLight("{accent}", 160, 24, 2);
          sweepLight.position.set(0, 2.5, 4.0);
          scene.add(sweepLight);

          const ringGroup = new THREE.Group();
          ringGroup.position.set(0, 2.2, -1.5);
          scene.add(ringGroup);

          const ringMat = new THREE.MeshStandardMaterial({{
            color: "{accent}",
            roughness: 0.45,
            metalness: 0.7,
            emissive: "{accent}",
            emissiveIntensity: 0.25,
            transparent: true,
            opacity: 0.42,
          }});
          const ring1 = new THREE.Mesh(new THREE.TorusGeometry(2.1, 0.035, 12, 48), ringMat);
          const ring2 = new THREE.Mesh(new THREE.TorusGeometry(2.8, 0.025, 12, 48), ringMat);
          ringGroup.add(ring1, ring2);

          const rand = mulberry32({int(seed)});
          const partCount = 48;
          const partPos = new Float32Array(partCount * 3);
          for (let i = 0; i < partCount; i++) {{
            partPos[i * 3] = (rand() - 0.5) * 9.0;
            partPos[i * 3 + 1] = -2.0 + rand() * 8.0;
            partPos[i * 3 + 2] = -1.0 - rand() * 6.0;
          }}
          const partGeo = new THREE.BufferGeometry();
          partGeo.setAttribute("position", new THREE.BufferAttribute(partPos, 3));
          const partMat = new THREE.PointsMaterial({{
            color: "{accent}",
            size: 0.08,
            transparent: true,
            opacity: 0.65,
          }});
          const particles = new THREE.Points(partGeo, partMat);
          scene.add(particles);

          const rotTrack = new THREE.NumberKeyframeTrack(
            ".rotation[z]",
            [0, {dur:.2f}],
            [0, Math.PI * 0.8]
          );
          const rotClip = new THREE.AnimationClip("editorial_rings", {dur:.2f}, [rotTrack]);
          const mixer = new THREE.AnimationMixer(ringGroup);
          mixer.clipAction(rotClip).play();

          const renderAt = (tRaw) => {{
            const t = Math.max(0, Number.isFinite(tRaw) ? tRaw : 0);
            mixer.setTime(t);
            ring1.rotation.x = Math.sin(t * 0.6) * 0.35;
            ring2.rotation.y = Math.cos(t * 0.5) * 0.4;
            sweepLight.position.x = Math.sin(t * 0.9) * 3.5;
            particles.rotation.y = t * 0.04;
            renderer.render(scene, camera);
          }};

          window.addEventListener("hf-seek", (e) => {{
            renderAt(e?.detail?.time ?? 0);
          }});

          window.__hf = window.__hf || {{}};
          window.__hf.buildReady = window.__hf.buildReady || {{}};
          window.__hf.buildReady.threejs = Promise.resolve().then(() => {{
            renderer.compile(scene, camera);
            renderAt(0);
          }});
        }} catch (err) {{
          canvas.style.display = "none";
          console.warn("[ThreeJS editorial fallback] WebGL indisponivel:", err);
        }}
      }})();
    </script>"""

    return {"css": css, "html": html_canvas, "script": script}
