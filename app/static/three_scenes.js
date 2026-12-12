import * as THREE from './vendor/three.module.js';

function mulberry32(a) {
  return function () {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

async function initThree() {
  if (threeState.ready) return;
  [THREE, { OrbitControls }] = await Promise.all([
    import("three"),
    import("three/addons/controls/OrbitControls.js"),
  ]);
  const container = $("#three-container");
  const width = container.clientWidth || 800;
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(width, 600);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  container.appendChild(renderer.domElement);
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x9fd4f5);
  scene.fog = new THREE.Fog(0xcfe9f7, 20, 48);
  const camera = new THREE.PerspectiveCamera(42, width / 600, 0.1, 120);
  camera.position.set(0, 2.6, -10.5);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.target.set(0, 1.7, 0);
  controls.enableDamping = true;
  controls.maxPolarAngle = Math.PI * 0.55;
  controls.minDistance = 4;
  controls.maxDistance = 24;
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
  Object.assign(threeState, { ready: true, renderer, scene, camera, controls });
  const loop = () => {
    requestAnimationFrame(loop);
    controls.update();
    renderer.render(scene, camera);
  };
  loop();
  window.addEventListener("resize", () => {
    const w = container.clientWidth || 800;
    renderer.setSize(w, 600);
    camera.aspect = w / 600;
    camera.updateProjectionMatrix();
  });
}

function stdMat(color, rough = 0.85, metal = 0, emissive = null, estr = 0) {
  const m = new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: metal });
  if (emissive) { m.emissive = new THREE.Color(emissive); m.emissiveIntensity = estr; }
  return m;
}
function addMesh(parent, geo, mat, x, y, z, sx = 1, sy = 1, sz = 1, rx = 0, ry = 0, rz = 0) {
  const m = new THREE.Mesh(geo, mat);
  m.position.set(x, y, z);
  m.scale.set(sx, sy, sz);
  m.rotation.set(rx, ry, rz);
  m.castShadow = true;
  m.receiveShadow = true;
  parent.add(m);
  return m;
}
const sph = (p, mat, x, y, z, sx, sy, sz, ry = 0, rz = 0) =>
  addMesh(p, new THREE.SphereGeometry(1, 28, 20), mat, x, y, z, sx, sy, sz, 0, ry, rz);
const cylM = (p, mat, x, y, z, r, h, rz = 0, rx = 0) =>
  addMesh(p, new THREE.CylinderGeometry(r, r, h, 20), mat, x, y, z, 1, 1, 1, rx, 0, rz);
const boxM = (p, mat, x, y, z, sx, sy, sz, ry = 0) =>
  addMesh(p, new THREE.BoxGeometry(1, 1, 1), mat, x, y, z, sx, sy, sz, 0, ry, 0);
const coneM = (p, mat, x, y, z, r, h, seg = 24, rz = 0, ry = 0, rx = 0) =>
  addMesh(p, new THREE.ConeGeometry(r, h, seg), mat, x, y, z, 1, 1, 1, rx, ry, rz);

