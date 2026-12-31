// The rifle model: parts, movable units, materials, highlight and cut-away. Model axes: +X muzzle, +Z up, +Y left.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

export const S = 980 / 1707 / 1000; // metres per pixel of the traced reference photo
export const fx = (u) => (1000 - u) * S;
export const fz = (v) => (227 - v) * S;

export const PART_INFO = {
  upper: ['윗총몸', '노리쇠뭉치가 앞뒤로 움직이는 통로입니다. 오른쪽에 장전손잡이 홈과 탄피 배출구가 있습니다.'],
  barrel: ['총열', '길이 465mm입니다.'],
  muzzle: ['소염기', '총구 화염을 줄입니다.'],
  front_sight: ['가늠쇠', '원형 보호대 안에 가늠쇠 기둥이 있습니다.'],
  gas_block: ['가스블록', '총열의 가스를 가스 실린더로 보냅니다.'],
  gas_tube: ['가스 실린더', '피스톤이 이 안에서 움직입니다.'],
  regulator: ['가스조절기', 'O 총류탄, L 오염 시, M 평상시, S 과열 시의 4단계입니다.'],
  front_band: ['앞 멜빵고리 받침', '총열에 고정된 고리입니다.'],
  front_swivel: ['앞 멜빵고리', '멜빵을 거는 곳입니다.'],
  rear_sight: ['가늠자', '좌우와 높낮이를 조절합니다.'],
  rear_aperture: ['가늠구멍', '가늠쇠와 일직선으로 맞춥니다.'],
  windage_drum: ['좌우 조절기', '돌려서 탄착점을 좌우로 옮깁니다.'],
  oprod: ['가스피스톤·작동봉', '가스압을 받아 노리쇠뭉치를 뒤로 밉니다. 긴 행정 방식입니다.'],
  carrier: ['노리쇠뭉치', '노리쇠와 공이를 싣고 앞뒤로 움직입니다.'],
  bolt: ['노리쇠', '회전해서 약실을 잠그고 풉니다. 돌기가 7개입니다.'],
  extractor: ['갈퀴', '발사한 탄피를 약실에서 끌어냅니다.'],
  extractor_pin: ['갈퀴핀', '갈퀴를 노리쇠에 고정합니다.'],
  firing_pin: ['공이', '뇌관을 때리는 긴 핀입니다.'],
  cam_pin: ['캠핀', '노리쇠를 회전시키는 핀입니다.'],
  retaining_pin: ['공이 고정핀', '공이가 빠지지 않게 잡아 줍니다.'],
  charging_handle: ['장전손잡이', '당겨서 첫 탄을 장전합니다. 발사할 때 노리쇠와 함께 움직입니다.'],
  supporter: ['복좌용수철 받침', '누르면 윗총몸이 열립니다.'],
  recoil_rod: ['복좌용수철 봉', '용수철이 휘지 않게 잡아 줍니다.'],
  recoil_bushing: ['용수철 부싱', '용수철 앞쪽을 받칩니다.'],
  recoil_spring: ['복좌용수철', '뒤로 간 노리쇠뭉치를 앞으로 되돌립니다.'],
  recoil_spring_b: ['복좌용수철', '뒤로 간 노리쇠뭉치를 앞으로 되돌립니다.'],
  handguard_l: ['총열덮개(좌)', '앞쪽 나사 하나로 좌우 두 쪽을 고정합니다.'],
  handguard_r: ['총열덮개(우)', '앞쪽 나사 하나로 좌우 두 쪽을 고정합니다.'],
  liner_l: ['방열판', '총열 열기를 막는 안쪽 판입니다.'],
  liner_r: ['방열판', '총열 열기를 막는 안쪽 판입니다.'],
  hg_screw: ['총열덮개 나사', '덮개를 고정합니다.'],
  hg_washer: ['나사 와셔', '나사 풀림을 막습니다.'],
  lower: ['아랫총몸', '탄창 삽입구와 방아쇠가 있는 몸체입니다. 왼쪽에 "대한민국" 각인이 있습니다.'],
  selector: ['조정간', '안전, 단발, 점사(3발), 연발을 고릅니다.'],
  trigger: ['방아쇠', '당기면 격발합니다.'],
  trigger_guard: ['방아쇠울', '방아쇠를 보호합니다.'],
  mag_release: ['탄창 멈치', '누르면 탄창이 빠집니다.'],
  mag_catch: ['탄창 멈치 걸쇠', '탄창을 붙잡는 걸쇠입니다.'],
  bolt_catch: ['노리쇠 멈치', '마지막 탄을 쏘면 노리쇠를 뒤에 붙잡습니다.'],
  pins: ['격발기구 축핀', '아랫총몸 옆의 핀입니다.'],
  pivot_pin: ['총몸 축핀', '윗총몸이 여기를 축으로 열립니다.'],
  grip: ['권총손잡이', '격자무늬를 새긴 플라스틱 손잡이입니다.'],
  grip_checker: ['권총손잡이', '격자무늬를 새긴 플라스틱 손잡이입니다.'],
  stock: ['개머리판', '오른쪽으로 접으면 전장이 980mm에서 730mm로 줄어듭니다.'],
  butt_plate: ['개머리판 고무판', '어깨에 닿는 부분입니다.'],
  stock_seam: ['개머리판', '고무판 이음매입니다.'],
  hinge: ['접철 힌지', '개머리판이 접히는 축입니다.'],
  hinge_swivel: ['멜빵고리', '힌지 아래의 삼각 고리입니다.'],
  rear_swivel: ['뒤 멜빵고리', '왼쪽 뒤의 고리입니다.'],
  magazine: ['탄창 몸통', '30발이 두 줄로 엇갈려 들어갑니다.'],
  mag_floor: ['탄창 바닥판', '밀어서 분리합니다.'],
  mag_spring: ['탄창 용수철', '탄을 위로 밀어 올립니다.'],
  follower: ['밀대', '마지막 탄 아래를 받칩니다.'],
  mag_round_top: ['5.56mm 탄', '길이 57.4mm, 탄피 길이 44.7mm입니다.'],
  mag_round_second: ['5.56mm 탄', '길이 57.4mm, 탄피 길이 44.7mm입니다.'],
};
for (const k of ['mark_country', 'mark_caliber', 'mark_safe', 'mark_semi', 'mark_auto', 'mark_burst']) PART_INFO[k] = ['각인', '총몸에 새긴 글자입니다.'];

