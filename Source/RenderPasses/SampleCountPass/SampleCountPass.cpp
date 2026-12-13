/***************************************************************************
 # SampleCountPass.cpp  (spec_TSK.md R-5.5)
 #
 # [5-dispatch 구조] SampleCountPass.cs.slang 참조
 #   histMain -> solveMain -> baseMain -> deltaMain -> finalMain
 # 전체 예산 B = sTarget · 픽셀 수 를 가중치 w = ε + I 에 따라 나눈다. 픽셀당 1..maxSpp.
 # [디버그 출력] sampleCountVis: HAS_SAMPLE_COUNT_VIS 가 1 일 때만 쓴다.
 **************************************************************************/
#include "SampleCountPass.h"

namespace
{
    const std::string kShaderFile = "RenderPasses/SampleCountPass/SampleCountPass.cs.slang";

    // 채널 이름 (reflect() 와 일치해야 함)
    const std::string kInputImportance      = "importance";
    const std::string kOutputSampleCount    = "sampleCount";
    const std::string kOutputSampleCountVis = "sampleCountVis"; ///< [디버그 시각화]

    // Property 키
    const std::string kPropSTarget    = "sTarget";
    const std::string kPropMaxSamples = "maxSamples";
    const std::string kPropEpsilon    = "epsilon";
    const std::string kPropLogBudget  = "logBudget";         ///< [디버그]
    const std::string kPropConstImp   = "constantImportance"; ///< [디버그]
    const std::string kPropFastAlloc  = "fastAllocation";     ///< v1 경로 (누적합 Solve, 그룹 Hist/Base)
    const std::string kPropGroupHist  = "groupHist";          ///< [디버그] Hist 만 그룹 단위
    const std::string kPropGroupBase  = "groupBase";          ///< [디버그] Base 만 그룹 단위
}

// ===========================================================================
// Construction / Properties
// ===========================================================================

SampleCountPass::SampleCountPass(ref<Device> pDevice, const Properties& props)
    : RenderPass(pDevice)
{
    parseProperties(props);

    auto makePass = [&](const char* entry)
    {
        ProgramDesc desc;
        desc.addShaderLibrary(kShaderFile).csEntry(entry);
        return ComputePass::create(mpDevice, desc);
    };
    mpHistPass  = makePass("histMain");
    mpSolvePass = makePass("solveMain");
    mpBasePass  = makePass("baseMain");
    mpDeltaPass = makePass("deltaMain");
    mpFinalPass = makePass("finalMain");
    mpSolveFastPass = makePass("solveFastMain");
    mpHistGroupPass = makePass("histGroupMain");
    mpBaseGroupPass = makePass("baseGroupMain");

    // 버퍼 크기는 해상도와 무관하다 (히스토그램 bin 수 고정).
    mpHist = mpDevice->createStructuredBuffer(
        sizeof(uint32_t), kWeightBins + 2 * kFracBins + 1,
        ResourceBindFlags::UnorderedAccess | ResourceBindFlags::ShaderResource,
        MemoryType::DeviceLocal, nullptr, false);
    mpScale = mpDevice->createStructuredBuffer(
        sizeof(float), 1u,
        ResourceBindFlags::UnorderedAccess | ResourceBindFlags::ShaderResource,
        MemoryType::DeviceLocal, nullptr, false);
    mpDelta = mpDevice->createStructuredBuffer(
        sizeof(int32_t), 4u,
        ResourceBindFlags::UnorderedAccess | ResourceBindFlags::ShaderResource,
        MemoryType::DeviceLocal, nullptr, false);
    mpStats = mpDevice->createStructuredBuffer(
        sizeof(uint32_t), kStatCount,
        ResourceBindFlags::UnorderedAccess | ResourceBindFlags::ShaderResource,
        MemoryType::DeviceLocal, nullptr, false);
    mpStatsStaging = mpDevice->createBuffer(kStatCount * sizeof(uint32_t), ResourceBindFlags::None, MemoryType::ReadBack);
}

void SampleCountPass::parseProperties(const Properties& props)
{
    for (const auto& [key, value] : props)
    {
        if      (key == kPropSTarget)    mSTarget    = value;
        else if (key == kPropMaxSamples) mMaxSamples = value;
        else if (key == kPropEpsilon)    mEpsilon    = value;
        else if (key == kPropLogBudget)  mLogBudget  = value;
        else if (key == kPropConstImp)   mConstImportance = value;
        else if (key == kPropFastAlloc)  mFastAllocation  = value;
        else if (key == kPropGroupHist)  mGroupHist       = value;
        else if (key == kPropGroupBase)  mGroupBase       = value;
        else logWarning("SampleCountPass: Unknown property '{}'.", key);
    }
}

Properties SampleCountPass::getProperties() const
{
    Properties props;
    props[kPropSTarget]    = mSTarget;
    props[kPropMaxSamples] = mMaxSamples;
    props[kPropEpsilon]    = mEpsilon;
    props[kPropLogBudget]  = mLogBudget;
    props[kPropConstImp]   = mConstImportance;
    props[kPropFastAlloc]  = mFastAllocation;
    props[kPropGroupHist]  = mGroupHist;
    props[kPropGroupBase]  = mGroupBase;
    return props;
}

