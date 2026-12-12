// Headless Three.js renderer (no browser window needed).
// Usage: node render.mjs --prompt "an elephant in the forest" --out file.png
//        [--width 800] [--height 600] [--engine auto|gl|chrome]
//        [--azimuth 0] [--elevation 0.09] [--distance 10.5]
// Engines: "gl" = headless-gl (native WebGL in Node), "chrome" =
// puppeteer-core driving system Chromium headless. Auto tries gl, then chrome.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import * as THREE from "../static/vendor/three.module.js";
import { buildSceneForPrompt, buildPrimsScene } from "../static/three_scenes.js";

const args = {};
for (let i = 2; i < process.argv.length; i++) {
  const a = process.argv[i];
  if (a.startsWith("--")) args[a.slice(2)] = process.argv[++i];
}
const prompt = args.prompt || "an elephant in the forest";
const out = args.out || "render.png";
const W = parseInt(args.width || "800", 10);
const H = parseInt(args.height || "600", 10);
const engineWanted = args.engine || "auto";
const az = parseFloat(args.azimuth || "0");
const el = parseFloat(args.elevation || "0.09");
const dist = parseFloat(args.distance || (args.prims ? "7.8" : "10.5"));

function setupScene() {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x9fd4f5);
  scene.fog = new THREE.Fog(0xcfe9f7, 20, 48);
  const hemi = new THREE.HemisphereLight(0xdff2ff, 0x8a7a5a, 0.85);
  scene.add(hemi);
  const sun = new THREE.DirectionalLight(0xfff2dd, 2.2);
  sun.position.set(-6, 10, -7);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.camera.left = -10; sun.shadow.camera.right = 10;
  sun.shadow.camera.top = 10; sun.shadow.camera.bottom = -10;
  scene.add(sun);
  const fill = new THREE.DirectionalLight(0xdfeaff, 0.5);
  fill.position.set(7, 4, -8);
  scene.add(fill);
  return scene;
}

function setupCamera() {
  const camera = new THREE.PerspectiveCamera(42, W / H, 0.1, 120);
  const target = new THREE.Vector3(0, args.prims ? 0 : 1.7, 0);
  camera.position.set(
    target.x + dist * Math.cos(el) * Math.sin(az),
    target.y + dist * Math.sin(el),
    target.z - dist * Math.cos(el) * Math.cos(az),
  );
  camera.lookAt(target);
  return camera;
}

function configureRenderer(renderer) {
  renderer.setSize(W, H, false);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  return renderer;
}

async function renderWithGl(scene, camera) {
  const createGL = (await import("gl")).default;
  const gl = createGL(W, H, { preserveDrawingBuffer: true, antialias: true });
  if (!gl) throw new Error("headless-gl context creation failed");
  // THREE.WebGLRenderer touches document.createElementNS unless a canvas
  // is supplied; give it a minimal fake canvas backed by this context.
  const canvas = {
    width: W, height: H, style: {},
    addEventListener() {}, removeEventListener() {}, setAttribute() {},
    getContext: () => gl,
  };
  const renderer = configureRenderer(new THREE.WebGLRenderer({ canvas, context: gl, antialias: true }));
  renderer.render(scene, camera);
  const pixels = new Uint8Array(W * H * 4);
  gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
  const { PNG } = await import("pngjs");
  const png = new PNG({ width: W, height: H });
  const rowBytes = W * 4;
  for (let y = 0; y < H; y++) {
    const srcRow = (H - 1 - y) * rowBytes;
    png.data.set(pixels.subarray(srcRow, srcRow + rowBytes), y * rowBytes);
  }
  fs.mkdirSync(path.dirname(path.resolve(out)), { recursive: true });
  fs.writeFileSync(out, PNG.sync.write(png));
  // No renderer.dispose(): it touches window.cancelAnimationFrame, which
  // does not exist headlessly; the process exits right after anyway.
}

async function renderWithChrome(sceneInfo) {
  const puppeteer = (await import("puppeteer-core")).default;
  const candidates = [
    process.env.CHROME_PATH,
    "/usr/bin/chromium", "/usr/bin/google-chrome", "/usr/bin/chromium-browser",
  ].filter(Boolean);
  const executablePath = candidates.find((p) => fs.existsSync(p));
  if (!executablePath) throw new Error("no system Chrome/Chromium found for puppeteer-core fallback");
  const here = path.dirname(fileURLToPath(import.meta.url));
  const pagePath = path.join(here, "..", "static", "render_page.html");
  const primsParam = args.prims ? `&prims=${encodeURIComponent(path.resolve(args.prims))}` : "";
  const url = "file://" + pagePath +
    `?prompt=${encodeURIComponent(prompt)}&azimuth=${az}&elevation=${el}&distance=${dist}${primsParam}`;
  const browser = await puppeteer.launch({
    executablePath, headless: true,
    args: ["--no-sandbox", "--disable-dev-shm-usage", "--enable-unsafe-swiftshader",
           "--allow-file-access-from-files"],
  });
  try {
    const page = await browser.newPage();
    page.on("pageerror", (e) => console.error("render_page error:", e.message));
    await page.setViewport({ width: W, height: H });
    await page.goto(url, { waitUntil: "networkidle0", timeout: 30000 });
    await page.waitForFunction(() => window.__ready === true, { timeout: 20000, polling: 200 });
    fs.mkdirSync(path.dirname(path.resolve(out)), { recursive: true });
    await page.screenshot({ path: out });
  } finally {
    await browser.close();
  }
}

