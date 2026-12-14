/***************************************************************************
 # EnemyField.cpp  (spec_TSK.md R-5.2 ~ R-5.4)
 ***************************************************************************/
#include "EnemyField.h"

#include <algorithm>
#include <cmath>
#include <limits>

namespace
{
struct Seed
{
    int32_t x = -1; // -1 이면 seed 없음
    int32_t y = -1;
    bool valid() const { return x >= 0; }
};

// 픽셀 (px, py) 에서 seed 까지 거리 제곱. seed 가 없으면 아주 큰 값.
int64_t dist2(int32_t px, int32_t py, const Seed& s)
{
    if (!s.valid())
        return std::numeric_limits<int64_t>::max();
    const int64_t dx = px - s.x;
    const int64_t dy = py - s.y;
    return dx * dx + dy * dy;
}
} // namespace

float enemyFalloff(bool inside, float d, float sigma)
{
    if (inside)
        return 1.f;
    if (!std::isfinite(d))
        return 0.f;
    if (sigma <= 0.f)
        return d <= 0.f ? 0.5f : 0.f;
    const float r = d / sigma;
    return 0.5f * std::exp(-r * r);
}

std::vector<uint32_t> jfaSteps(float sigmaPx)
{
    const float reach = 3.f * std::max(sigmaPx, 0.f);
    uint32_t maxStep = 1;
    while (static_cast<float>(maxStep) < reach)
        maxStep <<= 1;

    std::vector<uint32_t> steps;
    for (uint32_t s = maxStep; s >= 1; s >>= 1)
        steps.push_back(s);
    return steps;
}

std::vector<float> jfaDistance(const std::vector<uint8_t>& mask, uint32_t w, uint32_t h, const std::vector<uint32_t>& steps, uint32_t scale)
{
    // scale 이 2 이면 1/2 격자 (R-3.1). 격자 크기는 올림이다. seed 는 원래 해상도 좌표로 저장한다 (R-3.3).
    const uint32_t s  = std::max(scale, 1u);
    const uint32_t gw = (w + s - 1) / s;
    const uint32_t gh = (h + s - 1) / s;
    std::vector<Seed> a(static_cast<size_t>(gw) * gh), b(a.size());

    // init (R-3.2): s×s 블록에 적 픽셀이 하나라도 있으면 그중 하나를 seed 로 쓴다 (작은 적이 사라지지 않게)
    for (uint32_t gy = 0; gy < gh; gy++)
        for (uint32_t gx = 0; gx < gw; gx++)
        {
            Seed& seed = a[static_cast<size_t>(gy) * gw + gx];
            for (uint32_t y = gy * s; y < std::min(h, gy * s + s) && !seed.valid(); y++)
                for (uint32_t x = gx * s; x < std::min(w, gx * s + s) && !seed.valid(); x++)
                    if (mask[static_cast<size_t>(y) * w + x])
                    {
                        seed.x = static_cast<int32_t>(x);
                        seed.y = static_cast<int32_t>(y);
                    }
        }

    // step: 격자 위 9 이웃 중 가장 가까운 seed. 거리는 셀의 원래 해상도 좌표(왼쪽 위 픽셀)로 잰다 (R-3.3)
    for (const uint32_t st : steps)
    {
        const int32_t step = static_cast<int32_t>(st);
        for (uint32_t gy = 0; gy < gh; gy++)
            for (uint32_t gx = 0; gx < gw; gx++)
            {
                const size_t i = static_cast<size_t>(gy) * gw + gx;
                const int32_t ax = static_cast<int32_t>(gx * s), ay = static_cast<int32_t>(gy * s);
                Seed best = a[i];
                int64_t bestD = dist2(ax, ay, best);
                for (int32_t dy = -1; dy <= 1; dy++)
                    for (int32_t dx = -1; dx <= 1; dx++)
                    {
                        const int32_t qx = static_cast<int32_t>(gx) + dx * step;
                        const int32_t qy = static_cast<int32_t>(gy) + dy * step;
                        if (qx < 0 || qy < 0 || qx >= static_cast<int32_t>(gw) || qy >= static_cast<int32_t>(gh))
                            continue;
                        const Seed& cand = a[static_cast<size_t>(qy) * gw + qx];
                        const int64_t d = dist2(ax, ay, cand);
                        if (d < bestD)
                        {
                            bestD = d;
                            best = cand;
                        }
                    }
                b[i] = best;
            }
        std::swap(a, b);
    }

    // final (R-3.4): 원래 해상도 픽셀마다 자기 격자 셀의 seed 까지 거리를 픽셀 단위로 잰다
    std::vector<float> distance(static_cast<size_t>(w) * h, std::numeric_limits<float>::infinity());
    for (uint32_t y = 0; y < h; y++)
        for (uint32_t x = 0; x < w; x++)
        {
            const Seed& seed = a[static_cast<size_t>(y / s) * gw + x / s];
            const int64_t d = dist2(static_cast<int32_t>(x), static_cast<int32_t>(y), seed);
            if (d != std::numeric_limits<int64_t>::max())
                distance[static_cast<size_t>(y) * w + x] = std::sqrt(static_cast<float>(d));
        }
    return distance;
}

float updateAlphaRamp(float alpha, bool enemyVisible, float dtSec, const AlphaRampParams& params)
{
    const float target = enemyVisible ? params.alphaMax : 0.f;
    if (params.rampSec <= 0.f || dtSec <= 0.f)
        return target;

    const float step = params.alphaMax * dtSec / params.rampSec;
    if (alpha < target)
        return std::min(target, alpha + step);
    return std::max(target, alpha - step);
}
