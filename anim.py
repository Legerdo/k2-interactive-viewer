"""Field-strip and firing animations of the K2 model (geometry from Sculta, motion and render in Blender).

Usage: blender -b --factory-startup --python anim.py -- strip|fire [--res 1920] [--samples 48] [--still F ...]
Frames go to out/anim/<mode>/, captions/labels to out/anim/<mode>/meta.json, the scene to out/k2_<mode>.blend.
--still renders only the listed frame numbers (for checking).
"""
import json
import math
import os
import random
import sys
import time

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import k2scene as ks  # noqa: E402
from k2scene import OUT, fx, fz  # noqa: E402

FPS = 30
ARGS = sys.argv[sys.argv.index("--") + 1:]
MODE = ARGS[0]
STILLS = [int(v) for v in ARGS[ARGS.index("--still") + 1:]] if "--still" in ARGS else None
RES = int(ARGS[ARGS.index("--res") + 1]) if "--res" in ARGS else 1920
SAMPLES = int(ARGS[ARGS.index("--samples") + 1]) if "--samples" in ARGS else 48
random.seed(7)
DEG = math.radians


def V(x, y, z):
    return Vector((x, y, z))


def ease(s):
    s = min(max(s, 0.0), 1.0)
    return s * s * (3 - 2 * s)


def keyed(t, keys):
    """Piecewise smooth interpolation of (time, value) pairs."""
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, a), (t1, b) in zip(keys, keys[1:]):
        if t0 <= t <= t1:
            return a + (b - a) * (ease((t - t0) / (t1 - t0)) if t1 > t0 else 1.0)
    return keys[-1][1]


# ================= poses =================
class Pose:
    """Translation plus rotation vector (axis * angle) about a pivot."""

    def __init__(self, t=(0, 0, 0), r=(0, 0, 0), p=(0, 0, 0)):
        self.t, self.r, self.p = Vector(t), Vector(r), Vector(p)

    def matrix(self):
        rot = Matrix.Rotation(self.r.length, 4, self.r.normalized()) if self.r.length > 1e-9 else Matrix.Identity(4)
        return Matrix.Translation(self.t + self.p) @ rot @ Matrix.Translation(-self.p)

    @staticmethod
    def from_matrix(m, p):
        q = m.to_quaternion()
        r = Vector(q.axis) * q.angle if q.angle > 1e-6 else Vector((0, 0, 0))
        rot = q.to_matrix()
        p = Vector(p)
        return Pose(m.translation - (p - rot @ p), r, p)


class Unit:
    """Parts that move together. Keys are (time, pose, parent unit); poses live in the parent's frame."""

    def __init__(self, name, objs):
        self.name, self.objs = name, objs
        self.rest = [o.matrix_world.copy() for o in objs]
        pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
        self.lo = Vector([min(p[i] for p in pts) for i in range(3)])
        self.hi = Vector([max(p[i] for p in pts) for i in range(3)])
        self.center = (self.lo + self.hi) / 2
        self.keys = [(0.0, Pose(p=self.center), None)]

    def matrix(self, t):
        keys = self.keys
        pose, parent = keys[-1][1], keys[-1][2]
        if t <= keys[0][0]:
            pose, parent = keys[0][1], keys[0][2]
        else:
            for (t0, a, _), (t1, b, pb) in zip(keys, keys[1:]):
                if t0 <= t < t1:
                    s = ease((t - t0) / (t1 - t0))
                    pose, parent = Pose(a.t.lerp(b.t, s), a.r.lerp(b.r, s), b.p), pb
                    break
        m = pose.matrix()
        return parent.matrix(t) @ m if parent else m

    def move(self, t0, t1, to=None, d=None, r=None, pivot=None):
        """Hold until t0, then reach the new pose at t1 (in the current parent's frame)."""
        prev_t, prev_pose, parent = self.keys[-1]
        pose = prev_pose
        if pivot is not None:
            pivot = Vector(pivot)
            if (pivot - prev_pose.p).length > 1e-9:
                pose = Pose.from_matrix(prev_pose.matrix(), pivot)
                if t0 > prev_t:
                    self.keys.append((t0, prev_pose, parent))
        target = Vector(to) if to is not None else pose.t + Vector(d) if d is not None else pose.t.copy()
        self.keys.append((t0, pose, parent))
        self.keys.append((t1, Pose(target, pose.r if r is None else r, pose.p), parent))

    def reparent(self, t, parent=None):
        """Change the parent at time t without moving the parts."""
        world = self.matrix(t)
        _, pose, old = self.keys[-1]
        local = parent.matrix(t).inverted() @ world if parent else world
        self.keys.append((t, pose, old))
        self.keys.append((t, Pose.from_matrix(local, self.center), parent))

    def park(self, t0, t1, centre, r=(0, 0, 0)):
        """Leave the current parent and travel so that the parts' rest centre lands on `centre`."""
        self.reparent(t0, None)
        self.move(t0, t1, to=Vector(centre) - self.center, r=Vector(r), pivot=self.center)


# ================= scene =================
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = FPS
meshes = ks.import_glb(os.path.join(OUT, "k2.glb"))
ammo = ks.import_glb(os.path.join(OUT, "rounds.glb"))
ks.finish_meshes(meshes + ammo)
ks.make_materials(wear="--no-wear" not in ARGS)
bpy.context.view_layer.update()
PARTS = {ks.base(o): o for o in meshes if not o.name.startswith("chk")}
for o in meshes:
    if o.name.startswith("chk"):
        world = o.matrix_world.copy()
        o.parent = PARTS["grip"]
        o.matrix_parent_inverse = PARTS["grip"].matrix_world.inverted()
        o.matrix_world = world


def joined(objs, name, offset=(0, 0, 0)):
    """Join ammunition pieces into one mesh whose origin is shifted by `offset`."""
    for o in objs:
        o.data.transform(o.matrix_world)
        o.matrix_world = Matrix.Identity(4)
    with bpy.context.temp_override(active_object=objs[0], selected_editable_objects=objs):
        bpy.ops.object.join()
    objs[0].data.transform(Matrix.Translation(-Vector(offset)))
    objs[0].name = name
    return objs[0]


ammo_by = {ks.base(o): o for o in ammo}
ROUND = joined([ammo_by[n] for n in ("round_case", "round_primer", "round_bullet", "round_tip")], "round_tpl")
# the casing origin sits mid-length so that the rigid body tumbles about its centre
CASING = joined([ammo_by["casing"], ammo_by["casing_primer"]], "casing_tpl", offset=(0.02235, 0.08, 0))
for tpl in (ROUND, CASING):
    scene.collection.objects.unlink(tpl) if tpl.name in scene.collection.objects else None


def clone(tpl, name):
    obj = tpl.copy()
    obj.name = name
    scene.collection.objects.link(obj)
    return obj


# two rounds under the magazine lips (case head at x = -50 mm)
MAG_ROUNDS = [clone(ROUND, "mag_round_top"), clone(ROUND, "mag_round_second")]
MAG_ROUNDS[0].location = (-0.050, -0.0022, -0.0128)
MAG_ROUNDS[1].location = (-0.050, 0.0022, -0.0205)
bpy.context.view_layer.update()


