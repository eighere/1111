// 의상 SDF: 크롭 니트 상의, 주름 스커트, 벨트, 양말, 장갑, 플랫폼 부츠
#pragma once
#include "character.h"

// 스커트/벨트 공용: 골반 공간에서의 타원 반지름
inline float skirtR(float theta, float f) {
  float a = 0.138f + 0.11f * std::pow(f, 1.1f), b = 0.106f + 0.104f * std::pow(f, 1.1f);
  float c = std::cos(theta), s = std::sin(theta); return a * b / std::sqrt(b * b * c * c + a * a * s * s);
}
constexpr float SK_TOP = 1.04f, SK_HEM = 0.772f, SK_CZ = -0.008f;

struct TopSDF : SDF { // 니트 크롭 상의 (몸의 오목한 곳을 메우는 큰 smin + 4.5mm 오프셋)
  const Character& C; TopSDF(const Character& c) : C(c) {}
  float d(const V3& p) const override {
    Character::Ctx c; C.localize(p, c);
    float v = C.evalGroup(c, G_TOP, 1.25f, 0.008f) - 0.0042f;
    // 니트 결/주름: 저주파 노이즈로 살짝 울게
    v += 0.0007f * fbm(c.lp[B_CHEST] * 45.f, 2);
    v = std::max(v, 1.158f + 0.004f * std::sin(c.lp[B_SPINE].x * 30) - c.lp[B_SPINE].y); // 밑단
    // 목둘레: 목 축 주변 원기둥 제거
    V3 q = c.lp[B_NECK]; float rn = std::hypot(q.x, (q.z + 0.012f) * 1.08f) - 0.066f; v = std::max(v, std::min(-rn, 1.4f - q.y + 0.07f));
    v = std::max(v, q.y - 1.47f);
    for (int s = 0; s < 2; s++) { int w = s ? B_WRR : B_WRL, e = s ? B_ELBR : B_ELBL; V3 dir = normalize(C.sk.bind[w] - C.sk.bind[e]);
      if (length(c.lp[w] - C.sk.bind[w]) < 0.12f) v = std::max(v, dot(c.lp[w] - C.sk.bind[w], dir) - 0.006f); }
    return v;
  }
  VertInfo info(const V3& p) const override {
    Character::Ctx c; C.localize(p, c); VertInfo vi{T_KNIT, c.lp[B_CHEST], {0, 0}};
    for (int s = 0; s < 2; s++) { int w = s ? B_WRR : B_WRL, e = s ? B_ELBR : B_ELBL, a = s ? B_ARMR : B_ARML;
      V3 W = C.sk.bind[w], E = C.sk.bind[e], A = C.sk.bind[a];
      V3 de = c.lp[e]; float tE = dot(de - E, normalize(W - E)); V3 da = c.lp[a]; float tA = dot(da - A, normalize(E - A));
      float rE = length(de - E - normalize(W - E) * tE), rA = length(da - A - normalize(E - A) * tA);
      bool onFore = tE > -0.01f && rE < 0.06f, onUpper = tA > 0.02f && tA < 0.28f && rA < 0.07f;
      if (onFore || onUpper) { vi.col = onFore ? de : da; vi.uv = {onFore ? 1.f : 0.5f, 0};
        if (onFore && dot(c.lp[w] - W, normalize(W - E)) > -0.05f) vi.tag = T_CUFF; } // 소매 끝 5cm: 하늘색 커프스
    }
    return vi;
  }
};

struct SkirtSDF : SDF {
  const Character& C; SkirtSDF(const Character& c) : C(c) {}
  float d(const V3& p) const override {
    V3 q = C.sk.toBind(B_HIPS, p); float y = q.y; float f = clampf((SK_TOP - y) / (SK_TOP - SK_HEM), 0, 1);
    float th = std::atan2(q.z - SK_CZ, q.x); float rho = std::hypot(q.x, q.z - SK_CZ);
    const int N = 28; float s = (th / (2 * PI) + 1.f) * N; s -= std::floor(s);
    float saw = s < 0.82f ? s / 0.82f : (1 - s) / 0.18f; saw = saw * saw * (3 - 2 * saw); // 칼주름
    float amp = 0.002f + 0.02f * std::pow(f, 0.9f);
    float hemWave = 0.003f * std::sin(th * 3 + 1.3f) * f;
    float target = skirtR(th, f) + amp * (saw - 0.5f) + hemWave;
    float dr = (rho - target) * 0.55f; float shell = std::fabs(dr) - 0.0011f;
    float hem = SK_HEM + 0.004f * std::sin(th * 5.f) - y;
    return std::max(shell, std::max(y - SK_TOP, hem));
  }
  VertInfo info(const V3& p) const override { return {T_SKIRT, C.sk.toBind(B_HIPS, p), {}}; }
};

