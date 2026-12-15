// 캐릭터: 뼈대 + SDF 해부학 프리미티브 + 의상 SDF → 메시들
#pragma once
#include "vec.h"
#include "mesher.h"
#include "meshsdf.h"
#include <array>
#include <map>

enum Tag { T_SKIN = 1, T_FACE, T_NAIL, T_KNIT, T_CUFF, T_GLOVE, T_SKIRT, T_LEATHER, T_SOLE, T_WELT, T_METAL, T_SOCK, T_HAIR, T_LIP, T_EYE };

// ---------------- SDF 프리미티브 ----------------
inline float smin(float a, float b, float k) { if (k <= 0) return std::min(a, b); float h = std::max(k - std::fabs(a - b), 0.f) / k; return std::min(a, b) - h * h * k * 0.25f; }
inline float smax(float a, float b, float k) { return -smin(-a, -b, k); }
inline float sdRoundCone(V3 p, V3 a, V3 b, float r1, float r2) { // IQ
  V3 ba = b - a; float l2 = dot(ba, ba), rr = r1 - r2, a2 = l2 - rr * rr, il2 = 1.f / l2;
  V3 pa = p - a; float y = dot(pa, ba), z = y - l2; V3 xv = pa * l2 - ba * y; float x2 = dot(xv, xv), y2 = y * y * l2, z2 = z * z * l2;
  float k = (rr > 0 ? 1.f : -1.f) * rr * rr * x2;
  if ((z > 0 ? 1.f : -1.f) * a2 * z2 > k) return std::sqrt(x2 + z2) * il2 - r2;
  if ((y > 0 ? 1.f : -1.f) * a2 * y2 < k) return std::sqrt(x2 + y2) * il2 - r1;
  return (std::sqrt(x2 * a2 * il2) + y * rr) * il2 - r1;
}
inline float sdEllipsoid(V3 p, V3 r) { float k0 = length(p / r), k1 = length(p / (r * r)); return k1 > 0 ? k0 * (k0 - 1) / k1 : -std::min(r.x, std::min(r.y, r.z)); }
inline float sdRoundBox(V3 p, V3 b, float r) { V3 q = vabs(p) - b + V3(r); return length(vmax(q, V3(0))) + std::min(std::max(q.x, std::max(q.y, q.z)), 0.f) - r; }

// ---------------- 뼈대 ----------------
enum Bone { B_ROOT, B_HIPS, B_SPINE, B_CHEST, B_NECK, B_HEAD, B_CLAVL, B_ARML, B_ELBL, B_WRL, B_CLAVR, B_ARMR, B_ELBR, B_WRR, B_THL, B_KNL, B_ANL, B_THR, B_KNR, B_ANR, B_COUNT };
struct Skeleton {
  int parent[B_COUNT]; V3 bind[B_COUNT]; Quat local[B_COUNT]; V3 rootPos; Xf world[B_COUNT];
  Skeleton() {
    const float A = 13 * PI / 180;
    auto set = [&](int b, int p, V3 v) { parent[b] = p; bind[b] = v; };
    set(B_ROOT, -1, V3(0)); set(B_HIPS, B_ROOT, V3(0, 0.95f, 0)); set(B_SPINE, B_HIPS, V3(0, 1.06f, -0.005f)); set(B_CHEST, B_SPINE, V3(0, 1.22f, 0));
    set(B_NECK, B_CHEST, V3(0, 1.43f, -0.012f)); set(B_HEAD, B_NECK, V3(0, 1.505f, -0.004f));
    for (int s = 0; s < 2; s++) { float sg = s == 0 ? 1.f : -1.f; int o = s * 4;
      V3 sh(0.163f * sg, 1.385f, -0.012f), dir(std::sin(A) * sg, -std::cos(A), 0);
      set(B_CLAVL + o, B_CHEST, V3(0.02f * sg, 1.39f, -0.012f)); set(B_ARML + o, B_CLAVL + o, sh); set(B_ELBL + o, B_ARML + o, sh + dir * 0.27f); set(B_WRL + o, B_ELBL + o, sh + dir * 0.505f);
      int l = s * 3; set(B_THL + l, B_HIPS, V3(0.088f * sg, 0.935f, 0)); set(B_KNL + l, B_THL + l, V3(0.094f * sg, 0.522f, 0.006f)); set(B_ANL + l, B_KNL + l, V3(0.1f * sg, 0.107f, -0.005f)); }
    rootPos = V3(0);
  }
  void update() {
    for (int b = 0; b < B_COUNT; b++) {
      if (parent[b] < 0) { world[b] = {local[b], rootPos}; continue; }
      const Xf& P = world[parent[b]]; world[b] = P * Xf{local[b], bind[b] - bind[parent[b]]};
    }
  }
  V3 toBind(int b, const V3& p) const { return bind[b] + world[b].q.conj().rot(p - world[b].t); } // 자세 공간 → 뼈 바인드 공간
  V3 toPose(int b, const V3& p) const { return world[b].apply(p - bind[b]); }
  V3 pos(int b) const { return world[b].t; }
};

