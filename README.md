# IAPathTracer

**Towards Interaction-aware Real-Time Rendering for FPS Games**

<p align="center">
  <img src="mask_overlay_hold_v2_frame0300.png" width="700" alt="Hold">
</p>
<p align="center">
  <img src="mask_overlay_scan_v2_frame2100.png" width="700" alt="Scan">
</p>
<p align="center">
  <img src="mask_overlay_traverse_v2_frame1840.png" width="700" alt="Traverse">
</p>
<p align="center">
  <img src="mask_overlay_track_v2_frame2440.png" width="700" alt="Track">
</p>
<b>IAPathTracer</b>는 FPS 게임에서 플레이어가 지금 하고 있는 행동(task)을 판정하고, 그 행동에 중요한 화면 영역에 더 많은 샘플을 배분하는 실시간 패스 트레이서입니다. NVIDIA의 실시간 렌더링 프레임워크 [Falcor](https://github.com/NVIDIAGameWorks/Falcor) 8.0을 기반으로 구현했습니다.

## 연구 소개

실시간 패스 트레이싱은 픽셀당 샘플 수(spp)가 제한됩니다. 모든 픽셀에 같은 수의 샘플을 쓰면 플레이어가 주목하지 않는 영역에도 같은 비용이 듭니다. FPS 게임에서 플레이어가 주목하는 영역은 적을 조준할 때와 이동할 때가 서로 다릅니다. 본 연구는 전체 샘플 예산을 균일 렌더링과 똑같이 유지하면서, 플레이어의 행동에 따라 샘플을 다시 배분해 중요 영역의 품질을 높입니다.

### 행동(task) 분류

카메라의 회전 속도와 이동 속도, 적의 위치, 발사 등을 입력받아 매 프레임 다음 다섯 가지 행동 중 하나를 판정합니다.

| Task | 상황 | 중요 영역 |
|---|---|---|
| Hold | 정지한 채 한 곳을 주시 | 화면 중앙 |
| Scan | 시점을 돌리며 탐색 | 회전하는 방향 쪽 |
| Traverse | 이동 | 화면 중앙과 진행 경로의 바닥 |
| Track | 적을 조준하며 추적 | 적 주변 |
| Flick | 적을 향해 빠르게 시점 전환 | 적 주변과 조준점에서 적까지의 경로 |

### 렌더링 파이프라인

```
GBufferRT → ImportancePass → SampleCountPass → PathTracer → SVGFPass → OverlayPass
```

- **ImportancePass**: task를 판정하고, 영상 특징과 task별 중요 영역을 합쳐 픽셀별 중요도 맵을 만듭니다.
- **SampleCountPass**: 중요도에 따라 픽셀마다 1~16spp를 배분합니다. 화면 평균은 4spp로 유지합니다.
- **PathTracer, SVGFPass**: Falcor의 패스 트레이서와 디노이저입니다. 패스 트레이서는 배분된 샘플 수를 입력으로 받습니다.
- **OverlayPass**: 화면 중앙에 조준점을 그립니다.

### 주요 결과

균일 4spp 렌더링(베이스라인)과 비교한 결과입니다. 품질은 64spp 레퍼런스에 대한 중요 영역(ROI)의 PSNR이고, 시간은 프레임당 GPU 시간입니다.

| Task | ROI PSNR 베이스라인 (dB) | ROI PSNR IAPathTracer (dB) | 차이 (dB) | GPU 시간 베이스라인 (ms) | GPU 시간 IAPathTracer (ms) |
|---|---:|---:|---:|---:|---:|
| Hold | 45.29 | 47.44 | +2.15 | 40.98 | 44.02 |
| Scan | 53.48 | 54.35 | +0.87 | 45.80 | 47.60 |
| Traverse | 54.31 | 58.70 | +4.39 | 46.24 | 47.08 |
| Track | 41.91 | 46.98 | +5.07 | 29.33 | 32.70 |

측정 환경: GeForce RTX 4050 Laptop GPU, 1920×1080, Release 빌드. Flick은 이 실험에 포함하지 않았습니다.

## 실행 방법

### 1. 요구 환경

- Windows 10 20H2 이상
- Visual Studio 2022 (C++를 사용한 데스크톱 개발 워크로드)
- Windows 10 SDK 10.0.19041.0
- DirectX Raytracing을 지원하는 GPU (예: NVIDIA GeForce RTX)
- NVIDIA 드라이버 466.11 이상
- Git

아래 명령은 모두 명령 프롬프트(cmd) 기준입니다.

### 2. 저장소 받기

```bat
git clone --recursive https://github.com/bogon-kim/SWCONCapstoneDesign.git
cd SWCONCapstoneDesign
```

### 3. 프로젝트 설정과 빌드

`setup_vs2022.bat`이 의존성을 내려받고 Visual Studio 솔루션을 만듭니다. 인터넷 연결이 필요합니다.

```bat
setup_vs2022.bat
tools\.packman\cmake\bin\cmake.exe --build build\windows-vs2022 --config Release --target Mogwai
```

Visual Studio에서 빌드하려면 `build\windows-vs2022\Falcor.sln`을 열고 구성을 `Release`로 바꾼 뒤 `Mogwai` 프로젝트를 빌드합니다.

### 4. 실행 설정 (선택)

렌더 그래프 스크립트와 씬은 저장소 루트의 [config.py](config.py)에서 설정을 읽습니다. 기본 설정 그대로 실행할 수 있으며, 필요하면 다음 값을 바꿉니다.

- `VERSION`: `v0`(최적화 없음), `v1`(샘플 배분 최적화), `v2`(`v1`에 적 영역 계산 최적화 추가, 최종 버전)
- `CURRENT_PRESET`: 사용할 설정 묶음입니다. 기본값인 `default`는 자동 캡처 없이 실행합니다. `exp1`~`exp5`는 차례로 Hold, Scan, Traverse, Track, Flick 실험용이며 프레임을 자동으로 캡처해 파일로 저장합니다. 이 프리셋을 쓰려면 먼저 `scripts`의 각 스크립트에 있는 `OUTPUT_BASE`를 자신의 PC에 맞는 경로로 바꿔야 합니다.
- `TASK` (각 프리셋의 `pyscene` 항목): 씬의 카메라를 정합니다. `hold`는 복도 입구, `flick`은 적이 보이는 위치에서 시작합니다. `scan`, `traverse`, `track`은 [recordings](recordings) 폴더에 있는 카메라 녹화를 재생합니다. 어느 값을 쓰든 실제 task는 실행 중의 카메라 움직임과 입력에 따라 판정됩니다.

예를 들어 자동 캡처 없이 Scan 녹화를 재생하려면 `default` 프리셋의 `TASK`를 `'scan'`으로 바꿉니다. 녹화 속 카메라는 실행 직후가 아니라 약 15~25초 뒤부터 움직입니다.

### 5. 실행

저장소 루트에서 실행합니다.

```bat
build\windows-vs2022\bin\Release\Mogwai.exe --script "%CD%\scripts\PathTracerAdaptive.py" --scene "%CD%\custom_scenes\FPS_A.pyscene"
```

균일 4spp 베이스라인과 비교하려면 스크립트만 `PathTracerBaseline.py`로 바꿉니다.

```bat
build\windows-vs2022\bin\Release\Mogwai.exe --script "%CD%\scripts\PathTracerBaseline.py" --scene "%CD%\custom_scenes\FPS_A.pyscene"
```

**조작**

| 입력 | 동작 |
|---|---|
| W / A / S / D | 이동 |
| Q / E | 아래 / 위로 이동 |
| Shift / Ctrl | 빠르게 / 느리게 이동 |
| 마우스 왼쪽 버튼 드래그 | 시점 회전 |
| F | 발사 (task 판정에 사용) |

**출력 선택**

렌더 그래프 UI의 `Output` 목록에서 화면에 표시할 결과를 고릅니다.

| 출력 | 내용 |
|---|---|
| `OverlayPass.output` | 최종 화면 |
| `ImportancePass.importanceVis` | 중요도 맵 |
| `ImportancePass.tagMap` | 적, 벽, 바닥 등의 오브젝트 구분 |
| `SampleCountPass.sampleCountVis` | 픽셀별 샘플 수 |

task 판정 임계값은 [TaskConfig.json](Source/RenderPasses/ImportancePass/TaskConfig.json)에서 바꿀 수 있습니다.

## 저작권 및 라이선스

이 프로젝트는 NVIDIA의 **Falcor**를 수정하고 확장한 것입니다.

> Copyright (c) 2020, NVIDIA CORPORATION. All rights reserved.

Falcor는 BSD 3-Clause License로 배포됩니다. 라이선스 전문은 [LICENSE.md](LICENSE.md)에 있으며, 이 저장소를 재배포할 때에도 위 저작권 표시와 라이선스 전문을 유지해야 합니다. NVIDIA CORPORATION과 Falcor 기여자는 이 프로젝트를 보증하거나 홍보하지 않습니다.

Falcor에 포함된 다음 구성 요소에는 별도의 라이선스가 적용됩니다.

- [DLSS](https://github.com/NVIDIA/DLSS/blob/main/LICENSE.txt)
- [RTXGI](https://github.com/NVIDIAGameWorks/RTXGI/blob/main/License.txt)
- [RTXDI](https://github.com/NVIDIAGameWorks/RTXDI/blob/main/LICENSE.txt)
- [NRD](https://github.com/NVIDIAGameWorks/RayTracingDenoiser/blob/master/LICENSE.txt)

이 프로젝트에서 추가한 주요 코드는 `Source/RenderPasses`의 `ImportancePass`, `SampleCountPass`, `OverlayPass`와 `custom_scenes`의 FPS 씬, `recordings`의 카메라 녹화, `config.py`, `scripts`의 `PathTracerAdaptive.py`, `PathTracerBaseline.py`, `PathTracerReference.py`입니다. 또한 `GBufferRT`, 카메라 컨트롤러 등 Falcor의 기존 코드 일부를 수정했습니다.

Falcor 인용 정보는 다음과 같습니다.

```bibtex
@Misc{Kallweit22,
   author =      {Simon Kallweit and Petrik Clarberg and Craig Kolb and Tom{'a}{\v s} Davidovi{\v c} and Kai-Hwa Yao and Theresa Foley and Yong He and Lifan Wu and Lucy Chen and Tomas Akenine-M{\"o}ller and Chris Wyman and Cyril Crassin and Nir Benty},
   title =       {The {Falcor} Rendering Framework},
   year =        {2022},
   month =       {8},
   url =         {https://github.com/NVIDIAGameWorks/Falcor},
   note =        {\url{https://github.com/NVIDIAGameWorks/Falcor}}
}
```
