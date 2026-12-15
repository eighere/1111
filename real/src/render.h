// Embree 장면 + 경로 추적기 (NEE/MIS, 무작위 보행 SSS, 머리카락 BSDF) + OIDN 디노이즈 + 톤매핑
#pragma once
#include "bsdf.h"
#include "mesher.h"
#include "character.h"
#include "hair.h"
#include <embree4/rtcore.h>
#include <OpenImageDenoise/oidn.h>
#include <vector>
#include <string>

struct Texture {
  int w = 0, h = 0; std::vector<V3> px;
  V3 sample(float u, float v) const { // 양선형, v=0이 아래
    if (!w) return V3(1); float x = clampf(u, 0, 1) * (w - 1), y = clampf(1 - v, 0, 1) * (h - 1); int x0 = (int)x, y0 = (int)y; int x1 = std::min(x0 + 1, w - 1), y1 = std::min(y0 + 1, h - 1);
    float fx = x - x0, fy = y - y0; return lerp(lerp(px[y0 * w + x0], px[y0 * w + x1], fx), lerp(px[y1 * w + x0], px[y1 * w + x1], fx), fy); }
};

struct RectLight { V3 o, u, v, Le; V3 n() const { return normalize(cross(u, v)); } float area() const { return length(cross(u, v)); } };
struct Camera { V3 pos, look, up{0, 1, 0}; float fovY = 30, aperture = 0, focus = 3; };

// 지오메트리 종류
enum GKind { K_MESH, K_HAIR, K_LIGHT, K_CURVE_METAL };
struct GeomRec { GKind kind; int index; };

struct Scene {
  RTCDevice dev; RTCScene scene, skinScene;
  std::vector<Mesh> meshes; std::vector<GeomRec> recs; std::vector<RectLight> lights;
  // 머리카락
  std::vector<float> hairCP; std::vector<uint32_t> hairIdx, segStrand; std::vector<float> strandMel; std::vector<float> hairRad;
  Texture face; std::vector<std::vector<V2>> eyePoly, lipPoly; V3 skinAlbedo = rgb8(222, 182, 160);
  V3 envTop = V3(0.02f), envBot = V3(0.008f);
  int metalCurveGeom = -1; std::vector<float> metalCP; std::vector<uint32_t> metalIdx;

