from falcor import *
import os   # 캡처 폴더 자동 생성을 위해 추가

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

import config
_cfg = config.PRESETS[config.CURRENT_PRESET]["modified"]
ENABLE_AUTO_CAPTURE = _cfg["ENABLE_AUTO_CAPTURE"]
ENABLE_FRAMETIME_MEASUREMENT = _cfg["ENABLE_FRAMETIME_MEASUREMENT"]
CAMERA_ANIMATION = _cfg["CAMERA_ANIMATION"]

# 버전별 패스 속성 (R-1.1, R-1.4). config.VERSION 으로 고른다. v3 는 아직 없다.
VERSION_FLAGS = {
    "v0": {"fastAllocation": False, "halfResEnemyField": False},
    "v1": {"fastAllocation": True,  "halfResEnemyField": False},
    "v2": {"fastAllocation": True,  "halfResEnemyField": True},
}
if config.VERSION not in VERSION_FLAGS:
    raise ValueError(f"config.VERSION = {config.VERSION!r} is not one of {list(VERSION_FLAGS)}")
_flags = VERSION_FLAGS[config.VERSION]

def render_graph_AdaptivePathTracer():
    g = RenderGraph("AdaptivePathTracer")

    # --- Passes -----------------------------------------------------------
    GBufferRT = createPass("GBufferRT")
    g.addPass(GBufferRT, "GBufferRT")

    ImportancePass = createPass("ImportancePass", {
        'halfResEnemyField': _flags["halfResEnemyField"],
        'fixedTimeStep': ENABLE_AUTO_CAPTURE,   # 품질 캡처에서만 task 신호를 1/60초 고정 간격으로 계산
    })
    g.addPass(ImportancePass, "ImportancePass")

    SampleCountPass = createPass("SampleCountPass", {'sTarget': 4, 'fastAllocation': _flags["fastAllocation"]})  # 예산 B = 4 · 픽셀 수 (A=Baseline의 4spp와 일치)
    g.addPass(SampleCountPass, "SampleCountPass")

    PathTracer = createPass("PathTracer", {'samplesPerPixel': 1})
    g.addPass(PathTracer, "PathTracer")

    # AccumulatePass 삭제: 오브젝트 애니메이션으로 매 프레임 누적이 초기화되어 효과 없음
    # 대신 SVGFPass로 시간적 디노이징 수행 (motion vector 기반 재투영)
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

    # ToneMapper 삭제: 최종 출력을 float32 HDR(.exr)로 보존하기 위해 제거

    # OverlayPass: 화면 중앙 크로스헤어 오버레이 (ImGui DrawList 방식)
    OverlayPass = createPass("OverlayPass")
    g.addPass(OverlayPass, "OverlayPass")

    # --- Edges ------------------------------------------------------------
    # 1. Primary Visibility
    g.addEdge("GBufferRT.vbuffer", "PathTracer.vbuffer")

    # 2. Importance Pipeline (GBuffer -> Importance -> SampleCount)
    g.addEdge("GBufferRT.diffuseOpacity", "ImportancePass.diffuseOpacity")
    g.addEdge("GBufferRT.guideNormalW",   "ImportancePass.guideNormalW")
    g.addEdge("GBufferRT.faceNormalW",    "ImportancePass.faceNormalW")
    g.addEdge("GBufferRT.mvecW",          "ImportancePass.mvecW")
    g.addEdge("GBufferRT.linearZ",        "ImportancePass.linearZ")
    g.addEdge("GBufferRT.metalness",      "ImportancePass.metalness")
    g.addEdge("GBufferRT.specRough",      "ImportancePass.specRough")
    g.addEdge("GBufferRT.objectID",       "ImportancePass.objectID")   # 태그 식별 (spec_TSK R-2.3)

    g.addEdge("ImportancePass.importance",  "SampleCountPass.importance")
    g.addEdge("SampleCountPass.sampleCount", "PathTracer.sampleCount")

    # 3. PathTracer Connections
    g.addEdge("GBufferRT.viewW", "PathTracer.viewW")
    g.addEdge("GBufferRT.mvecW", "PathTracer.mvec")

    # 4. SVGF 연결: PathTracer 출력 + GBuffer 보조 데이터
    g.addEdge("PathTracer.color",      "SVGFPass.Color")
    g.addEdge("PathTracer.albedo",     "SVGFPass.Albedo")
    g.addEdge("GBufferRT.emissive",    "SVGFPass.Emission")             
    g.addEdge("GBufferRT.mvecW",       "SVGFPass.MotionVec")
    g.addEdge("GBufferRT.guideNormalW","SVGFPass.WorldNormal")
    g.addEdge("GBufferRT.posW",        "SVGFPass.WorldPosition")       
    g.addEdge("GBufferRT.linearZ",     "SVGFPass.LinearZ")              

    # 5. OverlayPass 연결: SVGF 출력을 받아 크로스헤어 오버레이 후 최종 출력
    g.addEdge("SVGFPass.Filtered image", "OverlayPass.input")

    # --- Output -----------------------------------------------------------
    # 최종 출력: OverlayPass.output (크로스헤어 오버레이 적용)
    g.markOutput("OverlayPass.output")
    # Raw importance map (R32Float) — ROI 마스크 추출용
    g.markOutput("ImportancePass.importance")
    # Importance Map 시각화 출력 등록
    g.markOutput("ImportancePass.importanceVis")
    g.markOutput("ImportancePass.tagMap")   # track/traverse ROI 용 태그맵 (compute_roi_psnr.py)
    # Sample Count Map 시각화 출력 등록
    g.markOutput("SampleCountPass.sampleCountVis")

    return g