struct BeltSDF : SDF {
  const Character& C; BeltSDF(const Character& c) : C(c) {}
  static constexpr float Y = 1.021f, HH = 0.0165f; static constexpr int NG = 22;
  float d(const V3& p) const override {
    V3 q = C.sk.toBind(B_HIPS, p); float th = std::atan2(q.z - SK_CZ, q.x); float rho = std::hypot(q.x, q.z - SK_CZ);
    float f = (SK_TOP - Y) / (SK_TOP - SK_HEM); float R = skirtR(th, f) + 0.006f;
    float band = std::max(std::fabs(rho - R) - 0.0022f, std::fabs(q.y - Y) - HH);
    band = -smin(-band, -(0.0006f - 0.0f), 0.0f); // (모서리 그대로)
    // 그로밋 고리
    float best = 1e9f; float a = (th / (2 * PI) + 1.f) * NG; int k = (int)std::floor(a + 0.5f);
    for (int dk = -1; dk <= 1; dk++) { float tk = (k + dk) / float(NG) * 2 * PI; float Rk = skirtR(tk, f) + 0.006f + 0.0025f;
      V3 cn(std::cos(tk) * Rk, Y, std::sin(tk) * Rk + SK_CZ); V3 n(std::cos(tk), 0, std::sin(tk)); V3 r = q - cn;
      float ax = dot(r, n); V3 pl = r - n * ax; float t = std::hypot(length(pl) - 0.0045f, ax) - 0.0014f; best = std::min(best, t); }
    // 버클 (정면, θ = +π/2)
    float Rf = skirtR(PI / 2, f) + 0.012f; V3 b = q - V3(0.0f, Y, Rf + SK_CZ);
    float outer = sdRoundBox(b, V3(0.024f, 0.021f, 0.0022f), 0.002f), inner = sdRoundBox(b, V3(0.0175f, 0.0145f, 0.01f), 0.002f);
    float buckle = std::max(outer, -inner); buckle = std::min(buckle, sdRoundCone(b, V3(-0.012f, 0, 0.002f), V3(0.012f, 0, 0.002f), 0.0016f, 0.0016f));
    return std::min(band, std::min(best, buckle));
  }
  VertInfo info(const V3& p) const override {
    V3 q = C.sk.toBind(B_HIPS, p); float th = std::atan2(q.z - SK_CZ, q.x); float rho = std::hypot(q.x, q.z - SK_CZ);
    float f = (SK_TOP - Y) / (SK_TOP - SK_HEM);
    bool metal = rho > skirtR(th, f) + 0.0085f || std::fabs(q.y - Y) > HH + 0.0005f;
    return {metal ? T_METAL : T_LEATHER, q, {}};
  }
};

struct SockSDF : SDF {
  const Character& C; SockSDF(const Character& c) : C(c) {}
  float d(const V3& p) const override { Character::Ctx c; C.localize(p, c);
    float v = 1e9f;
    for (int s = 0; s < 2; s++) { int k = s ? B_KNR : B_KNL; V3 q = c.lp[k];
      float leg = 1e9f; for (auto& pr : C.prims) if (pr.bone == k) leg = std::min(leg, (leg > 1e8f) ? C.evalPrim(pr, c) : smin(leg, C.evalPrim(pr, c), pr.k));
      float top = 0.285f; float bulge = 0.0018f * sstep(top - 0.03f, top - 0.012f, q.y) * (1 - sstep(top - 0.004f, top, q.y));
      float sv = leg - 0.0022f - bulge; sv = std::max(sv, std::max(q.y - top, 0.12f - q.y)); v = std::min(v, sv); }
    return v; }
  VertInfo info(const V3& p) const override { Character::Ctx c; C.localize(p, c); V3 q = p.x > 0 ? c.lp[B_KNL] : c.lp[B_KNR]; return {T_SOCK, q, {}}; }
};