function ground(parent, color = 0x57a75a) {
  const m = addMesh(parent, new THREE.CircleGeometry(34, 48), stdMat(color, 1), 0, 0, 6, 1, 1, 1, -Math.PI / 2);
  m.castShadow = false;
  return m;
}
function leafTree(parent, x, z, s, canopy = 0x2f7d46, fruit = null) {
  const trunkM = stdMat(0x6d4c2f, 0.95);
  cylM(parent, trunkM, x, 1.1 * s, z, 0.16 * s, 2.2 * s);
  const leafM = stdMat(canopy, 0.95);
  sph(parent, leafM, x, 3.0 * s, z, 1.5 * s, 1.25 * s, 1.5 * s);
  sph(parent, leafM, x - 0.9 * s, 2.5 * s, z, 1.05 * s, 0.9 * s, 1.05 * s);
  sph(parent, leafM, x + 0.95 * s, 2.6 * s, z, 1.1 * s, 0.95 * s, 1.1 * s);
  if (fruit) {
    const fm = stdMat(fruit, 0.5);
    const rng = mulberry32(7);
    for (let i = 0; i < 7; i++) {
      sph(parent, fm, x + (rng() - 0.5) * 3 * s, (2.0 + rng() * 1.6) * s, z - 1.3 * s, 0.11 * s, 0.11 * s, 0.11 * s);
    }
  }
}
function pineTree(parent, x, z, s, color = 0x1d4a38) {
  cylM(parent, stdMat(0x5d4630, 1), x, 0.5 * s, z, 0.12 * s, 1.0 * s);
  const m = stdMat(color, 0.95);
  coneM(parent, m, x, 1.7 * s, z, 1.05 * s, 1.9 * s, 10);
  coneM(parent, m, x, 2.9 * s, z, 0.78 * s, 1.6 * s, 10);
  coneM(parent, m, x, 4.0 * s, z, 0.5 * s, 1.3 * s, 10);
}
function clouds(parent, color = 0xffffff) {
  const m = stdMat(color, 1);
  for (const [x, y, z, s] of [[-4.5, 5.6, 9, 1.5], [3.8, 6.2, 10, 1.8], [0.5, 7.2, 12, 1.3]]) {
    sph(parent, m, x, y, z, s, s * 0.42, s * 0.7);
    sph(parent, m, x + s * 0.8, y + s * 0.18, z, s * 0.7, s * 0.35, s * 0.55);
  }
}
function flowerDots(parent, seed = 5, count = 22) {
  const rng = mulberry32(seed);
  const cols = [0xffffff, 0xffd94d, 0xff9ecb, 0xff6b6b];
  for (let i = 0; i < count; i++) {
    sph(parent, stdMat(cols[i % cols.length], 0.7), (rng() - 0.5) * 13, 0.12, -3 + rng() * 6, 0.09, 0.09, 0.09);
  }
}

function buildElephant(parent, scene) {
  ground(parent, 0x57a75a);
  const pineM = 0x2f6b4f;
  for (const px of [-7, -4.5, 4.5, 7]) pineTree(parent, px, 8, 1.1, pineM);
  leafTree(parent, -3.6, 2.2, 1.0, 0x2f7d46, 0xe53935);
  leafTree(parent, 3.8, 2.8, 0.85, 0x357a42);
  sph(parent, stdMat(0xffd94d, 0.4, 0, 0xffd94d, 1.2), -5.5, 6.2, 7, 0.7, 0.7, 0.7);
  clouds(parent);
  const gray = stdMat(0x8a8f98, 0.9);
  const grayDark = stdMat(0x767c86, 0.9);
  const grayLight = stdMat(0x9aa0a8, 0.9);
  const e = new THREE.Group();
  parent.add(e);
  sph(e, gray, 0, 1.75, 0, 1.9, 1.35, 1.15);
  sph(e, grayLight, 0.1, 1.45, -0.28, 1.3, 0.82, 0.92);
  sph(e, gray, 1.75, 2.15, 0, 0.95, 0.90, 0.88);
  sph(e, grayDark, 1.45, 2.2, -0.55, 0.55, 0.75, 0.16, 0.5);
  sph(e, grayLight, 1.50, 2.2, -0.68, 0.38, 0.55, 0.10, 0.5);
  const trunkCurve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(2.35, 2.05, -0.35), new THREE.Vector3(2.75, 1.65, -0.5),
    new THREE.Vector3(2.8, 1.05, -0.55), new THREE.Vector3(2.55, 0.55, -0.6),
  ]);
  addMesh(e, new THREE.TubeGeometry(trunkCurve, 24, 0.30, 12), gray, 0, 0, 0);
  sph(e, gray, 2.5, 0.48, -0.62, 0.26, 0.26, 0.26);
  sph(e, gray, 2.4, 0.34, -0.63, 0.20, 0.20, 0.20);
  const tuskM = stdMat(0xf7f3e8, 0.5);
  coneM(e, tuskM, 2.32, 1.52, -0.42, 0.09, 0.85, 16, 2.65, 0, 0.35);
  coneM(e, tuskM, 2.18, 1.58, -0.18, 0.07, 0.65, 16, 2.7, 0, 0.25);
  for (const [lx, lz] of [[1.0, -0.45], [1.0, 0.45], [-1.0, -0.45], [-1.0, 0.45]]) {
    cylM(e, grayDark, lx, 0.75, lz, 0.30, 1.5);
    sph(e, grayDark, lx, 0.10, lz, 0.42, 0.18, 0.42);
  }
  for (const tx of [0.9, 1.05, 1.2]) {
    sph(e, white0(), tx, 0.12, -0.78, 0.07, 0.06, 0.07);
  }
  const tailCurve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(-1.85, 2.0, 0.05), new THREE.Vector3(-2.05, 1.45, 0.12), new THREE.Vector3(-2.0, 0.95, 0.18),
  ]);
  addMesh(e, new THREE.TubeGeometry(tailCurve, 12, 0.07, 8), grayDark, 0, 0, 0);
  coneM(e, stdMat(0x3a3f47, 0.95), -2.0, 0.82, 0.18, 0.11, 0.35, 12, Math.PI);
  sph(e, stdMat(0x222222, 0.35), 1.95, 2.45, -0.82, 0.09, 0.10, 0.07);
  sph(e, stdMat(0xffffff, 0.3, 0, 0xffffff, 0.8), 1.92, 2.49, -0.89, 0.03, 0.03, 0.03);
  flowerDots(parent, 5, 14);
}
function white0() { return stdMat(0xf7f3e8, 0.6); }