AdaptiveGraph = render_graph_AdaptivePathTracer()
try: m.addGraph(AdaptiveGraph)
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
        # 버전별 폴더 (2_spec R-4.2): PSNR/modified_v1_hold 처럼 버전과 task 를 함께 쓴다
        output_dir = OUTPUT_BASE + "/PSNR/modified_" + config.VERSION + "_" + CAMERA_ANIMATION
        os.makedirs(output_dir, exist_ok=True)   # 캡처 폴더가 없으면 생성
        m.frameCapture.outputDir    = output_dir
        m.frameCapture.baseFilename = "modified"
        
        m.clock.framerate = FIXED_FRAMERATE
        m.clock.time = 0        # 시각 리셋
        m.clock.frame = 0       # 프레임 카운터 리셋
    

        # 캡처할 프레임 번호 목록을 미리 등록
        CAPTURE_START, CAPTURE_END = config.CAPTURE_WINDOWS.get(CAMERA_ANIMATION, (0, CAPTURE_TOTAL_FRAMES))
        frames_to_capture = list(range(CAPTURE_START, CAPTURE_END, CAPTURE_EVERY_N_FRAMES))
        # CAPTURE_END 도달 시 자동 종료
        # m.clock.exitFrame = CAPTURE_END
        m.frameCapture.addFrames(AdaptiveGraph, frames_to_capture)

except NameError:
    None  # 렌더 그래프 에디터에서 단독 로드 시 m이 없을 때 무시

# ============================================================
# 타이밍 측정 설정
# ============================================================
# [방법] 워밍업 후 500프레임 구간 5개를 연속 캡처(경계점 6장).
#        각 구간 = mtime 차이 / 500 → 5개 값으로 mean ± std 산출.
#        구간 끝 캡처 스톨은 다음 구간 시작점에서 상쇄되므로 구간 내 오차 ~13%.
# ============================================================
ENABLE_FRAMETIME_MEASUREMENT = _cfg["ENABLE_FRAMETIME_MEASUREMENT"]
WARMUP_FRAMES   = 100   # 초기 오버헤드 제외용 워밍업 프레임 수
MEASURE_FRAMES  = 500   # 구간당 프레임 수
NUM_INTERVALS   = 5     # 구간 수 (캡처 파일 = NUM_INTERVALS + 1 = 6장)

try:
    if ENABLE_FRAMETIME_MEASUREMENT:
        # outputDir/baseFilename 설정을 if 블록 안으로 이동:
        # 비활성화 시 위 '캡처 설정'의 출력 경로/파일명을 덮어쓰지 않도록 함
        output_dir = OUTPUT_BASE + "/frame_time/modified_" + CAMERA_ANIMATION
        os.makedirs(output_dir, exist_ok=True)   # 캡처 폴더가 없으면 생성
        m.frameCapture.outputDir    = output_dir
        m.frameCapture.baseFilename = "modified"

        # m.clock.frame은 read-only라 리셋 불가 → 현재값 기준 절대 프레임 번호 계산
        base = m.clock.frame

        # 구간 경계점 6장 캡처: [W, W+500, W+1000, W+1500, W+2000, W+2500]
        capture_frames = [base + WARMUP_FRAMES + i * MEASURE_FRAMES
                          for i in range(NUM_INTERVALS + 1)]
        m.frameCapture.addFrames(AdaptiveGraph, capture_frames)
        m.clock.exitFrame = capture_frames[-1] + 1

except NameError:
    None
