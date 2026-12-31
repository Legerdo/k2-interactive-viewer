// Spent cases and live rounds as tumbling cylinders, muzzle flash and smoke.
import * as THREE from 'three';

export const FLOOR = -0.3;
const G = 9.81;

/** A pool of identical rigid cylinders (axis = local x) that bounce and roll on the mat. */
export class Tumblers {
  constructor(scene, template, max, length, radius, centreX = 0) {
    this.meshes = [];
    template.traverse((o) => {
      if (!o.isMesh) return;
      const geometry = o.geometry.clone();
      o.updateMatrix();
      geometry.applyMatrix4(o.matrix).translate(-centreX, 0, 0);
      const material = o.material.clone();
      if (material.name === 'brass') material.color.setRGB(0.78, 0.5, 0.14);
      const mesh = new THREE.InstancedMesh(geometry, material, max);
      mesh.castShadow = true;
      mesh.frustumCulled = false;
      scene.add(mesh);
      this.meshes.push(mesh);
    });
    this.max = max;
    this.half = length / 2;
    this.radius = radius;
    this.inertia = length * length / 12 + radius * radius / 4; // per unit mass
    this.items = [];
    this.next = 0;
    this.onBounce = null;
    this.clear();
  }

  show() {
    for (const mesh of this.meshes) mesh.count = this.items.length ? Math.max(...this.items.map((i) => i.slot)) + 1 : 0;
  }

  clear() {
    const none = new THREE.Matrix4().makeScale(0, 0, 0);
    for (const mesh of this.meshes) {
      for (let i = 0; i < this.max; i++) mesh.setMatrixAt(i, none);
      mesh.instanceMatrix.needsUpdate = true;
    }
    this.items = [];
    this.next = 0;
    this.show();
  }

  get count() { return this.items.length; }

  spawn(position, velocity, spin) {
    const item = {
      slot: this.next, p: position.clone(), v: velocity.clone(), w: spin.clone(),
      q: new THREE.Quaternion(), bounces: 0, rest: 0,
    };
    this.next = (this.next + 1) % this.max;
    const old = this.items.findIndex((i) => i.slot === item.slot);
    if (old >= 0) this.items.splice(old, 1);
    this.items.push(item);
    this.write(item);
    this.show();
  }

  write(item) {
    const m = new THREE.Matrix4().compose(item.p, item.q, new THREE.Vector3(1, 1, 1));
    for (const mesh of this.meshes) {
      mesh.setMatrixAt(item.slot, m);
      mesh.instanceMatrix.needsUpdate = true;
    }
  }

  step(dt) {
    if (dt <= 0) return;
    const n = Math.min(60, Math.ceil(dt / (1 / 900)));
    const h = dt / n;
    const axis = new THREE.Vector3(), radial = new THREE.Vector3(), r = new THREE.Vector3();
    const vc = new THREE.Vector3(), tmp = new THREE.Vector3(), dq = new THREE.Quaternion();
    for (const item of this.items) {
      if (item.rest > 0.4) continue;
      for (let s = 0; s < n; s++) {
        item.v.z -= G * h;
        item.v.multiplyScalar(1 - 0.12 * h);
        item.p.addScaledVector(item.v, h);
        const speed = item.w.length();
        if (speed > 1e-6) item.q.premultiply(dq.setFromAxisAngle(tmp.copy(item.w).divideScalar(speed), speed * h)).normalize();
        axis.set(1, 0, 0).applyQuaternion(item.q);
        for (const end of [-1, 1]) {
          // lowest point of this end circle
          radial.set(0, 0, -1).addScaledVector(axis, axis.z);
          if (radial.lengthSq() < 1e-8) radial.set(0, 0, 0);
          else radial.normalize().multiplyScalar(this.radius);
          r.copy(axis).multiplyScalar(end * this.half).add(radial);
          const depth = FLOOR - (item.p.z + r.z);
          if (depth <= 0) continue;
          item.p.z += depth;
          vc.copy(item.w).cross(r).add(item.v);
          if (vc.z >= 0) continue;
          const impact = -vc.z;
          const restitution = impact > 0.25 ? 0.38 : 0;
          const lever = tmp.set(r.y, -r.x, 0).lengthSq(); // |r x n|^2
          const jn = (1 + restitution) * impact / (1 + lever / this.inertia);
          item.v.z += jn;
          item.w.x += (r.y * jn) / this.inertia;
          item.w.y -= (r.x * jn) / this.inertia;
          const vt = Math.hypot(vc.x, vc.y);
          if (vt > 1e-5) {
            const jt = Math.min(0.45 * jn, vt / (1 + r.lengthSq() / this.inertia));
            const ix = -jt * vc.x / vt, iy = -jt * vc.y / vt;
            item.v.x += ix; item.v.y += iy;
            item.w.x += (-r.z * iy) / this.inertia;
            item.w.y += (r.z * ix) / this.inertia;
            item.w.z += (r.x * iy - r.y * ix) / this.inertia;
          }
          item.w.multiplyScalar(1 - 1.5 * h);
          if (impact > 0.5 && item.bounces < 3) { item.bounces++; this.onBounce?.(impact); }
        }
      }
      const calm = item.v.length() < 0.03 && item.w.length() < 1.5 && item.p.z - FLOOR < this.radius + 0.004;
      item.rest = calm ? item.rest + dt : 0;
      this.write(item);
    }
  }
}