// 그룹 비트
enum { G_BODY = 1, G_HEADN = 2, G_HAND = 4, G_TOP = 8, G_GLOVE = 16, G_LEG = 32 };
struct Prim { int type; int bone; V3 a, b; float r1, r2; float k; int groups; int tag; Quat q; };

struct Character {
  Skeleton sk; std::vector<Prim> prims; MeshSDF head; std::string assetDir;
  V3 headC; // head 뼈 로컬 두개골 중심
  // ---- 해부학 정의 (바인드 자세, 월드 좌표) ----
  void addCone(int bone, V3 a, V3 b, float r1, float r2, float k, int g, int tag = T_SKIN) { prims.push_back({0, bone, a, b, r1, r2, k, g, tag, {}}); }
  void addEll(int bone, V3 c, V3 r, float k, int g, Quat q = {}, int tag = T_SKIN) { prims.push_back({1, bone, c, r, 0, 0, k, g, tag, q}); }
  void addBox(int bone, V3 c, V3 h, float r, float k, int g, Quat q = {}, int tag = T_SKIN) { prims.push_back({2, bone, c, h, r, 0, k, g, tag, q}); }
  void define() {
    const int BT = G_BODY | G_TOP;
    // 골반/엉덩이
    addEll(B_HIPS, V3(0, 0.935f, -0.008f), V3(0.158f, 0.105f, 0.098f), 0, G_BODY | G_LEG);
    for (float s : {1.f, -1.f}) addEll(B_HIPS, V3(0.062f * s, 0.905f, -0.045f), V3(0.083f, 0.092f, 0.078f), 0.03f, G_BODY | G_LEG);
    // 허리·배
    addEll(B_SPINE, V3(0, 1.04f, 0.0f), V3(0.118f, 0.095f, 0.082f), 0.06f, BT);
    addEll(B_SPINE, V3(0, 0.99f, 0.015f), V3(0.12f, 0.06f, 0.075f), 0.04f, BT);
    // 흉곽·가슴
    addEll(B_CHEST, V3(0, 1.19f, -0.008f), V3(0.128f, 0.135f, 0.092f), 0.06f, BT);
    addEll(B_CHEST, V3(0, 1.315f, -0.012f), V3(0.142f, 0.08f, 0.085f), 0.05f, BT);
    for (float s : {1.f, -1.f}) addEll(B_CHEST, V3(0.054f * s, 1.248f, 0.058f), V3(0.064f, 0.058f, 0.052f), 0.035f, BT, Quat::axisAngle({0, 1, 0}, 0.25f * s));
    // 어깨·승모근·쇄골
    for (float s : {1.f, -1.f}) {
      addCone(B_CHEST, V3(0.0f, 1.405f, -0.022f), V3(0.15f * s, 1.39f, -0.018f), 0.046f, 0.042f, 0.035f, BT);
      addEll(s > 0 ? B_ARML : B_ARMR, V3(0.166f * s, 1.372f, -0.01f), V3(0.046f, 0.058f, 0.05f), 0.03f, BT);
    }
    // 목 (몸 메시에는 아랫부분만, 머리 메시에는 전부)
    addCone(B_NECK, V3(0, 1.38f, -0.018f), V3(0, 1.535f, -0.004f), 0.054f, 0.046f, 0.04f, G_BODY | G_HEADN);
    for (float s : {1.f, -1.f}) addCone(B_CHEST, V3(0.0f, 1.40f, -0.024f), V3(0.11f * s, 1.385f, -0.02f), 0.044f, 0.04f, 0.03f, G_HEADN);
    // 팔
    for (int si = 0; si < 2; si++) { float s = si ? -1.f : 1.f; int o = si * 4;
      V3 sh = sk.bind[B_ARML + o], el = sk.bind[B_ELBL + o], wr = sk.bind[B_WRL + o]; V3 d = normalize(wr - el);
      addCone(B_ARML + o, sh, el, 0.041f, 0.032f, 0.03f, BT | G_HAND);
      addEll(B_ARML + o, lerp(sh, el, 0.45f) + V3(0, 0, 0.008f), V3(0.036f, 0.075f, 0.037f), 0.02f, BT, Quat::fromTo({0, 1, 0}, el - sh));
      addCone(B_ELBL + o, el, wr, 0.032f, 0.0235f, 0.015f, BT | G_HAND);
      addEll(B_ELBL + o, lerp(el, wr, 0.28f) + V3(0.004f * s, 0, 0.004f), V3(0.036f, 0.07f, 0.031f), 0.02f, BT | G_HAND, Quat::fromTo({0, 1, 0}, d));
      (void)d;
    }
    // 다리
    for (int si = 0; si < 2; si++) { float s = si ? -1.f : 1.f; int o = si * 3;
      V3 th = sk.bind[B_THL + o], kn = sk.bind[B_KNL + o], an = sk.bind[B_ANL + o];
      addCone(B_THL + o, th + V3(-0.006f * s, 0.02f, 0), kn, 0.082f, 0.048f, 0.05f, G_BODY | G_LEG);
      addEll(B_THL + o, lerp(th, kn, 0.3f) + V3(-0.022f * s, 0, 0.006f), V3(0.05f, 0.11f, 0.055f), 0.03f, G_BODY | G_LEG); // 안쪽 허벅지
      addEll(B_KNL + o, kn + V3(0, 0.005f, 0.012f), V3(0.042f, 0.045f, 0.038f), 0.02f, G_BODY | G_LEG);
      addCone(B_KNL + o, kn, an, 0.046f, 0.031f, 0.02f, G_BODY | G_LEG);
      addEll(B_KNL + o, lerp(kn, an, 0.3f) + V3(0.004f * s, 0, -0.018f), V3(0.042f, 0.085f, 0.042f), 0.025f, G_BODY | G_LEG); // 종아리
      addEll(B_ANL + o, an + V3(0, -0.035f, 0.045f), V3(0.035f, 0.03f, 0.085f), 0.02f, G_BODY | G_LEG); // 발 (부츠 속)
    }
    // 손 (손목 뼈, 손 로컬: 손가락 -Y, 손바닥 -X(몸쪽))
    for (int si = 0; si < 2; si++) { float s = si ? -1.f : 1.f; int wb = si ? B_WRR : B_WRL;
      V3 W = sk.bind[wb]; Quat R = Quat::axisAngle({0, 0, 1}, 13 * PI / 180 * s);
      auto H = [&](V3 p) { return W + R.rot(V3(p.x * s, p.y, p.z)); };
      auto HQ = [&](Quat q) { return R * q; };
      const int HG = G_HAND;
      addBox(wb, H(V3(0.0f, -0.048f, 0.002f)), V3(0.0105f, 0.036f, 0.029f), 0.0085f, 0.01f, HG | G_GLOVE, HQ({}));
      addEll(wb, H(V3(-0.006f, -0.03f, 0.022f)), V3(0.013f, 0.026f, 0.015f), 0.01f, HG | G_GLOVE, HQ(Quat::axisAngle({1, 0, 0}, -0.5f)));
      addEll(wb, H(V3(0.0f, -0.012f, 0.0f)), V3(0.019f, 0.022f, 0.027f), 0.012f, HG | G_GLOVE);
      struct F { float z, y, L, spread; float c[3]; float r; };
      F fs[4] = {{0.0225f, -0.080f, 0.066f, 0.07f, {0.10f, 0.20f, 0.12f}, 0.0080f}, {0.0075f, -0.084f, 0.073f, 0.f, {0.15f, 0.26f, 0.14f}, 0.0083f},
                 {-0.0078f, -0.082f, 0.069f, -0.07f, {0.20f, 0.30f, 0.16f}, 0.0077f}, {-0.0225f, -0.076f, 0.055f, -0.15f, {0.26f, 0.36f, 0.20f}, 0.0067f}};
      const float seg[3] = {0.45f, 0.30f, 0.25f};
      for (auto& f : fs) {
        V3 p(0.001f, f.y, f.z); float A = 0; float r = f.r;
        for (int j = 0; j < 3; j++) { A += f.c[j]; V3 d(-std::sin(A), -std::cos(A), 0); d = Quat::axisAngle({1, 0, 0}, f.spread).rot(d);
          V3 q = p + d * (f.L * seg[j]); float r2 = f.r * (1 - 0.2f * (j + 1) / 3.f);
          addCone(wb, H(p), H(q), r, r2, j == 0 ? 0.006f : 0.002f, HG, j == 2 ? T_NAIL : T_SKIN);
          if (j == 0) addCone(wb, H(p - d * 0.004f), H(lerp(p, q, 0.5f)), r, mixf(r, r2, 0.5f), 0.006f, G_GLOVE);
          p = q; r = r2; }
      }
      V3 tp[5] = {V3(-0.004f, -0.014f, 0.017f), V3(-0.011f, -0.034f, 0.034f), V3(-0.017f, -0.052f, 0.046f), V3(-0.021f, -0.068f, 0.051f), V3(-0.023f, -0.079f, 0.052f)};
      float tr[5] = {0.012f, 0.0108f, 0.0095f, 0.0088f, 0.0078f};
      for (int j = 0; j < 4; j++) addCone(wb, H(tp[j]), H(tp[j + 1]), tr[j], tr[j + 1], j == 0 ? 0.008f : 0.002f, HG | (j == 0 ? G_GLOVE : 0), j == 3 ? T_NAIL : T_SKIN);
      addCone(wb, H(tp[1]), H(lerp(tp[1], tp[2], 0.4f)), tr[1], tr[2], 0.004f, G_GLOVE);
    }
  }
  void load(const std::string& dir) {
    assetDir = dir; head = loadHead(dir + "/head.json");
    auto c = jsonArray(readFile(dir + "/head.json"), "center"); headC = V3(c[0], c[1], c[2]);
    define();
  }