function buildHouse(parent, scene) {
  ground(parent, 0x5da85f);
  const wall = stdMat(0xf0dfbc, 0.9);
  const roofM = stdMat(0xb5502f, 0.9);
  boxM(parent, wall, 0, 1.35, 2, 4.6, 2.7, 3.0);
  const roof = coneM(parent, roofM, 0, 3.3, 2, 2.9, 1.5, 4, 0, Math.PI / 4);
  roof.scale.set(1.25, 1, 1.05);
  boxM(parent, stdMat(0x9c5a4a, 0.9), 1.3, 3.9, 2.2, 0.55, 1.1, 0.55);
  boxM(parent, stdMat(0x7a4a21, 0.8), 0, 0.95, 0.48, 0.85, 1.9, 0.1);
  const winM = stdMat(0xa8d4f0, 0.25, 0.1);
  for (const wx of [-1.3, 1.3]) boxM(parent, winM, wx, 1.7, 0.48, 0.85, 0.85, 0.08);
  boxM(parent, stdMat(0xcfc4ae, 1), 0, 0.03, -2.4, 1.1, 0.06, 3.6);
  leafTree(parent, -3.6, 1.5, 1.05, 0x2f7d46, 0xe53935);
  leafTree(parent, 3.8, 2.0, 0.85, 0x357a42);
  const fenceM = stdMat(0xf5efdd, 0.9);
  for (let fx = -4.4; fx <= 4.4; fx += 0.55) {
    if (Math.abs(fx) < 0.9) continue;
    boxM(parent, fenceM, fx, 0.45, -1.4, 0.12, 0.9, 0.12);
  }
  sph(parent, stdMat(0xffd94d, 0.4, 0, 0xffd94d, 1.4), -4.5, 5.6, 6, 0.7, 0.7, 0.7);
  clouds(parent);
  flowerDots(parent, 7, 20);
}

