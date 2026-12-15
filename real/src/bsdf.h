// BSDF: 유전체/금속 GGX + 램버트 + 시엔(천) 레이어, Chiang 2016 머리카락 BSDF (pbrt-v3 구현을 따름)
#pragma once
#include "vec.h"

inline float schlickW(float c) { float m = clampf(1 - c, 0, 1); return m * m * m * m * m; }
inline V3 fresnelSchlick(V3 F0, float c) { return F0 + (V3(1) - F0) * schlickW(c); }
inline float frDielectric(float cosI, float etaI, float etaT) {
  cosI = clampf(cosI, -1, 1); if (cosI < 0) { std::swap(etaI, etaT); cosI = -cosI; }
  float sinI = std::sqrt(std::max(0.f, 1 - cosI * cosI)), sinT = etaI / etaT * sinI; if (sinT >= 1) return 1;
  float cosT = std::sqrt(std::max(0.f, 1 - sinT * sinT));
  float rp = (etaT * cosI - etaI * cosT) / (etaT * cosI + etaI * cosT), rs = (etaI * cosI - etaT * cosT) / (etaI * cosI + etaT * cosT);
  return (rp * rp + rs * rs) / 2;
}
inline V3 cosineSample(float u1, float u2) { float r = std::sqrt(u1), p = 2 * PI * u2; return {r * std::cos(p), r * std::sin(p), std::sqrt(std::max(0.f, 1 - u1))}; }

// ---- GGX (로컬 좌표, z = 법선) ----
inline float ggxD(const V3& h, float a) { float a2 = a * a, c = h.z * h.z; float d = c * (a2 - 1) + 1; return a2 / (PI * d * d); }
inline float ggxL(const V3& v, float a) { float c2 = v.z * v.z; if (c2 <= 0) return 0; float t2 = (1 - c2) / c2; return (-1 + std::sqrt(1 + a * a * t2)) / 2; }
inline float ggxG1(const V3& v, float a) { return 1 / (1 + ggxL(v, a)); }
inline float ggxG2(const V3& o, const V3& i, float a) { return 1 / (1 + ggxL(o, a) + ggxL(i, a)); }
inline V3 ggxSampleVNDF(const V3& o, float a, float u1, float u2) { // Heitz 2018
  V3 vh = normalize(V3(a * o.x, a * o.y, o.z)); float l2 = vh.x * vh.x + vh.y * vh.y;
  V3 T1 = l2 > 0 ? V3(-vh.y, vh.x, 0) / std::sqrt(l2) : V3(1, 0, 0); V3 T2 = cross(vh, T1);
  float r = std::sqrt(u1), phi = 2 * PI * u2, t1 = r * std::cos(phi), t2 = r * std::sin(phi), s = 0.5f * (1 + vh.z);
  t2 = (1 - s) * std::sqrt(std::max(0.f, 1 - t1 * t1)) + s * t2;
  V3 nh = T1 * t1 + T2 * t2 + vh * std::sqrt(std::max(0.f, 1 - t1 * t1 - t2 * t2));
  return normalize(V3(a * nh.x, a * nh.y, std::max(1e-6f, nh.z)));
}
inline float ggxPdfReflect(const V3& o, const V3& h, float a) { // pdf(wi) = G1(o) D(h) max(0,o·h) / (o.z) / (4 o·h)
  if (o.z <= 0) return 0; return ggxG1(o, a) * ggxD(h, a) / (4 * o.z);
}

struct Layered { // 램버트 + 시엔 + GGX 반사 (금속은 diffuse 없음)
  V3 albedo{0.5f}; V3 F0{0.04f}; float rough = 0.5f; V3 sheen{0}; float sheenR = 0.5f; bool metal = false; float diffuseW = 1; // diffuseW=0이면 반사만
  float pSpec(const V3& o) const { if (metal || diffuseW <= 0) return 1; return clampf(luminance(fresnelSchlick(F0, o.z)) * 2.5f + 0.08f, 0.1f, 0.9f); }
  // f·cos
  V3 eval(const V3& o, const V3& i, float& pdf) const {
    pdf = 0; if (o.z <= 0 || i.z <= 0) return V3(0);
    float a = std::max(0.02f, rough * rough); V3 h = normalize(o + i);
    V3 F = fresnelSchlick(F0, dot(o, h));
    V3 spec = F * (ggxD(h, a) * ggxG2(o, i, a) / (4 * o.z * i.z)) * i.z;
    V3 r = spec; float ps = pSpec(o);
    pdf = ps * ggxPdfReflect(o, h, a);
    if (!metal && diffuseW > 0) {
      float kd = 1 - luminance(fresnelSchlick(F0, o.z));
      r += albedo * (kd * diffuseW / PI * i.z);
      if (maxc(sheen) > 0) { float inv = 1 / std::max(0.07f, sheenR); float sh = std::sqrt(std::max(0.f, 1 - h.z * h.z));
        float D = (2 + inv) * std::pow(sh, inv) / (2 * PI); float V = 1 / (4 * (i.z + o.z - i.z * o.z)); r += sheen * (D * V * i.z); }
      pdf += (1 - ps) * i.z / PI;
    }
    return r;
  }
  bool sample(const V3& o, float u0, float u1, float u2, V3& i, V3& w, float& pdf) const {
    if (o.z <= 0) return false; float ps = pSpec(o); float a = std::max(0.02f, rough * rough);
    if (u0 < ps) { V3 h = ggxSampleVNDF(o, a, u1, u2); i = h * (2 * dot(o, h)) - o; } else i = cosineSample(u1, u2);
    if (i.z <= 0) return false; V3 f = eval(o, i, pdf); if (pdf <= 0) return false; w = f / pdf; return true;
  }
};

