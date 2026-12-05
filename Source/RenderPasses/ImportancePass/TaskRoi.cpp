/***************************************************************************
 # TaskRoi.cpp  (spec_TSK.md R-5.1)
 ***************************************************************************/
#include "TaskRoi.h"

#include <algorithm>
#include <cmath>

float taskRoiScore(const RoiInput& in)
{
    // 높이 단위 좌표: 가로를 종횡비로 늘려 원이 화면에서도 원으로 보이게 한다.
    const float qx = in.u * in.aspect;
    const float qy = in.v;
    const float cx = in.aimUV[0] * in.aspect;
    const float cy = in.aimUV[1];

    const float dxC  = qx - cx;
    const float dyC  = qy - cy;
    const float dist = std::sqrt(dxC * dxC + dyC * dyC);
    const bool inCircle = dist <= in.centerRadiusUV;

    switch (in.task)
    {
    case UserTask::Hold:
        // 원형 분포: 조준점에서 멀어질수록 선형으로 떨어진다. 원 바깥은 0.
        return inCircle ? 1.f - dist / std::max(in.centerRadiusUV, 1e-6f) : 0.f;

    case UserTask::Scan:
        // 가로 위치가 회전 방향 쪽일수록 높다. 가운데(u = 0.5)는 0.5 이다.
        return std::clamp(0.5f + in.scanDirX * (in.u - 0.5f), 0.f, 1.f);

    case UserTask::Traverse:
    {
        if (inCircle)
            return 1.f;
        const bool onPath = std::fabs(qx - 0.5f * in.aspect) <= in.pathHalfWidthUV;
        return (onPath && in.tag == ObjectTag::Floor) ? 1.f : 0.f;
    }

    case UserTask::Track:
    case UserTask::Flick:
    {
        if (!in.enemyValid)
            return 0.f;
        const bool inBox = in.u >= in.enemyBBoxUV[0] && in.v >= in.enemyBBoxUV[1] &&
                           in.u <= in.enemyBBoxUV[2] && in.v <= in.enemyBBoxUV[3];
        if (inBox)
            return 1.f;
        if (in.task == UserTask::Track)
            return 0.f;

        // Flick: 조준점 -> 적 중심 선분에서 반너비 이내 (선분 끝을 넘지 않는다)
        const float bx  = in.enemyCentroidUV[0] * in.aspect;
        const float by  = in.enemyCentroidUV[1];
        const float abx = bx - cx;
        const float aby = by - cy;
        const float len2 = abx * abx + aby * aby;
        const float t = len2 > 1e-12f ? std::clamp(((qx - cx) * abx + (qy - cy) * aby) / len2, 0.f, 1.f) : 0.f;
        const float px = cx + t * abx - qx;
        const float py = cy + t * aby - qy;
        return std::sqrt(px * px + py * py) <= in.corridorHalfWidthUV ? 1.f : 0.f;
    }
    }
    return 0.f;
}