// ---- Animation mode: --prims base.json --anim anim.json --frames-dir DIR
// anim.json: {frames, fps, layers:{name:{pivot:[cx,cy], dx:[], dy:[], sx:[], sy:[]}}}
// Per frame, prims of animated layers are transformed (scale about pivot,
// then translate) and the scene is rebuilt + rendered with headless-gl.
function layerPivot(primsOfLayer) {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  const eat = (x, y) => { x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); };
  for (const [, op, a] of primsOfLayer) {
    if (op === "rect" || op === "ellipse" || op === "grad") { eat(a[0], a[1]); eat(a[0] + a[2], a[1] + a[3]); }
    else for (const [x, y] of a) eat(x, y);
  }
  return [(x0 + x1) / 2, (y0 + y1) / 2];
}

function transformPrims(prims, anim, frameIdx) {
  const byLayer = {};
  for (const p of prims) (byLayer[p[0]] ||= []).push(p);
  return prims.map(([layer, op, a, color, size]) => {
    const spec = anim.layers?.[layer];
    if (!spec) return [layer, op, a, color, size];
    const [cx, cy] = spec.pivot || layerPivot(byLayer[layer]);
    const dx = spec.dx?.[frameIdx] ?? 0, dy = spec.dy?.[frameIdx] ?? 0;
    const sx = spec.sx?.[frameIdx] ?? 1, sy = spec.sy?.[frameIdx] ?? 1;
    const T = ([x, y]) => [cx + (x - cx) * sx + dx, cy + (y - cy) * sy + dy];
    if (op === "rect" || op === "ellipse" || op === "grad") {
      const [x, y, w, h] = a;
      const [nx, ny] = T([x, y]);
      return [layer, op, [nx, ny, w * sx, h * sy], color, size];
    }
    return [layer, op, a.map(T), color, size];
  });
}

async function renderAnimWithGl(prims, anim) {
  const framesDir = args["frames-dir"];
  if (!framesDir) throw new Error("--anim requires --frames-dir");
  fs.mkdirSync(framesDir, { recursive: true });
  const createGL = (await import("gl")).default;
  const gl = createGL(W, H, { preserveDrawingBuffer: true, antialias: true });
  if (!gl) throw new Error("headless-gl context creation failed");
  const canvas = {
    width: W, height: H, style: {},
    addEventListener() {}, removeEventListener() {}, setAttribute() {},
    getContext: () => gl,
  };
  const renderer = configureRenderer(new THREE.WebGLRenderer({ canvas, context: gl, antialias: true }));
  const camera = setupCamera();
  const { PNG } = await import("pngjs");
  const n = anim.frames;
  for (let f = 0; f < n; f++) {
    const scene = setupScene();
    const group = buildPrimsScene(scene, transformPrims(prims, anim, f));
    scene.add(group);
    renderer.render(scene, camera);
    const pixels = new Uint8Array(W * H * 4);
    gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
    const png = new PNG({ width: W, height: H });
    const rowBytes = W * 4;
    for (let y = 0; y < H; y++) {
      const srcRow = (H - 1 - y) * rowBytes;
      png.data.set(pixels.subarray(srcRow, srcRow + rowBytes), y * rowBytes);
    }
    fs.writeFileSync(path.join(framesDir, `frame_${String(f).padStart(4, "0")}.png`), PNG.sync.write(png));
    group.traverse((o) => { if (o.geometry) o.geometry.dispose(); });
  }
}

async function main() {
  const t0 = Date.now();
  const scene = setupScene();
  const camera = setupCamera();
  // Scene builders may override background/fog (e.g. rocket space).
  let group;
  if (args.prims) {
    const prims = JSON.parse(fs.readFileSync(args.prims, "utf8"));
    group = buildPrimsScene(scene, prims);
  } else {
    group = buildSceneForPrompt(scene, prompt);
  }
  scene.add(group);
  const buildMs = Date.now() - t0;

  if (args.anim) {
    if (engineWanted === "chrome") throw new Error("--anim supports engine gl/auto only");
    const basePrims = JSON.parse(fs.readFileSync(args.prims, "utf8"));
    const anim = JSON.parse(fs.readFileSync(args.anim, "utf8"));
    const tBuild = Date.now();
    await renderAnimWithGl(basePrims, anim);
    const totalMs2 = Date.now() - t0;
    console.log(JSON.stringify({
      engine: "gl", frames: anim.frames, build_ms: buildMs,
      render_ms: Date.now() - tBuild, total_ms: totalMs2,
      frames_dir: args["frames-dir"],
    }));
    return;
  }

  let engine = null;
  const errors = [];
  if (engineWanted === "gl" || engineWanted === "auto") {
    try {
      await renderWithGl(scene, camera);
      engine = "gl";
    } catch (e) {
      errors.push(`gl: ${e.message}`);
      if (engineWanted === "gl") throw e;
    }
  }
  if (!engine) {
    await renderWithChrome();
    engine = "chrome";
  }
  const totalMs = Date.now() - t0;
  console.log(JSON.stringify({
    engine, build_ms: buildMs, render_ms: totalMs - buildMs, total_ms: totalMs,
    out, errors: errors.length ? errors : undefined,
  }));
}

main().catch((e) => {
  console.error(`three render failed: ${e.stack || e}`);
  process.exit(1);
});
