// 실사 렌더러 진입점
//   ./realrender <out.png> <shot: full|face|half|hand> <W> <H> <spp> [assetDir]
#define STB_IMAGE_IMPLEMENTATION
#define STB_IMAGE_WRITE_IMPLEMENTATION
#include <stb/stb_image.h>
#include <stb/stb_image_write.h>
#include "render.h"
#include "garments.h"
#include <chrono>

static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }

// 화보 포즈: 체중을 오른다리에, 골반 살짝 기울이고, 고개는 살짝 갸웃
static void setPose(Skeleton& sk) {
  for (auto& q : sk.local) q = Quat();
  sk.local[B_HIPS] = Quat::euler(0.0f, 0.12f, -0.035f);
  sk.local[B_SPINE] = Quat::euler(0.02f, -0.05f, 0.03f);
  sk.local[B_CHEST] = Quat::euler(-0.02f, -0.06f, 0.02f);
  sk.local[B_NECK] = Quat::euler(0.04f, -0.04f, -0.02f);
  sk.local[B_HEAD] = Quat::euler(0.03f, 0.05f, 0.07f);
  // 팔: 몸 쪽으로 모으고 팔꿈치를 살짝 굽힘
  sk.local[B_ARML] = Quat::euler(0.05f, 0.0f, -0.1f); sk.local[B_ELBL] = Quat::euler(-0.35f, 0.0f, 0.0f); sk.local[B_WRL] = Quat::euler(0.05f, -0.4f, 0.05f);
  sk.local[B_ARMR] = Quat::euler(0.08f, 0.0f, 0.06f); sk.local[B_ELBR] = Quat::euler(-0.2f, 0.0f, 0.0f); sk.local[B_WRR] = Quat::euler(0.0f, 0.4f, -0.05f);
  // 다리: 왼다리를 살짝 앞·안쪽으로 (콘트라포스토)
  sk.local[B_THL] = Quat::euler(-0.1f, 0.0f, -0.02f); sk.local[B_KNL] = Quat::euler(0.2f, 0.0f, 0.0f); sk.local[B_ANL] = Quat::euler(-0.1f, 0.15f, 0.0f);
  sk.local[B_THR] = Quat::euler(0.02f, -0.12f, 0.035f); sk.local[B_KNR] = Quat::euler(0.0f, 0.0f, 0.0f); sk.local[B_ANR] = Quat::euler(0.0f, -0.1f, -0.035f);
  sk.update();
  // 서 있는 발이 바닥에 닿게 루트 높이 보정
  float low = 1e9f; for (int a : {B_ANL, B_ANR}) low = std::min(low, sk.pos(a).y);
  sk.rootPos = V3(0, 0.107f - low, 0); sk.update();
}