  Scene() { dev = rtcNewDevice(nullptr); scene = rtcNewScene(dev); skinScene = rtcNewScene(dev); rtcSetSceneBuildQuality(scene, RTC_BUILD_QUALITY_HIGH); }
  void addMeshTo(RTCScene sc, const Mesh& m, unsigned id) {
    RTCGeometry g = rtcNewGeometry(dev, RTC_GEOMETRY_TYPE_TRIANGLE);
    float* vb = (float*)rtcSetNewGeometryBuffer(g, RTC_BUFFER_TYPE_VERTEX, 0, RTC_FORMAT_FLOAT3, 3 * sizeof(float), m.p.size());
    for (size_t i = 0; i < m.p.size(); i++) { vb[i * 3] = m.p[i].x; vb[i * 3 + 1] = m.p[i].y; vb[i * 3 + 2] = m.p[i].z; }
    uint32_t* ib = (uint32_t*)rtcSetNewGeometryBuffer(g, RTC_BUFFER_TYPE_INDEX, 0, RTC_FORMAT_UINT3, 3 * sizeof(uint32_t), m.tri.size() / 3);
    std::copy(m.tri.begin(), m.tri.end(), ib); rtcCommitGeometry(g); rtcAttachGeometryByID(sc, g, id); rtcReleaseGeometry(g);
  }
  void addMesh(Mesh m, bool skin) { unsigned id = recs.size(); meshes.push_back(std::move(m)); recs.push_back({K_MESH, (int)meshes.size() - 1});
    addMeshTo(scene, meshes.back(), id); if (skin) addMeshTo(skinScene, meshes.back(), id); }
  void addLight(RectLight L, bool visible = true) {
    lights.push_back(L); if (!visible) return; Mesh m; m.p = {L.o, L.o + L.u, L.o + L.u + L.v, L.o + L.v}; m.tri = {0, 1, 2, 0, 2, 3};
    unsigned id = recs.size(); recs.push_back({K_LIGHT, (int)lights.size() - 1}); addMeshTo(scene, m, id); }
  void addHair(const HairSet& hs, const Skeleton& sk) {
    for (size_t si = 0; si < hs.s.size(); si++) { const Strand& st = hs.s[si]; int n = st.p.size(); if (n < 2) continue;
      uint32_t base = hairCP.size() / 4; std::vector<V3> P; P.push_back(st.p[0]); for (auto& q : st.p) P.push_back(q); P.push_back(st.p.back());
      for (size_t i = 0; i < P.size(); i++) { float f = i / float(P.size() - 1); V3 w = sk.toPose(B_HEAD, P[i] + sk.bind[B_HEAD]);
        hairCP.insert(hairCP.end(), {w.x, w.y, w.z, mixf(st.r0, st.r1, f)}); }
      for (size_t i = 0; i + 3 < P.size(); i++) { hairIdx.push_back(base + i); segStrand.push_back(si); }
      strandMel.push_back(st.melanin); }
    RTCGeometry g = rtcNewGeometry(dev, RTC_GEOMETRY_TYPE_ROUND_BSPLINE_CURVE);
    float* vb = (float*)rtcSetNewGeometryBuffer(g, RTC_BUFFER_TYPE_VERTEX, 0, RTC_FORMAT_FLOAT4, 16, hairCP.size() / 4); std::copy(hairCP.begin(), hairCP.end(), vb);
    uint32_t* ib = (uint32_t*)rtcSetNewGeometryBuffer(g, RTC_BUFFER_TYPE_INDEX, 0, RTC_FORMAT_UINT, 4, hairIdx.size()); std::copy(hairIdx.begin(), hairIdx.end(), ib);
    rtcCommitGeometry(g); unsigned id = recs.size(); recs.push_back({K_HAIR, 0}); rtcAttachGeometryByID(scene, g, id); rtcReleaseGeometry(g);
    fprintf(stderr, "  hair: %zu strands, %zu segments\n", strandMel.size(), hairIdx.size());
  }
  void addMetalCurves(const std::vector<std::vector<V3>>& curves, float r) {
    for (auto& c : curves) { uint32_t base = metalCP.size() / 4; std::vector<V3> P; P.push_back(c[0]); for (auto& q : c) P.push_back(q); P.push_back(c.back());
      for (auto& q : P) metalCP.insert(metalCP.end(), {q.x, q.y, q.z, r}); for (size_t i = 0; i + 3 < P.size(); i++) metalIdx.push_back(base + i); }
    RTCGeometry g = rtcNewGeometry(dev, RTC_GEOMETRY_TYPE_ROUND_BSPLINE_CURVE);
    float* vb = (float*)rtcSetNewGeometryBuffer(g, RTC_BUFFER_TYPE_VERTEX, 0, RTC_FORMAT_FLOAT4, 16, metalCP.size() / 4); std::copy(metalCP.begin(), metalCP.end(), vb);
    uint32_t* ib = (uint32_t*)rtcSetNewGeometryBuffer(g, RTC_BUFFER_TYPE_INDEX, 0, RTC_FORMAT_UINT, 4, metalIdx.size()); std::copy(metalIdx.begin(), metalIdx.end(), ib);
    rtcCommitGeometry(g); unsigned id = recs.size(); recs.push_back({K_CURVE_METAL, 0}); rtcAttachGeometryByID(scene, g, id); rtcReleaseGeometry(g);
  }
  void commit() { rtcCommitScene(scene); rtcCommitScene(skinScene); }

  // ---------------- 광선 ----------------
  struct Hit { bool ok = false; float t; unsigned geom, prim; float u, v; V3 Ng; };
  Hit trace(RTCScene sc, V3 o, V3 d, float tmin = 0, float tmax = 1e30f) const {
    RTCRayHit rh; rh.ray.org_x = o.x; rh.ray.org_y = o.y; rh.ray.org_z = o.z; rh.ray.dir_x = d.x; rh.ray.dir_y = d.y; rh.ray.dir_z = d.z;
    rh.ray.tnear = tmin; rh.ray.tfar = tmax; rh.ray.mask = -1; rh.ray.flags = 0; rh.ray.time = 0; rh.hit.geomID = RTC_INVALID_GEOMETRY_ID; rh.hit.instID[0] = RTC_INVALID_GEOMETRY_ID;
    rtcIntersect1(sc, &rh); Hit h; if (rh.hit.geomID == RTC_INVALID_GEOMETRY_ID) return h;
    h.ok = true; h.t = rh.ray.tfar; h.geom = rh.hit.geomID; h.prim = rh.hit.primID; h.u = rh.hit.u; h.v = rh.hit.v; h.Ng = V3(rh.hit.Ng_x, rh.hit.Ng_y, rh.hit.Ng_z); return h;
  }
  bool occluded(V3 o, V3 d, float tmax) const {
    RTCRay r; r.org_x = o.x; r.org_y = o.y; r.org_z = o.z; r.dir_x = d.x; r.dir_y = d.y; r.dir_z = d.z; r.tnear = 0; r.tfar = tmax; r.mask = -1; r.flags = 0; r.time = 0;
    rtcOccluded1(scene, &r); return r.tfar < 0;
  }
  V3 env(const V3& d) const { return lerp(envBot, envTop, clampf(d.y * 0.5f + 0.5f, 0, 1)); }
};

