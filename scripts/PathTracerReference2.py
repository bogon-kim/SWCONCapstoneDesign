from falcor import *
import os   # 캡처 폴더 자동 생성을 위해 추가

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

import config
_cfg = config.PRESETS[config.CURRENT_PRESET]["ref"]

CAMERA_ANIMATION = _cfg["CAMERA_ANIMATION"]

# 패스 트레이서의 난수는 (픽셀, 시드 * 16 + 샘플 번호)로 정해지고, 시드의 기본값은 프레임 번호이다.
# 그대로 두면 레퍼런스가 baseline/modified 와 같은 샘플을 공유해 PSNR 이 부풀려지므로,
# 겹치지 않는 시드로 16spp 를 NUM_REF_SEEDS 번 렌더링해 평균한 뒤 SVGF 에 넣는다.
NUM_REF_SEEDS = 4          # 픽셀당 샘플 수 = 16 * NUM_REF_SEEDS
SEED_STRIDE = 1_000_000    # 시드 = SEED_STRIDE * (i + 1) + 프레임 번호

def render_graph_PathTracerBaseline():
    g = RenderGraph("PathTracerBaseline")

    # --- Passes -----------------------------------------------------------
    for i in range(NUM_REF_SEEDS):
        PathTracer = createPass("PathTracer", {'samplesPerPixel': 16, 'fixedSeed': SEED_STRIDE * (i + 1)})
        g.addPass(PathTracer, f"PathTracer{i}")

    GBufferRT = createPass("GBufferRT")
    g.addPass(GBufferRT, "GBufferRT")

    SVGFPass = createPass("SVGFPass", {
        'Enabled': True,
        'Iterations': 4,
        'FeedbackTap': 1,
        'VarianceEpsilon': 1e-4,
        'PhiColor': 10.0,
        'PhiNormal': 128.0,
        'Alpha': 0.05,
        'MomentsAlpha': 0.5,
    })
    g.addPass(SVGFPass, "SVGFPass")

    OverlayPass = createPass("OverlayPass")
    g.addPass(OverlayPass, "OverlayPass")

    # --- Edges ------------------------------------------------------------
    for i in range(NUM_REF_SEEDS):
        g.addEdge("GBufferRT.vbuffer", f"PathTracer{i}.vbuffer")
        g.addEdge("GBufferRT.viewW", f"PathTracer{i}.viewW")
        g.addEdge("GBufferRT.mvecW", f"PathTracer{i}.mvec")

    # 시드별 color 를 1/NUM_REF_SEEDS 씩 누적해 평균을 구한다.
    color = "PathTracer0.color"
    for i in range(1, NUM_REF_SEEDS):
        Average = createPass("Composite", {
            'scaleA': 1.0 / NUM_REF_SEEDS if i == 1 else 1.0,
            'scaleB': 1.0 / NUM_REF_SEEDS,
        })
        g.addPass(Average, f"Average{i}")
        g.addEdge(color, f"Average{i}.A")
        g.addEdge(f"PathTracer{i}.color", f"Average{i}.B")
        color = f"Average{i}.out"

    g.addEdge(color,                   "SVGFPass.Color")
    g.addEdge("PathTracer0.albedo",    "SVGFPass.Albedo")
    g.addEdge("GBufferRT.emissive",    "SVGFPass.Emission")             
    g.addEdge("GBufferRT.mvecW",       "SVGFPass.MotionVec")
    g.addEdge("GBufferRT.guideNormalW","SVGFPass.WorldNormal")
    g.addEdge("GBufferRT.posW",        "SVGFPass.WorldPosition")       
    g.addEdge("GBufferRT.linearZ",     "SVGFPass.LinearZ") 

    g.addEdge("SVGFPass.Filtered image", "OverlayPass.input")

    # --- Output -----------------------------------------------------------
    g.markOutput("OverlayPass.output")
    return g

PathTracerBaseline = render_graph_PathTracerBaseline()

# 매 프레임 렌더링 직전에 호출된다. 시드가 고정되면 SVGF 의 시간적 누적이 같은 노이즈를 반복하므로 프레임마다 바꾼다.
def update_seeds(scene, time):
    for i in range(NUM_REF_SEEDS):
        PathTracerBaseline.getPass(f"PathTracer{i}").fixedSeed = SEED_STRIDE * (i + 1) + m.clock.frame

try:
    m.addGraph(PathTracerBaseline)
    m.sceneUpdateCallback = update_seeds
except NameError: None

# ============================================================
# 캡처 설정
# ============================================================
ENABLE_AUTO_CAPTURE = _cfg["ENABLE_AUTO_CAPTURE"]
CAMERA_ANIMATION = _cfg["CAMERA_ANIMATION"]
CAPTURE_EVERY_N_FRAMES = 10   # 매 N프레임마다 캡처 (1 = 매 프레임)
CAPTURE_TOTAL_FRAMES = 600   # 총 프레임 수
FIXED_FRAMERATE = 60         # 카메라 애니메이션 고정 fps

OUTPUT_BASE = "C:/Users/bg001/Desktop/SWCONCapstoneDesign/Experiments"

try:
    if ENABLE_AUTO_CAPTURE:
        output_dir = OUTPUT_BASE + "/PSNR/ref_seed_" + CAMERA_ANIMATION   # 시드를 공유한 기존 ref_<task> 는 보존
        os.makedirs(output_dir, exist_ok=True)   # 캡처 폴더가 없으면 생성
        m.frameCapture.outputDir    = output_dir
        m.frameCapture.baseFilename = "ref"
        
        m.clock.framerate = FIXED_FRAMERATE
        m.clock.time = 0        # 시각 리셋
        m.clock.frame = 0       # 프레임 카운터 리셋
    

        # 캡처할 프레임 번호 목록을 미리 등록
        CAPTURE_START, CAPTURE_END = config.CAPTURE_WINDOWS.get(CAMERA_ANIMATION, (0, CAPTURE_TOTAL_FRAMES))
        frames_to_capture = list(range(CAPTURE_START, CAPTURE_END, CAPTURE_EVERY_N_FRAMES))
        # CAPTURE_END 도달 시 자동 종료
        # m.clock.exitFrame = CAPTURE_END
        m.frameCapture.addFrames(PathTracerBaseline, frames_to_capture)

except NameError:
    None  # 렌더 그래프 에디터에서 단독 로드 시 m이 없을 때 무시