static Texture loadFace(const std::string& f, Scene& S, const MeshSDF& head) {
  int w, h, c; unsigned char* d = stbi_load(f.c_str(), &w, &h, &c, 3); Texture t; if (!d) { fprintf(stderr, "no face texture %s\n", f.c_str()); return t; }
  t.w = w; t.h = h; t.px.resize(w * h); for (int i = 0; i < w * h; i++) t.px[i] = srgb2lin(V3(d[i * 3], d[i * 3 + 1], d[i * 3 + 2]) / 255.f); stbi_image_free(d);
  // 부분 디라이팅: 큰 반경으로 흐린 휘도로 나눈다
  std::vector<float> Y(w * h), tmp(w * h); for (int i = 0; i < w * h; i++) Y[i] = luminance(t.px[i]);
  int R = w / 28; for (int pass = 0; pass < 3; pass++) {
    for (int y = 0; y < h; y++) { float s = 0; int n = 0; for (int x = -R; x < w + R; x++) { if (x + R < w) { s += Y[y * w + x + R]; n++; } if (x - R - 1 >= 0) { s -= Y[y * w + x - R - 1]; n--; } if (x >= 0 && x < w) tmp[y * w + x] = s / std::max(1, n); } }
    for (int x = 0; x < w; x++) { float s = 0; int n = 0; for (int y = -R; y < h + R; y++) { if (y + R < h) { s += tmp[(y + R) * w + x]; n++; } if (y - R - 1 >= 0) { s -= tmp[(y - R - 1) * w + x]; n--; } if (y >= 0 && y < h) Y[y * w + x] = s / std::max(1, n); } } }
  auto uvOf = [&](int lmIdx) { return head.UV[lmIdx]; };
  float mean = 0; { V2 a = uvOf(50), b = uvOf(280); for (V2 u : {a, b}) mean += Y[int((1 - u.v) * (h - 1)) * w + int(u.u * (w - 1))]; mean /= 2; }
  for (int i = 0; i < w * h; i++) { float sh = Y[i] / std::max(1e-4f, mean); t.px[i] = t.px[i] / (0.45f + 0.55f * clampf(sh, 0.25f, 2.0f)); }
  // 볼 색을 목표 피부 알베도로 정규화
  V3 cheek(0); { for (int lm : {50, 280, 205, 425}) cheek += t.sample(uvOf(lm).u, uvOf(lm).v); cheek = cheek / 4.f; }
  V3 scale = S.skinAlbedo / vmax(cheek, V3(1e-3f)); for (auto& p : t.px) p = vmin(p * scale, V3(0.95f));
  fprintf(stderr, "  face: cheek(lin) %.3f %.3f %.3f -> scale %.2f %.2f %.2f\n", cheek.x, cheek.y, cheek.z, scale.x, scale.y, scale.z);
  // 눈/입술 다각형
  const int eL[] = {33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246};
  const int eR[] = {263, 249, 390, 373, 374, 380, 381, 382, 362, 398, 384, 385, 386, 387, 388, 466};
  const int lip[] = {61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185};
  std::vector<V2> a, b, l; for (int i : eL) a.push_back(uvOf(i)); for (int i : eR) b.push_back(uvOf(i)); for (int i : lip) l.push_back(uvOf(i));
  S.eyePoly = {a, b}; S.lipPoly = {l};
  return t;
}

static Mesh cyclorama() {
  Mesh m; const int NX = 40, NS = 120; float x0 = -6, x1 = 6;
  // 경로: 바닥 (z=6 → -2.2), 반지름 1.2 곡면, 벽 (y → 6)
  std::vector<V3> path; std::vector<V3> nrm;
  for (int i = 0; i < NS; i++) { float s = i / float(NS - 1) * 14.f; V3 p, n;
    float a = 8.2f, arc = PI / 2 * 1.2f;
    if (s < a) { p = V3(0, 0, 6 - s); n = V3(0, 1, 0); }
    else if (s < a + arc) { float t = (s - a) / 1.2f; p = V3(0, 1.2f - 1.2f * std::cos(t), -2.2f - 1.2f * std::sin(t)); n = V3(0, std::cos(t), std::sin(t)); }
    else { p = V3(0, 1.2f + (s - a - arc), -3.4f); n = V3(0, 0, 1); }
    path.push_back(p); nrm.push_back(n); }
  for (int i = 0; i < NS; i++) for (int j = 0; j <= NX; j++) { float x = x0 + (x1 - x0) * j / NX; m.p.push_back(V3(x, path[i].y, path[i].z)); m.n.push_back(nrm[i]); m.tag.push_back(100); m.col.push_back(V3(1)); m.uv.push_back({}); }
  for (int i = 0; i < NS - 1; i++) for (int j = 0; j < NX; j++) { uint32_t a = i * (NX + 1) + j, b = a + 1, c = a + NX + 1, d = c + 1; m.tri.insert(m.tri.end(), {a, c, b, b, c, d}); }
  return m;
}
static RectLight softbox(V3 c, V3 target, float w, float h, V3 Le) {
  V3 n = normalize(target - c); V3 r = normalize(cross(n, V3(0, 1, 0))); V3 u = cross(r, n);
  V3 U = r * w, Vv = u * h; if (dot(cross(U, Vv), n) < 0) U = -U; return {c - U * 0.5f - Vv * 0.5f, U, Vv, Le};
}

