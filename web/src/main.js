import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { loadRifle, PART_INFO, hingeMatrix, ease, fx, fz } from './rifle.js';
import { createStrip } from './strip.js';
import { createFire } from './fire.js';
import { createAudio } from './audio.js';
import { FLOOR } from './effects.js';

const $ = (id) => document.getElementById(id);
const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
const V = (x, y, z) => new THREE.Vector3(x, y, z);
const HFOV = 2 * Math.atan(18 / 70);

// ---------------- renderer and studio ----------------
const stage = $('stage');
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' });
renderer.toneMapping = THREE.NeutralToneMapping;
renderer.toneMappingExposure = 1.0;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;
stage.prepend(renderer.domElement);
renderer.domElement.setAttribute('aria-label', 'K2 소총 3D 모델. 끌어서 돌리고 휠로 확대합니다.');

const scene = new THREE.Scene();
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentRotation.set(Math.PI / 2, 0, 0);
scene.environmentIntensity = 0.62;

const key = new THREE.DirectionalLight(0xfff2e0, 2.6);
key.position.set(0.5, -0.9, 1.3);
key.castShadow = true;
key.shadow.mapSize.set(2048, 2048);
Object.assign(key.shadow.camera, { left: -1.1, right: 1.1, top: 1.1, bottom: -1.1, near: 0.2, far: 4 });
key.shadow.bias = -0.0003;
key.shadow.normalBias = 0.0015;
key.shadow.radius = 4;
const rim = new THREE.DirectionalLight(0xcfe0ff, 1.7);
rim.position.set(-0.7, 1.0, 0.5);
const fill = new THREE.DirectionalLight(0xdfe6ff, 0.6);
fill.position.set(-1.0, -0.5, 0.1);
scene.add(key, rim, fill);

const fade = document.createElement('canvas');
fade.width = fade.height = 256;
{
  const g = fade.getContext('2d');
  const grad = g.createRadialGradient(128, 128, 20, 128, 128, 128);
  grad.addColorStop(0, '#fff');
  grad.addColorStop(0.55, '#bbb');
  grad.addColorStop(1, '#000');
  g.fillStyle = grad;
  g.fillRect(0, 0, 256, 256);
}
const floor = new THREE.Mesh(new THREE.PlaneGeometry(4.2, 3.2),
  new THREE.MeshStandardMaterial({ color: 0x1f2418, roughness: 1, metalness: 0, alphaMap: new THREE.CanvasTexture(fade), transparent: true, envMapIntensity: 0.1 }));
floor.receiveShadow = true;
floor.position.z = -0.45;
scene.add(floor);

const camera = new THREE.PerspectiveCamera(20, 1, 0.01, 30);
camera.up.set(0, 0, 1);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.dampingFactor = 0.09;
controls.minDistance = 0.12;
controls.maxDistance = 8;

let panelInset = { x: 0, y: 0 };
function resize() {
  const w = stage.clientWidth, h = stage.clientHeight;
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.fov = THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(HFOV / 2) / camera.aspect));
  // keep the model centred in the part of the stage the side panel does not cover
  const wide = w > 860;
  panelInset = wide ? { x: $('panel').offsetWidth + 24, y: 0 } : { x: 0, y: 0 };
  if (panelInset.x) camera.setViewOffset(w, h, panelInset.x / 2, 0, w, h);
  else camera.clearViewOffset();
  camera.updateProjectionMatrix();
}
new ResizeObserver(resize).observe(stage);

/** Camera goal from a target, a view direction and the width in metres that must be visible. */
function goalPosition(view) {
  const w = stage.clientWidth, h = stage.clientHeight;
  const freeW = Math.max(200, w - panelInset.x);
  const visibleW = view.width * (w / freeW);
  const forWidth = visibleW / (2 * Math.tan(HFOV / 2));
  const forHeight = (view.width * 0.56) / (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2) * (w < h ? 1 : 0.9));
  return view.target.clone().addScaledVector(view.direction, Math.max(forWidth, forHeight));
}

// ---------------- messages, captions, labels ----------------
let toastTimer = 0;
function toast(message) {
  const el = $('toast');
  el.textContent = message;
  el.dataset.show = 'true';
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.dataset.show = 'false'; }, 2600);
}
function caption(step, title, note) {
  $('caption').hidden = !title;
  $('captionStep').textContent = step;
  $('captionStep').hidden = !step;
  $('captionTitle').textContent = title;
  $('captionNote').textContent = note;
}

