// Field strip and reassembly. Part motion comes from the keys exported by anim.py, so both show the same steps.
import * as THREE from 'three';
import { ease, poseMatrix } from './rifle.js';

export const STEPS = [
  { t: 2.9, title: '결합 상태', note: '아래 순서대로 분해합니다.', units: [] },
  { t: 4.8, title: '조정간을 안전에 놓는다', note: '총구는 안전한 방향으로 둡니다.', units: ['selector'] },
  { t: 7.6, title: '탄창을 뺀다', note: '총몸 오른쪽의 탄창 멈치를 누릅니다.', units: ['magazine', 'release'] },
  { t: 9.4, title: '약실을 확인한다', note: '장전손잡이를 당겨 비었는지 보고 놓습니다.', units: ['handle'] },
  { t: 12.1, title: '윗총몸을 연다', note: '복좌용수철 받침을 누르면 앞쪽 축핀을 중심으로 열립니다.', units: ['recoil', 'upper'] },
  { t: 14.9, title: '복좌용수철 뭉치를 뺀다', note: '받침, 용수철, 봉이 한 묶음입니다.', units: ['recoil'] },
  { t: 18.0, title: '장전손잡이를 뽑는다', note: '끝까지 당기면 홈 뒤의 둥근 구멍에서 빠집니다.', units: ['handle'] },
  { t: 20.6, title: '노리쇠뭉치와 피스톤을 뺀다', note: '피스톤이 노리쇠뭉치에 걸려 함께 나옵니다.', units: ['carrier', 'oprod', 'bolt'] },
  { t: 22.9, title: '가스조절기를 뺀다', note: '가스 실린더 앞에서 빠집니다.', units: ['regulator'] },
  { t: 25.5, title: '축핀을 빼고 총몸을 분리한다', note: '축핀은 왼쪽에서 뺍니다.', units: ['pivot_pin', 'upper', 'lower'] },
  { t: 29.0, title: '총열덮개를 떼어낸다', note: '앞쪽 나사를 풀면 좌우로 갈라집니다.', units: ['screw', 'guard_l', 'guard_r'] },
  { t: 31.8, title: '공이 고정핀을 뽑는다', note: '여기부터는 노리쇠뭉치 분해입니다.', units: ['retaining_pin'] },
  { t: 33.85, title: '공이를 뺀다', note: '노리쇠를 밀어 넣고 뒤로 뽑습니다.', units: ['firing_pin'] },
  { t: 35.65, title: '캠핀을 돌려 뽑는다', note: '90도 돌리면 빠집니다.', units: ['cam_pin'] },
  { t: 37.15, title: '노리쇠를 앞으로 뺀다', note: '', units: ['bolt'] },
  { t: 39.0, title: '갈퀴를 분리한다', note: '갈퀴핀을 먼저 뽑습니다.', units: ['extractor_pin', 'extractor'] },
  { t: 43.9, title: '탄창을 분해한다', note: '탄을 빼고 바닥판, 용수철, 밀대 순서로 뺍니다.', units: ['magazine', 'mag_floor', 'follower', 'mag_spring', 'round_a', 'round_b'] },
  { t: 45.2, title: '분해 완료', note: '결합은 반대 순서입니다.', units: [] },
];
const LAST = STEPS.length - 1;