// ===========================================================================
// Reflect
// ===========================================================================

RenderPassReflection SampleCountPass::reflect(const CompileData& compileData)
{
    RenderPassReflection reflector;

    // ImportancePass 의 R32Float importance 텍스처 입력.
    reflector.addInput(kInputImportance, "Per-pixel importance [0,1] (R32Float)")
        .format(ResourceFormat::R32Float);

    // R8Uint sampleCount 출력 — PathTracer 가 Texture2D<uint> 로 읽는다.
    reflector.addOutput(kOutputSampleCount, "Per-pixel sample count (R8Uint)")
        .format(ResourceFormat::R8Uint)
        .bindFlags(ResourceBindFlags::UnorderedAccess | ResourceBindFlags::ShaderResource);

    // [디버그 시각화] spp 를 히트맵으로 나타낸 RGBA8Unorm 텍스처.
    reflector.addOutput(kOutputSampleCountVis, "Sample count visualization (RGBA8Unorm)")
        .format(ResourceFormat::RGBA8Unorm)
        .bindFlags(ResourceBindFlags::UnorderedAccess | ResourceBindFlags::ShaderResource);

    return reflector;
}

// ===========================================================================
// Execute  —  5-dispatch
// ===========================================================================

void SampleCountPass::execute(RenderContext* pRenderContext, const RenderData& renderData)
{
    FALCOR_PROFILE(pRenderContext, "SampleCountPass");
    ref<Texture> pImportance     = renderData.getTexture(kInputImportance);
    ref<Texture> pOutput         = renderData.getTexture(kOutputSampleCount);
    ref<Texture> pSampleCountVis = renderData.getTexture(kOutputSampleCountVis);
    FALCOR_ASSERT(pImportance && pOutput);

    const uint32_t w = pOutput->getWidth();
    const uint32_t h = pOutput->getHeight();

    SppCB cb = {};
    cb.frameDim[0] = w;
    cb.frameDim[1] = h;
    cb.budget      = mSTarget * w * h;          // B
    cb.maxSpp      = mMaxSamples;
    cb.epsilon     = mEpsilon;
    cb.wMax        = 1.f + mEpsilon;
    cb.statsOn        = mLogBudget ? 1u : 0u;
    cb.constImportance = mConstImportance;

    // 히스토그램과 보정 카운터는 매 프레임 0 으로 시작한다.
    pRenderContext->clearUAV(mpHist->getUAV().get(), uint4(0));
    pRenderContext->clearUAV(mpDelta->getUAV().get(), uint4(0));
    pRenderContext->clearUAV(mpStats->getUAV().get(), uint4(0));

    // v1 이면 그룹 단위 진입점을 쓴다 (같은 FALCOR_PROFILE 이름을 유지한다, R-1.7).
    // groupHist / groupBase 는 디버그용으로 Hist 또는 Base 만 따로 바꿔 비교할 때 쓴다.
    const ref<ComputePass> pHistPass  = (mFastAllocation || mGroupHist) ? mpHistGroupPass : mpHistPass;
    const ref<ComputePass> pSolvePass = mFastAllocation ? mpSolveFastPass : mpSolvePass;
    const ref<ComputePass> pBasePass  = (mFastAllocation || mGroupBase) ? mpBaseGroupPass : mpBasePass;

    // ---- 1) 가중치 히스토그램 ----
    {
        FALCOR_PROFILE(pRenderContext, "SampleCountPass.Hist");
        auto var = pHistPass->getRootVar();
        var["CB"].setBlob(&cb, sizeof(cb));
        var["gImportance"] = pImportance;
        var["gHist"]       = mpHist;
        pHistPass->execute(pRenderContext, w, h);
    }
    pRenderContext->uavBarrier(mpHist.get());

    // ---- 2) s 찾기 (1 스레드) ----
    {
        FALCOR_PROFILE(pRenderContext, "SampleCountPass.Solve");
        auto var = pSolvePass->getRootVar();
        var["CB"].setBlob(&cb, sizeof(cb));
        var["gHist"]  = mpHist;
        var["gScale"] = mpScale;
        pSolvePass->execute(pRenderContext, 1u, 1u);
    }
    pRenderContext->uavBarrier(mpScale.get());

    // ---- 3) 정수 부분 base 와 소수 부분 히스토그램 ----
    {
        FALCOR_PROFILE(pRenderContext, "SampleCountPass.Base");
        auto var = pBasePass->getRootVar();
        var["CB"].setBlob(&cb, sizeof(cb));
        var["gImportance"] = pImportance;
        var["gOutput"]     = pOutput;
        var["gHist"]       = mpHist;
        var["gScale"]      = mpScale;
        pBasePass->execute(pRenderContext, w, h);
    }
    pRenderContext->uavBarrier(mpHist.get());
    pRenderContext->uavBarrier(pOutput.get());

    // ---- 4) 보정 기준 (1 스레드) ----
    {
        FALCOR_PROFILE(pRenderContext, "SampleCountPass.Delta");
        auto var = mpDeltaPass->getRootVar();
        var["CB"].setBlob(&cb, sizeof(cb));
        var["gHist"]  = mpHist;
        var["gDelta"] = mpDelta;
        mpDeltaPass->execute(pRenderContext, 1u, 1u);
    }
    pRenderContext->uavBarrier(mpDelta.get());

    // ---- 5) 최종 spp ----
    mpFinalPass->getProgram()->addDefine("HAS_SAMPLE_COUNT_VIS", pSampleCountVis ? "1" : "0");
    {
        FALCOR_PROFILE(pRenderContext, "SampleCountPass.Final");
        auto var = mpFinalPass->getRootVar();
        var["CB"].setBlob(&cb, sizeof(cb));
        var["gImportance"]     = pImportance;
        var["gOutput"]         = pOutput;
        var["gScale"]          = mpScale;
        var["gDelta"]          = mpDelta;
        var["gSampleCountVis"] = pSampleCountVis; ///< nullptr 도 허용 (셰이더에서 guard)
        var["gStats"]          = mpStats;
        mpFinalPass->execute(pRenderContext, w, h);
    }

    if (mLogBudget)
        logBudgetStats(pRenderContext, cb.budget, w * h);
}