const labelLayer = $('labels');
function drawLabels(list, rifle) {
  while (labelLayer.children.length < list.length) labelLayer.append(document.createElement('span'));
  [...labelLayer.children].forEach((el, i) => { el.hidden = i >= list.length; });
  if (!list.length) return;
  const w = stage.clientWidth, h = stage.clientHeight;
  const spots = list.map(([name, text]) => {
    const unit = rifle.units.get(name);
    const m = unit.objects[0].matrix.clone().multiply(unit.rest[0].clone().invert());
    const low = V(unit.center.x, unit.center.y, unit.box.min.z).applyMatrix4(m).project(camera);
    return { text, x: (low.x + 1) / 2 * w, y: (1 - low.y) / 2 * h };
  }).sort((a, b) => Math.round(a.y / 40) - Math.round(b.y / 40) || a.x - b.x);
  const placed = [];
  spots.forEach((s, i) => {
    const el = labelLayer.children[i];
    el.textContent = s.text;
    const width = el.offsetWidth, height = el.offsetHeight;
    let top = s.y + 8;
    while (placed.some((p) => s.x - width / 2 < p.r && s.x + width / 2 > p.l && top < p.b && top + height > p.t)) top += 6;
    placed.push({ l: s.x - width / 2, r: s.x + width / 2, t: top, b: top + height });
    el.style.translate = `${Math.round(s.x - width / 2)}px ${Math.round(top)}px`;
  });
}

/** Screen rectangle (stage pixels) of a unit, from the boxes of its parts. */
function screenBox(rifle, unit) {
  const box = new THREE.Box3();
  rifle.units.get(unit).objects.forEach((o) => box.expandByObject(o));
  const w = stage.clientWidth, h = stage.clientHeight, p = new THREE.Vector3();
  const r = { l: Infinity, t: Infinity, r: -Infinity, b: -Infinity };
  for (let i = 0; i < 8; i++) {
    p.set(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z).project(camera);
    const x = (p.x + 1) / 2 * w, y = (1 - p.y) / 2 * h;
    r.l = Math.min(r.l, x); r.r = Math.max(r.r, x); r.t = Math.min(r.t, y); r.b = Math.max(r.b, y);
  }
  return r;
}
const SMALL = 90; // px: below this a part gets a ring and a wider click area

const ringLayer = $('rings');
function drawRings(units, rifle) {
  const small = units.map((u) => screenBox(rifle, u)).filter((r) => Math.max(r.r - r.l, r.b - r.t) < SMALL);
  while (ringLayer.children.length < small.length) ringLayer.append(document.createElement('span'));
  [...ringLayer.children].forEach((el, i) => {
    el.hidden = i >= small.length;
    if (el.hidden) return;
    const r = small[i], size = Math.max(36, Math.max(r.r - r.l, r.b - r.t) + 16);
    el.style.width = el.style.height = `${size}px`;
    el.style.translate = `${(r.l + r.r - size) / 2}px ${(r.t + r.b - size) / 2}px`;
  });
}

// ---------------- explore mode ----------------
const P_PIN = V(fx(968), 0, fz(262));
const P_STOCK = V(fx(1362), -0.017, 0);
const SPREAD = {
  upper: [0, 0, 0.12], lower: [0, 0, -0.06], stock: [-0.1, 0, -0.06], selector: [0, 0.09, -0.06], trigger: [0, 0, -0.13],
  release: [0, -0.09, -0.06], pivot_pin: [0, 0.11, -0.01], carrier: [-0.17, 0, 0.23], bolt: [-0.02, 0, 0.26],
  extractor: [0.0, -0.04, 0.29], extractor_pin: [0.0, -0.04, 0.32], cam_pin: [-0.17, 0, 0.29], firing_pin: [-0.33, 0, 0.23],
  retaining_pin: [-0.17, -0.07, 0.23], oprod: [0.0, 0, 0.18], handle: [-0.17, -0.11, 0.2], recoil: [-0.36, 0, 0.12],
  regulator: [0.1, 0, 0.12], guard_l: [0, 0.1, 0.12], guard_r: [0, -0.1, 0.12], screw: [0, 0.17, 0.12],
  magazine: [0, 0, -0.17], mag_floor: [0.02, 0, -0.23], follower: [-0.11, 0, -0.17], mag_spring: [0.11, 0, -0.18],
  round_a: [0, 0, -0.11], round_b: [0, 0, -0.135],
};
const UPPER_GROUP = ['upper', 'carrier', 'bolt', 'extractor', 'extractor_pin', 'cam_pin', 'firing_pin', 'retaining_pin', 'oprod', 'handle', 'recoil', 'regulator', 'guard_l', 'guard_r', 'screw'];
const MAG_GROUP = ['magazine', 'mag_floor', 'follower', 'mag_spring', 'round_a', 'round_b'];