// ---------------- 재질 ----------------
inline bool inPoly(const std::vector<V2>& P, float u, float v) { bool c = false; for (size_t i = 0, j = P.size() - 1; i < P.size(); j = i++) {
  if (((P[i].v > v) != (P[j].v > v)) && (u < (P[j].u - P[i].u) * (v - P[i].v) / (P[j].v - P[i].v) + P[i].u)) c = !c; } return c; }
inline float distSeg2(float x, float y, float ax, float ay, float bx, float by) { float dx = bx - ax, dy = by - ay; float t = clampf(((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy + 1e-12f), 0, 1); return std::hypot(x - ax - t * dx, y - ay - t * dy); }

struct SurfInfo {
  V3 p, n, ng; int tag; Layered L; bool sss = false; V3 sssAlbedo, sssRadius; bool hair = false; bool light = false; int lightIdx = -1; V3 Le;
  V3 aovAlbedo; float hairH = 0; V3 hairT; V3 hairSigma; float hairR = 0; bool curveMetal = false;
};

inline float stitchDash(float s, float period = 0.0065f) { float f = s / period; f -= std::floor(f); return f < 0.62f ? 1.f : 0.f; }

inline void shadeMaterial(const Scene& S, SurfInfo& si, V3 col, V2 uv, const V3& wo) {
  Layered& L = si.L; si.aovAlbedo = V3(0.5f);
  switch (si.tag) {
    case T_SKIN: case T_FACE: {
      V3 a = S.skinAlbedo; float rough = 0.42f; V3 radius = V3(0.0032f, 0.0013f, 0.0007f);
      if (si.tag == T_FACE) { a = S.face.sample(uv.u, uv.v);
        bool eye = false, lip = false; for (auto& P : S.eyePoly) eye |= inPoly(P, uv.u, uv.v); for (auto& P : S.lipPoly) lip |= inPoly(P, uv.u, uv.v);
        if (eye) { L.albedo = a; L.F0 = V3(0.03f); L.rough = 0.08f; si.aovAlbedo = a; return; } // 눈: 젖은 광택, 산란 없음
        if (lip) { rough = 0.22f; radius = V3(0.0025f, 0.001f, 0.0006f); }
      } else if (maxc(col) > 0 && maxc(col) < 0.999f) a = col; // 두피 쪽 정점 색
      L.albedo = a; L.F0 = V3(0.028f); L.rough = rough; L.diffuseW = 0; si.sss = true; si.sssAlbedo = a; si.sssRadius = radius; si.aovAlbedo = a; return; }
    case T_NAIL: L.albedo = rgb8(232, 178, 172); L.F0 = V3(0.045f); L.rough = 0.12f; break;
    case T_KNIT: case T_CUFF: {
      V3 q = col; bool cuff = si.tag == T_CUFF; L.albedo = cuff ? rgb8(110, 172, 228) : V3(0.016f, 0.016f, 0.018f);
      L.sheen = cuff ? V3(0.25f, 0.35f, 0.45f) : V3(0.09f); L.sheenR = 0.35f; L.F0 = V3(0.035f); L.rough = 0.7f;
      // 니트 골: 세로 리브
      float rib = 0.5f + 0.5f * std::sin((q.x * 2 + q.z) * 2400.f); L.albedo *= 0.85f + 0.3f * rib;
      float st = 0; // 파란 스티치
      if (uv.u == 0 && !cuff) {
        if (std::fabs(q.y - 1.167f) < 0.0011f) st = stitchDash(q.x * 1.3f + q.z);
        float rn = std::hypot(q.x, (q.z + 0.012f) * 1.08f) - 0.066f; if (q.y > 1.37f && rn > 0.006f && rn < 0.0082f) st = stitchDash(std::atan2(q.x, q.z) * 0.07f);
        if (q.z > 0.02f) { float xs = 0.062f + 0.09f * clampf(q.y - 1.17f, 0, 0.2f); if (std::fabs(std::fabs(q.x) - xs) < 0.0011f && q.y < 1.36f) st = stitchDash(q.y); }
      } else if (!cuff) { // 소매 바깥 솔기
        float sx = col.x; (void)sx;
      }
      if (st > 0) { L.albedo = rgb8(58, 130, 222); L.sheen = V3(0.1f, 0.2f, 0.35f); }
      si.aovAlbedo = L.albedo; break; }
    case T_GLOVE: L.albedo = V3(0.017f); L.sheen = V3(0.08f); L.sheenR = 0.35f; L.rough = 0.75f; { float rib = 0.5f + 0.5f * std::sin(col.x * 2600.f + col.z * 900.f); L.albedo *= 0.8f + 0.4f * rib; } break;
    case T_SKIRT: L.albedo = V3(0.017f, 0.017f, 0.019f); L.sheen = V3(0.07f); L.sheenR = 0.45f; L.F0 = V3(0.04f); L.rough = 0.48f; break;
    case T_LEATHER: { float n = fbm(col * 600.f, 3); L.albedo = V3(0.011f); L.F0 = V3(0.045f); L.rough = 0.26f + 0.08f * n; break; }
    case T_SOLE: L.albedo = V3(0.022f); L.F0 = V3(0.04f); L.rough = 0.75f; break;
    case T_WELT: L.albedo = rgb8(196, 160, 62); L.F0 = V3(0.04f); L.rough = 0.6f; break;
    case T_METAL: L.F0 = V3(0.95f, 0.93f, 0.88f); L.metal = true; L.rough = 0.16f; break;
    case T_SOCK: { V3 q = col; float ang = std::atan2(q.z, q.x); float rib = 0.5f + 0.5f * std::sin(ang * 70.f);
      L.albedo = rgb8(118, 178, 232) * (0.75f + 0.35f * rib); L.sheen = V3(0.2f, 0.28f, 0.35f); L.sheenR = 0.3f; L.rough = 0.8f;
      // 리브 굴곡: 법선을 둘레 방향으로 흔든다
      V3 tg = normalize(cross(V3(0, 1, 0), si.n)); si.n = normalize(si.n + tg * (0.35f * std::cos(ang * 70.f))); break; }
    case 100: L.albedo = rgb8(150, 146, 142); L.F0 = V3(0.03f); L.rough = 0.85f; break; // 배경지
    case 101: L.albedo = V3(0.3f); L.rough = 0.8f; break;
    default: L.albedo = V3(0.5f);
  }
  si.aovAlbedo = L.metal ? L.F0 : L.albedo;
}

struct Renderer {
  const Scene& S; Camera cam; int W, H;
  float lightPowerSum = 0; std::vector<float> lightCdf;
  Renderer(const Scene& s, Camera c, int w, int h) : S(s), cam(c), W(w), H(h) {
    for (auto& L : S.lights) { lightPowerSum += luminance(L.Le) * L.area(); lightCdf.push_back(lightPowerSum); }
  }
  // 교차 → 표면 정보
  bool surface(const Scene::Hit& h, const V3& o, const V3& d, SurfInfo& si) const {
    const GeomRec& r = S.recs[h.geom]; si.p = o + d * h.t;
    if (r.kind == K_LIGHT) { si.light = true; si.lightIdx = r.index; si.Le = S.lights[r.index].Le; si.n = S.lights[r.index].n(); return true; }
    if (r.kind == K_HAIR || r.kind == K_CURVE_METAL) {
      // 곡선 접선: 제어점으로 B-스플라인 미분
      const auto& CP = r.kind == K_HAIR ? S.hairCP : S.metalCP; const auto& IX = r.kind == K_HAIR ? S.hairIdx : S.metalIdx; uint32_t b = IX[h.prim]; float t = h.u;
      V3 P[4]; float rad = 0; for (int k = 0; k < 4; k++) { P[k] = V3(CP[(b + k) * 4], CP[(b + k) * 4 + 1], CP[(b + k) * 4 + 2]); rad += CP[(b + k) * 4 + 3] * 0.25f; }
      float t2 = t * t; V3 dt = P[0] * (-0.5f * (1 - t) * (1 - t)) + P[1] * (0.5f * (3 * t2 - 4 * t)) + P[2] * (0.5f * (-3 * t2 + 2 * t + 1)) + P[3] * (0.5f * t2);
      V3 T = normalize(dt); V3 N = normalize(h.Ng); si.ng = N; si.n = N; si.hairR = rad;
      if (r.kind == K_CURVE_METAL) { si.curveMetal = true; si.tag = T_METAL; si.L.F0 = V3(0.95f, 0.93f, 0.88f); si.L.metal = true; si.L.rough = 0.15f; si.aovAlbedo = si.L.F0; si.hairT = T; return true; }
      si.hair = true; si.tag = T_HAIR; si.hairT = T;
      V3 wo = -d; V3 z = normalize(wo - T * dot(wo, T)); V3 y = cross(z, T); si.hairH = clampf(dot(N, y), -0.999f, 0.999f);
      float mel = S.strandMel[S.segStrand[h.prim]]; si.hairSigma = hairSigmaA(1.25f * mel, 0.28f * mel); si.aovAlbedo = rgb8(60, 42, 34);
      return true;
    }
    const Mesh& m = S.meshes[r.index]; uint32_t a = m.tri[h.prim * 3], b = m.tri[h.prim * 3 + 1], c = m.tri[h.prim * 3 + 2]; float w = 1 - h.u - h.v;
    si.ng = normalize(h.Ng); V3 n = m.n.empty() ? si.ng : normalize(m.n[a] * w + m.n[b] * h.u + m.n[c] * h.v);
    if (dot(n, si.ng) < 0) n = -n; si.n = n;
    si.tag = m.tag.empty() ? 101 : m.tag[a];
    V3 col = m.col.empty() ? V3(1) : m.col[a] * w + m.col[b] * h.u + m.col[c] * h.v;
    V2 uv = m.uv.empty() ? V2{} : V2{m.uv[a].u * w + m.uv[b].u * h.u + m.uv[c].u * h.v, m.uv[a].v * w + m.uv[b].v * h.u + m.uv[c].v * h.v};
    if (!m.uv.empty() && si.tag != T_FACE) uv = m.uv[a]; // 영역 플래그는 보간하지 않음
    shadeMaterial(S, si, col, uv, -d);
    return true;
  }
  // 광원 샘플: 점, 방향, pdf(입체각)
  bool sampleLight(const V3& p, RNG& rng, V3& wi, float& dist, V3& Le, float& pdf) const {
    if (S.lights.empty()) return false; float x = rng.f() * lightPowerSum; int i = 0; while (i < (int)lightCdf.size() - 1 && lightCdf[i] < x) i++;
    const RectLight& L = S.lights[i]; float pSel = (luminance(L.Le) * L.area()) / lightPowerSum;
    V3 q = L.o + L.u * rng.f() + L.v * rng.f(); V3 d = q - p; dist = length(d); wi = d / dist;
    float cosL = -dot(wi, L.n()); if (cosL <= 0) return false; pdf = pSel * dist * dist / (cosL * L.area()); Le = L.Le; return true;
  }
  float lightPdf(int idx, const V3& p, const V3& wi, const V3& q) const {
    const RectLight& L = S.lights[idx]; float cosL = -dot(wi, L.n()); if (cosL <= 0) return 0; float d2 = dot(q - p, q - p);
    return (luminance(L.Le) * L.area()) / lightPowerSum * d2 / (cosL * L.area());
  }
  // BSDF 평가 (월드 방향)
  struct Frame { V3 t, b, n; V3 to(const V3& v) const { return {dot(v, t), dot(v, b), dot(v, n)}; } V3 from(const V3& v) const { return t * v.x + b * v.y + n * v.z; } };
  V3 evalBSDF(const SurfInfo& si, const V3& wo, const V3& wi, float& pdf) const {
    if (si.hair) { HairBSDF hb(si.hairH, si.hairSigma); Frame F = hairFrame(si, wo); V3 o = F.to(wo), i = F.to(wi); pdf = hb.pdf(o, i); return hb.f(o, i); }
    Frame F = surfFrame(si.n); V3 o = F.to(wo), i = F.to(wi); if (dot(wi, si.ng) * dot(wo, si.ng) <= 0 && !si.curveMetal) { pdf = 0; return V3(0); }
    return si.L.eval(o, i, pdf);
  }
  Frame surfFrame(const V3& n) const { Frame F; F.n = n; onb(n, F.t, F.b); return F; }
  Frame hairFrame(const SurfInfo& si, const V3& wo) const { Frame F; F.t = si.hairT; F.n = normalize(wo - si.hairT * dot(wo, si.hairT)); F.b = cross(F.n, F.t);
    // 로컬 (x=섬유, y=폭, z=시선) 순서로 맞춘다: to()가 (t,b,n)을 반환하므로 그대로 x,y,z
    return F; }
  static float powerH(float a, float b) { return a * a / (a * a + b * b); }

  // 무작위 보행 SSS: 표면 p에서 들어가 나오는 점과 법선을 찾는다
  bool randomWalk(const V3& p, const V3& ng, const V3& albedo, const V3& radius, RNG& rng, V3& outP, V3& outN, V3& beta) const {
    V3 sigt, alpha; for (int c = 0; c < 3; c++) { float A = clampf(albedo[c], 0.001f, 0.999f);
      alpha[c] = 1 - std::exp(A * (-5.09406f + A * (2.61188f - A * 4.31805f))); float s = 1.9f - A + 3.5f * (A - 0.8f) * (A - 0.8f); sigt[c] = 1 / std::max(radius[c] * s, 1e-7f); }
    V3 sigs = sigt * alpha;
    V3 t, b; onb(-ng, t, b); V3 lc = cosineSample(rng.f(), rng.f()); V3 dir = normalize(t * lc.x + b * lc.y + (-ng) * lc.z);
    V3 x = p - ng * 2e-5f; V3 thr(1);
    for (int step = 0; step < 256; step++) {
      // 채널 선택 (처리량 비례)
      float w0 = thr.x, w1 = thr.y, w2 = thr.z, ws = w0 + w1 + w2; if (ws <= 0) return false;
      float pc[3] = {w0 / ws, w1 / ws, w2 / ws}; float u = rng.f(); int c = u < pc[0] ? 0 : (u < pc[0] + pc[1] ? 1 : 2);
      float dist = -std::log(1 - rng.f()) / sigt[c];
      Scene::Hit h = S.trace(S.skinScene, x, dir, 1e-6f, dist);
      if (h.ok) { // 표면에 도달 → 나간다
        V3 Tr = vexp(-sigt * h.t); float pdf = pc[0] * Tr.x + pc[1] * Tr.y + pc[2] * Tr.z; thr = thr * Tr / pdf;
        outP = x + dir * h.t; V3 n = normalize(h.Ng); if (dot(n, dir) < 0) n = -n; outN = n; beta *= thr; return true; }
      x = x + dir * dist; V3 Tr = vexp(-sigt * dist); float pdf = pc[0] * sigt.x * Tr.x + pc[1] * sigt.y * Tr.y + pc[2] * sigt.z * Tr.z;
      thr = thr * sigs * Tr / pdf;
      float m = maxc(thr); if (step > 8 && m < 0.2f) { if (rng.f() > m / 0.2f) return false; thr = thr * (0.2f / m); }
      float z = 1 - 2 * rng.f(), r = std::sqrt(std::max(0.f, 1 - z * z)), ph = 2 * PI * rng.f(); dir = V3(r * std::cos(ph), r * std::sin(ph), z);
    }
    return false;
  }

  V3 Li(V3 o, V3 d, RNG& rng, V3& aovA, V3& aovN) {
    V3 L(0), beta(1); float prevPdf = 0; bool prevSpec = true; aovA = V3(0); aovN = V3(0);
    for (int depth = 0; depth < 12; depth++) {
      Scene::Hit h = S.trace(S.scene, o, d, 0);
      if (!h.ok) { L += beta * S.env(d); if (depth == 0) { aovA = S.env(d); aovN = -d; } break; }
      SurfInfo si; surface(h, o, d, si); V3 wo = -d;
      if (si.light) { if (dot(d, si.n) < 0) { float w = 1; if (!prevSpec) { float lp = lightPdf(si.lightIdx, o, d, si.p); w = powerH(prevPdf, lp); } L += beta * si.Le * w; }
        if (depth == 0) { aovA = V3(1); aovN = si.n; } break; }
      if (depth == 0) { aovA = si.aovAlbedo; aovN = si.hair ? normalize(wo - si.hairT * dot(wo, si.hairT)) : si.n; }
      // 진입 법선 정리
      if (!si.hair && !si.curveMetal) { if (dot(si.ng, wo) < 0) { si.ng = -si.ng; si.n = -si.n; } if (dot(si.n, wo) < 0.02f) si.n = normalize(si.n + si.ng * (0.02f - dot(si.n, wo) + 0.05f)); }
      if (si.curveMetal) { si.n = normalize(si.n); if (dot(si.n, wo) < 0) si.n = -si.n; si.ng = si.n; }
      auto offset = [&](const V3& p, const V3& dir) { if (si.hair || si.curveMetal) return p + dir * (si.hairR * 2.5f + 1e-5f); return p + si.ng * (dot(dir, si.ng) > 0 ? 3e-5f : -3e-5f); };
      // ---- NEE ----
      auto nee = [&](const SurfInfo& s, const V3& p, const V3& wo_) {
        V3 wi, Le; float dist, lp; if (!sampleLight(p, rng, wi, dist, Le, lp)) return;
        float bp; V3 f = evalBSDF(s, wo_, wi, bp); if (maxc(f) <= 0) return;
        V3 org = (s.hair || s.curveMetal) ? p + wi * (s.hairR * 2.5f + 1e-5f) : p + s.ng * (dot(wi, s.ng) > 0 ? 3e-5f : -3e-5f);
        if (S.occluded(org, wi, dist * 0.999f - 1e-4f)) return; L += beta * f * Le * (powerH(lp, bp) / lp);
      };
      if (si.sss) {
        // 반사층(GGX)만 NEE + 샘플
        Layered spec = si.L; spec.diffuseW = 0; SurfInfo s2 = si; s2.L = spec; nee(s2, si.p, wo);
        Frame F = surfFrame(si.n); V3 ol = F.to(wo); float Fr = luminance(fresnelSchlick(V3(0.028f), std::max(0.f, ol.z)));
        float q = clampf(Fr * 3 + 0.08f, 0.08f, 0.5f);
        if (rng.f() < q) { V3 il, w; float pdf; if (!spec.sample(ol, 0, rng.f(), rng.f(), il, w, pdf)) break;
          beta *= w / q; d = F.from(il); o = offset(si.p, d); prevPdf = pdf; prevSpec = false; }
        else {
          beta *= (1 - Fr) / (1 - q); V3 xp, xn; if (!randomWalk(si.p, si.ng, si.sssAlbedo, si.sssRadius, rng, xp, xn, beta)) break;
          // 나온 점: 램버트(알베도 1) 표면
          SurfInfo ex; ex.p = xp; ex.n = xn; ex.ng = xn; ex.L.albedo = V3(1); ex.L.F0 = V3(0); ex.L.diffuseW = 1; ex.tag = T_SKIN;
          nee(ex, xp, xn);
          Frame G = surfFrame(xn); V3 il = cosineSample(rng.f(), rng.f()); d = G.from(il); o = xp + xn * 3e-5f; prevPdf = il.z / PI; prevSpec = false;
        }
      } else if (si.hair) {
        nee(si, si.p, wo);
        HairBSDF hb(si.hairH, si.hairSigma); Frame F = hairFrame(si, wo); V3 il, w; float pdf;
        if (!hb.sample(F.to(wo), rng.f(), rng.f(), rng.f(), rng.f(), il, w, pdf)) break;
        beta *= w; d = normalize(F.from(il)); o = si.p + d * (si.hairR * 2.5f + 1e-5f); prevPdf = pdf; prevSpec = false;
      } else {
        nee(si, si.p, wo);
        Frame F = surfFrame(si.n); V3 il, w; float pdf; if (!si.L.sample(F.to(wo), rng.f(), rng.f(), rng.f(), il, w, pdf)) break;
        d = F.from(il); if (dot(d, si.ng) <= 0 && !si.curveMetal) break; beta *= w; o = offset(si.p, d); prevPdf = pdf; prevSpec = false;
      }
      if (depth > 3) { float pr = std::min(0.95f, maxc(beta)); if (rng.f() > pr) break; beta = beta / pr; }
      if (!(maxc(beta) < 1e4f)) break;
    }
    return L;
  }

  // 렌더 (spp 샘플) → HDR 버퍼 + AOV
  void render(int spp, std::vector<V3>& col, std::vector<V3>& alb, std::vector<V3>& nrm) {
    col.assign(W * H, V3(0)); alb.assign(W * H, V3(0)); nrm.assign(W * H, V3(0));
    V3 fw = normalize(cam.look - cam.pos), rt = normalize(cross(fw, cam.up)), up = cross(rt, fw);
    float th = std::tan(cam.fovY * PI / 360), asp = float(W) / H;
    int done = 0;
    #pragma omp parallel for schedule(dynamic, 1)
    for (int y = 0; y < H; y++) {
      for (int x = 0; x < W; x++) {
        RNG rng(uint64_t(y) * 9781 + x * 6271 + 1, uint64_t(x) * 31 + y);
        V3 acc(0), aa(0), an(0);
        for (int s = 0; s < spp; s++) {
          float px = (x + rng.f()) / W * 2 - 1, py = 1 - (y + rng.f()) / H * 2;
          V3 dir = normalize(fw + rt * (px * th * asp) + up * (py * th)); V3 o = cam.pos;
          if (cam.aperture > 0) { V3 fp = cam.pos + dir * (cam.focus / dot(dir, fw)); float r = std::sqrt(rng.f()) * cam.aperture, a = 2 * PI * rng.f();
            o = cam.pos + rt * (r * std::cos(a)) + up * (r * std::sin(a)); dir = normalize(fp - o); }
          V3 a, n; V3 c = Li(o, dir, rng, a, n);
          if (!(c.x == c.x && c.y == c.y && c.z == c.z)) c = V3(0); c = vmin(c, V3(60)); // 반딧불 억제
          acc += c; aa += a; an += n;
        }
        col[y * W + x] = acc / float(spp); alb[y * W + x] = aa / float(spp); nrm[y * W + x] = an / float(spp);
      }
      #pragma omp atomic
      done++;
      if (omp_get_thread_num() == 0 && y % 20 == 0) fprintf(stderr, "\r  rows %d/%d", done, H);
    }
    fprintf(stderr, "\n");
  }
};

inline void denoise(std::vector<V3>& col, std::vector<V3>& alb, std::vector<V3>& nrm, int W, int H) {
  OIDNDevice dev = oidnNewDevice(OIDN_DEVICE_TYPE_CPU); oidnCommitDevice(dev);
  size_t bytes = size_t(W) * H * 3 * sizeof(float);
  OIDNBuffer bc = oidnNewBuffer(dev, bytes), ba = oidnNewBuffer(dev, bytes), bn = oidnNewBuffer(dev, bytes), bo = oidnNewBuffer(dev, bytes);
  memcpy(oidnGetBufferData(bc), col.data(), bytes); memcpy(oidnGetBufferData(ba), alb.data(), bytes); memcpy(oidnGetBufferData(bn), nrm.data(), bytes);
  OIDNFilter f = oidnNewFilter(dev, "RT");
  oidnSetFilterImage(f, "color", bc, OIDN_FORMAT_FLOAT3, W, H, 0, 0, 0); oidnSetFilterImage(f, "albedo", ba, OIDN_FORMAT_FLOAT3, W, H, 0, 0, 0);
  oidnSetFilterImage(f, "normal", bn, OIDN_FORMAT_FLOAT3, W, H, 0, 0, 0); oidnSetFilterImage(f, "output", bo, OIDN_FORMAT_FLOAT3, W, H, 0, 0, 0);
  oidnSetFilterBool(f, "hdr", true); oidnSetFilterInt(f, "quality", OIDN_QUALITY_HIGH); oidnCommitFilter(f); oidnExecuteFilter(f);
  const char* err; if (oidnGetDeviceError(dev, &err) != OIDN_ERROR_NONE) fprintf(stderr, "OIDN: %s\n", err);
  memcpy(col.data(), oidnGetBufferData(bo), bytes);
  oidnReleaseBuffer(bc); oidnReleaseBuffer(ba); oidnReleaseBuffer(bn); oidnReleaseBuffer(bo); oidnReleaseFilter(f); oidnReleaseDevice(dev);
}

// ACES (Hill) 톤매핑 → sRGB 8비트
inline void tonemap(const std::vector<V3>& hdr, int W, int H, float exposure, std::vector<uint8_t>& out) {
  out.resize(size_t(W) * H * 3);
  auto aces = [](V3 c) {
    V3 a(0.59719f * c.x + 0.35458f * c.y + 0.04823f * c.z, 0.07600f * c.x + 0.90834f * c.y + 0.01566f * c.z, 0.02840f * c.x + 0.13383f * c.y + 0.83777f * c.z);
    V3 n = a * (a + V3(0.0245786f)) - V3(0.000090537f), dd = a * (a * 0.983729f + V3(0.4329510f)) + V3(0.238081f); V3 r = n / dd;
    return V3(1.60475f * r.x - 0.53108f * r.y - 0.07367f * r.z, -0.10208f * r.x + 1.10813f * r.y - 0.00605f * r.z, -0.00327f * r.x - 0.07276f * r.y + 1.07602f * r.z); };
  for (size_t i = 0; i < hdr.size(); i++) { V3 c = aces(hdr[i] * exposure);
    for (int k = 0; k < 3; k++) { float v = clampf(c[k], 0, 1); v = v <= 0.0031308f ? v * 12.92f : 1.055f * std::pow(v, 1 / 2.4f) - 0.055f; out[i * 3 + k] = (uint8_t)std::lround(clampf(v, 0, 1) * 255); } }
}
