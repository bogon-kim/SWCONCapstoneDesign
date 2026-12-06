"""
keys_to_pyscene.py  —  3단계: 키 CSV 를 Falcor 카메라 애니메이션 코드로 바꾼다.

simplify_camera_path.py 가 만든 *_keys.csv 를 읽어,
pyscene 의 카메라 정의 뒤에 붙여넣을 코드를 쓴다 (Experiments/etc/camera_aiming.py 와 같은 형식).
target 은 position + forward 로 만든다 (Transform 은 방향만 쓰므로 거리는 상관없음).
키 시각은 씬 시간 그대로이므로 적 patrol 과의 시간 관계가 녹화 때와 같다.

사용법:
    python keys_to_pyscene.py recordings/hold_keys.csv --name hold
    출력: 기본값 recordings/hold_keys_anim.py  (--out 으로 변경)
"""

import argparse
import csv


def main():
    ap = argparse.ArgumentParser(description="Convert camera key CSV to pyscene animation code.")
    ap.add_argument("keys_csv")
    ap.add_argument("--name", required=True, help="애니메이션 이름 접두어 (예: hold → 'hold_recorded')")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    with open(args.keys_csv, newline="") as f:
        keys = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f)]
    duration = keys[-1]["time"]

    L = [
        "# ============================================================",
        f"# {args.name} 녹화 카메라 경로 (keys_to_pyscene.py 로 생성, 원본: {args.keys_csv})",
        f"#   키 {len(keys)}개, t = {keys[0]['time']:.3f} ~ {duration:.3f} s (씬 시간)",
        "#   재생 시 m.clock.framerate = 60 으로 고정 스텝을 쓴다.",
        "# ============================================================",
        f"_cam_anim = sceneBuilder.createAnimation(camera, '{args.name}_recorded', {duration:.6f})",
        "_cam_anim.postInfinityBehavior = Animation.Behavior.Constant",
        "_cam_anim.interpolationMode = Animation.InterpolationMode.Linear",
    ]
    for k in keys:
        p = (k["px"], k["py"], k["pz"])
        t = (k["px"] + k["fx"], k["py"] + k["fy"], k["pz"] + k["fz"])
        u = (k["ux"], k["uy"], k["uz"])
        f3 = lambda v: "float3({:.6f}, {:.6f}, {:.6f})".format(*v)
        L.append(f"_cam_anim.addKeyframe({k['time']:.6f}, Transform("
                 f"position={f3(p)}, target={f3(t)}, up={f3(u)}))")

    out = args.out or args.keys_csv.replace(".csv", "_anim.py")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print(f"{out}: {len(keys)} keyframes, duration {duration:.3f}s")


if __name__ == "__main__":
    main()