// ---- Chiang 2016 머리카락 ----
struct HairBSDF {
  float h, gammaO, eta = 1.55f; V3 sigma_a; float v[4], s, sin2k[3], cos2k[3];
  static float I0(float x) { float val = 0, x2i = 1, ifact = 1; float i4 = 1; for (int i = 0; i < 10; i++) { if (i > 1) ifact *= i; val += x2i / (i4 * ifact * ifact); x2i *= x * x; i4 *= 4; } return val; }
  static float LogI0(float x) { return x > 12 ? x + 0.5f * (-std::log(2 * PI) + std::log(1 / x) + 1 / (8 * x)) : std::log(I0(x)); }
  static float Mp(float cI, float cO, float sI, float sO, float v) {
    float a = cI * cO / v, b = sI * sO / v;
    return v <= 0.1f ? std::exp(LogI0(a) - b - 1 / v + 0.6931f + std::log(1 / (2 * v))) : std::exp(-b) * I0(a) / (std::sinh(1 / v) * 2 * v);
  }
  static float Logistic(float x, float s) { x = std::fabs(x); float e = std::exp(-x / s); return e / (s * (1 + e) * (1 + e)); }
  static float LogisticCDF(float x, float s) { return 1 / (1 + std::exp(-x / s)); }
  static float TrimmedLogistic(float x, float s, float a, float b) { return Logistic(x, s) / (LogisticCDF(b, s) - LogisticCDF(a, s)); }
  static float SampleTrimmedLogistic(float u, float s, float a, float b) { float k = LogisticCDF(b, s) - LogisticCDF(a, s); float x = -s * std::log(1 / (u * k + LogisticCDF(a, s)) - 1); return clampf(x, a, b); }
  static float Phi(int p, float gO, float gT) { return 2 * p * gT - 2 * gO + p * PI; }
  static float Np(float phi, int p, float s, float gO, float gT) { float d = phi - Phi(p, gO, gT); while (d > PI) d -= 2 * PI; while (d < -PI) d += 2 * PI; return TrimmedLogistic(d, s, -PI, PI); }
  static float safeAsin(float x) { return std::asin(clampf(x, -1, 1)); }
  static float safeSqrt(float x) { return std::sqrt(std::max(0.f, x)); }
  HairBSDF(float h_, V3 sa, float bm = 0.25f, float bn = 0.35f, float alphaDeg = 2.f) : h(h_), sigma_a(sa) {
    gammaO = safeAsin(h);
    v[0] = std::pow(0.726f * bm + 0.812f * bm * bm + 3.7f * std::pow(bm, 20.f), 2.f); v[1] = 0.25f * v[0]; v[2] = 4 * v[0]; v[3] = v[2];
    s = std::sqrt(PI / 8) * (0.265f * bn + 1.194f * bn * bn + 5.372f * std::pow(bn, 22.f));
    sin2k[0] = std::sin(alphaDeg * PI / 180); cos2k[0] = safeSqrt(1 - sin2k[0] * sin2k[0]);
    for (int i = 1; i < 3; i++) { sin2k[i] = 2 * cos2k[i - 1] * sin2k[i - 1]; cos2k[i] = cos2k[i - 1] * cos2k[i - 1] - sin2k[i - 1] * sin2k[i - 1]; }
  }
  void Ap(float cosThetaO, V3 T, V3 ap[4]) const {
    float cosGammaO = safeSqrt(1 - h * h), cosTheta = cosThetaO * cosGammaO; float f = frDielectric(cosTheta, 1, eta);
    ap[0] = V3(f); ap[1] = T * ((1 - f) * (1 - f)); ap[2] = ap[1] * T * f; ap[3] = ap[2] * T * f / (V3(1) - T * f);
  }
  void rot(int p, float sO, float cO, float& sOp, float& cOp) const {
    if (p == 0) { sOp = sO * cos2k[1] - cO * sin2k[1]; cOp = cO * cos2k[1] + sO * sin2k[1]; }
    else if (p == 1) { sOp = sO * cos2k[0] + cO * sin2k[0]; cOp = cO * cos2k[0] - sO * sin2k[0]; }
    else if (p == 2) { sOp = sO * cos2k[2] + cO * sin2k[2]; cOp = cO * cos2k[2] - sO * sin2k[2]; }
    else { sOp = sO; cOp = cO; }
    cOp = std::fabs(cOp);
  }
  void terms(float sinThetaO, float cosThetaO, V3 ap[4], float& gammaT) const {
    float sinThetaT = sinThetaO / eta, cosThetaT = safeSqrt(1 - sinThetaT * sinThetaT);
    float etap = std::sqrt(eta * eta - sinThetaO * sinThetaO) / cosThetaO; float sinGammaT = h / etap, cosGammaT = safeSqrt(1 - sinGammaT * sinGammaT);
    gammaT = safeAsin(sinGammaT); V3 T = vexp(-sigma_a * (2 * cosGammaT / cosThetaT)); Ap(cosThetaO, T, ap);
  }
  // 로컬: x = 섬유 방향. 반환값은 f (코사인 곱하지 않음 → 경로 처리량에 그대로)
  V3 f(const V3& wo, const V3& wi) const {
    float sO = wo.x, cO = safeSqrt(1 - sO * sO), phiO = std::atan2(wo.z, wo.y);
    float sI = wi.x, cI = safeSqrt(1 - sI * sI), phiI = std::atan2(wi.z, wi.y);
    V3 ap[4]; float gT; terms(sO, cO, ap, gT); float phi = phiI - phiO; V3 fs(0);
    for (int p = 0; p < 3; p++) { float sOp, cOp; rot(p, sO, cO, sOp, cOp); fs += ap[p] * (Mp(cI, cOp, sI, sOp, v[p]) * Np(phi, p, s, gammaO, gT)); }
    fs += ap[3] * (Mp(cI, cO, sI, sO, v[3]) / (2 * PI));
    return fs;
  }
  void apPdf(float cO, float pdf[4]) const { float sO = safeSqrt(1 - cO * cO); V3 ap[4]; float gT; terms(sO, cO, ap, gT);
    float sum = 0; for (int i = 0; i < 4; i++) sum += luminance(ap[i]); for (int i = 0; i < 4; i++) pdf[i] = sum > 0 ? luminance(ap[i]) / sum : 0.25f; }
  float pdf(const V3& wo, const V3& wi) const {
    float sO = wo.x, cO = safeSqrt(1 - sO * sO), phiO = std::atan2(wo.z, wo.y), sI = wi.x, cI = safeSqrt(1 - sI * sI), phiI = std::atan2(wi.z, wi.y);
    float etap = std::sqrt(eta * eta - sO * sO) / cO, gT = safeAsin(h / etap); float ap[4]; apPdf(cO, ap); float phi = phiI - phiO, pd = 0;
    for (int p = 0; p < 3; p++) { float sOp, cOp; rot(p, sO, cO, sOp, cOp); pd += Mp(cI, cOp, sI, sOp, v[p]) * ap[p] * Np(phi, p, s, gammaO, gT); }
    pd += Mp(cI, cO, sI, sO, v[3]) * ap[3] / (2 * PI); return pd;
  }
  bool sample(const V3& wo, float u0, float u1, float u2, float u3, V3& wi, V3& w, float& pd) const {
    float sO = wo.x, cO = safeSqrt(1 - sO * sO), phiO = std::atan2(wo.z, wo.y); float ap[4]; apPdf(cO, ap);
    int p = 0; for (; p < 3; p++) { if (u0 < ap[p]) break; u0 -= ap[p]; }
    float sOp, cOp; rot(p, sO, cO, sOp, cOp);
    u2 = std::max(u2, 1e-5f); float cosT = 1 + v[p] * std::log(u2 + (1 - u2) * std::exp(-2 / v[p])); float sinT = safeSqrt(1 - cosT * cosT); float cosPhi = std::cos(2 * PI * u3);
    float sI = -cosT * sOp + sinT * cosPhi * cOp, cI = safeSqrt(1 - sI * sI);
    float etap = std::sqrt(eta * eta - sO * sO) / cO, gT = safeAsin(h / etap);
    float dphi = p < 3 ? Phi(p, gammaO, gT) + SampleTrimmedLogistic(u1, s, -PI, PI) : 2 * PI * u1;
    float phiI = phiO + dphi; wi = V3(sI, cI * std::cos(phiI), cI * std::sin(phiI));
    pd = pdf(wo, wi); if (pd <= 0) return false; w = f(wo, wi) / pd; return true;
  }
};
inline V3 hairSigmaA(float ce, float cp) { V3 eu(0.419f, 0.697f, 1.37f), ph(0.187f, 0.4f, 1.05f); return eu * ce + ph * cp; }