function buildMountains(parent, scene) {
  const lakeM = stdMat(0x37507e, 0.25, 0.2);
  const lake = addMesh(parent, new THREE.CircleGeometry(26, 48), lakeM, 0, 0.02, 2, 1, 1, 1, -Math.PI / 2);
  lake.castShadow = false;
  const mt = stdMat(0x5b4a8a, 0.95);
  const snow = stdMat(0xf4f6ff, 0.7);
  for (const [mx, mh] of [[-6.5, 3.4], [-3.2, 4.6], [0.4, 5.2], [3.8, 4.0], [6.8, 3.2]]) {
    coneM(parent, mt, mx, mh / 2, 9, 2.5, mh, 5);
    coneM(parent, snow, mx, mh - 0.4, 9, 0.75, 0.9, 5);
  }
  sph(parent, stdMat(0xffd27a, 0.4, 0, 0xff9e7a, 1.6), 0.4, 4.6, 10, 1.1, 1.1, 1.1);
  clouds(parent, 0xf7c8dd);
}

function buildRocket(parent, scene) {
  scene.background = new THREE.Color(0x11172e);
  scene.fog = null;
  const white = stdMat(0xf2f2f2, 0.35);
  const red = stdMat(0xd43d2f, 0.5);
  cylM(parent, white, 0, 2.2, 0, 0.55, 2.6);
  coneM(parent, red, 0, 4.1, 0, 0.55, 1.2, 24);
  cylM(parent, stdMat(0x7fb6d9, 0.15, 0.2), 0, 2.9, -0.48, 0.26, 0.18, 0, Math.PI / 2);
  boxM(parent, red, -0.62, 1.15, 0, 0.18, 1.2, 0.9, 0, 0);
  boxM(parent, red, 0.62, 1.15, 0, 0.18, 1.2, 0.9, 0, 0);
  coneM(parent, stdMat(0xf2994a, 0.5, 0, 0xf2994a, 2.0), 0, 0.55, 0, 0.34, 1.1, 20, Math.PI);
  sph(parent, stdMat(0xc97b4a, 0.9), 3.4, 3.4, 3, 1.05, 1.05, 1.05);
  const rng = mulberry32(42);
  const sm = stdMat(0xffffff, 0.4, 0, 0xffffff, 1.6);
  for (let i = 0; i < 70; i++) {
    sph(parent, sm, (rng() - 0.5) * 18, rng() * 7, 2 + rng() * 7, 0.04, 0.04, 0.04);
  }
}

function buildFlower(parent, scene) {
  ground(parent, 0x58a85e);
  cylM(parent, stdMat(0x2e7d32, 0.9), 0, 1.9, 0, 0.09, 3.8);
  sph(parent, stdMat(0x43a047, 0.9), -0.7, 1.6, 0, 0.7, 0.22, 0.3, 0, 0.5);
  sph(parent, stdMat(0x388e3c, 0.9), 0.7, 2.3, 0, 0.7, 0.22, 0.3, 0, -0.5);
  const petal = stdMat(0xff6b9d, 0.7);
  for (let k = 0; k < 8; k++) {
    const a = (k * Math.PI) / 4;
    sph(parent, petal, Math.cos(a) * 1.25, 3.9 + Math.sin(a) * 1.25, -0.15, 0.62, 0.62, 0.30);
  }
  sph(parent, stdMat(0xffd94d, 0.7), 0, 3.9, -0.35, 0.58, 0.58, 0.34);
  sph(parent, stdMat(0xffd94d, 0.4, 0, 0xffd94d, 1.2), 3.6, 4.6, 5, 0.55, 0.55, 0.55);
  clouds(parent);
  flowerDots(parent, 5, 20);
}

function buildLandscape(parent, scene) {
  ground(parent, 0x5da85f);
  sph(parent, stdMat(0xffd94d, 0.4, 0, 0xffd94d, 1.4), 4.5, 5.4, 7, 0.75, 0.75, 0.75);
  clouds(parent);
  leafTree(parent, -3.4, 2.0, 1.1, 0x2f7d46, 0xe53935);
  pineTree(parent, 3.6, 3.0, 1.2, 0x1d4a38);
  flowerDots(parent, 8, 18);
}

function disposeGroup(group) {
  group.traverse((o) => {
    o.geometry?.dispose();
    const mats = Array.isArray(o.material) ? o.material : [o.material];
    mats.forEach((m) => m?.dispose?.());
  });
}




