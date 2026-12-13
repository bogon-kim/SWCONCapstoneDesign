/***************************************************************************
 # SampleCountPass.h  (spec_TSK.md R-5.5)
 #
 # 배분 규칙 (SppAllocation.h 와 같다):
 #   B     = sTarget · 픽셀 수                      전체 예산
 #   w_p   = ε + I_p                                가중치
 #   x_p   = clamp(s · w_p, 1, maxSpp)              Σ x_p = B 가 되도록 s 를 정한다
 #   spp_p = clamp(floor(x_p) + δ_p, 1, maxSpp)     Σ spp_p = B (가능한 범위일 때)
 #
 # GPU 구성 (5 dispatch, SampleCountPass.cs.slang):
 #   histMain / solveMain / baseMain / deltaMain / finalMain
 # [디버그 출력] sampleCountVis: spp 를 파랑(1) → 빨강(maxSpp) 으로 보여 준다.
 **************************************************************************/
#pragma once
#include "Falcor.h"
#include "RenderGraph/RenderPass.h"
#include "RenderGraph/RenderPassHelpers.h"
#include "SppAllocation.h"
using namespace Falcor;

class SampleCountPass : public RenderPass
{
public:
    FALCOR_PLUGIN_CLASS(SampleCountPass, "SampleCountPass",
        "Outputs per-pixel sample count: total budget B distributed by importance (R-5.5).");

    static ref<SampleCountPass> create(ref<Device> pDevice, const Properties& props)
    {
        return make_ref<SampleCountPass>(pDevice, props);
    }

    SampleCountPass(ref<Device> pDevice, const Properties& props);

    virtual Properties           getProperties()  const override;
    virtual RenderPassReflection reflect(const CompileData& compileData) override;
    virtual void                 execute(RenderContext* pRenderContext, const RenderData& renderData) override;
    virtual void                 renderUI(Gui::Widgets& widget) override;

private:
    void parseProperties(const Properties& props);

    // 상수 버퍼 (SampleCountPass.cs.slang 의 CB 와 같아야 한다)
    struct alignas(16) SppCB
    {
        uint32_t frameDim[2];  //  0
        uint32_t budget;       //  8
        uint32_t maxSpp;       // 12
        float    epsilon;      // 16
        float    wMax;         // 20
        uint32_t statsOn;      // 24  [디버그] 통계 기록 여부
        float    constImportance; // 28  [디버그] >= 0 이면 중요도 상수 고정 (-1 = 끔)
    };  // 32 bytes

    static constexpr uint32_t kStatCount = 5;   ///< 디버그 통계 버퍼 원소 수

    // 설정 (속성·UI)
    uint32_t mSTarget    = 4u;    ///< 평균 spp. 예산 B = mSTarget · 픽셀 수
    uint32_t mMaxSamples = 16u;   ///< 픽셀당 최대 spp
    float    mEpsilon    = 0.1f;  ///< ε: 가중치 바닥값
    bool     mFastAllocation = true;  ///< v1: 누적합 Solve, 그룹 Hist/Base (R-1.1). 끄면 v0 경로 (T-06: S-7.2 scan 1.5%p 초과를 사용자가 예외 승인하여 기본값 true)
    bool     mGroupHist = false;      ///< [디버그] Hist 만 그룹 단위로 (T-05 단계별 비교). fastAllocation 이면 항상 켜진다
    bool     mGroupBase = false;      ///< [디버그] Base 만 그룹 단위로 (T-05 단계별 비교). fastAllocation 이면 항상 켜진다

    // 디버그 설정
    bool     mLogBudget       = false; ///< 프레임별 예산 합계를 로그로 남긴다 (CPU 동기화 발생, 검증 run 전용)
    float    mConstImportance = -1.f;  ///< >= 0 이면 중요도를 상수로 고정 (A/B bit 동일성 검사용)
    uint32_t mLogFrame        = 0u;    ///< 로그 프레임 번호

    // 5 개의 compute 패스 (같은 셰이더 파일, 진입점만 다르다)
    ref<ComputePass> mpHistPass;
    ref<ComputePass> mpSolvePass;
    ref<ComputePass> mpBasePass;
    ref<ComputePass> mpDeltaPass;
    ref<ComputePass> mpFinalPass;

    // v1 경로 (fastAllocation). 같은 셰이더 파일의 다른 진입점이다.
    ref<ComputePass> mpSolveFastPass;
    ref<ComputePass> mpHistGroupPass;
    ref<ComputePass> mpBaseGroupPass;

    // 공유 버퍼
    ref<Buffer> mpHist;   ///< uint × HIST_SIZE (가중치·소수 부분 히스토그램, Σbase)
    ref<Buffer> mpScale;  ///< float × 1 (s)
    ref<Buffer> mpDelta;  ///< int × 4 (mode, thr, rem, ticket)
    ref<Buffer> mpStats;        ///< uint × kStatCount (디버그 통계, GPU)
    ref<Buffer> mpStatsStaging; ///< ReadBack 버퍼 (디버그 통계를 CPU 로 복사)

    void logBudgetStats(RenderContext* pRenderContext, uint32_t budget, uint32_t numPixels);
};