  // ---- 평가 ----
  struct Ctx { V3 lp[B_COUNT]; };
  void localize(const V3& p, Ctx& c) const { for (int b = 0; b < B_COUNT; b++) c.lp[b] = sk.toBind(b, p); }
  float evalPrim(const Prim& pr, const Ctx& c) const {
    const V3& p = c.lp[pr.bone];
    if (pr.type == 0) return sdRoundCone(p, pr.a, pr.b, pr.r1, pr.r2);
    if (pr.type == 1) return sdEllipsoid(pr.q.conj().rot(p - pr.a), pr.b);
    return sdRoundBox(pr.q.conj().rot(p - pr.a), pr.b, pr.r1);
  }
  float evalGroup(const Ctx& c, int g, float kScale = 1, float kAdd = 0, int* tag = nullptr) const {
    float d = 1e9f; int best = -1; float bd = 1e9f;
    for (size_t i = 0; i < prims.size(); i++) { const Prim& pr = prims[i]; if (!(pr.groups & g)) continue;
      float e = evalPrim(pr, c); if (e < bd) { bd = e; best = i; } d = (d > 1e8f) ? e : smin(d, e, pr.k * kScale + kAdd); }
    if (tag && best >= 0) *tag = prims[best].tag; return d;
  }
  float headD(const V3& lpHead) const { return head.query(lpHead - sk.bind[B_HEAD]).d; } // head.json은 head 뼈 원점 기준
};