def unit(name, *part_names, extra=()):
    return Unit(name, [PARTS[n] for n in part_names] + list(extra))


U = {
    "upper": unit("upper", "upper", "muzzle", "barrel", "front_band", "front_swivel", "gas_block", "front_sight",
                  "gas_tube", "rear_sight", "rear_aperture", "windage_drum"),
    "lower": unit("lower", "lower", "mark_country", "mark_caliber", "mark_safe", "mark_semi", "mark_auto",
                  "mark_burst", "bolt_catch", "mag_catch", "pins", "trigger_guard", "grip", "hinge", "hinge_swivel",
                  "rear_swivel"),
    "stock": unit("stock", "stock", "butt_plate", "stock_seam"),
    "selector": unit("selector", "selector"),
    "trigger": unit("trigger", "trigger"),
    "release": unit("release", "mag_release"),
    "pivot_pin": unit("pivot_pin", "pivot_pin"),
    "carrier": unit("carrier", "carrier"),
    "bolt": unit("bolt", "bolt"),
    "extractor": unit("extractor", "extractor"),
    "extractor_pin": unit("extractor_pin", "extractor_pin"),
    "cam_pin": unit("cam_pin", "cam_pin"),
    "firing_pin": unit("firing_pin", "firing_pin"),
    "retaining_pin": unit("retaining_pin", "retaining_pin"),
    "oprod": unit("oprod", "oprod"),
    "handle": unit("handle", "charging_handle"),
    "recoil": unit("recoil", "supporter", "recoil_rod", "recoil_bushing", "recoil_spring", "recoil_spring_b"),
    "regulator": unit("regulator", "regulator"),
    "guard_l": unit("guard_l", "handguard_l", "liner_l"),
    "guard_r": unit("guard_r", "handguard_r", "liner_r"),
    "screw": unit("screw", "hg_screw", "hg_washer"),
    "magazine": unit("magazine", "magazine"),
    "mag_floor": unit("mag_floor", "mag_floor"),
    "follower": unit("follower", "follower"),
    "mag_spring": unit("mag_spring", "mag_spring"),
    "round_a": Unit("round_a", [MAG_ROUNDS[0]]),
    "round_b": Unit("round_b", [MAG_ROUNDS[1]]),
}
used = {o for u in U.values() for o in u.objs}
missing = [n for n, o in PARTS.items() if o not in used]
assert not missing, f"parts without a unit: {missing}"

IN_UPPER = ["carrier", "bolt", "extractor", "extractor_pin", "cam_pin", "firing_pin", "retaining_pin", "oprod",
            "handle", "recoil", "regulator", "guard_l", "guard_r", "screw"]
BCG = ["carrier", "bolt", "extractor", "extractor_pin", "cam_pin", "firing_pin", "retaining_pin"]
MAG = ["magazine", "mag_floor", "follower", "mag_spring", "round_a", "round_b"]

P_FRONT_PIN = V(fx(968), 0, fz(262))
P_SELECTOR = V(fx(1205), 0.0165, fz(280))
P_TRIGGER = V(fx(1172), 0, fz(310))
P_STOCK = V(fx(1362), -0.017, 0)
SELECTOR_ANGLE = {"안전": 180, "단발": 90, "연발": 0, "점사": -90}

# ================= camera, lights, background =================
cam = bpy.data.cameras.new("cam")
cam.lens = 70
cam.clip_start = 0.01
CAM = bpy.data.objects.new("cam", cam)
scene.collection.objects.link(CAM)
scene.camera = CAM
CAM.rotation_mode = "QUATERNION"

bg_color = ks.studio_world(scene, 0.6)
bg_color.default_value = (0.030, 0.033, 0.040, 1)
KEY_RIG = []
for name, offset, energy, size, color in [
        ("key", (0.55, -0.85, 0.80), 13, 0.6, (1.0, 0.96, 0.90)), ("fill", (-0.95, -0.75, 0.05), 5, 0.9, (0.86, 0.9, 1)),
        ("top", (0.0, 0.25, 0.95), 14, 1.3, (0.95, 0.97, 1.0)), ("back", (-0.6, 0.8, 0.25), 9, 0.4, (0.8, 0.87, 1.0)),
        ("kick", (0.8, 0.7, -0.1), 5, 0.5, (1.0, 0.9, 0.8))]:
    KEY_RIG.append(ks.area_light(scene, name, (0, 0, -0.05), offset, energy, size, color))


def camera_state(t, keys):
    """keys: (time, target, direction, frame width in metres); equal times make a hard cut."""
    a = b = keys[0]
    for k0, k1 in zip(keys, keys[1:]):
        if k0[0] <= t < k1[0]:
            a, b = k0, k1
            break
    else:
        if t >= keys[-1][0]:
            a = b = keys[-1]
    s = ease((t - a[0]) / (b[0] - a[0])) if b[0] > a[0] else 0.0
    target = Vector(a[1]).lerp(Vector(b[1]), s)
    direction = Vector(a[2]).normalized().slerp(Vector(b[2]).normalized(), s)
    width = a[3] + (b[3] - a[3]) * s
    loc = target + direction * (width * cam.lens / cam.sensor_width)
    return loc, direction.to_track_quat("Z", "Y")