const PRESETS = {
  quarter: { target: V(0.03, 0, -0.04), direction: V(-0.45, -0.85, 0.32).normalize(), width: 1.18 },
  left: { target: V(0.03, 0, -0.06), direction: V(0, 1, 0.0001).normalize(), width: 1.14 },
  right: { target: V(0.03, 0, -0.06), direction: V(0, -1, 0.0001).normalize(), width: 1.14 },
  top: { target: V(0.03, 0, 0), direction: V(0, -0.02, 1).normalize(), width: 1.14 },
  muzzle: { target: V(0.4, 0, 0.01), direction: V(0.62, -0.72, 0.3).normalize(), width: 0.36 },
  receiver: { target: V(-0.07, 0, -0.02), direction: V(0.12, 0.96, 0.24).normalize(), width: 0.38 },
};

function createExplore(app) {
  const { rifle } = app;
  const value = { explode: 0, fold: 0, open: 0, mag: 0 };
  const goal = { ...value };
  let selected = null;

  function select(part) {
    selected = part;
    const info = part && PART_INFO[part];
    $('partCard').hidden = !info;
    if (info) { $('partName').textContent = info[0]; $('partText').textContent = info[1]; }
    app.syncHighlight();
  }
  const on = (id, event, fn) => $(id).addEventListener(event, fn);
  on('explode', 'input', (e) => { goal.explode = e.target.value / 100; widen(); });
  on('fold', 'change', (e) => { goal.fold = e.target.checked ? 1 : 0; });
  on('openUpper', 'change', (e) => { goal.open = e.target.checked ? 1 : 0; });
  on('dropMag', 'change', (e) => { goal.mag = e.target.checked ? 1 : 0; });
  on('xray', 'change', (e) => { rifle.setXray(e.target.checked); });
  on('spin', 'change', (e) => { controls.autoRotate = e.target.checked; controls.autoRotateSpeed = 1.2; });
  on('partClose', 'click', () => select(null));
  document.querySelectorAll('[data-view]').forEach((b) => b.addEventListener('click', () => app.flyTo(PRESETS[b.dataset.view])));

  let wide = false;
  function widen() {
    const now = goal.explode > 0.35;
    if (now === wide) return;
    wide = now;
    app.flyTo(now ? { target: V(-0.06, 0, 0.02), direction: V(-0.3, -0.92, 0.24).normalize(), width: 1.45 } : PRESETS.quarter);
  }

  return {
    name: 'explore',
    get selected() { return selected; },
    enter() {
      rifle.setXray($('xray').checked);
      app.caption('', '', '');
      controls.autoRotate = $('spin').checked;
      app.cameraFollow = false;
      app.flyTo(PRESETS.quarter);
    },
    leave() {
      controls.autoRotate = false;
      select(null);
      app.fire.hideMagazine();
      rifle.clearSeeThrough();
      rifle.visible('mag_round_top', true);
      rifle.visible('mag_round_second', true);
    },
    update(dt) {
      const k = reduceMotion ? 1 : 1 - Math.exp(-dt / 0.16);
      for (const name in value) value[name] += (goal[name] - value[name]) * k;
      const openM = hingeMatrix([0, 1, 0], P_PIN, (Math.PI / 6) * value.open);
      const foldM = hingeMatrix([0, 0, 1], P_STOCK, Math.PI * value.fold);
      const spread = ease(value.explode);
      // seen through, an assembled magazine shows its thirty rounds
      const loaded = $('xray').checked && spread < 0.01 ? app.fire.fillMagazine(30, -0.13 * value.mag) : null;
      if (!loaded) app.fire.hideMagazine();
      rifle.visible('mag_round_top', !loaded);
      rifle.visible('mag_round_second', !loaded);
      rifle.apply((name) => {
        if (loaded?.[name]) return loaded[name];
        const s = SPREAD[name] ?? [0, 0, 0];
        const m = new THREE.Matrix4().makeTranslation(s[0] * spread, s[1] * spread, s[2] * spread);
        if (UPPER_GROUP.includes(name)) m.multiply(openM);
        if (name === 'stock') m.multiply(foldM);
        if (MAG_GROUP.includes(name)) m.multiply(new THREE.Matrix4().makeTranslation(0, 0, -0.13 * value.mag));
        return m;
      });
    },
    camera: () => null,
    labels: () => [],
    guideUnits: () => [],
    click(unit, part) { select(part ?? null); return true; },
    key(event) {
      if (event.key === 'Escape') select(null);
      else if (event.code === 'KeyX') $('xray').click();
      else if (event.code === 'KeyF') $('fold').click();
      else return false;
      return true;
    },
  };
}

