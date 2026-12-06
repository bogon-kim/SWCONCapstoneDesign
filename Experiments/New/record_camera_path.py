# ============================================================
# record_camera_path.py  —  1단계: 카메라 경로 녹화 (Mogwai 스크립트)
#
# [사용 방법]
#   1. 평소처럼 그래프 스크립트와 FPS_A.pyscene 을 띄운다 (씬 로드 시 시간이 0으로 리셋됨).
#   2. TASK 를 바꾼 뒤 File > Load Script 로 이 파일을 로드하고 task 를 수행한다.
#   3. 끝나면 창을 닫는다. CSV 는 줄 단위로 flush 되므로 강제 종료해도 남는다.
#   녹화 중에는 m.clock.framerate = 0 (벽시계) 으로 둔다. 재생 때만 60 으로 고정한다.
#
# [기록 시점]
#   m.sceneUpdateCallback 은 scene.update() 직전에 호출된다.
#   따라서 콜백에서 읽은 카메라는 "직전 프레임" 에 렌더된 상태이고,
#   직전 콜백의 시간과 같은 행에 기록한다.
#
# [열]
#   frame        : 녹화 시작 후 기록 순번
#   time         : 씬 시간(초). 적 애니메이션과 같은 시간축
#   px,py,pz     : 카메라 위치
#   fx,fy,fz     : 정규화된 forward (target - position)
#   ux,uy,uz     : 카메라 up
#   yaw_deg      : atan2(fx, fz), +z 방향이 0도
#   pitch_deg    : asin(fy)
#   enemy_*      : enemy_red 위치 (FPS_A.pyscene 의 patrol 식으로 시간에서 계산)
# ============================================================
import csv, math, os
from falcor import *

TASK = "hold"   # hold / scan / traverse / track / flick
OUT_DIR = r"C:/Users/bg001/Desktop/SWCONCapstoneDesign/Experiments/New/recordings"
OUT = os.path.join(OUT_DIR, f"{TASK}.csv")

os.makedirs(OUT_DIR, exist_ok=True)
_f = open(OUT, "w", newline="", buffering=1)   # 줄 단위 flush
_w = csv.writer(_f)
_w.writerow(["frame", "time", "px", "py", "pz", "fx", "fy", "fz", "ux", "uy", "uz",
             "yaw_deg", "pitch_deg", "enemy_x", "enemy_y", "enemy_z"])
_s = {"frame": 0, "prev_time": None}


def enemy_red_pos(t, period=10.0, xa=-10.0, xb=10.0, y=1.7, z=25.0):
    # FPS_A.pyscene 의 enemy_red_patrol 과 같은 식 (Linear, Cycle: A → B → A)
    u = (t % period) / period
    s = 2 * u if u < 0.5 else 2 - 2 * u
    return xa + (xb - xa) * s, y, z


def on_scene_update(scene, t):
    prev = _s["prev_time"]
    _s["prev_time"] = t
    if prev is None or scene is None:
        return
    cam = scene.camera
    p, tg, up = cam.position, cam.target, cam.up   # 직전 프레임(prev 시각)에 렌더된 카메라
    fx, fy, fz = tg.x - p.x, tg.y - p.y, tg.z - p.z
    n = math.sqrt(fx * fx + fy * fy + fz * fz)
    fx, fy, fz = fx / n, fy / n, fz / n
    yaw = math.degrees(math.atan2(fx, fz))
    pitch = math.degrees(math.asin(max(-1.0, min(1.0, fy))))
    ex, ey, ez = enemy_red_pos(prev)
    _w.writerow([_s["frame"], f"{prev:.6f}", p.x, p.y, p.z, fx, fy, fz, up.x, up.y, up.z,
                 yaw, pitch, ex, ey, ez])
    _s["frame"] += 1


m.sceneUpdateCallback = on_scene_update
print(f"[record_camera_path] recording to {OUT}")
