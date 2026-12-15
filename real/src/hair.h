// 머리카락: 덩어리 가이드 → 수만 가닥의 실제 곡선 (머리 뼈 로컬에서 생성 후 자세 공간으로)
#pragma once
#include "character.h"

struct Strand { std::vector<V3> p; float r0, r1; float melanin; };
struct HairSet { std::vector<Strand> s; };

inline HairSet buildHair(const Character& C, int density = 1) {
  RNG rng(77, 3); auto R = [&]() { return rng.f(); };
  const MeshSDF& H = C.head; V3 hb = C.sk.bind[B_HEAD]; V3 Cc = C.headC; // head 로컬 (head.json 좌표)
  auto hd = [&](V3 q) { return H.query(q).d; };
  auto hgrad = [&](V3 q) { float e = 5e-4f; return normalize(V3(hd(q + V3(e, 0, 0)) - hd(q - V3(e, 0, 0)), hd(q + V3(0, e, 0)) - hd(q - V3(0, e, 0)), hd(q + V3(0, 0, e)) - hd(q - V3(0, 0, e)))); };
  struct Sh { float rx = 0.082f, ryU = 0.118f, ryD = 0.1f, rzF = 0.099f, rzB = 0.107f; } SH;
  auto shell = [&](float th, float lat, float k) { float x = std::sin(th) * std::cos(lat), y = std::sin(lat), z = std::cos(th) * std::cos(lat);
    return Cc + V3(x * SH.rx * k, y * (y > 0 ? SH.ryU : SH.ryD) * k, z * (z > 0 ? SH.rzF : SH.rzB) * k); };
  // 얼굴 외곽 반폭
  auto ovalArr = jsonArray(readFile(C.assetDir + "/head.json"), "oval"); std::vector<V3> oval;
  for (size_t i = 0; i + 2 < ovalArr.size(); i += 3) oval.push_back(V3(ovalArr[i], ovalArr[i + 1], ovalArr[i + 2]));
  auto faceHalfW = [&](float y) { float m = 0; for (auto& o : oval) m = std::max(m, std::fabs(o.x) * std::max(0.f, 1 - std::fabs(o.y - y) / 0.02f)); return m; };
  auto lm = [&](const char* k) { auto a = jsonArray(readFile(C.assetDir + "/head.json"), k); return V3(a[0], a[1], a[2]); };
  float brow = std::max(lm("browL").y, lm("browR").y);
  // 이마 표면 z (앞에서 -z로 스피어 트레이싱)
  auto frontZ = [&](float x, float y) { float z = 0.2f; for (int i = 0; i < 200; i++) { float d = hd(V3(x, y, z)); if (d < 0.0004f) return z; z -= std::max(d * 0.8f, 0.0005f); if (z < -0.05f) break; } return 0.07f; };

  struct Guide { std::vector<V3> p; float width; float tint; bool bang; };
  std::vector<Guide> G;
  // 1) 뒤/옆 덩어리
  const int nClump = 72;
  for (int layer = 0; layer < 3; layer++) for (int i = 0; i < nClump; i++) {
    float th = 0.95f + (2 * PI - 1.9f) * (i + (layer % 2) * 0.5f + (R() - 0.5f) * 0.4f) / nClump;
    float front = std::fabs(std::atan2(std::sin(th), std::cos(th)));
    float k = 1.0f + layer * 0.028f + (R() - 0.5f) * 0.01f;
    float latRel = front > 2.3f ? -0.6f : front > 1.45f ? -0.26f : -0.08f;
    float yEnd = -0.1f - 0.025f * sstep(1.0f, 2.6f, front) + (R() - 0.5f) * 0.014f - layer * 0.005f + (front < 1.2f ? 0.012f : 0);
    float lat0 = (layer == 0 ? 1.52f : 1.3f - layer * 0.08f) - R() * 0.1f; float ph = R() * 6.28f;
    std::vector<V3> pts; const int nA = 10, nB = 14;
    for (int a = 0; a <= nA; a++) { float f = a / float(nA); pts.push_back(shell(th, lat0 + (latRel - lat0) * f, k + 0.012f * f)); }
    V3 pA = pts.back(); V3 out = normalize(V3(std::sin(th), 0, std::cos(th) * 1.05f)); V3 tg(std::cos(th), 0, -std::sin(th));
    for (int b = 1; b <= nB; b++) { float f = b / float(nB); V3 q = pA; q.y = pA.y + (yEnd - pA.y) * f;
      q += out * (0.012f * std::sin(f * PI * 0.9f) + 0.032f * std::pow(f, 2.6f));
      q += tg * (0.006f * std::sin(f * PI * 2.2f + ph) * f);
      if (front < 1.7f) { float hw = faceHalfW(q.y) + 0.014f; if (std::fabs(q.x) < hw) q.x += (q.x >= 0 ? 1 : -1) * (hw - std::fabs(q.x)) * sstep(-0.04f, 0.02f, q.z); }
      pts.push_back(q); }
    G.push_back({pts, (0.022f + 0.014f * R()) * (layer == 0 ? 1.4f : 1.f), 0.85f + R() * 0.3f, false});
  }
  // 2) 얼굴 옆선
  for (float sg : {1.f, -1.f}) for (int i = 0; i < 10; i++) {
    float th = sg * (0.72f + i * 0.03f + R() * 0.02f), lat0 = 1.1f - R() * 0.1f; std::vector<V3> pts;
    for (int a = 0; a <= 7; a++) { float f = a / 7.f; pts.push_back(shell(th, lat0 + (0.3f - lat0) * f, 1.035f + 0.01f * f)); }
    V3 pA = pts.back(); float yEnd = -0.065f - R() * 0.03f, ph = R() * 6;
    for (int b = 1; b <= 14; b++) { float f = b / 14.f; V3 q = pA; q.y = pA.y + (yEnd - pA.y) * f;
      float hw = faceHalfW(q.y) + 0.01f + 0.004f * f; q.x = sg * std::max(std::fabs(pA.x), hw) + sg * 0.012f * std::pow(f, 2.5f);
      q.z = pA.z - 0.03f * f + 0.003f * std::sin(f * 6 + ph); pts.push_back(q); }
    G.push_back({pts, 0.012f + 0.008f * R(), 0.85f + R() * 0.3f, false});
  }
  // 3) 시스루 앞머리
  for (int i = 0; i < 40; i++) {
    float u = -1 + 2 * (i + R() * 0.6f) / 40.f, side = std::fabs(u);
    float x0 = u * 0.04f, x1 = u * (0.052f + 0.02f * side) + (R() - 0.5f) * 0.006f;
    float y0 = 0.17f, y1 = brow + 0.004f - 0.03f * std::pow(side, 3) + (R() - 0.5f) * 0.008f;
    std::vector<V3> pts;
    for (int a = 0; a <= 16; a++) { float f = a / 16.f, e = 1 - std::pow(1 - f, 1.6f); float x = x0 + (x1 - x0) * e, y = y0 + (y1 - y0) * f;
      float z = frontZ(x, y) + 0.0035f + 0.005f * std::sin(f * PI) + 0.003f * std::pow(f, 4); pts.push_back(V3(x, y, z)); }
    G.push_back({pts, 0.012f + 0.008f * R(), 0.85f + R() * 0.25f, true});
  }
  // ---- 가이드 → 가닥 ----
  HairSet hs;
  auto resample = [](const std::vector<V3>& p, int n) { std::vector<float> acc{0}; for (size_t i = 1; i < p.size(); i++) acc.push_back(acc.back() + length(p[i] - p[i - 1]));
    std::vector<V3> o; for (int i = 0; i < n; i++) { float s = acc.back() * i / (n - 1); size_t j = 1; while (j < acc.size() - 1 && acc[j] < s) j++;
      float u = (s - acc[j - 1]) / std::max(1e-6f, acc[j] - acc[j - 1]); o.push_back(lerp(p[j - 1], p[j], u)); } return o; };
  for (auto& g : G) {
    int ns = int((g.bang ? 70 : 150) * density * g.width / 0.025f);
    auto gp = resample(g.p, g.bang ? 18 : 28);
    for (int si = 0; si < ns; si++) {
      // 덩어리 단면 안의 오프셋 (가로로 넓은 타원)
      float a = R() * 2 * PI, rr = std::sqrt(R()); float ox = std::cos(a) * rr * 0.5f, oy = std::sin(a) * rr * 0.16f;
      float lenK = 0.9f + 0.1f * R(); float frizz = 0.0006f + 0.0012f * R() * R(); float ph = R() * 100;
      Strand st; st.r0 = 0.00009f; st.r1 = 0.00004f; st.melanin = g.tint * (0.92f + 0.16f * R());
      int n = int(gp.size() * lenK); n = std::max(n, 4);
      for (int i = 0; i < n; i++) { float f = i / float(gp.size() - 1);
        V3 t = normalize(gp[std::min<size_t>(gp.size() - 1, i + 1)] - gp[i > 0 ? i - 1 : 0]);
        V3 radial = normalize(gp[i] - Cc); if (g.bang) radial = V3(0, 0, 1);
        V3 side = normalize(cross(t, radial)); V3 nrm = normalize(cross(side, t));
        float clump = 1 - 0.55f * sstep(0.55f, 1.f, f); // 끝으로 갈수록 모인다
        V3 q = gp[i] + side * (ox * g.width * clump) + nrm * (oy * g.width * clump);
        q += V3(vnoise(V3(ph, f * 9, 0)), vnoise(V3(ph, f * 9, 7)), vnoise(V3(ph, f * 9, 13))) * frizz * (0.3f + f);
        // 머리 충돌: 두피 바깥 2.5mm 이상
        for (int it = 0; it < 3; it++) { float d = hd(q); if (d < 0.0025f + (g.bang ? 0.001f : 0)) q += hgrad(q) * (0.0025f - d); }
        st.p.push_back(q); }
      hs.s.push_back(std::move(st));
    }
  }
  return hs;
}