# ================= field strip =================
def strip_timeline():
    """Steps follow the DR200 manual (selector safe ... extractor), then the magazine."""
    captions, cams = [], []
    U["selector"].keys = [(0.0, Pose((0, 0, 0), (0, DEG(90), 0), P_SELECTOR), None)]
    for name in IN_UPPER:
        U[name].keys = [(0.0, Pose(p=U[name].center), U["upper"])]
    for name in MAG[1:]:
        U[name].keys = [(0.0, Pose(p=U[name].center), U["magazine"])]

    def cap(t0, t1, step, title, sub=""):
        captions.append((t0, t1, step, title, sub))

    def look(t0, t1, target, direction, width):
        """Hold the previous view until t0 and arrive at the new one at t1."""
        if cams:
            cams.append((t0,) + cams[-1][1:])
        cams.append((t1, Vector(target), Vector(direction), width))

    cams.append((0.0, V(0.03, 0, -0.05), V(-0.55, -0.80, 0.30), 1.30))
    cap(0.2, 2.9, "", "K2 소총 야전 분해·결합", "DR200(K2 민수형) 사용설명서의 분해 순서")
    look(0.1, 2.9, (0.03, 0, -0.05), (0.20, -0.95, 0.20), 1.18)

    # 1 selector safe
    look(2.9, 3.7, (fx(1210), 0.02, fz(285)), (0.05, 0.98, 0.16), 0.24)
    cap(3.0, 4.9, "1", "조정간을 '안전'에 놓는다", "총구는 안전한 방향으로")
    U["selector"].move(3.9, 4.5, r=(0, DEG(180), 0))

    # 2 magazine
    look(4.8, 5.5, (-0.03, 0, -0.09), (0.30, -0.93, 0.18), 0.56)
    cap(5.0, 7.3, "2", "탄창 멈치를 누르고 탄창을 뺀다", "멈치는 총몸 오른쪽")
    U["release"].move(5.5, 5.7, d=(0, 0.0022, 0))
    U["release"].move(6.1, 6.3, d=(0, -0.0022, 0))
    U["magazine"].move(5.75, 6.5, d=(0, 0, -0.10))
    U["magazine"].park(6.6, 7.6, (0.43, 0, -0.355))

    # 3 chamber check
    look(7.0, 7.9, (-0.05, 0, 0.0), (-0.25, -0.92, 0.30), 0.44)
    cap(7.5, 9.6, "3", "장전손잡이를 당겨 약실을 확인한다", "비어 있으면 놓는다")
    for name in BCG + ["oprod", "handle"]:
        U[name].move(8.0, 8.6, d=(-0.085, 0, 0))
        U[name].move(9.0, 9.18, d=(0.085, 0, 0))

    # 4 open the upper receiver
    look(9.4, 10.2, (-0.07, 0, 0.055), (-0.55, -0.78, 0.32), 0.82)
    cap(9.8, 12.2, "4", "복좌용수철 받침을 밀고 윗총몸을 들어 올린다", "뒤쪽이 열리고 앞쪽 핀을 축으로 회전")
    U["recoil"].move(10.3, 10.6, d=(0.0035, 0, 0))
    U["upper"].move(10.8, 11.9, r=(0, DEG(30), 0), pivot=P_FRONT_PIN)

    # 5 recoil spring assembly (slides out along the tilted upper)
    look(12.1, 12.8, (-0.20, 0, 0.10), (-0.20, -0.95, 0.22), 0.80)
    cap(12.3, 14.8, "5", "복좌용수철 뭉치를 빼낸다", "받침·용수철·봉이 한 묶음")
    U["recoil"].move(12.9, 13.9, d=(-0.215, 0, 0))
    U["recoil"].park(13.9, 14.9, (-0.36, 0, -0.232))

    # 6 charging handle
    look(14.9, 15.6, (-0.12, 0, 0.05), (-0.30, -0.90, 0.30), 0.50)
    cap(15.0, 17.5, "6", "장전손잡이를 끝까지 당겨 뽑는다", "홈 뒤쪽의 둥근 구멍에서 빠진다")
    for name in BCG + ["oprod", "handle"]:
        U[name].move(15.7, 16.3, d=(-0.098, 0, 0))
    U["handle"].move(16.5, 17.1, d=(0, -0.055, 0))
    U["handle"].park(17.1, 18.0, (0.30, 0, -0.232))

    # 7 bolt carrier group with the gas piston
    look(17.4, 18.3, (-0.30, 0, 0.03), (-0.10, -0.98, 0.16), 1.12)
    cap(17.7, 20.4, "7", "노리쇠뭉치와 가스피스톤을 뒤로 빼낸다", "긴 행정 피스톤이 노리쇠뭉치에 걸려 있다")
    for name in BCG + ["oprod"]:
        U[name].move(18.1, 19.5, d=(-0.475, 0, 0))
    U["oprod"].park(19.6, 20.6, (0.01, 0, -0.232))
    for name in BCG:
        U[name].reparent(19.6, None)
        U[name].move(19.6, 20.6, to=V(-0.33, 0, -0.335) - U["carrier"].center, r=(0, 0, 0), pivot=U["carrier"].center)

    # 8 gas regulator (the upper is still tilted, so aim where the regulator is now)
    look(20.5, 21.3, U["regulator"].matrix(21.3) @ U["regulator"].center, (0.55, -0.80, 0.22), 0.34)
    cap(20.7, 22.7, "8", "가스조절기를 빼낸다", "조절 위치 O·L·M·S")
    U["regulator"].move(21.4, 22.0, d=(0.055, 0, 0))
    U["regulator"].park(22.0, 22.9, (0.39, 0, -0.232))

    # 9 pivot pin, separate receivers
    look(22.6, 23.4, (-0.02, 0, -0.05), (0.30, 0.92, 0.24), 0.62)
    cap(22.9, 25.9, "9", "총몸 축핀을 밀어 빼고 윗·아랫총몸을 분리한다", "축핀은 왼쪽에서 뺀다")
    U["pivot_pin"].move(23.5, 24.1, d=(0, 0.05, 0))
    U["pivot_pin"].park(24.1, 25.0, (0.575, 0, -0.232))
    look(24.2, 25.4, (0.03, 0, -0.07), (-0.08, -0.99, 0.14), 1.22)
    U["upper"].move(24.3, 25.5, to=V(0.09, 0, 0.075) - U["upper"].center, r=(0, 0, 0), pivot=U["upper"].center)
    lower_group = ["lower", "stock", "selector", "trigger", "release"]
    shift = V(-0.215, 0, -0.095) - U["lower"].center
    for name in lower_group:
        U[name].move(24.3, 25.5, d=shift)

    # 10 handguards
    look(25.8, 26.6, U["guard_l"].matrix(26.0) @ U["guard_l"].center, (0.30, 0.90, 0.30), 0.42)
    cap(26.0, 29.0, "10", "총열덮개 나사를 풀고 좌우 덮개를 떼어낸다", "안쪽에 방열판")
    U["screw"].move(26.7, 27.3, d=(0, 0.045, 0), r=(0, DEG(720), 0), pivot=V(fx(624), 0, fz(199)))
    U["guard_l"].move(27.4, 28.0, d=(0, 0.05, 0))
    U["guard_r"].move(27.4, 28.0, d=(0, -0.05, 0))
    look(27.9, 28.9, (0.06, 0, -0.04), (-0.08, -0.99, 0.16), 1.00)
    U["screw"].park(28.0, 29.0, (0.48, 0, -0.232))
    U["guard_l"].park(28.0, 29.0, (0.10, 0, -0.075))
    U["guard_r"].park(28.0, 29.0, (0.34, 0, -0.075))

    # 11-15 bolt group, close up
    bench = V(-0.33, 0, -0.335)
    look(29.0, 30.0, bench + V(0.0, 0, 0.005), (-0.15, -0.90, 0.40), 0.30)
    cap(30.0, 31.8, "11", "공이 고정핀을 뽑는다", "")
    U["retaining_pin"].move(30.3, 30.9, d=(0, -0.035, 0))
    U["retaining_pin"].move(30.9, 31.5, to=V(-0.245, 0, -0.372) - U["retaining_pin"].center)
    cap(31.9, 33.8, "12", "노리쇠를 밀어 넣고 공이를 뒤로 뺀다", "")
    for name in ("bolt", "extractor", "extractor_pin"):
        U[name].move(32.0, 32.4, d=(-0.006, 0, 0))
    U["firing_pin"].move(32.5, 33.2, d=(-0.085, 0, 0))
    U["firing_pin"].move(33.2, 33.8, to=V(-0.385, 0, -0.392) - U["firing_pin"].center)
    cap(33.9, 35.6, "13", "노리쇠 캠핀을 돌려 뽑는다", "")
    U["cam_pin"].move(34.0, 34.5, r=(0, 0, DEG(90)), pivot=U["cam_pin"].center)
    U["cam_pin"].move(34.5, 35.0, d=(0, 0, 0.032))
    U["cam_pin"].move(35.0, 35.6, to=V(-0.285, 0, -0.372) - U["cam_pin"].center)
    cap(35.7, 37.1, "14", "노리쇠를 앞으로 빼낸다", "")
    U["bolt"].move(35.7, 36.4, d=(0.07, 0, 0))
    U["extractor"].move(35.7, 36.4, d=(0.07, 0, 0))
    U["extractor_pin"].move(35.7, 36.4, d=(0.07, 0, 0))
    for name in ("bolt", "extractor", "extractor_pin"):
        U[name].move(36.4, 37.1, d=(0.012, 0, -0.04))
    cap(37.2, 39.0, "15", "갈퀴핀을 뽑고 갈퀴를 분리한다", "")
    U["extractor_pin"].move(37.3, 37.8, d=(0, 0, 0.022))
    U["extractor_pin"].move(37.8, 38.4, d=(0.04, 0, -0.018))
    U["extractor"].move(37.9, 38.4, d=(0, -0.028, 0))
    U["extractor"].move(38.4, 38.9, d=(0.028, 0, 0))

    # magazine: unload, floor plate, spring, follower
    look(39.0, 40.2, (0.42, 0, -0.36), (0.30, -0.90, 0.30), 0.52)
    cap(39.6, 43.6, "탄창", "탄알을 빼고 바닥판을 밀어 분리한다", "바닥판 → 용수철 → 밀대 순서")
    for i, name in enumerate(("round_a", "round_b")):
        unit_ = U[name]
        unit_.reparent(40.3 + 0.3 * i, None)
        unit_.move(40.3 + 0.3 * i, 40.7 + 0.3 * i, d=(0, 0, 0.035))
        unit_.move(40.7 + 0.3 * i, 41.3 + 0.3 * i, to=V(0.27, 0, -0.44 - 0.026 * i) - unit_.center)
    U["mag_floor"].move(41.5, 42.1, d=(0.045, 0, 0.0))
    U["mag_floor"].move(42.1, 42.6, d=(0.015, 0, -0.045))
    U["mag_spring"].move(42.3, 43.0, d=(0, 0, -0.14))
    U["mag_spring"].move(43.0, 43.4, d=(0.09, 0, 0.13))
    U["follower"].move(42.8, 43.5, d=(0, 0, -0.14))
    U["follower"].move(43.5, 43.9, d=(-0.10, 0, 0.02))

    # overview with labels
    look(43.8, 45.2, (-0.035, 0, -0.125), (0.0, -0.995, 0.10), 1.38)
    # line the small parts of the bolt group up in one row
    row = {"carrier": -0.43, "bolt": -0.30, "extractor": -0.215, "extractor_pin": -0.145, "firing_pin": -0.035,
           "cam_pin": 0.065, "retaining_pin": 0.135}
    for name, x in row.items():
        U[name].move(43.9, 45.1, to=V(x, 0, -0.345) - U[name].center, r=(0, 0, 0), pivot=U[name].center)
    cap(45.3, 49.0, "", "분해 완료", "결합은 분해의 역순")
    cams.append((49.0, cams[-1][1], cams[-1][2], cams[-1][3]))
    labels = [("upper", "윗총몸·총열"), ("lower", "아랫총몸·개머리판"), ("guard_l", "총열덮개(좌)"), ("guard_r", "총열덮개(우)"),
              ("recoil", "복좌용수철 뭉치"), ("oprod", "가스피스톤·작동봉"), ("handle", "장전손잡이"), ("regulator", "가스조절기"),
              ("screw", "덮개 나사"), ("pivot_pin", "총몸 축핀"), ("carrier", "노리쇠뭉치"), ("bolt", "노리쇠"),
              ("firing_pin", "공이"), ("cam_pin", "캠핀"), ("retaining_pin", "공이 고정핀"), ("extractor", "갈퀴"),
              ("extractor_pin", "갈퀴핀"), ("magazine", "탄창 몸통"), ("mag_floor", "바닥판"), ("mag_spring", "탄창 용수철"),
              ("follower", "밀대"), ("round_b", "5.56mm 탄")]

    # reassembly: replay the stripping backwards from the overview, ending with the selector still on safe
    rev_start, rev_from, rev_to, speed = 49.0, 45.2, 4.6, 1.8
    rev_end = rev_start + (rev_from - rev_to) / speed

    def remap(t):
        return t if t <= rev_start else max(rev_to, rev_from - (t - rev_start) * speed)

    steps = [  # (source range in the stripping timeline, Korean step text)
        (39.6, 45.2, "탄창: 밀대·용수철·바닥판을 끼운다"), (35.7, 39.0, "노리쇠에 갈퀴를 달고 노리쇠뭉치에 넣는다"),
        (33.9, 35.7, "캠핀을 넣고 돌려 고정한다"), (31.9, 33.8, "공이를 넣는다"), (29.6, 31.8, "공이 고정핀을 꽂는다"),
        (25.8, 29.0, "총열덮개를 맞추고 나사를 조인다"), (22.9, 25.6, "윗·아랫총몸을 맞추고 축핀을 끼운다"),
        (20.7, 22.7, "가스조절기를 끼운다"), (17.7, 20.4, "노리쇠뭉치와 가스피스톤을 넣는다"),
        (15.0, 17.5, "장전손잡이를 끼운다"), (12.3, 14.8, "복좌용수철 뭉치를 넣는다"), (9.6, 12.2, "윗총몸을 닫는다"),
        (7.3, 9.6, "장전손잡이를 당겼다 놓아 작동을 확인한다"), (4.6, 7.3, "탄창을 끼운다")]
    for number, (s0, s1, text) in enumerate(steps, 1):
        v0 = rev_start + (rev_from - s1) / speed
        v1 = rev_start + (rev_from - s0) / speed
        captions.append((v0 + 0.02, v1 - 0.02, f"결합 {number}", text, ""))
    captions.append((rev_end + 0.2, rev_end + 3.4, "", "결합 완료", "조정간은 '안전'"))
    return dict(duration=rev_end + 3.4, captions=captions, cams=cams, labels=labels, label_range=(45.5, 49.0),
                remap=remap, rev_end=rev_end)


