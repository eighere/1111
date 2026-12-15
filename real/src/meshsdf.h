// 닫힌 삼각형 메시의 부호 거리장 (머리 메시용). 격자 가속 + 플러드필로 먼 곳의 안/밖 판정.
#pragma once
#include "vec.h"
#include <vector>
#include <string>
#include <fstream>
#include <sstream>
#include <cstring>

// 아주 작은 JSON 숫자 배열 리더: "key": [ ... ] 또는 "key": number
inline std::vector<double> jsonArray(const std::string& s, const std::string& key) {
  std::vector<double> out; size_t k = s.find("\"" + key + "\""); if (k == std::string::npos) return out;
  size_t i = s.find(':', k) + 1; while (s[i] == ' ') i++;
  if (s[i] != '[') { out.push_back(strtod(s.c_str() + i, nullptr)); return out; }
  int depth = 0; const char* c = s.c_str() + i;
  for (; *c; c++) {
    if (*c == '[') depth++; else if (*c == ']') { if (--depth == 0) break; }
    else if ((*c >= '0' && *c <= '9') || *c == '-' || *c == '.') { char* e; out.push_back(strtod(c, &e)); c = e - 1; }
  }
  return out;
}
inline std::string readFile(const std::string& f) { std::ifstream in(f); std::stringstream ss; ss << in.rdbuf(); return ss.str(); }

// 점-삼각형 최근접점 (Ericson), 무게중심 좌표 반환
inline V3 closestTri(const V3& p, const V3& a, const V3& b, const V3& c, float& u, float& v, float& w) {
  V3 ab = b - a, ac = c - a, ap = p - a; float d1 = dot(ab, ap), d2 = dot(ac, ap);
  if (d1 <= 0 && d2 <= 0) { u = 1; v = w = 0; return a; }
  V3 bp = p - b; float d3 = dot(ab, bp), d4 = dot(ac, bp);
  if (d3 >= 0 && d4 <= d3) { v = 1; u = w = 0; return b; }
  float vc = d1 * d4 - d3 * d2;
  if (vc <= 0 && d1 >= 0 && d3 <= 0) { float t = d1 / (d1 - d3); u = 1 - t; v = t; w = 0; return a + ab * t; }
  V3 cp = p - c; float d5 = dot(ab, cp), d6 = dot(ac, cp);
  if (d6 >= 0 && d5 <= d6) { w = 1; u = v = 0; return c; }
  float vb = d5 * d2 - d1 * d6;
  if (vb <= 0 && d2 >= 0 && d6 <= 0) { float t = d2 / (d2 - d6); u = 1 - t; w = t; v = 0; return a + ac * t; }
  float va = d3 * d6 - d5 * d4;
  if (va <= 0 && (d4 - d3) >= 0 && (d5 - d6) >= 0) { float t = (d4 - d3) / ((d4 - d3) + (d5 - d6)); v = 1 - t; w = t; u = 0; return b + (c - b) * t; }
  float den = 1 / (va + vb + vc); v = vb * den; w = vc * den; u = 1 - v - w; return a + ab * v + ac * w;
}

