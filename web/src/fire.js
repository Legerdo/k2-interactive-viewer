// Operating and firing: selector, trigger, bolt cycle, feeding, ejection, recoil. Timing matches anim.py.
import * as THREE from 'three';
import { fx, fz, ease, hingeMatrix, poseMatrix } from './rifle.js';
import { Tumblers, createMuzzleEffects } from './effects.js';

const X_FACE = 0.012; // bolt face when closed
const CYCLE = 0.075; // about 800 rounds per minute
const MAG_SIZE = 30;
const SELECTOR_ANGLE = { safe: 180, semi: 90, burst: -90, auto: 0 };
const P_SELECTOR = new THREE.Vector3(fx(1205), 0.0165, fz(280));
const P_TRIGGER = new THREE.Vector3(fx(1172), 0, fz(310));
const DEG = Math.PI / 180;

// centre line of the rounds inside the magazine (photo pixels), top to bottom
const PATH = [[1037, 262], [1036, 320], [1031, 375], [1022, 430], [1010, 480], [992, 535]].map(([u, v]) => new THREE.Vector2(fx(u), fz(v)));
const LENGTHS = PATH.slice(1).map((p, i) => p.distanceTo(PATH[i]));
const TOTAL = LENGTHS.reduce((a, b) => a + b, 0);
const PITCH = (TOTAL - 0.012) / MAG_SIZE;

function along(s) {
  let i = 0;
  while (i < LENGTHS.length - 1 && s > LENGTHS[i]) s -= LENGTHS[i++];
  const t = Math.min(1, s / LENGTHS[i]);
  const point = PATH[i].clone().lerp(PATH[i + 1], t);
  const dir = PATH[i + 1].clone().sub(PATH[i]).normalize();
  return { x: point.x, z: point.y, tilt: Math.atan2(-dir.x, -dir.y) };
}