const XRAY = new Set(['upper', 'lower', 'handguard_l', 'handguard_r', 'liner_l', 'liner_r', 'gas_tube', 'gas_block', 'barrel',
  'magazine', 'mag_floor', 'mag_catch', 'trigger_guard', 'mark_country', 'mark_caliber', 'mark_safe', 'mark_semi', 'mark_auto', 'mark_burst']);

const NOISE = `
float h31(vec3 p){ p = fract(p*0.3183099 + 0.1); p *= 17.0; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float vn(vec3 x){ vec3 i = floor(x), f = fract(x); f = f*f*(3.0-2.0*f);
  return mix(mix(mix(h31(i),h31(i+vec3(1,0,0)),f.x), mix(h31(i+vec3(0,1,0)),h31(i+vec3(1,1,0)),f.x),f.y),
             mix(mix(h31(i+vec3(0,0,1)),h31(i+vec3(1,0,1)),f.x), mix(h31(i+vec3(0,1,1)),h31(i+vec3(1,1,1)),f.x),f.y), f.z); }
`;

// uneven sheen and faint grain so that flat faces do not look like plastic CG
function weather(material) {
  material.onBeforeCompile = (shader) => {
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vObj;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvObj = position;');
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', `#include <common>\nvarying vec3 vObj;\n${NOISE}`)
      .replace('#include <color_fragment>', '#include <color_fragment>\ndiffuseColor.rgb *= 0.9 + 0.2*vn(vObj*70.0);')
      .replace('#include <roughnessmap_fragment>',
        '#include <roughnessmap_fragment>\nroughnessFactor = clamp(roughnessFactor + 0.16*(vn(vObj*38.0)-0.5) + 0.10*(vn(vObj*900.0)-0.5), 0.05, 1.0);');
  };
  material.customProgramCacheKey = () => 'weather';
}