# ================= firing =================
SHOTS_SINGLE = [7.3, 8.1, 8.9]
SHOTS_BURST = [10.6 + 0.075 * i for i in range(3)]
SHOTS_AUTO = [12.6 + 0.075 * i for i in range(10)]
SLOW_V0, SLOW_V1, SLOW_T0, SLOW_SPAN = 15.0, 23.0, 15.0, 0.2
SHOTS_SLOW = [15.008]
SHOTS = SHOTS_SINGLE + SHOTS_BURST + SHOTS_AUTO + SHOTS_SLOW
X_FACE = 0.012  # bolt face when in battery
MANUAL = [(0, 0.0), (3.45, 0.0), (4.15, -0.085), (4.45, -0.085), (4.53, 0.0)]


def physics_time(t):
    """Video time -> physics time (real time except the slow-motion window)."""
    if t < SLOW_V0:
        return t
    if t < SLOW_V1:
        return SLOW_T0 + (t - SLOW_V0) * SLOW_SPAN / (SLOW_V1 - SLOW_V0)
    return SLOW_T0 + SLOW_SPAN + (t - SLOW_V1)


def carrier_x(tau):
    """Bolt carrier position (metres, negative = rearward) from hand charging and the last shot."""
    x = keyed(tau, MANUAL)
    fired = [s for s in SHOTS if s <= tau]
    if fired:
        dt = tau - fired[-1]
        if dt < 0.004:
            shot_x = 0.0
        elif dt < 0.030:
            shot_x = -0.080 * math.sin((dt - 0.004) / 0.026 * math.pi / 2)
        elif dt < 0.040:
            shot_x = -0.080 + 0.0025 * math.sin((dt - 0.030) / 0.010 * math.pi)
        elif dt < 0.068:
            shot_x = -0.080 * (1 - ((dt - 0.040) / 0.028) ** 2)
        else:
            shot_x = 0.0
        x = min(x, shot_x)
    return x