struct GloveSDF : SDF {
  const Character& C; int side; GloveSDF(const Character& c, int s) : C(c), side(s) {}
  float d(const V3& p) const override { Character::Ctx c; C.localize(p, c); float v = C.evalGroup(c, G_GLOVE, 1.4f, 0.003f) - 0.0014f;
    int w = side ? B_WRR : B_WRL, e = side ? B_ELBR : B_ELBL; V3 dir = normalize(C.sk.bind[w] - C.sk.bind[e]);
    v = std::max(v, -dot(c.lp[w] - C.sk.bind[w], dir) - 0.025f);
    if ((side == 0) != (p.x > C.sk.pos(B_HIPS).x) ) {} // (손 박스로 제한되므로 그대로)
    return v; }
  VertInfo info(const V3& p) const override { Character::Ctx c; C.localize(p, c); return {T_GLOVE, c.lp[side ? B_WRR : B_WRL], {}}; }
};

struct BootSDF : SDF { // 발목 뼈 공간. 바닥 y=0
  const Character& C; int side; BootSDF(const Character& c, int s) : C(c), side(s) {}
  float d(const V3& p) const override {
    int an = side ? B_ANR : B_ANL; V3 A = C.sk.bind[an]; V3 q = C.sk.toBind(an, p) - V3(A.x, 0, A.z); // x,z는 발목 기준, y는 바닥 기준
    float sole = sdRoundBox(q - V3(0, 0.026f, 0.04f), V3(0.047f, 0.026f, 0.128f), 0.014f);
    sole = smin(sole, sdEllipsoid(q - V3(0, 0.026f, 0.14f), V3(0.05f, 0.03f, 0.05f)), 0.02f);
    float toe = sdEllipsoid(q - V3(0, 0.068f, 0.108f), V3(0.047f, 0.034f, 0.068f));
    float heel = sdRoundBox(q - V3(0, 0.095f, -0.022f), V3(0.038f, 0.045f, 0.05f), 0.03f);
    float instep = sdRoundCone(q, V3(0, 0.085f, 0.075f), V3(0, 0.13f, 0.01f), 0.04f, 0.042f);
    float upper = smin(smin(toe, heel, 0.03f), instep, 0.03f);
    float shaftO = sdRoundCone(q, V3(0, 0.1f, -0.008f), V3(0, 0.205f, -0.004f), 0.054f, 0.054f);
    float shaft = std::max(std::fabs(shaftO + 0.002f) - 0.0032f, q.y - 0.2f);
    float v = smin(sole, upper, 0.008f); v = std::min(smin(v, shaftO, 0.0f) , v);
    v = std::max(v, q.y - 0.2f);
    // 발목 입구 안쪽 파내기 (양말 다리가 들어가는 구멍)
    float hole = sdRoundCone(q, V3(0, 0.12f, -0.006f), V3(0, 0.3f, -0.004f), 0.046f, 0.046f);
    v = std::max(v, -hole); v = std::min(v, shaft);
    // 끈 (앞면 X자)
    float lace = 1e9f;
    for (int i = 0; i < 6; i++) { float y = 0.1f + i * 0.017f; float zf = 0.075f - i * 0.011f + (i > 3 ? 0.0f : 0.0f);
      V3 c0(-0.022f, y, zf), c1(0.022f, y + 0.012f, zf - 0.006f); if (i % 2) std::swap(c0.x, c1.x);
      V3 nn = normalize(V3(0, 0.3f, 1)); float off = (i < 2 ? 0.044f : 0.05f);
      lace = std::min(lace, sdRoundCone(q, c0 + V3(0, 0, off * 0.0f), c1, 0.0025f, 0.0025f)); (void)nn; }
    v = std::min(v, lace + 0.0f);
    return v;
  }
  VertInfo info(const V3& p) const override {
    int an = side ? B_ANR : B_ANL; V3 A = C.sk.bind[an]; V3 q = C.sk.toBind(an, p) - V3(A.x, 0, A.z);
    int t = q.y < 0.047f ? T_SOLE : (q.y < 0.054f ? T_WELT : T_LEATHER);
    return {t, q, {}};
  }
};