// ---------------- 메시별 SDF ----------------
struct BodySDF : SDF { // 몸통·팔·다리 (머리/손 제외, 목은 칼라 아래에서 자름)
  const Character& C; BodySDF(const Character& c) : C(c) {}
  float d(const V3& p) const override { Character::Ctx c; C.localize(p, c); float v = C.evalGroup(c, G_BODY);
    v = std::max(v, c.lp[B_NECK].y - 1.425f); // 목 윗부분은 머리 메시가 담당
    for (int s = 0; s < 2; s++) { int w = s ? B_WRR : B_WRL; int e = s ? B_ELBR : B_ELBL; V3 dir = normalize(C.sk.bind[w] - C.sk.bind[e]);
      float cut = dot(c.lp[w] - C.sk.bind[w], dir) - 0.012f; if (length(c.lp[w] - C.sk.bind[w]) < 0.08f) v = std::max(v, cut); } // 손은 손 메시
    return v; }
  VertInfo info(const V3& p) const override { return {T_SKIN, V3(1), {}}; }
};
struct HeadSDF : SDF { // 머리 메시 + 목 + 승모근 일부
  const Character& C; HeadSDF(const Character& c) : C(c) {}
  float d(const V3& p) const override { Character::Ctx c; C.localize(p, c);
    float h = C.headD(c.lp[B_HEAD]); float n = C.evalGroup(c, G_HEADN);
    float v = smin(h, n, 0.022f); return std::max(v, 1.395f - c.lp[B_NECK].y); }
  VertInfo info(const V3& p) const override {
    Character::Ctx c; C.localize(p, c); auto q = C.head.query(c.lp[B_HEAD] - C.sk.bind[B_HEAD]);
    VertInfo vi; vi.tag = T_SKIN; vi.col = V3(1);
    if (q.tri != UINT32_MAX && std::fabs(q.d) < 0.004f) {
      const auto& T = C.head.T; uint32_t a = T[q.tri * 3], b = T[q.tri * 3 + 1], e = T[q.tri * 3 + 2];
      vi.uv = {C.head.UV[a].u * q.u + C.head.UV[b].u * q.v + C.head.UV[e].u * q.w, C.head.UV[a].v * q.u + C.head.UV[b].v * q.v + C.head.UV[e].v * q.w};
      if ((int)q.tri < C.head.faceTris) vi.tag = T_FACE; else vi.col = C.head.C[a] * q.u + C.head.C[b] * q.v + C.head.C[e] * q.w;
    }
    return vi; }
};
struct HandSDF : SDF {
  const Character& C; int side; HandSDF(const Character& c, int s) : C(c), side(s) {}
  float d(const V3& p) const override { Character::Ctx c; C.localize(p, c); float v = C.evalGroup(c, G_HAND);
    int w = side ? B_WRR : B_WRL, e = side ? B_ELBR : B_ELBL; V3 dir = normalize(C.sk.bind[w] - C.sk.bind[e]);
    v = std::max(v, -dot(c.lp[w] - C.sk.bind[w], dir) - 0.03f); return v; } // 손목 위 3cm까지 (소매 속)
  VertInfo info(const V3& p) const override; // 손톱 판정은 아래
};
inline VertInfo HandSDF::info(const V3& p) const {
  Character::Ctx c; C.localize(p, c); int wb = side ? B_WRR : B_WRL; float s = side ? -1.f : 1.f;
  Quat R = Quat::axisAngle({0, 0, 1}, 13 * PI / 180 * s); V3 hl = R.conj().rot(c.lp[wb] - C.sk.bind[wb]); hl.x *= s; // 손 로컬
  VertInfo vi{T_SKIN, V3(1), {}};
  // 손톱: 손가락 끝 근처의 손등 쪽. 끝점은 프리미티브 끝에서 찾는다
  for (auto& pr : C.prims) { if (pr.bone != wb || pr.type != 0 || pr.tag != T_NAIL) continue;
    V3 tip = R.conj().rot(pr.b - C.sk.bind[wb]); tip.x *= s; V3 base = R.conj().rot(pr.a - C.sk.bind[wb]); base.x *= s;
    V3 ax = normalize(tip - base); float along = dot(hl - tip, ax); float L = length(tip - base);
    if (along > -L * 0.65f && along < 0.006f) { // 마지막 마디의 끝쪽 2/3
      V3 rel = hl - tip - ax * along; V3 back = normalize(V3(1, 0, 0) - ax * ax.x);
      if (dot(normalize(rel), back) > 0.55f) vi.tag = T_NAIL; }
  }
  return vi;
}
