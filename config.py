# 2_spec 버전 (v0~v3). PathTracerAdaptive.py 의 패스 속성과 profile_capture.py 의 태그에 쓴다.
VERSION = "v2"
CAPTURE_WINDOWS = {"scan": (1200, 2980), "traverse": (900, 2790), "track": (1390, 3500)}   # R-4.5: task별 캡처 구간 [start, end) 프레임 (hold 는 미지정 → 0~CAPTURE_TOTAL_FRAMES)

PRESETS = {
    "default": {
        "ref": {"ENABLE_AUTO_CAPTURE": False, "CAMERA_ANIMATION": 'none'},
        "baseline": {"ENABLE_AUTO_CAPTURE": False, "ENABLE_FRAMETIME_MEASUREMENT": False, "CAMERA_ANIMATION": 'none'},
        "modified": {"ENABLE_AUTO_CAPTURE": False, "ENABLE_FRAMETIME_MEASUREMENT": False, "CAMERA_ANIMATION": 'none'},
        "pyscene": {"TASK": 'hold'}
    },
    "exp1": {
        "ref": {"ENABLE_AUTO_CAPTURE": True, "CAMERA_ANIMATION": 'hold'},
        "baseline": {"ENABLE_AUTO_CAPTURE": True, "ENABLE_FRAMETIME_MEASUREMENT": False, "CAMERA_ANIMATION": 'hold'},
        "modified": {"ENABLE_AUTO_CAPTURE": True, "ENABLE_FRAMETIME_MEASUREMENT": False, "CAMERA_ANIMATION": 'hold'},
        "pyscene": {"TASK": 'hold'}
    }, 
    "exp2": {
        "ref": {"ENABLE_AUTO_CAPTURE": True, "CAMERA_ANIMATION": 'scan'},
        "baseline": {"ENABLE_AUTO_CAPTURE": True, "ENABLE_FRAMETIME_MEASUREMENT": False, "CAMERA_ANIMATION": 'scan'},
        "modified": {"ENABLE_AUTO_CAPTURE": True, "ENABLE_FRAMETIME_MEASUREMENT": False, "CAMERA_ANIMATION": 'scan'},
        "pyscene": {"TASK": 'scan'}
    }, 
    "exp3": {
        "ref": {"ENABLE_AUTO_CAPTURE": True, "CAMERA_ANIMATION": 'traverse'},
        "baseline": {"ENABLE_AUTO_CAPTURE": True, "ENABLE_FRAMETIME_MEASUREMENT": False, "CAMERA_ANIMATION": 'traverse'},
        "modified": {"ENABLE_AUTO_CAPTURE": True, "ENABLE_FRAMETIME_MEASUREMENT": False, "CAMERA_ANIMATION": 'traverse'},
        "pyscene": {"TASK": 'traverse'}
    }, 
    "exp4": {
        "ref": {"ENABLE_AUTO_CAPTURE": True, "CAMERA_ANIMATION": 'track'},
        "baseline": {"ENABLE_AUTO_CAPTURE": True, "ENABLE_FRAMETIME_MEASUREMENT": False, "CAMERA_ANIMATION": 'track'},
        "modified": {"ENABLE_AUTO_CAPTURE": True, "ENABLE_FRAMETIME_MEASUREMENT": False, "CAMERA_ANIMATION": 'track'},
        "pyscene": {"TASK": 'track'}
    },
    "exp5": {
        "ref": {"ENABLE_AUTO_CAPTURE": True, "CAMERA_ANIMATION": 'flick'},
        "baseline": {"ENABLE_AUTO_CAPTURE": True, "ENABLE_FRAMETIME_MEASUREMENT": False, "CAMERA_ANIMATION": 'flick'},
        "modified": {"ENABLE_AUTO_CAPTURE": True, "ENABLE_FRAMETIME_MEASUREMENT": False, "CAMERA_ANIMATION": 'flick'},
        "pyscene": {"TASK": 'flick'}
    } 
}

CURRENT_PRESET = "default"