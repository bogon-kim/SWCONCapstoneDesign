"""
simplify_camera_path.py  —  2단계: 녹화 데이터를 키프레임 수준으로 줄인다.

record_camera_path.py 가 만든 CSV 를 읽어, 재생에 쓸 키만 남긴 CSV 를 쓴다.
재생은 Linear 보간이므로, 오차는 "남긴 키 사이를 선형 보간한 값" 과 원본의 차이로 잰다.

방법 (둘 중 하나):
    기본      오차 허용 범위 안에서 줄이기 (시간 기준 Ramer-Douglas-Peucker)
              --pos-eps (m), --ang-eps (deg) 를 둘 다 만족할 때까지 키를 추가한다.
    --interval  일정 간격(초)으로 솎아낸다. 마지막 프레임은 항상 포함.

시간은 씬 시간 그대로 둔다 (0 으로 당기지 않는다). 적 애니메이션과의 시간 관계를 유지하기 위해서다.

사용법:
    python simplify_camera_path.py recordings/hold.csv [--pos-eps 0.02] [--ang-eps 0.5]
    python simplify_camera_path.py recordings/hold.csv --interval 0.1
    출력: 기본값 recordings/hold_keys.csv  (--out 으로 변경)
"""

import argparse
import csv
import math
import sys

COLS = ["time", "px", "py", "pz", "fx", "fy", "fz", "ux", "uy", "uz"]


def load(path):
    with open(path, newline="") as f:
        rows = [{k: float(r[k]) for k in COLS} for r in csv.DictReader(f)]
    # 시계 일시정지 등으로 시간이 늘지 않은 행은 버린다
    out = []
    for r in rows:
        if not out or r["time"] > out[-1]["time"]:
            out.append(r)
    return out


def normalize(v):
    n = math.sqrt(sum(c * c for c in v))
    return [c / n for c in v]


def lerp_row(a, b, t):
    """시각 t 에서 a, b 사이 선형 보간한 위치와 forward."""
    s = (t - a["time"]) / (b["time"] - a["time"])
    pos = [a[k] + (b[k] - a[k]) * s for k in ("px", "py", "pz")]
    fwd = normalize([a[k] + (b[k] - a[k]) * s for k in ("fx", "fy", "fz")])
    return pos, fwd


def errors(r, a, b):
    """원본 행 r 과 a~b 선형 보간 사이의 위치 오차(m), 방향 오차(deg)."""
    pos, fwd = lerp_row(a, b, r["time"])
    dp = math.dist(pos, [r["px"], r["py"], r["pz"]])
    dot = sum(x * y for x, y in zip(fwd, [r["fx"], r["fy"], r["fz"]]))
    da = math.degrees(math.acos(max(-1.0, min(1.0, dot))))
    return dp, da


def simplify_rdp(rows, pos_eps, ang_eps):
    keep = {0, len(rows) - 1}
    stack = [(0, len(rows) - 1)]
    while stack:
        i, j = stack.pop()
        worst, worst_k = 1.0, None
        for k in range(i + 1, j):
            dp, da = errors(rows[k], rows[i], rows[j])
            score = max(dp / pos_eps, da / ang_eps)
            if score > worst:
                worst, worst_k = score, k
        if worst_k is not None:
            keep.add(worst_k)
            stack += [(i, worst_k), (worst_k, j)]
    return [rows[k] for k in sorted(keep)]


def simplify_interval(rows, interval):
    keys, next_t = [], rows[0]["time"]
    for r in rows:
        if r["time"] >= next_t:
            keys.append(r)
            next_t = r["time"] + interval
    if keys[-1] is not rows[-1]:
        keys.append(rows[-1])
    return keys


def max_errors(rows, keys):
    """남긴 키로 재생했을 때 전체 원본 프레임에 대한 최대 오차."""
    max_dp = max_da = 0.0
    j = 0
    for r in rows:
        while j < len(keys) - 2 and r["time"] > keys[j + 1]["time"]:
            j += 1
        dp, da = errors(r, keys[j], keys[j + 1])
        max_dp, max_da = max(max_dp, dp), max(max_da, da)
    return max_dp, max_da


def main():
    ap = argparse.ArgumentParser(description="Simplify recorded camera path to keyframes.")
    ap.add_argument("csv_path")
    ap.add_argument("--pos-eps", type=float, default=0.02, help="위치 허용 오차 m (기본 0.02)")
    ap.add_argument("--ang-eps", type=float, default=0.5, help="방향 허용 오차 deg (기본 0.5)")
    ap.add_argument("--interval", type=float, default=None, help="지정하면 RDP 대신 일정 간격(초)으로 솎아냄")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    rows = load(args.csv_path)
    if len(rows) < 2:
        sys.exit("ERROR: 유효한 행이 2개 미만입니다.")

    keys = simplify_interval(rows, args.interval) if args.interval else \
        simplify_rdp(rows, args.pos_eps, args.ang_eps)

    out = args.out or args.csv_path.replace(".csv", "_keys.csv")
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(COLS)
        for k in keys:
            w.writerow([f"{k[c]:.6f}" for c in COLS])

    dp, da = max_errors(rows, keys)
    print(f"{out}: {len(rows)} frames -> {len(keys)} keys, "
          f"t={rows[0]['time']:.3f}~{rows[-1]['time']:.3f}s, max pos err {dp:.4f} m, max ang err {da:.3f} deg")


if __name__ == "__main__":
    main()
