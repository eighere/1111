// 기본 수학: 벡터, 쿼터니언, 행렬, 난수
#pragma once
#include <cmath>
#include <cstdint>
#include <algorithm>

constexpr float PI = 3.14159265358979f;
struct V3 {
  float x = 0, y = 0, z = 0;
  V3() {}
  V3(float a) : x(a), y(a), z(a) {}
  V3(float a, float b, float c) : x(a), y(b), z(c) {}
  V3 operator+(const V3& o) const { return {x + o.x, y + o.y, z + o.z}; }
  V3 operator-(const V3& o) const { return {x - o.x, y - o.y, z - o.z}; }
  V3 operator*(const V3& o) const { return {x * o.x, y * o.y, z * o.z}; }
  V3 operator/(const V3& o) const { return {x / o.x, y / o.y, z / o.z}; }
  V3 operator*(float s) const { return {x * s, y * s, z * s}; }
  V3 operator/(float s) const { return {x / s, y / s, z / s}; }
  V3 operator-() const { return {-x, -y, -z}; }
  V3& operator+=(const V3& o) { x += o.x; y += o.y; z += o.z; return *this; }
  V3& operator-=(const V3& o) { x -= o.x; y -= o.y; z -= o.z; return *this; }
  V3& operator*=(const V3& o) { x *= o.x; y *= o.y; z *= o.z; return *this; }
  V3& operator*=(float s) { x *= s; y *= s; z *= s; return *this; }
  float operator[](int i) const { return i == 0 ? x : i == 1 ? y : z; }
  float& operator[](int i) { return i == 0 ? x : i == 1 ? y : z; }
};
inline V3 operator*(float s, const V3& v) { return v * s; }
inline float dot(const V3& a, const V3& b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
inline V3 cross(const V3& a, const V3& b) { return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x}; }
inline float length(const V3& a) { return std::sqrt(dot(a, a)); }
inline V3 normalize(const V3& a) { float l = length(a); return l > 0 ? a / l : V3(0, 1, 0); }
inline V3 vmin(const V3& a, const V3& b) { return {std::min(a.x, b.x), std::min(a.y, b.y), std::min(a.z, b.z)}; }
inline V3 vmax(const V3& a, const V3& b) { return {std::max(a.x, b.x), std::max(a.y, b.y), std::max(a.z, b.z)}; }
inline V3 vabs(const V3& a) { return {std::fabs(a.x), std::fabs(a.y), std::fabs(a.z)}; }
inline V3 lerp(const V3& a, const V3& b, float t) { return a + (b - a) * t; }
inline V3 vexp(const V3& a) { return {std::exp(a.x), std::exp(a.y), std::exp(a.z)}; }
inline float maxc(const V3& a) { return std::max(a.x, std::max(a.y, a.z)); }
inline float avgc(const V3& a) { return (a.x + a.y + a.z) / 3.f; }
inline float luminance(const V3& a) { return 0.2126f * a.x + 0.7152f * a.y + 0.0722f * a.z; }
inline float clampf(float x, float a, float b) { return std::min(b, std::max(a, x)); }
inline float sstep(float a, float b, float x) { float t = clampf((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); }
inline float mixf(float a, float b, float t) { return a + (b - a) * t; }
inline V3 srgb2lin(V3 c) { auto f = [](float v) { return v <= 0.04045f ? v / 12.92f : std::pow((v + 0.055f) / 1.055f, 2.4f); }; return {f(c.x), f(c.y), f(c.z)}; }
inline V3 rgb8(int r, int g, int b) { return srgb2lin(V3(r, g, b) / 255.f); }

struct Quat {
  float w = 1, x = 0, y = 0, z = 0;
  static Quat axisAngle(V3 a, float ang) { a = normalize(a); float s = std::sin(ang / 2); return {std::cos(ang / 2), a.x * s, a.y * s, a.z * s}; }
  // 오일러 YXZ (three.js와 같은 순서)
  static Quat euler(float ex, float ey, float ez) { return axisAngle({0, 1, 0}, ey) * axisAngle({1, 0, 0}, ex) * axisAngle({0, 0, 1}, ez); }
  Quat operator*(const Quat& q) const {
    return {w * q.w - x * q.x - y * q.y - z * q.z, w * q.x + x * q.w + y * q.z - z * q.y, w * q.y - x * q.z + y * q.w + z * q.x, w * q.z + x * q.y - y * q.x + z * q.w};
  }
  Quat conj() const { return {w, -x, -y, -z}; }
  V3 rot(const V3& v) const { V3 u(x, y, z); V3 t = cross(u, v) * 2.f; return v + t * w + cross(u, t); }
  static Quat fromTo(V3 a, V3 b) {
    a = normalize(a); b = normalize(b); float d = dot(a, b);
    if (d < -0.9999f) { V3 ax = std::fabs(a.x) < 0.9f ? cross(a, {1, 0, 0}) : cross(a, {0, 1, 0}); return axisAngle(ax, PI); }
    V3 c = cross(a, b); Quat q{1 + d, c.x, c.y, c.z}; float n = std::sqrt(q.w * q.w + q.x * q.x + q.y * q.y + q.z * q.z); return {q.w / n, q.x / n, q.y / n, q.z / n};
  }
};
struct Xf { // 강체 변환
  Quat q; V3 t;
  V3 apply(const V3& p) const { return q.rot(p) + t; }
  V3 dir(const V3& d) const { return q.rot(d); }
  Xf inv() const { Quat c = q.conj(); return {c, c.rot(-t)}; }
  Xf operator*(const Xf& o) const { return {q * o.q, q.rot(o.t) + t}; }
};

// 빠른 난수 (PCG)
struct RNG {
  uint64_t s, inc;
  RNG(uint64_t seed = 1, uint64_t seq = 1) : s(0), inc((seq << 1u) | 1u) { next(); s += seed; next(); }
  uint32_t next() { uint64_t o = s; s = o * 6364136223846793005ULL + inc; uint32_t x = ((o >> 18u) ^ o) >> 27u; uint32_t r = o >> 59u; return (x >> r) | (x << ((-r) & 31)); }
  float f() { return (next() >> 8) * (1.f / 16777216.f); }
};
inline void onb(const V3& n, V3& t, V3& b) { // 직교 기저
  float s = n.z >= 0 ? 1.f : -1.f; float a = -1.f / (s + n.z); float bb = n.x * n.y * a;
  t = {1 + s * n.x * n.x * a, s * bb, -s * n.x}; b = {bb, s + n.y * n.y * a, -n.y};
}
// 해시 기반 3D 노이즈 (값 노이즈 + fbm)
inline float hash3(int x, int y, int z) { uint32_t h = x * 374761393u + y * 668265263u + z * 2147483647u; h = (h ^ (h >> 13)) * 1274126177u; return ((h ^ (h >> 16)) & 0xffffff) / float(0xffffff); }
inline float vnoise(V3 p) {
  int ix = (int)std::floor(p.x), iy = (int)std::floor(p.y), iz = (int)std::floor(p.z); float fx = p.x - ix, fy = p.y - iy, fz = p.z - iz;
  auto s = [](float t) { return t * t * (3 - 2 * t); }; fx = s(fx); fy = s(fy); fz = s(fz);
  float r = 0;
  for (int k = 0; k < 8; k++) { int a = k & 1, b = (k >> 1) & 1, c = k >> 2; r += hash3(ix + a, iy + b, iz + c) * (a ? fx : 1 - fx) * (b ? fy : 1 - fy) * (c ? fz : 1 - fz); }
  return r * 2 - 1;
}
inline float fbm(V3 p, int oct = 4) { float s = 0, a = 0.5f; for (int i = 0; i < oct; i++) { s += a * vnoise(p); p = p * 2.03f + V3(17.1f, 3.7f, 9.3f); a *= 0.5f; } return s; }