struct MeshSDF {
  std::vector<V3> P, N, C; std::vector<V2> UV; std::vector<uint32_t> T; int faceTris = 0;
  V3 lo, hi; float cs = 0.006f, band = 0.014f; int gx, gy, gz;
  std::vector<std::vector<uint32_t>> cells; std::vector<int8_t> inside; // -1 안, +1 밖, 0 밴드
  struct Q { float d; uint32_t tri; float u, v, w; };
  void build() {
    N.assign(P.size(), V3(0));
    for (size_t t = 0; t < T.size(); t += 3) { V3 a = P[T[t]], b = P[T[t + 1]], c = P[T[t + 2]]; V3 n = cross(b - a, c - a); for (int k = 0; k < 3; k++) N[T[t + k]] += n; }
    for (auto& n : N) n = normalize(n);
    lo = V3(1e9f); hi = V3(-1e9f); for (auto& p : P) { lo = vmin(lo, p); hi = vmax(hi, p); }
    lo -= V3(band + 2 * cs); hi += V3(band + 2 * cs);
    gx = int((hi.x - lo.x) / cs) + 1; gy = int((hi.y - lo.y) / cs) + 1; gz = int((hi.z - lo.z) / cs) + 1;
    cells.assign(size_t(gx) * gy * gz, {});
    for (uint32_t t = 0; t < T.size() / 3; t++) {
      V3 a = P[T[t * 3]], b = P[T[t * 3 + 1]], c = P[T[t * 3 + 2]];
      V3 mn = vmin(a, vmin(b, c)) - V3(band), mx = vmax(a, vmax(b, c)) + V3(band);
      int i0 = int((mn.x - lo.x) / cs), j0 = int((mn.y - lo.y) / cs), k0 = int((mn.z - lo.z) / cs);
      int i1 = int((mx.x - lo.x) / cs), j1 = int((mx.y - lo.y) / cs), k1 = int((mx.z - lo.z) / cs);
      for (int k = k0; k <= k1; k++) for (int j = j0; j <= j1; j++) for (int i = i0; i <= i1; i++) cells[(size_t(k) * gy + j) * gx + i].push_back(t);
    }
    // 플러드필: 경계에서 밴드가 아닌 셀을 따라 퍼지면 밖
    inside.assign(cells.size(), -1);
    std::vector<int> st; auto id = [&](int i, int j, int k) { return (k * gy + j) * gx + i; };
    for (int k = 0; k < gz; k++) for (int j = 0; j < gy; j++) for (int i = 0; i < gx; i++) {
      if (!cells[id(i, j, k)].empty()) inside[id(i, j, k)] = 0;
      else if (i == 0 || j == 0 || k == 0 || i == gx - 1 || j == gy - 1 || k == gz - 1) { inside[id(i, j, k)] = 1; st.push_back(id(i, j, k)); }
    }
    while (!st.empty()) { int c = st.back(); st.pop_back(); int i = c % gx, j = (c / gx) % gy, k = c / (gx * gy);
      const int D[6][3] = {{1, 0, 0}, {-1, 0, 0}, {0, 1, 0}, {0, -1, 0}, {0, 0, 1}, {0, 0, -1}};
      for (auto& d : D) { int a = i + d[0], b = j + d[1], e = k + d[2]; if (a < 0 || b < 0 || e < 0 || a >= gx || b >= gy || e >= gz) continue;
        int n = id(a, b, e); if (inside[n] == -1) { inside[n] = 1; st.push_back(n); } } }
  }
  Q query(const V3& p) const {
    Q q{band, UINT32_MAX, 0, 0, 0};
    int i = int(std::floor((p.x - lo.x) / cs)), j = int(std::floor((p.y - lo.y) / cs)), k = int(std::floor((p.z - lo.z) / cs));
    if (i < 0 || j < 0 || k < 0 || i >= gx || j >= gy || k >= gz) { q.d = band + 0.01f; return q; }
    size_t c = (size_t(k) * gy + j) * gx + i;
    if (inside[c] != 0) { q.d = inside[c] * band; return q; }
    float best = 1e9f; V3 bq; for (uint32_t t : cells[c]) { float u, v, w; V3 x = closestTri(p, P[T[t * 3]], P[T[t * 3 + 1]], P[T[t * 3 + 2]], u, v, w);
      float d2 = dot(x - p, x - p); if (d2 < best) { best = d2; bq = x; q.tri = t; q.u = u; q.v = v; q.w = w; } }
    if (q.tri == UINT32_MAX) { q.d = band; return q; }
    V3 n = N[T[q.tri * 3]] * q.u + N[T[q.tri * 3 + 1]] * q.v + N[T[q.tri * 3 + 2]] * q.w;
    float d = std::sqrt(best); q.d = dot(p - bq, n) >= 0 ? d : -d; return q;
  }
};

inline MeshSDF loadHead(const std::string& file) {
  std::string s = readFile(file); MeshSDF m;
  auto pos = jsonArray(s, "pos"), uv = jsonArray(s, "uv"), col = jsonArray(s, "col"), idx = jsonArray(s, "idx");
  for (size_t i = 0; i < pos.size(); i += 3) m.P.push_back(V3(pos[i], pos[i + 1], pos[i + 2]));
  for (size_t i = 0; i < uv.size(); i += 2) m.UV.push_back({float(uv[i]), float(uv[i + 1])});
  for (size_t i = 0; i < col.size(); i += 3) m.C.push_back(srgb2lin(V3(col[i], col[i + 1], col[i + 2])));
  for (auto v : idx) m.T.push_back(uint32_t(v));
  m.faceTris = int(jsonArray(s, "faceTris")[0]);
  m.build(); return m;
}