def bolt_pose(tau):
    """Bolt (x offset, roll): the carrier moves 6 mm first and turns the bolt out of lock."""
    cx = carrier_x(tau)
    return min(0.0, cx + 0.006), DEG(22.5) * min(1.0, max(0.0, -cx / 0.006))


def recoil_matrix(tau):
    push = 0.0
    for s in SHOTS:
        dt = tau - s
        if 0 <= dt < 0.6:
            push += (1 - math.exp(-dt / 0.007)) * math.exp(-dt / 0.065)
    pivot = V(-0.45, 0, -0.02)
    return (Matrix.Translation((-0.0075 * push, 0, 0)) @ Matrix.Translation(pivot)
            @ Matrix.Rotation(-DEG(1.1) * push, 4, "Y") @ Matrix.Translation(-pivot))


def release_time(shot):
    """When the case has cleared the chamber and leaves through the port."""
    return shot + 0.019


def simulate_casings(floor_z):
    """Rigid-body simulation (Bullet) at 240 steps per second; returns per-casing sampled matrices."""
    rate, t0 = 240, SHOTS[0] - 0.1
    frames = int((SHOTS[-1] + 2.2 - t0) * rate)
    scene.render.fps = rate
    bpy.ops.rigidbody.world_add()
    world = scene.rigidbody_world
    world.substeps_per_frame, world.solver_iterations = 10, 30
    world.point_cache.frame_start, world.point_cache.frame_end = 1, frames

    def add_body(obj, kind, **settings):
        with bpy.context.temp_override(active_object=obj, object=obj, selected_objects=[obj],
                                       selected_editable_objects=[obj]):
            bpy.ops.rigidbody.object_add(type=kind)
        for key, value in settings.items():
            setattr(obj.rigid_body, key, value)

    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, floor_z - 0.1))
    ground = bpy.context.object
    ground.scale = (8, 8, 0.2)
    add_body(ground, "PASSIVE", friction=0.7, restitution=0.35, use_margin=True, collision_margin=0.0005)
    bodies = []
    for i, shot in enumerate(SHOTS):
        obj = clone(CASING, f"sim_{i}")
        obj.rotation_mode = "QUATERNION"
        add_body(obj, "ACTIVE", mass=0.0064, collision_shape="CONVEX_HULL", friction=0.55, restitution=0.42,
                 use_margin=True, collision_margin=0.0003, linear_damping=0.05, angular_damping=0.15)
        release = int(round((release_time(shot) - t0) * rate)) + 1
        bolt_x = bolt_pose(release_time(shot))[0]
        start = V(X_FACE + bolt_x + 0.02235, -0.004, 0.001)
        velocity = V(random.uniform(0.2, 0.55), -random.uniform(0.85, 1.25), random.uniform(0.8, 1.15))
        spin = V(random.uniform(-12, 12), random.uniform(10, 25), -random.uniform(28, 45))
        park = V(3 + 0.2 * i, 3, floor_z + 0.02)
        for frame, position, angle in [(1, park, 0.0), (release - 4, park, 0.0)] + \
                [(release - k, start - velocity * (k / rate), -spin.length * k / rate) for k in (3, 2, 1, 0)]:
            obj.location = position
            obj.rotation_quaternion = Matrix.Rotation(angle, 4, spin.normalized()).to_quaternion()
            obj.keyframe_insert("location", frame=frame)
            obj.keyframe_insert("rotation_quaternion", frame=frame)
        for frame, flag in ((1, True), (release, True), (release + 1, False)):
            obj.rigid_body.kinematic = flag
            obj.keyframe_insert("rigid_body.kinematic", frame=frame)
        bodies.append(obj)
    samples = [[] for _ in bodies]
    for frame in range(1, frames + 1):
        scene.frame_set(frame)
        deps = bpy.context.evaluated_depsgraph_get()
        for i, obj in enumerate(bodies):
            samples[i].append(obj.evaluated_get(deps).matrix_world.copy())
    bpy.ops.rigidbody.world_remove()
    for obj in bodies + [ground]:
        bpy.data.objects.remove(obj)
    scene.render.fps = FPS
    scene.frame_set(1)
    low = min(s[-1].translation.z for s in samples)
    print("SIM casings", len(samples), "frames", frames, "lowest rest z %.3f (floor %.3f)" % (low, floor_z))

    def sample(i, tau):
        pos = (tau - t0) * rate
        k = max(0, min(frames - 2, int(pos)))
        f = min(max(pos - k, 0.0), 1.0)
        a, b = samples[i][k], samples[i][k + 1]
        rot = a.to_quaternion().slerp(b.to_quaternion(), f)
        return Matrix.LocRotScale(a.translation.lerp(b.translation, f), rot, (1, 1, 1))

    rests = [s[-1].translation.copy() for s in samples]
    for axis in range(3):
        print("SIM rest", "xyz"[axis], "%.2f .. %.2f" % (min(p[axis] for p in rests), max(p[axis] for p in rests)))
    return sample, rests


def fit_view(direction, points, fill):
    """Target and frame width that put all `points` inside `fill` of a 16:9 picture."""
    d = Vector(direction).normalized()
    quat = d.to_track_quat("Z", "Y")
    right, up = quat @ V(1, 0, 0), quat @ V(0, 1, 0)
    half_w = cam.sensor_width / 2 / cam.lens
    half_h = half_w * 9 / 16
    mid = sum(points, Vector()) / len(points)
    local = [((p - mid).dot(right), (p - mid).dot(up), (p - mid).dot(d)) for p in points]
    sx = sy = 0.0
    for _ in range(8):
        dist = max(max(abs(x - sx) / (half_w * fill), abs(y - sy) / (half_h * fill)) + z for x, y, z in local)
        px = [(x - sx) / (dist - z) for x, y, z in local]
        py = [(y - sy) / (dist - z) for x, y, z in local]
        sx += (max(px) + min(px)) / 2 * dist
        sy += (max(py) + min(py)) / 2 * dist
    return mid + right * sx + up * sy, dist * cam.sensor_width / cam.lens