// [디버그] 이번 프레임의 최종 spp 합과 목표 B 를 비교해 로그로 남긴다.
// GPU 를 기다리므로 시간 측정 run 에서는 켜지 않는다.
void SampleCountPass::logBudgetStats(RenderContext* pRenderContext, uint32_t budget, uint32_t numPixels)
{
    pRenderContext->uavBarrier(mpStats.get());
    pRenderContext->copyResource(mpStatsStaging.get(), mpStats.get());
    pRenderContext->submit(true);

    const auto* s = static_cast<const uint32_t*>(mpStatsStaging->map());
    const uint32_t sum   = s[0];
    const uint32_t at1   = s[1];
    const uint32_t atMax = s[2];
    const uint32_t maxV  = s[4];
    const uint32_t minV  = mMaxSamples + 1u - s[3];   // 역으로 저장한 값을 되돌린다
    mpStatsStaging->unmap();

    const int64_t diff = static_cast<int64_t>(sum) - static_cast<int64_t>(budget);
    const double  avg  = static_cast<double>(sum) / numPixels;
    logInfo("[SampleCount] frame {}: target B={} actual={} diff={} avg={:.3f} min={} max={} at1={:.4f} atMax={:.4f} constImp={}",
        mLogFrame, budget, sum, diff, avg, minV, maxV,
        static_cast<double>(at1) / numPixels, static_cast<double>(atMax) / numPixels, mConstImportance);
    mLogFrame++;
}

// ===========================================================================
// UI
// ===========================================================================

void SampleCountPass::renderUI(Gui::Widgets& widget)
{
    // sTarget: 평균 spp. 전체 예산 B = sTarget · 픽셀 수.
    int sTargetInt = static_cast<int>(mSTarget);
    if (widget.var("Average spp (sTarget)", sTargetInt, 1, static_cast<int>(mMaxSamples), 1))
        mSTarget = static_cast<uint32_t>(sTargetInt);
    widget.tooltip("Average spp over all pixels. Total budget B = sTarget * pixel count, met exactly.");

    // maxSamples: 픽셀당 최대 spp (기본 16).
    int maxSamplesInt = static_cast<int>(mMaxSamples);
    if (widget.var("Max spp (maxSamples)", maxSamplesInt, 1, 256, 1))
        mMaxSamples = static_cast<uint32_t>(maxSamplesInt);
    widget.tooltip("Hard upper bound per pixel. Must be <= PathTracer's maxSamplesPerPixel.");

    // epsilon: 가중치 바닥값 w = ε + I.
    widget.var("Weight floor (epsilon)", mEpsilon, 0.f, 1.f, 0.01f);
    widget.tooltip("w = epsilon + importance. Larger values flatten the distribution.");

    // [디버그] 상수 중요도 (A/B bit 동일성 검사). 0 미만이면 끈다.
    widget.var("Constant importance (debug, <0 = off)", mConstImportance, -1.f, 1.f, 0.01f);
    widget.tooltip("Debug: if >= 0, every pixel uses this importance. With sTarget=N, B = N*pixels, so each pixel gets exactly N spp.");

    // [디버그] 프레임별 예산 합계 로그 (GPU 동기화 발생)
    widget.checkbox("Log budget per frame (debug)", mLogBudget);
    widget.tooltip("Debug: logs target B, actual sum, min/max spp each frame. Forces a GPU sync; off for timing runs.");
}

extern "C" FALCOR_API_EXPORT void registerPlugin(Falcor::PluginRegistry& registry)
{
    registry.registerClass<RenderPass, SampleCountPass>();
}
