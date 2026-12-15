// SDF → 삼각형 메시 (희소 Surface Nets). 블록 단위로 표면 근처만 평가하고, 정점은 SDF 그래디언트로 표면에 투영한다.
#pragma once
#include "vec.h"
#include <vector>
#include <unordered_map>
#include <functional>
#include <array>
#include <cstdio>
#include <omp.h>

struct V2 { float u = 0, v = 0; };
struct Mesh {
  std::vector<V3> p, n, col; std::vector<V2> uv; std::vector<int> tag; std::vector<uint32_t> tri;
  size_t verts() const { return p.size(); }
  void append(const Mesh& m) { uint32_t b = p.size(); p.insert(p.end(), m.p.begin(), m.p.end()); n.insert(n.end(), m.n.begin(), m.n.end());
    col.insert(col.end(), m.col.begin(), m.col.end()); uv.insert(uv.end(), m.uv.begin(), m.uv.end()); tag.insert(tag.end(), m.tag.begin(), m.tag.end());
    for (auto t : m.tri) tri.push_back(t + b); }
};

struct VertInfo { int tag = 0; V3 col = V3(1); V2 uv; };
struct SDF {
  virtual float d(const V3& p) const = 0;
  virtual VertInfo info(const V3& p) const { return {}; }
  V3 grad(const V3& p, float e = 2.5e-4f) const {
    return normalize(V3(d(p + V3(e, 0, 0)) - d(p - V3(e, 0, 0)), d(p + V3(0, e, 0)) - d(p - V3(0, e, 0)), d(p + V3(0, 0, e)) - d(p - V3(0, 0, e))));
  }
  virtual ~SDF() {}
};

inline Mesh surfaceNets(const SDF& f, V3 lo, V3 hi, float h, float safety = 1.8f, bool verbose = true) {
  const int B = 8;
  int nx = (int)std::ceil((hi.x - lo.x) / h), ny = (int)std::ceil((hi.y - lo.y) / h), nz = (int)std::ceil((hi.z - lo.z) / h);
  int bx = (nx + B - 1) / B, by = (ny + B - 1) / B, bz = (nz + B - 1) / B;
  auto key = [](int i, int j, int k) -> uint64_t { return (uint64_t(i + 1) << 42) | (uint64_t(j + 1) << 21) | uint64_t(k + 1); };
  auto corner = [&](int i, int j, int k) { return lo + V3(i * h, j * h, k * h); };
  float halfDiag = h * B * 0.8660254f;
  // 1) 활성 블록에서 부호가 바뀌는 간선 → 쿼드 (셀 4개)
  std::vector<std::vector<std::array<uint64_t, 4>>> quadsT(omp_get_max_threads());
  int nb = bx * by * bz;
  #pragma omp parallel for schedule(dynamic, 4)
  for (int b = 0; b < nb; b++) {
    int ib = b % bx, jb = (b / bx) % by, kb = b / (bx * by);
    V3 c = corner(ib * B, jb * B, kb * B) + V3(h * B / 2);
    if (std::fabs(f.d(c)) > halfDiag * safety) continue;
    const int S = B + 1; float val[S * S * S];
    for (int k = 0; k < S; k++) for (int j = 0; j < S; j++) for (int i = 0; i < S; i++) val[(k * S + j) * S + i] = f.d(corner(ib * B + i, jb * B + j, kb * B + k));
    auto& Q = quadsT[omp_get_thread_num()];
    for (int k = 0; k < B; k++) for (int j = 0; j < B; j++) for (int i = 0; i < B; i++) {
      int gi = ib * B + i, gj = jb * B + j, gk = kb * B + k;
      if (gi >= nx || gj >= ny || gk >= nz) continue;
      float v0 = val[(k * S + j) * S + i];
      for (int a = 0; a < 3; a++) {
        int di = a == 0, dj = a == 1, dk = a == 2;
        float v1 = val[((k + dk) * S + j + dj) * S + i + di];
        if ((v0 < 0) == (v1 < 0)) continue;
        std::array<uint64_t, 4> q;
        if (a == 0) q = {key(gi, gj - 1, gk - 1), key(gi, gj, gk - 1), key(gi, gj, gk), key(gi, gj - 1, gk)};
        else if (a == 1) q = {key(gi - 1, gj, gk - 1), key(gi - 1, gj, gk), key(gi, gj, gk), key(gi, gj, gk - 1)};
        else q = {key(gi - 1, gj - 1, gk), key(gi, gj - 1, gk), key(gi, gj, gk), key(gi - 1, gj, gk)};
        if (v0 > 0) std::swap(q[1], q[3]);
        Q.push_back(q);
      }
    }
  }
  std::vector<std::array<uint64_t, 4>> quads; for (auto& q : quadsT) quads.insert(quads.end(), q.begin(), q.end());
  // 2) 필요한 셀마다 정점
  std::unordered_map<uint64_t, uint32_t> vid; vid.reserve(quads.size());
  std::vector<uint64_t> cells;
  for (auto& q : quads) for (auto c : q) if (vid.emplace(c, (uint32_t)cells.size()).second) cells.push_back(c);
  Mesh m; m.p.resize(cells.size()); m.n.resize(cells.size()); m.col.resize(cells.size()); m.uv.resize(cells.size()); m.tag.resize(cells.size());
  #pragma omp parallel for schedule(dynamic, 256)
  for (size_t ci = 0; ci < cells.size(); ci++) {
    uint64_t c = cells[ci]; int i = int((c >> 42) & 0x1fffff) - 1, j = int((c >> 21) & 0x1fffff) - 1, k = int(c & 0x1fffff) - 1;
    float v[8]; V3 cp[8];
    for (int t = 0; t < 8; t++) { cp[t] = corner(i + (t & 1), j + ((t >> 1) & 1), k + (t >> 2)); v[t] = f.d(cp[t]); }
    static const int E[12][2] = {{0, 1}, {2, 3}, {4, 5}, {6, 7}, {0, 2}, {1, 3}, {4, 6}, {5, 7}, {0, 4}, {1, 5}, {2, 6}, {3, 7}};
    V3 s(0); int n = 0;
    for (auto& e : E) { float a = v[e[0]], b = v[e[1]]; if ((a < 0) != (b < 0)) { float t = a / (a - b); s += lerp(cp[e[0]], cp[e[1]], t); n++; } }
    V3 p = n ? s / float(n) : corner(i, j, k) + V3(h / 2);
    for (int it = 0; it < 3; it++) { float dv = f.d(p); V3 g = f.grad(p); p -= g * dv; } // 표면 투영
    // 셀 밖으로 너무 나가지 않게
    V3 c0 = corner(i, j, k); p = vmax(c0 - V3(h * 0.5f), vmin(c0 + V3(h * 1.5f), p));
    m.p[ci] = p; m.n[ci] = f.grad(p);
    VertInfo vi = f.info(p); m.tag[ci] = vi.tag; m.col[ci] = vi.col; m.uv[ci] = vi.uv;
  }
  for (auto& q : quads) {
    uint32_t a = vid[q[0]], b = vid[q[1]], c = vid[q[2]], d = vid[q[3]];
    if (length(m.p[a] - m.p[c]) < length(m.p[b] - m.p[d])) { m.tri.insert(m.tri.end(), {a, b, c, a, c, d}); }
    else { m.tri.insert(m.tri.end(), {a, b, d, b, c, d}); }
  }
  if (verbose) fprintf(stderr, "  surfaceNets: grid %dx%dx%d h=%.1fmm -> %zu verts, %zu tris\n", nx, ny, nz, h * 1000, m.p.size(), m.tri.size() / 3);
  return m;
}