// ---------------- app ----------------
async function start() {
  const rifle = await loadRifle($('model').textContent.trim(), JSON.parse($('stripData').textContent).units);
  const stripData = JSON.parse($('stripData').textContent);
  scene.add(rifle.root);
  const audio = createAudio();
  let mode = null;
  let hovered = null;
  let flight = null;

  const app = {
    rifle, scene, toast, caption,
    kick: 0,
    cameraFollow: false,
    shake: () => $('shake').checked && !reduceMotion,
    flyTo(view) { flight = view; app.cameraFollow = false; },
    syncHighlight() {
      const guide = mode.guideUnits().flatMap((u) => rifle.units.get(u)?.objects.map((o) => o.name) ?? []);
      const picked = mode.name === 'explore' ? mode.selected : null;
      const names = guide.length ? guide : [picked, hovered].filter(Boolean);
      rifle.highlight(names, 0xffa62b, guide.length ? 0.45 : picked ? 0.32 : 0.16);
    },
  };

  app.fire = createFire(app, audio);
  const modes = { explore: createExplore(app), strip: createStrip(app, stripData), fire: app.fire };
  const floors = { explore: -0.45, strip: -0.58, fire: FLOOR };

  function setMode(name) {
    if (!modes[name]) name = 'explore';
    mode?.leave();
    mode = modes[name];
    document.body.dataset.mode = name;
    floor.position.z = floors[name];
    floor.visible = name !== 'strip'; // the strip layout is a flat board, shadows on a floor only confuse it
    document.querySelector(`input[name="mode"][value="${name}"]`).checked = true;
    hovered = null;
    flight = null;
    mode.enter();
    app.syncHighlight();
    if (name !== 'explore') { const v = mode.camera(); if (v) { flight = v; } }
    history.replaceState(null, '', `#${name}`);
  }
  document.querySelectorAll('input[name="mode"]').forEach((r) => r.addEventListener('change', () => setMode(r.value)));
  addEventListener('hashchange', () => { const name = location.hash.slice(1); if (modes[name] && modes[name] !== mode) setMode(name); });

  // pointer: hover names a part, a click without dragging acts on it
  const ray = new THREE.Raycaster();
  const mouse = new THREE.Vector2();
  let down = null;
  let hoverAt = null;
  const tip = $('tip');

  function pick(x, y) {
    const rect = renderer.domElement.getBoundingClientRect();
    mouse.set(((x - rect.left) / rect.width) * 2 - 1, -((y - rect.top) / rect.height) * 2 + 1);
    ray.setFromCamera(mouse, camera);
    const hits = ray.intersectObject(rifle.root, true).filter((h) => h.object.userData.part && h.object.parent.visible);
    // in guided mode the glowing part wins even when something covers it
    const wanted = new Set(mode?.guideUnits() ?? []);
    const target = wanted.size ? hits.find((h) => wanted.has(rifle.unitOf.get(h.object.userData.part))) : null;
    const solid = target ?? hits.find((h) => !rifle.isSeeThrough(h.object.userData.part)) ?? hits[0];
    return solid?.object.userData.part ?? null;
  }

  renderer.domElement.addEventListener('pointerdown', (e) => { down = { x: e.clientX, y: e.clientY }; });
  renderer.domElement.addEventListener('pointermove', (e) => { hoverAt = e.pointerType === 'mouse' && !e.buttons ? { x: e.clientX, y: e.clientY } : null; if (!hoverAt) tip.hidden = true; });
  renderer.domElement.addEventListener('pointerleave', () => { hoverAt = null; tip.hidden = true; hovered = null; app.syncHighlight(); });
  /** A click close to a small glowing part counts as a click on it. */
  function nearGuide(x, y) {
    const rect = stage.getBoundingClientRect();
    return mode.guideUnits().find((u) => {
      const r = screenBox(rifle, u);
      return Math.max(r.r - r.l, r.b - r.t) < SMALL && x - rect.left > r.l - 16 && x - rect.left < r.r + 16 && y - rect.top > r.t - 16 && y - rect.top < r.b + 16;
    });
  }
  renderer.domElement.addEventListener('pointerup', (e) => {
    if (!down || Math.hypot(e.clientX - down.x, e.clientY - down.y) > 6) return;
    const part = pick(e.clientX, e.clientY);
    const hit = part ? rifle.unitOf.get(part) : null;
    tip.hidden = true; // the view may move away under a resting mouse
    hovered = null;
    mode.click(mode.guideUnits().includes(hit) ? hit : nearGuide(e.clientX, e.clientY) ?? hit, part);
    app.syncHighlight();
  });
  // only a real camera gesture hands the view to the user; clicking a part does not
  function takeCamera() {
    flight = null;
    app.cameraFollow = false;
    for (const id of ['stripCam', 'fireCam']) $(id).checked = false;
  }
  renderer.domElement.addEventListener('wheel', takeCamera, { passive: true });
  renderer.domElement.addEventListener('pointermove', (e) => {
    if (down && e.buttons && Math.hypot(e.clientX - down.x, e.clientY - down.y) > 6) takeCamera();
  });

  addEventListener('keydown', (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.target.matches('input[type="range"]') && e.key.startsWith('Arrow')) return;
    if (e.code === 'Space' && e.target.matches('button, input, summary') && mode.name !== 'fire') return;
    if (mode.key(e)) e.preventDefault();
  });
  addEventListener('keyup', (e) => mode.keyup?.(e));
  addEventListener('blur', () => mode.keyup?.({ code: 'Space' }));

  const offset = V(0, 0, 0);
  let last = performance.now();
  let guidePulse = 0;
  camera.position.copy(goalPosition({ target: PRESETS.quarter.target, direction: V(-0.75, -0.6, 0.4).normalize(), width: 1.4 }));
  controls.target.copy(PRESETS.quarter.target);
  resize();
  setMode(location.hash.slice(1) || 'explore');
  $('loading').remove();

  renderer.setAnimationLoop((now) => {
    const dt = Math.min(0.1, Math.max(0, (now - last) / 1000));
    last = now;
    mode.update(dt);

    if (hoverAt) {
      const part = pick(hoverAt.x, hoverAt.y);
      const info = part && PART_INFO[part];
      tip.hidden = !info;
      if (info) {
        const rect = stage.getBoundingClientRect();
        tip.textContent = info[0];
        tip.style.translate = `${hoverAt.x - rect.left + 14}px ${hoverAt.y - rect.top + 14}px`;
      }
      renderer.domElement.style.cursor = info ? 'pointer' : 'grab';
      if (part !== hovered) { hovered = part; app.syncHighlight(); }
      hoverAt = null;
    }
    if (mode.guideUnits().length) {
      guidePulse += dt;
      if (guidePulse > 0.05) {
        guidePulse = 0;
        const names = mode.guideUnits().flatMap((u) => rifle.units.get(u)?.objects.map((o) => o.name) ?? []);
        rifle.highlight(names, 0xffa62b, 0.3 + 0.25 * Math.sin(now / 220));
      }
    }

    camera.position.sub(offset);
    offset.set(0, 0, 0);
    const view = app.cameraFollow ? mode.camera() : flight;
    if (view) {
      const k = reduceMotion ? 1 : 1 - Math.exp(-dt / (app.cameraFollow ? 0.22 : 0.3));
      const to = goalPosition(view);
      controls.target.lerp(view.target, k);
      camera.position.lerp(to, k);
      if (flight && camera.position.distanceTo(to) < 0.002) flight = null;
    }
    controls.update();
    if (app.kick > 0) {
      app.kick = Math.max(0, app.kick - dt * 9);
      offset.set((Math.random() - 0.5), (Math.random() - 0.5), (Math.random() - 0.5)).multiplyScalar(0.006 * app.kick);
      camera.position.add(offset);
    }
    rifle.root.updateMatrixWorld(true);
    renderer.render(scene, camera);
    drawLabels(mode.labels(), rifle);
    drawRings(mode.guideUnits(), rifle);
  });
  // handles for checking the viewer from the console and in automated tests
  window.k2 = { app, modes, setMode, pick, get mode() { return mode; }, rifle, renderer };
}

start().catch((error) => {
  console.error(error);
  $('loading').textContent = `모델을 여는 중 문제가 생겼습니다: ${error.message}. 최신 Chrome 또는 Edge에서 열어 주세요.`;
});