def emission_material(name, color, strength, fade_from_object=True, noise_scale=60.0, falloff="flash"):
    """Camera-facing glow or smoke: emission mixed with transparency by a radial, noisy alpha."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    n, link = nt.nodes.new, nt.links.new
    out = n("ShaderNodeOutputMaterial")
    coords = n("ShaderNodeTexCoord").outputs["UV"]
    mapping = n("ShaderNodeVectorMath")
    mapping.operation = "SUBTRACT"
    link(coords, mapping.inputs[0])
    mapping.inputs[1].default_value = (0.5, 0.5, 0.0) if falloff != "flash" else (0.0, 0.5, 0.0)
    stretch = n("ShaderNodeVectorMath")
    stretch.operation = "MULTIPLY"
    link(mapping.outputs[0], stretch.inputs[0])
    stretch.inputs[1].default_value = (2.0, 2.0, 0.0) if falloff != "flash" else (1.0, 2.0, 0.0)
    length = n("ShaderNodeVectorMath")
    length.operation = "LENGTH"
    link(stretch.outputs[0], length.inputs[0])
    radial = n("ShaderNodeMapRange")
    radial.inputs[1].default_value, radial.inputs[2].default_value = 0.1, 1.0
    radial.inputs[3].default_value, radial.inputs[4].default_value = 1.0, 0.0
    link(length.outputs["Value"], radial.inputs[0])
    info = n("ShaderNodeObjectInfo")
    shift = n("ShaderNodeVectorMath")
    link(coords, shift.inputs[0])
    link(info.outputs["Random"], shift.inputs[1])
    noise = n("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = noise_scale
    noise.inputs["Detail"].default_value = 4.0
    link(shift.outputs[0], noise.inputs["Vector"])
    contrast = n("ShaderNodeMapRange")
    contrast.inputs[1].default_value, contrast.inputs[2].default_value = 0.38, 0.68
    link(noise.outputs["Fac"], contrast.inputs[0])
    alpha = n("ShaderNodeMath")
    alpha.operation = "MULTIPLY"
    link(radial.outputs[0], alpha.inputs[0])
    link(contrast.outputs[0], alpha.inputs[1])
    faded = n("ShaderNodeMath")
    faded.operation = "MULTIPLY"
    link(alpha.outputs[0], faded.inputs[0])
    if fade_from_object:
        sep = n("ShaderNodeSeparateColor")
        link(info.outputs["Color"], sep.inputs[0])
        link(sep.outputs["Red"], faded.inputs[1])
    emit = n("ShaderNodeEmission")
    emit.inputs["Color"].default_value = (*color, 1)
    emit.inputs["Strength"].default_value = strength
    clear = n("ShaderNodeBsdfTransparent")
    mix = n("ShaderNodeMixShader")
    link(faded.outputs[0], mix.inputs["Fac"])
    link(clear.outputs[0], mix.inputs[1])
    link(emit.outputs[0], mix.inputs[2])
    link(mix.outputs[0], out.inputs["Surface"])
    return mat


def quad(name, corners, mat):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(corners, [], [tuple(range(len(corners)))])
    mesh.materials.append(mat)
    uv = mesh.uv_layers.new(name="UVMap")
    for loop, corner in zip(uv.data, ((0, 0), (1, 0), (1, 1), (0, 1))):
        loop.uv = corner
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.visible_shadow = False
    return obj


def fire_setup():
    """Casing simulation, muzzle flash, smoke, floor and the timeline of the firing video."""
    floor_z = -0.27
    casing_sample, rests = simulate_casings(floor_z)
    floor_mat = bpy.data.materials.new("bench")
    floor_mat.use_nodes = True
    bsdf = floor_mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.010, 0.011, 0.013, 1)
    bsdf.inputs["Roughness"].default_value = 0.92
    bsdf.inputs["Specular IOR Level"].default_value = 0.12
    quad("floor", [(-20, -20, floor_z), (20, -20, floor_z), (20, 20, floor_z), (-20, 20, floor_z)], floor_mat)

    flash_mat = emission_material("flash", (1.0, 0.42, 0.08), 38.0, fade_from_object=False, noise_scale=7.0)
    core_mat = emission_material("flash_core", (1.0, 0.80, 0.45), 90.0, fade_from_object=False, noise_scale=3.0)
    flashes = []
    for k, ang in enumerate((0, 45, 90, 135)):
        length, half = 0.16 - 0.02 * (k % 2), 0.042
        rot = Matrix.Rotation(DEG(ang), 3, "X")
        corners = [rot @ V(0, -half, 0), rot @ V(length, -half, 0), rot @ V(length, half, 0), rot @ V(0, half, 0)]
        flashes.append(quad(f"flash_{k}", corners, flash_mat))
    flashes.append(quad("flash_core", [V(0, -0.022, -0.022), V(0.05, -0.022, -0.022), V(0.05, 0.022, 0.022),
                                       V(0, 0.022, 0.022)], core_mat))
    lamp = bpy.data.lights.new("flash_light", "POINT")
    lamp.color, lamp.shadow_soft_size = (1.0, 0.55, 0.2), 0.02
    LAMP = bpy.data.objects.new("flash_light", lamp)
    scene.collection.objects.link(LAMP)
    smoke_mat = emission_material("smoke", (0.42, 0.44, 0.47), 0.55, noise_scale=5.0, falloff="smoke")
    puffs = []
    for i, shot in enumerate(SHOTS):
        for where, size, life in (("muzzle", 0.07, 1.3), ("port", 0.028, 0.6)):
            obj = quad(f"smoke_{where}_{i}", [V(-0.5, 0, -0.5), V(0.5, 0, -0.5), V(0.5, 0, 0.5), V(-0.5, 0, 0.5)],
                       smoke_mat)
            drift = V(random.uniform(0.10, 0.20), random.uniform(-0.02, 0.02), random.uniform(0.02, 0.07))
            origin = V(0.545, 0, 0) if where == "muzzle" else V(-0.012, -0.03, 0.003)
            if where == "port":
                drift = V(random.uniform(-0.01, 0.03), -random.uniform(0.05, 0.1), random.uniform(0.03, 0.07))
            puffs.append((obj, shot, size, life, origin, drift, random.uniform(-1.5, 1.5)))

    casings = [clone(CASING, f"casing_{i}") for i in range(len(SHOTS))]
    feeding = [clone(ROUND, f"chamber_{i}") for i in range(len(SHOTS) + 1)]

    # timeline: selector, trigger, magazine insertion
    for name in IN_UPPER:
        U[name].keys = [(0.0, Pose(p=U[name].center), U["upper"])]
    for name in MAG[1:]:
        U[name].keys = [(0.0, Pose(p=U[name].center), U["magazine"])]
    U["magazine"].keys = [(0.0, Pose((0.02, 0.0, -0.20), (0, DEG(-7), 0), U["magazine"].center), None)]
    U["magazine"].move(0.9, 1.9, to=(0, 0, -0.035), r=(0, 0, 0))
    U["magazine"].move(2.05, 2.25, to=(0, 0, 0))
    selector = [(0, 180), (5.55, 180), (5.95, 90), (9.55, 90), (9.95, -90), (11.55, -90), (11.95, 0), (14.1, 0),
                (14.5, 90), (23.5, 90), (23.9, 180)]
    pulls = [(SHOTS_SINGLE[0], 0.12), (SHOTS_SINGLE[1], 0.12), (SHOTS_SINGLE[2], 0.12),
             (SHOTS_BURST[0], SHOTS_BURST[-1] - SHOTS_BURST[0] + 0.12),
             (SHOTS_AUTO[0], SHOTS_AUTO[-1] - SHOTS_AUTO[0] + 0.05), (SHOTS_SLOW[0], 0.05)]

    def trigger_angle(tau):
        for start, hold in pulls:
            if start - 0.08 <= tau <= start + hold + 0.09:
                return keyed(tau, [(start - 0.08, 0.0), (start, 13.0), (start + hold, 13.0), (start + hold + 0.09, 0.0)])
        return 0.0

    captions = [
        (0.2, 2.6, "1", "장전: 탄창을 결합한다", "30발 탄창"),
        (2.8, 5.2, "2", "장전손잡이를 당겼다 놓는다", "첫 탄이 약실에 들어간다"),
        (5.3, 6.6, "3", "조정간 '단발'", "안전 → 단발"),
        (6.9, 9.4, "단발", "방아쇠 한 번에 한 발", "가스압 → 피스톤 → 노리쇠 후퇴 → 탄피 배출"),
        (9.5, 11.4, "점사", "한 번에 3발", "K2의 3점사"),
        (11.5, 14.0, "연발", "누르는 동안 계속 발사", "분당 700~900발"),
        (15.0, 23.0, "슬로", "한 발의 작동 순환 (1/40 속도)", "격발 → 노리쇠 후퇴·탄피 배출 → 다음 탄 삽입 → 폐쇄"),
        (23.3, 25.4, "", "조정간 '안전'", "탄피 배출 방향: 오른쪽 앞"),
    ]
    left_sel = (V(fx(1210), 0.02, fz(285)), V(0.05, 0.98, 0.16), 0.24)
    shoot = (V(0.04, -0.17, -0.10), V(-0.36, -0.72, 0.60), 1.28)
    port = (V(-0.045, -0.012, 0.0), V(-0.30, -0.91, 0.28), 0.40)
    cams = [(0.0, V(-0.02, 0, -0.07), V(0.40, 0.88, 0.22), 1.20), (0.5, V(-0.02, 0, -0.07), V(0.40, 0.88, 0.22), 1.20),
            (1.5, V(-0.02, 0, -0.09), V(0.30, 0.93, 0.17), 0.66), (2.6, V(-0.02, 0, -0.09), V(0.30, 0.93, 0.17), 0.66),
            (3.3,) + port, (5.2,) + port,
            (5.2,) + left_sel, (6.6,) + left_sel,
            (6.6,) + shoot, (9.45,) + shoot,
            (9.45,) + left_sel, (10.15,) + left_sel,
            (10.15,) + shoot, (11.45,) + shoot,
            (11.45,) + left_sel, (12.15,) + left_sel,
            (12.15,) + shoot, (14.05,) + shoot,
            (14.05,) + left_sel, (14.7,) + left_sel,
            (14.7, V(-0.035, -0.035, 0.006), V(-0.22, -0.94, 0.26), 0.25),
            (19.0, V(-0.030, -0.045, 0.012), V(-0.18, -0.95, 0.25), 0.27),
            (23.0, V(0.0, -0.09, 0.0), V(-0.30, -0.90, 0.31), 0.52),
            ]
    rifle = [V(x, y, z) for x in (-0.46, 0.52) for y in (-0.02, 0.02) for z in (-0.19, 0.07)]
    for when, direction, fill in ((23.0, V(-0.42, -0.62, 0.66), 0.88), (25.5, V(-0.18, -0.66, 0.73), 0.92)):
        target, width = fit_view(direction, rifle + rests, fill)
        cams.append((when, target, direction, width))

    def extra(t, tau, state, camera_quat):
        recoil = recoil_matrix(tau)
        fired = sum(1 for s in SHOTS if s <= tau)
        # chambered / feeding round: follows the returning bolt face up out of the magazine
        for i, obj in enumerate(feeding):
            visible, matrix = False, Matrix.Identity(4)
            if i == fired:
                bolt_x = bolt_pose(tau)[0]
                head = X_FACE + bolt_x
                returning = i == 0 and tau > 4.45 or i > 0 and tau > SHOTS[i - 1] + 0.040
                if returning and head >= -0.052:
                    rise = ease((head + 0.050) / 0.040)
                    visible = True
                    matrix = recoil @ Matrix.Translation((head, 0, -0.0125 * (1 - rise)))
            state[obj] = (matrix, visible)
        # casings: held by the bolt until release, then the simulated flight
        for i, obj in enumerate(casings):
            shot = SHOTS[i]
            visible, matrix = False, Matrix.Identity(4)
            if tau >= shot + 0.001:
                visible = True
                if tau < release_time(shot):
                    matrix = recoil @ Matrix.Translation((X_FACE + bolt_pose(tau)[0] + 0.02235, 0, 0))
                else:
                    matrix = casing_sample(i, tau)
            state[obj] = (matrix, visible)
        rate = SLOW_SPAN / (SLOW_V1 - SLOW_V0) if SLOW_V0 <= t < SLOW_V1 else 1.0
        burning = [tau - s for s in SHOTS if 0 <= tau - s < 0.9 * rate / FPS + 0.0035]
        muzzle = recoil @ Matrix.Translation((0.522, 0, 0))
        roll = (fired * 2.4) % (2 * math.pi)
        for i, obj in enumerate(flashes):
            size = 1.0 - 0.3 * (burning[-1] * 100) if burning else 0.0
            state[obj] = (muzzle @ Matrix.Rotation(roll, 4, "X") @ Matrix.Scale(max(0.4, size), 4), bool(burning))
        lamp.energy = 2.4 if burning else 0.0
        LAMP.location = muzzle @ V(0.04, 0, 0)
        for obj, shot, size, life, origin, drift, spin in puffs:
            age = tau - shot - 0.002
            if 0 <= age < life:
                grow = size * (0.45 + 2.2 * (1 - math.exp(-age / 0.35)))
                pos = recoil @ origin + drift * (1 - math.exp(-age / 0.45))
                face = camera_quat.to_matrix().to_4x4() @ Matrix.Rotation(DEG(90), 4, "X")
                matrix = Matrix.Translation(pos) @ face @ Matrix.Rotation(spin * age, 4, "Y") @ Matrix.Scale(grow, 4)
                fade = 0.85 * (1 - age / life) ** 1.4 * min(1.0, age / 0.015)
                state[obj] = (matrix, True)
                obj.color = (fade, 0, 0, 1)
            else:
                state[obj] = (Matrix.Identity(4), False)

    def animate(t, tau):
        cx = carrier_x(tau)
        bolt_x, roll = bolt_pose(tau)
        overrides = {}
        for name in ("carrier", "oprod", "handle", "retaining_pin"):
            overrides[name] = Matrix.Translation((cx, 0, 0))
        roll_m = Matrix.Rotation(roll, 4, "X")
        for name in ("bolt", "extractor", "extractor_pin"):
            overrides[name] = Matrix.Translation((bolt_x, 0, 0)) @ roll_m
        overrides["cam_pin"] = Matrix.Translation((cx, 0, 0)) @ Matrix.Translation((-0.024, 0, 0)) @ roll_m \
            @ Matrix.Translation((0.024, 0, 0))
        overrides["firing_pin"] = Matrix.Translation((cx + (0.0012 if any(0 <= tau - s < 0.004 for s in SHOTS) else 0), 0, 0))
        overrides["selector"] = Pose(r=(0, DEG(keyed(t, selector)), 0), p=P_SELECTOR).matrix()
        overrides["trigger"] = Pose(r=(0, DEG(trigger_angle(tau)), 0), p=P_TRIGGER).matrix()
        return overrides

    return dict(duration=25.5, captions=captions, cams=cams, labels=[], label_range=(0, 0),
                animate=animate, extra=extra, recoil=recoil_matrix)


PLAN = strip_timeline() if MODE == "strip" else fire_setup()
N = int(round(PLAN["duration"] * FPS))

if "--export-web" in ARGS:
    # the web viewer replays the same keys, so the step timings live only here
    def pose(p):
        return [round(v, 6) for v in (*p.t, *p.r, *p.p)]

    units = {n: {"parts": [ks.base(o) for o in u.objs],
                 "keys": [[round(t, 4), pose(p), parent.name if parent else None] for t, p, parent in u.keys]}
             for n, u in U.items()}
    cams = [[c[0], list(c[1]), list(c[2]), c[3]] for c in PLAN["cams"]]
    with open(os.path.join(OUT, "web_strip.json"), "w", encoding="utf-8") as fh:
        json.dump({"units": units, "cams": cams, "labels": PLAN["labels"]}, fh, ensure_ascii=False)
    print("EXPORTED web_strip.json", len(units))
    sys.exit(0)


def state_at(frame):
    """World matrix and visibility of every animated object at a frame."""
    t = frame / FPS
    tau = physics_time(t) if MODE == "fire" else t
    video_t = t
    if "remap" in PLAN:
        t = PLAN["remap"](t)
    state = {}
    overrides = PLAN["animate"](t, tau) if MODE == "fire" else {}
    recoil = PLAN["recoil"](tau) if MODE == "fire" else Matrix.Identity(4)
    for name, u in U.items():
        m = u.matrix(t)
        if name in overrides:
            m = m @ overrides[name]
        m = recoil @ m
        for obj, rest in zip(u.objs, u.rest):
            state[obj] = (m @ rest, True)
    if MODE == "fire":
        # the rounds in the magazine are only seen before it goes in
        for obj in MAG_ROUNDS:
            state[obj] = (state[obj][0], t < 4.4)
    loc, quat = camera_state(t, PLAN["cams"])
    if "rev_end" in PLAN and video_t > PLAN["rev_end"]:
        s = ease((video_t - PLAN["rev_end"]) / 1.4)
        loc1, quat1 = camera_state(1.0, PLAN["cams"])
        loc, quat = loc.lerp(loc1, s), quat.slerp(quat1, s)
    state[CAM] = (Matrix.LocRotScale(loc, quat, (1, 1, 1)), True)
    for light in KEY_RIG:
        offset = light.get("offset")
        if offset is None:
            offset = light["offset"] = list(light.location - V(0, 0, -0.05))
        side = 1.0 if (quat @ V(0, 0, 1)).y < 0 else -1.0
        off = V(offset[0], offset[1] * side, offset[2])
        state[light] = (Matrix.LocRotScale(V(0, 0, -0.05) + off, (-off).to_track_quat("-Z", "Y"), (1, 1, 1)), True)
    if MODE == "fire":
        PLAN["extra"](t, tau, state, quat)
    return state


# ================= bake keyframes =================
def bake():
    previous = {}
    lamp = bpy.data.objects.get("flash_light")
    smoke = [o for o in scene.objects if o.name.startswith("smoke_")]
    for frame in range(N):
        state = state_at(frame)
        for obj, (matrix, visible) in state.items():
            loc, quat, scale = matrix.decompose()
            last = previous.get(obj)
            if last and quat.dot(last[1]) < 0:
                quat.negate()
            now = (loc.copy(), quat.copy(), scale.copy(), visible)
            changed = last is None or (now[0] - last[0]).length > 1e-7 or (now[1] - last[1]).magnitude > 1e-7 \
                or (now[2] - last[2]).length > 1e-7 or now[3] != last[3]
            if changed:
                obj.rotation_mode = "QUATERNION"
                if last is not None and last[4] != frame - 1:
                    hold(obj, last, frame - 1)
                obj.location, obj.rotation_quaternion, obj.scale = now[0], now[1], now[2]
                obj.hide_render = not visible
                obj.hide_viewport = not visible
                for path in ("location", "rotation_quaternion", "scale", "hide_render", "hide_viewport"):
                    obj.keyframe_insert(path, frame=frame)
                previous[obj] = now + (frame,)
        if lamp:
            lamp.data.keyframe_insert("energy", frame=frame)
        for obj in smoke:
            obj.keyframe_insert("color", frame=frame)


def hold(obj, last, frame):
    obj.location, obj.rotation_quaternion, obj.scale = last[0], last[1], last[2]
    obj.hide_render = obj.hide_viewport = not last[3]
    for path in ("location", "rotation_quaternion", "scale", "hide_render", "hide_viewport"):
        obj.keyframe_insert(path, frame=frame)


bake()
scene.frame_start, scene.frame_end = 0, N - 1
if "--eevee" in ARGS:
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = SAMPLES
    scene.eevee.use_raytracing = True
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
else:
    ks.cycles(scene, SAMPLES)
scene.render.use_persistent_data = True
scene.render.resolution_x, scene.render.resolution_y = RES, RES * 9 // 16
scene.render.image_settings.file_format = "JPEG"
scene.render.image_settings.quality = 95
folder = os.path.join(OUT, "anim", MODE)
os.makedirs(folder, exist_ok=True)

# captions and per-frame label positions for the overlay pass
labels = {}
lo, hi = PLAN["label_range"]
for frame in range(int(lo * FPS), int(hi * FPS)):
    scene.frame_set(frame)
    bpy.context.view_layer.update()
    items = []
    for name, text in PLAN["labels"]:
        u = U[name]
        point = u.matrix(frame / FPS) @ ((u.lo + u.hi) / 2)
        low = u.matrix(frame / FPS) @ V((u.lo.x + u.hi.x) / 2, (u.lo.y + u.hi.y) / 2, u.lo.z)
        a = world_to_camera_view(scene, CAM, point)
        b = world_to_camera_view(scene, CAM, low)
        items.append((round(a.x, 4), round(1 - a.y, 4), round(1 - b.y, 4), text))
    labels[frame] = items
with open(os.path.join(folder, "meta.json"), "w", encoding="utf-8") as f:
    json.dump({"fps": FPS, "frames": N, "captions": PLAN["captions"], "labels": labels}, f, ensure_ascii=False)

scene.frame_set(0)
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, f"k2_{MODE}.blend"), compress=True)
print("BAKED", MODE, "frames", N)

if STILLS is None:
    scene.render.filepath = os.path.join(folder, "f_")
    bpy.ops.render.render(animation=True)
else:
    for frame in STILLS:
        scene.frame_set(frame)
        scene.render.filepath = os.path.join(folder, f"still_{frame:04d}.jpg")
        start = time.time()
        bpy.ops.render.render(write_still=True)
        print("WROTE still", frame, "%.2f s" % (time.time() - start))
print("DONE", MODE)