export function createStrip(app, data) {
  const vec = (a, i) => new THREE.Vector3(a[i], a[i + 1], a[i + 2]);
  const units = new Map(Object.entries(data.units).map(([name, u]) => [name, u.keys.map(([time, p, parent]) => (
    { time, t: vec(p, 0), r: vec(p, 3), p: vec(p, 6), parent }))]));

  function matrixAt(name, time) {
    const keys = units.get(name);
    let a = keys[keys.length - 1], b = a, s = 0;
    if (time <= keys[0].time) a = b = keys[0];
    else {
      for (let i = 0; i + 1 < keys.length; i++) {
        if (keys[i].time <= time && time < keys[i + 1].time) {
          a = keys[i]; b = keys[i + 1];
          s = ease((time - a.time) / (b.time - a.time));
          break;
        }
      }
    }
    const m = poseMatrix(a.t.clone().lerp(b.t, s), a.r.clone().lerp(b.r, s), b.p);
    return b.parent ? matrixAt(b.parent, time).multiply(m) : m;
  }

  function cameraAt(time) {
    const keys = data.cams;
    let a = keys[0], b = keys[0];
    let found = false;
    for (let i = 0; i + 1 < keys.length; i++) {
      if (keys[i][0] <= time && time < keys[i + 1][0]) { a = keys[i]; b = keys[i + 1]; found = true; break; }
    }
    if (!found && time >= keys[keys.length - 1][0]) a = b = keys[keys.length - 1];
    const s = b[0] > a[0] ? ease((time - a[0]) / (b[0] - a[0])) : 0;
    return {
      target: new THREE.Vector3(...a[1]).lerp(new THREE.Vector3(...b[1]), s),
      direction: new THREE.Vector3(...a[2]).normalize().lerp(new THREE.Vector3(...b[2]).normalize(), s).normalize(),
      width: a[3] + (b[3] - a[3]) * s,
    };
  }

  let time = STEPS[0].t;
  let step = 0;
  let speed = 1;
  let playing = 0; // +1 forward, -1 backward, 0 manual
  let pause = 0;
  let guided = false;
  let direction = 1;

  const $ = (id) => document.getElementById(id);
  const list = $('steps');
  STEPS.forEach((s, i) => {
    const li = document.createElement('li');
    const button = document.createElement('button');
    button.type = 'button';
    button.innerHTML = `<span class="num">${i === 0 || i === LAST ? '·' : i}</span><span>${s.title}</span>`;
    button.addEventListener('click', () => go(i));
    li.append(button);
    list.append(li);
  });

  function go(index, fromPlay = false) {
    step = Math.max(0, Math.min(LAST, index));
    if (!fromPlay) playing = 0;
    if (step === LAST) direction = -1;
    if (step === 0) direction = 1;
    speed = Math.max(1, Math.abs(STEPS[step].t - time) / 3.2);
    app.cameraFollow = $('stripCam').checked;
    refresh();
  }

  const nextIndex = () => step + direction;

  function refresh() {
    [...list.querySelectorAll('button')].forEach((b, i) => {
      b.toggleAttribute('data-done', i < step);
      if (i === step) b.setAttribute('aria-current', 'step');
      else b.removeAttribute('aria-current');
    });
    list.children[step].scrollIntoView({ block: 'nearest' });
    const s = STEPS[step];
    app.caption(step === 0 || step === LAST ? '' : String(step), s.title, s.note);
    $('stripPrev').disabled = step === 0;
    $('stripNext').disabled = step === LAST;
    $('stripPlay').textContent = playing === 1 ? '멈춤' : '자동 분해';
    $('stripBack').textContent = playing === -1 ? '멈춤' : '자동 결합';
    peek();
    const hint = $('guideHint');
    hint.hidden = !guided;
    if (guided) {
      const target = guideStep();
      hint.textContent = `${direction === 1 ? '분해' : '결합'}: 주황색으로 빛나는 부품을 누르세요. (${target.title})`;
    }
  }

  let peeking = '';
  // the next part can sit inside the receiver or the carrier: look through them while guiding
  function peek() {
    const wanted = guideUnits();
    const names = [];
    if (step <= 6 + (direction === 1 ? 0 : 1) && wanted.some((u) => ['recoil', 'carrier', 'oprod'].includes(u))) {
      names.push('upper', 'handguard_l', 'handguard_r', 'liner_l', 'liner_r', 'gas_tube');
    }
    if (wanted.some((u) => ['firing_pin', 'cam_pin'].includes(u))) names.push('carrier');
    if (names.join() === peeking) return;
    peeking = names.join();
    app.rifle.clearSeeThrough();
    if (names.length) app.rifle.setXray(true, names);
  }

  /** Units the user has to click next in guided mode. */
  const undoing = () => Math.min(step, LAST - 1); // the overview is not a step to undo
  const guideStep = () => (direction === 1 ? STEPS[nextIndex()] : STEPS[undoing()]);
  const guideUnits = () => (guided ? guideStep()?.units ?? [] : []);
  // after the last part is out, run on to the overview
  function guideAdvance() {
    if (direction === -1) go(undoing() - 1);
    else go(step + 1 === LAST - 1 ? LAST : step + 1);
  }

  $('stripPrev').addEventListener('click', () => go(step - 1));
  $('stripNext').addEventListener('click', () => go(step + 1));
  $('stripReset').addEventListener('click', () => { time = STEPS[0].t; go(0); });
  $('stripPlay').addEventListener('click', () => toggle(1));
  $('stripBack').addEventListener('click', () => toggle(-1));
  $('guided').addEventListener('change', (e) => { guided = e.target.checked; playing = 0; refresh(); app.syncHighlight(); });
  $('stripCam').addEventListener('change', (e) => { app.cameraFollow = e.target.checked; });

  function toggle(way) {
    if (playing === way) playing = 0;
    else {
      playing = way;
      if (way === 1 && step === LAST) { time = STEPS[0].t; step = 0; }
      if (way === -1 && step === 0) { time = STEPS[LAST].t; step = LAST; }
      pause = 0;
      go(step + way, true);
    }
    refresh();
  }

  return {
    name: 'strip',
    get time() { return time; },
    get step() { return step; },
    go,
    enter() { app.rifle.clearSeeThrough(); peeking = ''; refresh(); app.cameraFollow = $('stripCam').checked; },
    leave() { playing = 0; peeking = ''; app.rifle.clearSeeThrough(); },
    update(dt) {
      const goal = STEPS[step].t;
      if (time !== goal) {
        const delta = Math.sign(goal - time) * speed * dt;
        time = Math.abs(goal - time) <= Math.abs(delta) ? goal : time + delta;
      } else if (playing) {
        pause += dt;
        if (pause > 0.5) {
          pause = 0;
          if (step + playing < 0 || step + playing > LAST) { playing = 0; refresh(); }
          else go(step + playing, true);
        }
      }
      app.rifle.apply((name) => matrixAt(name, time));
    },
    // in guided mode look at the part to be clicked, not at where the last step ended
    // guided: forwards look where the next part comes off; backwards the parts lie on the layout, so show all of it
    camera: () => cameraAt(!guided || !guideStep() ? time : direction === 1 ? guideStep().t : STEPS[LAST].t),
    labels: () => (time >= 45.0 ? data.labels : []),
    guideUnits,
    click(unit) {
      if (!guided || !unit) return false;
      if (guideUnits().includes(unit)) {
        guideAdvance();
        return true;
      }
      app.toast(`지금 순서가 아닙니다. 다음: ${guideStep().title}`);
      return true;
    },
    key(event) {
      if (event.key === 'ArrowRight') go(step + 1);
      else if (event.key === 'ArrowLeft') go(step - 1);
      else return false;
      return true;
    },
  };
}