function canvasTexture(size, paint) {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = size;
  paint(canvas.getContext('2d'), size);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

function flashTexture() {
  return canvasTexture(256, (g, s) => {
    g.translate(0, s / 2);
    for (let i = 0; i < 26; i++) {
      const length = s * (0.35 + Math.random() * 0.6), spread = (Math.random() - 0.5) * s * 0.6;
      const grad = g.createLinearGradient(0, 0, length, spread);
      grad.addColorStop(0, 'rgba(255,244,210,0.9)');
      grad.addColorStop(0.35, 'rgba(255,170,50,0.55)');
      grad.addColorStop(1, 'rgba(255,90,10,0)');
      g.strokeStyle = grad;
      g.lineWidth = 6 + Math.random() * 22;
      g.lineCap = 'round';
      g.beginPath();
      g.moveTo(4, 0);
      g.quadraticCurveTo(length * 0.5, spread * 0.3, length, spread);
      g.stroke();
    }
    const core = g.createRadialGradient(s * 0.1, 0, 2, s * 0.1, 0, s * 0.22);
    core.addColorStop(0, 'rgba(255,255,255,1)');
    core.addColorStop(1, 'rgba(255,180,60,0)');
    g.fillStyle = core;
    g.fillRect(0, -s / 2, s, s);
  });
}

function smokeTexture() {
  return canvasTexture(128, (g, s) => {
    for (let i = 0; i < 60; i++) {
      const x = s / 2 + (Math.random() - 0.5) * s * 0.55, y = s / 2 + (Math.random() - 0.5) * s * 0.55;
      const rad = s * (0.08 + Math.random() * 0.14);
      const grad = g.createRadialGradient(x, y, 0, x, y, rad);
      grad.addColorStop(0, 'rgba(225,228,230,0.22)');
      grad.addColorStop(1, 'rgba(225,228,230,0)');
      g.fillStyle = grad;
      g.fillRect(0, 0, s, s);
    }
  });
}

export function createMuzzleEffects(scene, root) {
  const flash = new THREE.Group();
  const geometry = new THREE.PlaneGeometry(0.19, 0.1).translate(0.095, 0, 0);
  const material = new THREE.MeshBasicMaterial({ map: flashTexture(), transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide, toneMapped: false });
  for (let i = 0; i < 4; i++) {
    const plane = new THREE.Mesh(geometry, material);
    plane.rotation.x = (Math.PI / 4) * i;
    flash.add(plane);
  }
  flash.position.set(0.521, 0, 0);
  flash.visible = false;
  root.add(flash);
  const light = new THREE.PointLight(0xffa64a, 0, 1.6, 2);
  light.position.set(0.56, 0, 0);
  root.add(light);

  const smoke = smokeTexture();
  const puffs = Array.from({ length: 90 }, () => {
    const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: smoke, transparent: true, depthWrite: false, opacity: 0 }));
    sprite.visible = false;
    scene.add(sprite);
    return { sprite, age: 0, life: 0, from: new THREE.Vector3(), drift: new THREE.Vector3(), size: 0, spin: 0 };
  });
  let cursor = 0;
  let burning = 0;

  function puff(from, drift, size, life) {
    const p = puffs[cursor];
    cursor = (cursor + 1) % puffs.length;
    Object.assign(p, { age: 0, life, size, spin: (Math.random() - 0.5) * 1.5 });
    p.from.copy(from);
    p.drift.copy(drift);
    p.sprite.visible = true;
  }

  return {
    shot() {
      burning = 0.016;
      flash.rotation.x = Math.random() * Math.PI;
      flash.scale.setScalar(0.75 + Math.random() * 0.5);
      root.updateMatrixWorld(true);
      puff(root.localToWorld(new THREE.Vector3(0.55, 0, 0)), new THREE.Vector3(0.12 + Math.random() * 0.1, (Math.random() - 0.5) * 0.04, 0.03 + Math.random() * 0.04), 0.07, 1.4);
      puff(root.localToWorld(new THREE.Vector3(-0.012, -0.03, 0.003)), new THREE.Vector3(Math.random() * 0.03, -0.05 - Math.random() * 0.05, 0.03 + Math.random() * 0.03), 0.028, 0.6);
    },
    step(dt) {
      burning = Math.max(0, burning - dt);
      flash.visible = burning > 0;
      material.opacity = Math.min(1, burning / 0.008);
      light.intensity = burning > 0 ? 1.6 * Math.min(1, burning / 0.01) : 0;
      for (const p of puffs) {
        if (!p.sprite.visible) continue;
        p.age += dt;
        if (p.age >= p.life) { p.sprite.visible = false; continue; }
        const grow = p.size * (0.45 + 2.2 * (1 - Math.exp(-p.age / 0.35)));
        p.sprite.scale.setScalar(grow);
        p.sprite.position.copy(p.from).addScaledVector(p.drift, 1 - Math.exp(-p.age / 0.45));
        p.sprite.material.rotation = p.spin * p.age;
        p.sprite.material.opacity = 0.75 * (1 - p.age / p.life) ** 1.4 * Math.min(1, p.age / 0.015);
      }
    },
  };
}