int main(int argc, char** argv) {
  std::string out = argc > 1 ? argv[1] : "out.png", shot = argc > 2 ? argv[2] : "full";
  int W = argc > 3 ? atoi(argv[3]) : 960, H = argc > 4 ? atoi(argv[4]) : 540, spp = argc > 5 ? atoi(argv[5]) : 16;
  std::string assets = argc > 6 ? argv[6] : "../stage/assets";
  double t0 = now();
  Character C; C.load(assets); setPose(C.sk);
  fprintf(stderr, "character loaded (%zu prims) %.1fs\n", C.prims.size(), now() - t0);
  Scene S; S.face = loadFace(assets + "/face_tex.jpg", S, C.head);
  // 두피 정점 색도 같은 스케일로 (텍스처 경계 샘플이므로)
  { V3 sc = S.skinAlbedo / rgb8(228, 192, 176); for (auto& c : C.head.C) c = vmin(c * sc * 0.92f, V3(0.9f)); }

  bool closeup = shot != "full";
  auto box = [&](int b, V3 lo, V3 hi) { return std::pair<V3, V3>(C.sk.pos(b) + lo, C.sk.pos(b) + hi); };
  // ---- 메시 ----
  { BodySDF f(C); V3 lo(1e9f), hi(-1e9f); for (int b = 0; b < B_COUNT; b++) { lo = vmin(lo, C.sk.pos(b)); hi = vmax(hi, C.sk.pos(b)); }
    S.addMesh(surfaceNets(f, lo - V3(0.16f), hi + V3(0.16f), closeup ? 0.0016f : 0.002f), true); }
  { HeadSDF f(C); auto bx = box(B_HEAD, V3(-0.13f, -0.17f, -0.14f), V3(0.13f, 0.22f, 0.16f)); S.addMesh(surfaceNets(f, bx.first, bx.second, 0.0009f), true); }
  for (int s = 0; s < 2; s++) { int w = s ? B_WRR : B_WRL; auto bx = box(w, V3(-0.13f), V3(0.13f));
    HandSDF f(C, s); S.addMesh(surfaceNets(f, bx.first, bx.second, 0.0006f), true);
    GloveSDF g(C, s); S.addMesh(surfaceNets(g, bx.first, bx.second, 0.0006f), false);
    int an = s ? B_ANR : B_ANL; auto bb = box(an, V3(-0.1f, -0.14f, -0.12f), V3(0.1f, 0.15f, 0.25f)); BootSDF bt(C, s); S.addMesh(surfaceNets(bt, bb.first, bb.second, 0.0012f), false); }
  { TopSDF f(C); V3 lo(1e9f), hi(-1e9f); for (int b : {B_SPINE, B_CHEST, B_NECK, B_ARML, B_ELBL, B_WRL, B_ARMR, B_ELBR, B_WRR}) { lo = vmin(lo, C.sk.pos(b)); hi = vmax(hi, C.sk.pos(b)); }
    S.addMesh(surfaceNets(f, lo - V3(0.16f), hi + V3(0.16f), closeup ? 0.0014f : 0.0018f), false); }
  { SkirtSDF f(C); auto bx = box(B_HIPS, V3(-0.36f, -0.25f, -0.34f), V3(0.36f, 0.14f, 0.34f)); S.addMesh(surfaceNets(f, bx.first, bx.second, 0.0013f, 2.5f), false); }
  { BeltSDF f(C); auto bx = box(B_HIPS, V3(-0.22f, 0.02f, -0.2f), V3(0.22f, 0.13f, 0.22f)); S.addMesh(surfaceNets(f, bx.first, bx.second, 0.0008f), false); }
  { SockSDF f(C); V3 lo = vmin(C.sk.pos(B_ANL), C.sk.pos(B_ANR)) - V3(0.12f, 0.05f, 0.12f), hi = vmax(C.sk.pos(B_KNL), C.sk.pos(B_KNR)) + V3(0.12f, 0.0f, 0.12f);
    S.addMesh(surfaceNets(f, lo, hi, 0.0012f), false); }
  fprintf(stderr, "meshes %.1fs\n", now() - t0);
  // ---- 머리카락 ----
  HairSet hs = buildHair(C); S.addHair(hs, C.sk); fprintf(stderr, "hair %.1fs\n", now() - t0);
  // ---- 목걸이 2줄 (상의 표면 위) ----
  { TopSDF top(C); std::vector<std::vector<V3>> curves;
    for (int k = 0; k < 2; k++) { std::vector<V3> c; float drop = k ? 0.115f : 0.075f;
      for (int i = 0; i <= 64; i++) { float a = 2 * PI * i / 64.f; float fr = 0.5f + 0.5f * std::cos(a);
        V3 b(std::sin(a) * 0.072f, 1.43f - drop * std::pow(fr, 2.2f), -0.02f + std::cos(a) * 0.075f + 0.03f * fr);
        V3 p = C.sk.toPose(B_CHEST, b);
        for (int it = 0; it < 12; it++) { float d = top.d(p); if (std::fabs(d - 0.0012f) < 2e-4f) break; p -= top.grad(p) * (d - 0.0012f); }
        c.push_back(p); }
      curves.push_back(c); }
    S.addMetalCurves(curves, 0.0008f); }
  // ---- 스튜디오 ----
  S.addMesh(cyclorama(), false);
  V3 chest = C.sk.pos(B_CHEST), headP = C.sk.pos(B_HEAD) + V3(0, 0.08f, 0);
  S.addLight(softbox(V3(-1.7f, 2.5f, 2.3f), chest + V3(0, 0.2f, 0), 1.3f, 1.7f, V3(5.2f, 5.0f, 4.7f)));   // 키 (왼쪽 위 앞)
  S.addLight(softbox(V3(2.4f, 1.5f, 2.8f), chest, 2.0f, 2.2f, V3(0.75f, 0.78f, 0.82f)));                 // 필
  S.addLight(softbox(V3(-2.6f, 1.9f, -1.4f), chest, 0.4f, 2.0f, V3(10.f, 10.2f, 11.f)), false);                   // 림 왼쪽
  S.addLight(softbox(V3(2.6f, 2.0f, -1.3f), chest, 0.4f, 2.0f, V3(9.f, 9.2f, 10.f)), false);                     // 림 오른쪽
  S.addLight(softbox(V3(0, 4.5f, -1.0f), V3(0, 0, -3.0f), 3.0f, 1.2f, V3(1.6f)));                         // 배경 위
  S.envTop = V3(0.025f); S.envBot = V3(0.01f);
  S.commit(); fprintf(stderr, "scene committed %.1fs\n", now() - t0);
  // ---- 카메라 ----
  Camera cam;
  if (shot == "face") { V3 f = C.sk.toPose(B_HEAD, C.sk.bind[B_HEAD] + V3(0, 0.07f, 0.08f)); cam.pos = f + V3(0.12f, 0.03f, 0.62f); cam.look = f; cam.fovY = 24; cam.aperture = 0.006f; cam.focus = length(cam.pos - f) - 0.03f; }
  else if (shot == "half") { cam.pos = V3(0.15f, 1.35f, 1.9f); cam.look = V3(0, 1.3f, 0); cam.fovY = 30; cam.aperture = 0.008f; cam.focus = length(cam.pos - cam.look) - 0.05f; }
  else if (shot == "hand") { V3 w = C.sk.pos(B_WRL); cam.pos = w + V3(0.25f, 0.02f, 0.3f); cam.look = w + V3(0, -0.06f, 0); cam.fovY = 22; }
  else if (shot == "back") { cam.pos = V3(0.6f, 1.2f, -3.2f); cam.look = V3(0, 0.88f, 0); cam.fovY = 30; }
  else { cam.pos = V3(0.25f, 1.0f, 4.3f); cam.look = V3(0, 0.88f, 0); cam.fovY = 27; cam.aperture = 0.01f; cam.focus = length(cam.pos - chest); }
  Renderer R(S, cam, W, H); std::vector<V3> col, alb, nrm;
  R.render(spp, col, alb, nrm); fprintf(stderr, "render %.1fs\n", now() - t0);
  denoise(col, alb, nrm, W, H);
  std::vector<uint8_t> img; tonemap(col, W, H, 1.7f, img); stbi_write_png(out.c_str(), W, H, 3, img.data(), W * 3);
  fprintf(stderr, "wrote %s  total %.1fs\n", out.c_str(), now() - t0);
}