export function buildSceneForPrompt(scene, prompt) {
  const group = new THREE.Group();
  scene.background = new THREE.Color(0x9fd4f5);
  scene.fog = new THREE.Fog(0xcfe9f7, 20, 48);
  const p = (prompt || "").toLowerCase();
  if (p.includes("elephant")) buildElephant(group, scene);
  else if (/house|home|cottage/.test(p)) buildHouse(group, scene);
  else if (/rocket|space/.test(p)) buildRocket(group, scene);
  else if (p.includes("flower")) buildFlower(group, scene);
  else if (/mountain|lake|sea|beach|island/.test(p)) buildMountains(group, scene);
  else buildLandscape(group, scene);
  return group;
}

// ---- Primitive-list builder (shared 800x600 scene specs from the Python
// renderers): each prim becomes an extruded/flat 3D shape, front-to-back
// by list order, so GIMP/Krita/Three.js/Blender comparisons share layout.
function _hexLerp(c0, c1, t) {
  const a = [1, 3, 5].map((i) => parseInt(c0.slice(i, i + 2), 16));
  const b = [1, 3, 5].map((i) => parseInt(c1.slice(i, i + 2), 16));
  // THREE.Color floats are working-space (linear); convert sRGB bytes.
  return new THREE.Color(
    ...a.map((v, i) => Math.pow((v + (b[i] - v) * t) / 255, 2.2)),
  );
}
// Camera sits at -Z looking toward +Z, so world +X appears on the left of
// frame; negate X so prims keep their 2D left-to-right orientation.
const _px = (x) => (400 - x) / 100;
const _py = (y) => (300 - y) / 100;

export function buildPrimsScene(scene, prims) {
  const group = new THREE.Group();
  scene.background = new THREE.Color(0xffffff);
  scene.fog = null;
  const n = prims.length;
  prims.forEach(([layer, op, args, color, size], idx) => {
    const z = (n - idx) * 0.02;
    if (op === "rect") {
      const [x, y, w, h] = args;
      addMesh(group, new THREE.BoxGeometry(w / 100, h / 100, 0.18),
        stdMat(color, 0.9), _px(x + w / 2), _py(y + h / 2), z);
    } else if (op === "ellipse") {
      const [x, y, w, h] = args;
      const m = addMesh(group, new THREE.SphereGeometry(1, 24, 16), stdMat(color, 0.9),
        _px(x + w / 2), _py(y + h / 2), z, w / 200, h / 200, 0.16);
      m.castShadow = false;
    } else if (op === "poly") {
      const shape = new THREE.Shape(args.map(([x, y]) => new THREE.Vector2(_px(x), _py(y))));
      const geo = new THREE.ExtrudeGeometry(shape, { depth: 0.18, bevelEnabled: false });
      addMesh(group, geo, stdMat(color, 0.9), 0, 0, z - 0.09);
    } else if (op === "line") {
      const pts = args.map(([x, y]) => new THREE.Vector3(_px(x), _py(y), z));
      const curve = new THREE.CatmullRomCurve3(pts);
      const geo = new THREE.TubeGeometry(curve, Math.max(8, args.length * 3), Math.max(0.015, (size || 4) / 200), 8);
      addMesh(group, geo, stdMat(color, 0.9), 0, 0, 0);
    } else if (op === "grad") {
      const [x, y, w, h] = args;
      const [c0, c1] = color;
      for (let yy = y; yy < y + h; yy += 16) {
        const t = (yy - y) / Math.max(1, h - 1);
        const hh = Math.min(16, y + h - yy);
        addMesh(group, new THREE.BoxGeometry(w / 100, hh / 100, 0.18),
          new THREE.MeshStandardMaterial({ color: _hexLerp(c0, c1, t), roughness: 0.95 }),
          _px(x + w / 2), _py(yy + hh / 2), z);
      }
    }
  });
  return group;
}
