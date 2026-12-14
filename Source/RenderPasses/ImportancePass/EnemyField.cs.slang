/***************************************************************************
 # EnemyField.cs.slang  (spec_TSK.md R-5.2)
 # 적 영역 맵 I_enemy. Jump Flooding 으로 가장 가까운 적 픽셀까지 거리 d 를 구하고 감쇠를 준다.
 #   seedScale 1 : 전체 해상도 격자 (v0, v1)
 #   seedScale 2 : 1/2 격자 (v2, 2_spec R-3). seed 격자 셀 = 2×2 블록
 #   jfaInitMain : 셀 블록에 적 픽셀이 있으면 그중 하나의 원래 해상도 좌표를 seed 로 쓴다
 #   jfaStepMain : JFA_STEP 간격(격자 단위)의 9 이웃 중 가장 가까운 seed 를 고른다. 거리는 셀의 원래 해상도 좌표로 잰다
 #   jfaFinalMain: 원래 해상도에서 실행. 마스크 안 1, 밖 0.5 · exp(−(d/σ)²). d 는 자기 셀의 seed 까지 픽셀 단위 거리
 # 알고리즘은 EnemyField.cpp 의 jfaDistance(mask, w, h, steps, scale) 와 같다.
 ***************************************************************************/
#ifndef JFA_STEP
#define JFA_STEP 1
#endif

cbuffer FieldCB
{
    uint2 frameDim;    // 원래 해상도 (px)
    float sigmaPx;     // σ = sigmaRatio · 화면 높이 (px), 원래 해상도 기준
    uint  seedScale;   // 격자 배율: 1 = 전체 해상도, 2 = 1/2 격자 (R-3)
    uint2 seedDim;     // seed 격자 크기 = ceil(frameDim / seedScale)
    uint2 _pad;
};

Texture2D<uint>    gTagIn;      // 태그 맵 (TagPass 출력), 원래 해상도
Texture2D<uint2>   gSeedIn;     // step, final: 이전 단계의 seed (원래 해상도 좌표)
RWTexture2D<uint2> gSeedOut;    // init, step: 이번 단계의 seed
RWTexture2D<float> gEnemyRoi;   // final: I_enemy (원래 해상도)

static const uint2 kNoSeed = uint2(0xFFFFFFFFu, 0xFFFFFFFFu);

// anchor(원래 해상도 좌표)에서 seed 까지 거리 제곱 (seed 가 없으면 아주 큰 값)
int seedDist2(int2 anchor, uint2 s)
{
    if (s.x == 0xFFFFFFFFu) return 0x7fffffff;
    int2 d = anchor - int2(s);
    return d.x * d.x + d.y * d.y;
}

[numthreads(16, 16, 1)]
void jfaInitMain(uint3 dispatchThreadId : SV_DispatchThreadID)
{
    uint2 c = dispatchThreadId.xy;             // 격자 셀
    if (any(c >= seedDim)) return;
    uint2 seed = kNoSeed;
    for (uint dy = 0; dy < seedScale; dy++)
    {
        for (uint dx = 0; dx < seedScale; dx++)
        {
            uint2 p = c * seedScale + uint2(dx, dy);
            if (any(p >= frameDim)) continue;
            if (seed.x == 0xFFFFFFFFu && gTagIn[p] == 1u)
                seed = p;
        }
    }
    gSeedOut[c] = seed;
}

[numthreads(16, 16, 1)]
void jfaStepMain(uint3 dispatchThreadId : SV_DispatchThreadID)
{
    uint2 c = dispatchThreadId.xy;
    if (any(c >= seedDim)) return;

    int2 pi = int2(c);
    int2 anchor = pi * int(seedScale);         // 셀의 원래 해상도 좌표
    int2 gdim = int2(seedDim);
    uint2 best = gSeedIn[c];
    int bestD = seedDist2(anchor, best);
    for (int dy = -1; dy <= 1; dy++)
    {
        for (int dx = -1; dx <= 1; dx++)
        {
            int2 q = pi + int2(dx, dy) * JFA_STEP;
            if (q.x < 0 || q.y < 0 || q.x >= gdim.x || q.y >= gdim.y) continue;
            uint2 cand = gSeedIn[uint2(q)];
            int d = seedDist2(anchor, cand);
            if (d < bestD)
            {
                bestD = d;
                best = cand;
            }
        }
    }
    gSeedOut[c] = best;
}

[numthreads(16, 16, 1)]
void jfaFinalMain(uint3 dispatchThreadId : SV_DispatchThreadID)
{
    uint2 p = dispatchThreadId.xy;
    if (any(p >= frameDim)) return;

    if (gTagIn[p] == 1u)
    {
        gEnemyRoi[p] = 1.f;               // 마스크 안 (원본 태그 맵으로 판정, R-3.4)
        return;
    }
    uint2 s = gSeedIn[p / seedScale];     // 자기 격자 셀의 seed
    if (s.x == 0xFFFFFFFFu)
    {
        gEnemyRoi[p] = 0.f;               // 적이 없다
        return;
    }
    float d = length(float2(int2(p) - int2(s)));
    float r = d / max(sigmaPx, 1e-6f);
    gEnemyRoi[p] = 0.5f * exp(-r * r);    // 마스크 밖 (R-5.2)
}