export async function loadRifle(base64, unitSpecs) {
  const bytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
  const gltf = await new GLTFLoader().parseAsync(bytes.buffer, '');
  const root = new THREE.Group();
  const parts = new Map();

  const adopt = (object, name) => {
    object.name = name;
    object.updateMatrix();
    object.matrixAutoUpdate = false;
    object.traverse((o) => {
      if (!o.isMesh) return;
      o.userData.part = name;
      o.castShadow = o.receiveShadow = true;
      o.material = o.material.clone();
      o.material.envMapIntensity = 1.15;
      if (o.material.name === 'brass') o.material.color.setRGB(0.78, 0.5, 0.14);
      else if (o.material.name !== 'copper') weather(o.material);
    });
    parts.set(name, object);
    root.add(object);
  };

  const templates = {};
  for (const child of [...gltf.scene.children]) {
    if (child.name === 'round' || child.name === 'casing') templates[child.name] = child;
    else adopt(child, child.name);
  }
  // two loose rounds under the magazine lips (the pair that comes out first)
  for (const [name, y, z] of [['mag_round_top', -0.0022, -0.0128], ['mag_round_second', 0.0022, -0.0205]]) {
    const round = templates.round.clone(true);
    round.position.set(-0.05, y, z);
    adopt(round, name);
  }

  const units = new Map();
  for (const [name, spec] of Object.entries(unitSpecs)) {
    const names = spec.parts.slice();
    if (names.includes('grip')) names.push('grip_checker');
    const objects = names.map((n) => {
      const object = parts.get(n);
      if (!object) throw new Error(`모델에 없는 부품: ${n}`);
      return object;
    });
    const box = new THREE.Box3();
    root.updateMatrixWorld(true);
    objects.forEach((o) => box.expandByObject(o));
    units.set(name, { name, objects, rest: objects.map((o) => o.matrix.clone()), box, center: box.getCenter(new THREE.Vector3()) });
  }
  const unitOf = new Map();
  for (const u of units.values()) for (const o of u.objects) unitOf.set(o.name, u.name);

  const seeThrough = new Set();
  const materialsOf = (object) => {
    const list = [];
    object.traverse((o) => o.isMesh && list.push(o.material));
    return list;
  };

  return {
    root, parts, units, unitOf, templates,
    /** unitMatrix(name) places a whole unit; partMatrix(partName) may add a local motion on top. */
    apply(unitMatrix, partMatrix) {
      for (const u of units.values()) {
        const m = unitMatrix(u.name);
        u.objects.forEach((o, i) => {
          o.matrix.copy(m);
          const local = partMatrix?.(o.name);
          if (local) o.matrix.multiply(local);
          o.matrix.multiply(u.rest[i]);
          o.matrixWorldNeedsUpdate = true;
        });
      }
    },
    setXray(on, names = XRAY) {
      for (const name of names) {
        const object = parts.get(name);
        if (!object) continue;
        for (const m of materialsOf(object)) {
          m.transparent = on;
          m.opacity = on ? 0.14 : 1;
          m.depthWrite = !on;
          m.needsUpdate = true;
        }
        object.traverse((o) => { if (o.isMesh) o.castShadow = !on; });
        // lettering on the far side would show through mirrored
        if (name.startsWith('mark_')) object.visible = !on;
        if (on) seeThrough.add(name); else seeThrough.delete(name);
      }
    },
    isSeeThrough: (name) => seeThrough.has(name),
    clearSeeThrough() { this.setXray(false, [...seeThrough]); },
    highlight(names, hex = 0xffa62b, strength = 0.35) {
      for (const [name, object] of parts) {
        const on = names.includes(name);
        for (const m of materialsOf(object)) {
          m.emissive.setHex(on ? hex : 0x000000);
          m.emissiveIntensity = on ? strength : 1;
        }
      }
    },
    visible(name, on) {
      const object = parts.get(name);
      if (object) object.visible = on;
    },
  };
}

// ---------------- poses (the same maths as anim.py) ----------------
const X_AXIS = new THREE.Vector3(1, 0, 0);
const tmpQ = new THREE.Quaternion();
const tmpA = new THREE.Matrix4();

export function poseMatrix(t, r, p, out = new THREE.Matrix4()) {
  const angle = r.length();
  if (angle > 1e-9) tmpQ.setFromAxisAngle(r.clone().divideScalar(angle), angle);
  else tmpQ.setFromAxisAngle(X_AXIS, 0);
  out.makeTranslation(t.x + p.x, t.y + p.y, t.z + p.z);
  out.multiply(tmpA.makeRotationFromQuaternion(tmpQ));
  return out.multiply(tmpA.makeTranslation(-p.x, -p.y, -p.z));
}

export const ease = (s) => {
  s = Math.min(Math.max(s, 0), 1);
  return s * s * (3 - 2 * s);
};

/** Rotation of `angle` radians about an axis through `point`. */
export function hingeMatrix(axis, point, angle, out = new THREE.Matrix4()) {
  return poseMatrix(new THREE.Vector3(), new THREE.Vector3(...axis).multiplyScalar(angle), point, out);
}