export function createFire(app, audio) {
  const { rifle, scene } = app;
  const $ = (id) => document.getElementById(id);
  const effects = createMuzzleEffects(scene, rifle.root);
  const cases = new Tumblers(scene, rifle.templates.casing, 150, 0.0447, 0.0048);
  const lives = new Tumblers(scene, rifle.templates.round, 30, 0.0574, 0.0048, 0.0287);
  cases.onBounce = (impact) => audio.clink(impact, soundRate());

  // thirty rounds stacked inside the magazine, and the one on its way into the chamber
  const stack = [];
  rifle.templates.round.traverse((o) => {
    if (!o.isMesh) return;
    o.updateMatrix();
    const material = o.material.clone();
    if (material.name === 'brass') material.color.setRGB(0.78, 0.5, 0.14);
    const mesh = new THREE.InstancedMesh(o.geometry.clone().applyMatrix4(o.matrix), material, MAG_SIZE);
    mesh.frustumCulled = false;
    rifle.root.add(mesh);
    stack.push(mesh);
  });
  const chamberRound = rifle.templates.round.clone(true);
  rifle.root.add(chamberRound);

  const state = {
    selector: 'safe', chambered: false, held: false, rounds: MAG_SIZE, shots: 0,
    trigger: false, queued: 0, lever: 180, time: 0, shotAt: -10, ejectAt: -1, stripAt: -1,
    lastShot: false, charge: null, release: null, reload: null, pulled: 0, recoil: 0, recoilSpeed: 0,
  };
  let scale = 1;
  const soundRate = () => Math.max(0.3, Math.sqrt(scale));

  // ---------------- bolt carrier position (negative = rearward) ----------------
  function carrierX() {
    if (state.charge) return state.charge.x;
    if (state.release) return state.release.x;
    const dt = state.time - state.shotAt;
    const rest = state.held ? -0.068 : 0;
    if (dt < 0 || dt >= 0.068) return rest;
    if (dt < 0.004) return 0;
    if (dt < 0.030) return -0.080 * Math.sin((dt - 0.004) / 0.026 * Math.PI / 2);
    if (dt < 0.040) return -0.080 + 0.0025 * Math.sin((dt - 0.030) / 0.010 * Math.PI);
    const x = -0.080 * (1 - ((dt - 0.040) / 0.028) ** 2);
    return state.lastShot ? Math.min(x, -0.068) : x;
  }
  const boltX = () => Math.min(0, carrierX() + 0.006);
  const roll = () => 22.5 * DEG * Math.min(1, Math.max(0, -carrierX() / 0.006));

  const portPosition = () => {
    rifle.root.updateMatrixWorld(true);
    return rifle.root.localToWorld(new THREE.Vector3(X_FACE + boltX() + 0.022, -0.004, 0.001));
  };
  const rnd = (a, b) => a + Math.random() * (b - a);

  // ---------------- actions ----------------
  function shoot() {
    state.chambered = false;
    state.shotAt = state.time;
    state.ejectAt = state.time + 0.019;
    state.stripAt = state.time + 0.045;
    state.lastShot = state.rounds === 0;
    state.shots++;
    state.recoilSpeed += 1;
    effects.shot();
    audio.shot(soundRate());
    if (app.shake()) app.kick = 1;
    refresh();
  }

  function pullTrigger() {
    if (state.trigger) return;
    state.trigger = true;
    if (state.selector === 'safe') { audio.click(900, 0.15); app.toast('안전 상태입니다. 조정간을 단발, 점사, 연발 중 하나로 바꾸세요.'); return; }
    if (state.charge || state.reload || state.release) return;
    if (!state.chambered && state.time - state.shotAt > CYCLE) {
      audio.click(1800, 0.3);
      app.toast(state.held ? '노리쇠가 뒤에 걸려 있습니다. 탄창을 갈고 노리쇠 멈치를 누르세요.' : '약실이 비어 있습니다. 장전손잡이를 당기세요.');
      return;
    }
    state.queued = state.selector === 'burst' ? 3 : 1;
  }
  const releaseTrigger = () => { state.trigger = false; };

  function chargeHandle() {
    if (state.charge || state.reload) return;
    state.queued = 0;
    state.charge = { t: 0, x: state.held ? -0.068 : 0, from: state.held ? -0.068 : 0, ejected: false };
    state.held = false;
    state.release = null;
    state.shotAt = -10;
    audio.clack(soundRate());
  }

  function boltRelease() {
    if (!state.held || state.reload || state.charge) return app.toast(state.held ? '잠시 기다리세요.' : '노리쇠가 걸려 있지 않습니다.');
    state.held = false;
    state.shotAt = -10;
    state.release = { t: 0, x: -0.068 };
    audio.clack(soundRate());
  }

  function reload() {
    if (state.reload || state.charge) return;
    state.queued = 0;
    state.reload = { t: 0, y: 0, swapped: false };
    audio.click(1300, 0.4);
  }

  function chamber() {
    if (state.rounds > 0) { state.rounds--; state.chambered = true; }
    else state.held = true;
    refresh();
  }

  function setSelector(mode) {
    if (state.selector === mode) return;
    state.selector = mode;
    state.queued = 0;
    audio.click(2000, 0.35);
    const radio = document.querySelector(`input[name="selector"][value="${mode}"]`);
    if (radio) radio.checked = true;
    refresh();
  }

  // ---------------- simulation ----------------
  function step(dt) {
    state.time += dt;
    // fire the next queued shot as soon as the action is closed again
    const wantsAuto = state.trigger && state.selector === 'auto';
    if ((state.queued > 0 || wantsAuto) && state.chambered && !state.charge && !state.reload && state.time - state.shotAt >= CYCLE && state.selector !== 'safe') {
      if (state.queued > 0) state.queued--;
      shoot();
    }
    if (!state.chambered && state.time - state.shotAt > CYCLE * 2) state.queued = 0;

    if (state.ejectAt >= 0 && state.time >= state.ejectAt) {
      state.ejectAt = -1;
      cases.spawn(portPosition(), new THREE.Vector3(rnd(0.2, 0.55), rnd(-1.25, -0.85), rnd(0.8, 1.15)),
        new THREE.Vector3(rnd(-12, 12), rnd(10, 25), rnd(-45, -28)));
      refresh();
    }
    if (state.stripAt >= 0 && state.time >= state.stripAt) {
      state.stripAt = -1;
      chamber();
    }

    if (state.charge) {
      const c = state.charge;
      c.t += dt;
      if (c.t < 0.28) c.x = c.from + (-0.085 - c.from) * ease(c.t / 0.28);
      else if (c.t < 0.42) c.x = -0.085;
      else c.x = -0.085 * (1 - Math.min(1, (c.t - 0.42) / 0.07) ** 2);
      if (!c.ejected && c.t >= 0.22) {
        c.ejected = true;
        if (state.chambered) {
          state.chambered = false;
          lives.spawn(portPosition(), new THREE.Vector3(rnd(0.05, 0.2), rnd(-0.7, -0.45), rnd(0.4, 0.7)), new THREE.Vector3(rnd(-8, 8), rnd(4, 12), rnd(-18, -8)));
        }
        refresh();
      }
      if (c.t >= 0.49) { state.charge = null; audio.clack(soundRate()); chamber(); }
    }
    if (state.release) {
      state.release.t += dt;
      state.release.x = -0.068 * (1 - Math.min(1, state.release.t / 0.035) ** 2);
      if (state.release.t >= 0.035) { state.release = null; chamber(); }
    }
    if (state.reload) {
      const r = state.reload;
      r.t += dt;
      if (r.t < 0.55) r.y = -0.5 * 9.81 * r.t * r.t * 0.2;
      else {
        if (!r.swapped) { r.swapped = true; state.rounds = MAG_SIZE; refresh(); }
        r.y = -0.24 * (1 - ease((r.t - 0.55) / 0.55));
      }
      if (r.t >= 1.15) {
        state.reload = null;
        audio.clack(soundRate());
        if (state.held) app.toast('노리쇠 멈치(B)를 누르거나 장전손잡이(C)를 당기세요.');
        refresh();
      }
    }

    // recoil as a damped spring
    const pushed = (state.recoilSpeed * Math.exp(-dt / 0.007));
    state.recoil += (state.recoilSpeed - pushed) * (1 - Math.exp(-dt / 0.02));
    state.recoilSpeed = pushed;
    state.recoil *= Math.exp(-dt / 0.065);

    const goal = SELECTOR_ANGLE[state.selector];
    state.lever += Math.sign(goal - state.lever) * Math.min(Math.abs(goal - state.lever), 900 * dt);
    state.pulled += ((state.trigger && state.selector !== 'safe' ? 1 : 0) - state.pulled) * (1 - Math.exp(-dt / 0.012));

    effects.step(dt);
    cases.step(dt);
    lives.step(dt);
  }

  // ---------------- pose ----------------
  const identity = new THREE.Matrix4();
  const translate = (x, y = 0, z = 0) => new THREE.Matrix4().makeTranslation(x, y, z);

  /** Stack `rounds` cartridges in the magazine (shifted by magZ) and place the follower and spring under them. */
  function fillMagazine(rounds, magZ) {
    const follower = along(Math.min(TOTAL, rounds * PITCH + 0.006));
    const followerRest = along(0.017);
    const springBottom = fz(522);
    const springScale = Math.max(0.12, (fz(304) + (follower.z - followerRest.z) - springBottom) / (fz(304) - springBottom));
    const m = new THREE.Matrix4(), q = new THREE.Quaternion(), one = new THREE.Vector3(1, 1, 1), p = new THREE.Vector3();
    const up = new THREE.Vector3(0, 1, 0);
    for (let i = 0; i < rounds; i++) {
      const spot = along(i * PITCH);
      q.setFromAxisAngle(up, spot.tilt);
      p.set(spot.x - 0.029 * Math.cos(spot.tilt), i % 2 ? 0.0023 : -0.0023, spot.z + 0.029 * Math.sin(spot.tilt) + magZ);
      m.compose(p, q, one);
      stack.forEach((mesh) => mesh.setMatrixAt(i, m));
    }
    stack.forEach((mesh) => { mesh.visible = true; mesh.count = rounds; mesh.instanceMatrix.needsUpdate = true; });
    return {
      follower: translate(follower.x - followerRest.x, 0, magZ + follower.z - followerRest.z),
      mag_spring: translate(0, 0, magZ + springBottom * (1 - springScale)).multiply(new THREE.Matrix4().makeScale(1, 1, springScale)),
    };
  }

  function pose() {
    const cx = carrierX(), bx = boltX(), turn = new THREE.Matrix4().makeRotationX(roll());
    const magY = state.reload?.y ?? 0;
    const magazine = fillMagazine(state.rounds, magY);

    const units = {
      carrier: translate(cx), oprod: translate(cx), handle: translate(cx), retaining_pin: translate(cx), firing_pin: translate(cx), cam_pin: translate(cx).multiply(turn),
      bolt: translate(bx).multiply(turn), extractor: translate(bx).multiply(turn), extractor_pin: translate(bx).multiply(turn),
      selector: hingeMatrix([0, 1, 0], P_SELECTOR, state.lever * DEG),
      trigger: hingeMatrix([0, 1, 0], P_TRIGGER, 13 * DEG * state.pulled),
      magazine: translate(0, 0, magY), mag_floor: translate(0, 0, magY), round_a: translate(0, 0, magY), round_b: translate(0, 0, magY),
      follower: magazine.follower, mag_spring: magazine.mag_spring,
    };
    const squeeze = Math.max(0.3, 1 + cx / 0.18);
    const springPose = translate(-0.168 * (1 - squeeze)).multiply(new THREE.Matrix4().makeScale(squeeze, 1, 1));
    rifle.apply((name) => units[name] ?? identity, (part) => {
      if (part.startsWith('recoil_spring')) return springPose;
      if (part === 'recoil_bushing') return translate(cx);
      return null;
    });
    rifle.visible('mag_round_top', false);
    rifle.visible('mag_round_second', false);

    // the round in the chamber follows the closing bolt up out of the magazine
    const head = X_FACE + bx;
    chamberRound.visible = state.chambered && head >= -0.054 && !(state.charge && state.charge.t < 0.42);
    const rise = ease((head + 0.052) / 0.042);
    chamberRound.position.set(head, 0, -0.0125 * (1 - rise));

    const kick = state.recoil;
    rifle.root.matrixAutoUpdate = false;
    rifle.root.matrix.copy(poseMatrix(new THREE.Vector3(-0.0075 * kick, 0, 0), new THREE.Vector3(0, -1.1 * DEG * kick, 0), new THREE.Vector3(-0.45, 0, -0.02)));
    rifle.root.matrixWorldNeedsUpdate = true;
  }

  // ---------------- panel ----------------
  function refresh() {
    $('roundCount').textContent = String(state.rounds);
    $('chamberState').textContent = state.chambered ? '약실 장전됨' : '약실 비어 있음';
    $('chamberState').dataset.on = state.chambered;
    $('boltState').textContent = state.held ? '노리쇠 후퇴 고정' : '노리쇠 폐쇄';
    $('boltState').dataset.on = !state.held;
    $('shotCount').textContent = String(state.shots);
    // a CSS rotation about the hub, so that the transition keeps the lever on its pivot
    $('lever').style.transform = `rotate(${-SELECTOR_ANGLE[state.selector]}deg)`;
    const hint = state.stripAt >= 0 ? '노리쇠가 뒤로 갔다가 다음 탄을 밀어 넣습니다.'
      : state.held ? (state.rounds ? '노리쇠 멈치(B)를 눌러 다음 탄을 장전하세요.' : '탄창이 비었습니다. 탄창 교체(R).')
      : !state.chambered ? '장전손잡이(C)를 당겨 첫 탄을 장전하세요.'
        : state.selector === 'safe' ? '조정간을 안전에서 바꾸세요. (2 단발, 3 점사, 4 연발)' : '방아쇠(Space)를 당기세요.';
    $('fireHint').textContent = hint;
  }

  // ---------------- wiring ----------------
  const trigger = $('triggerButton');
  trigger.addEventListener('pointerdown', (e) => { if (e.button === 0) { trigger.setPointerCapture(e.pointerId); pullTrigger(); } });
  for (const type of ['pointerup', 'pointercancel', 'lostpointercapture', 'blur']) trigger.addEventListener(type, releaseTrigger);
  trigger.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.repeat) pullTrigger(); });
  trigger.addEventListener('keyup', (e) => { if (e.key === 'Enter') releaseTrigger(); });
  trigger.addEventListener('contextmenu', (e) => e.preventDefault());
  document.querySelectorAll('input[name="selector"]').forEach((r) => r.addEventListener('change', () => setSelector(r.value)));
  document.querySelectorAll('input[name="slow"]').forEach((r) => r.addEventListener('change', () => { scale = Number(r.value); }));
  $('chargeButton').addEventListener('click', chargeHandle);
  $('releaseButton').addEventListener('click', boltRelease);
  $('reloadButton').addEventListener('click', reload);
  $('clearButton').addEventListener('click', () => { cases.clear(); lives.clear(); state.shots = 0; refresh(); });
  $('fireXray').addEventListener('change', (e) => rifle.setXray(e.target.checked));
  $('sound').addEventListener('change', (e) => { audio.enabled = e.target.checked; });
  $('fireCam').addEventListener('change', (e) => { app.cameraFollow = e.target.checked; });

  const setVisible = (on) => {
    stack.forEach((m) => { m.visible = on; });
    chamberRound.visible = on && state.chambered;
  };
  setVisible(false);

  const view = () => {
    const close = scale < 0.2;
    return close
      ? { target: new THREE.Vector3(-0.02, -0.04, 0.0), direction: new THREE.Vector3(-0.24, -0.93, 0.28).normalize(), width: 0.42 }
      : { target: new THREE.Vector3(0.04, -0.2, -0.1), direction: new THREE.Vector3(-0.36, -0.72, 0.6).normalize(), width: 1.3 };
  };

  return {
    name: 'fire',
    state,
    fillMagazine,
    hideMagazine() { stack.forEach((m) => { m.visible = false; }); },
    enter() {
      setVisible(true);
      rifle.setXray($('fireXray').checked);
      app.cameraFollow = $('fireCam').checked;
      app.caption('', '', '');
      refresh();
    },
    leave() {
      releaseTrigger();
      setVisible(false);
      state.queued = 0;
      cases.clear(); lives.clear();
      rifle.root.matrix.identity();
      rifle.root.matrixWorldNeedsUpdate = true;
      rifle.visible('mag_round_top', true);
      rifle.visible('mag_round_second', true);
    },
    update(dt) {
      const sim = dt * scale;
      const n = Math.max(1, Math.ceil(sim / 0.004));
      for (let i = 0; i < n; i++) step(sim / n);
      pose();
    },
    camera: view,
    labels: () => [],
    guideUnits: () => [],
    click(unit) {
      if (unit === 'trigger') { pullTrigger(); setTimeout(releaseTrigger, 90); }
      else if (unit === 'handle') chargeHandle();
      else if (unit === 'magazine') reload();
      else if (unit === 'selector') setSelector({ safe: 'semi', semi: 'burst', burst: 'auto', auto: 'safe' }[state.selector]);
      else return false;
      return true;
    },
    key(event) {
      const mode = { 1: 'safe', 2: 'semi', 3: 'burst', 4: 'auto' }[event.key];
      if (event.code === 'Space') { if (!event.repeat) pullTrigger(); }
      else if (mode) setSelector(mode);
      else if (event.code === 'KeyC') chargeHandle();
      else if (event.code === 'KeyB') boltRelease();
      else if (event.code === 'KeyR') reload();
      else if (event.code === 'KeyS') {
        const radios = [...document.querySelectorAll('input[name="slow"]')];
        const next = radios[(radios.findIndex((r) => r.checked) + 1) % radios.length];
        next.checked = true;
        scale = Number(next.value);
      } else if (event.code === 'KeyX') $('fireXray').click();
      else return false;
      return true;
    },
    keyup(event) { if (event.code === 'Space') releaseTrigger(); },
  };
}
