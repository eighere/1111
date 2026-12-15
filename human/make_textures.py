"""Fictional Korean subway-car signage textures (PIL): ad posters, route map, door LED text, priority-seat sticker.
All brands/text are invented (no real company branding)."""
import os, random, math
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import config as C

OUT = os.path.join(C.BUILD, "tex"); os.makedirs(OUT, exist_ok=True)
FB = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
if not os.path.exists(FB):
    FB = "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc"
F = lambda s: ImageFont.truetype(FB, s, index=1)  # KR face in the collection
random.seed(7)

def grad(w, h, c0, c1):
    im = Image.new("RGB", (w, h)); d = ImageDraw.Draw(im)
    for y in range(h):
        t = y / h; d.line([(0, y), (w, y)], fill=tuple(int(c0[i] * (1 - t) + c1[i] * t) for i in range(3)))
    return im

POSTERS = [
    ((24, 70, 140), (80, 160, 220), "여름 세일", "최대 50% 할인", "하늘몰 · 7월 31일까지", (255, 255, 255)),
    ((250, 236, 214), (240, 200, 160), "하루 한 잔의 여유", "새벽커피 신메뉴 출시", "전국 매장에서 만나요", (60, 40, 30)),
    ((20, 120, 90), (120, 200, 160), "바른 자세 바른 척추", "튼튼정형외과", "02-000-0000 · 역 3번 출구", (255, 255, 255)),
    ((235, 235, 240), (200, 205, 215), "안전한 지하철 이용", "출입문에 기대지 마세요", "승객 여러분의 협조 부탁드립니다", (30, 40, 80)),
    ((120, 30, 60), (220, 90, 120), "토익 900 보장반", "한빛어학원", "수강 문의 1600-0000", (255, 240, 240)),
    ((30, 30, 34), (70, 70, 80), "가을 신상 컬렉션", "MONO STUDIO", "온라인 단독 15% 쿠폰", (240, 220, 180)),
]

for i, (c0, c1, h1, h2, h3, fg) in enumerate(POSTERS):
    W, H = 1100, 330
    im = grad(W, H, c0, c1); d = ImageDraw.Draw(im)
    # simple graphic: circles / bars
    for k in range(4):
        r = random.randint(40, 140); x = random.randint(650, 1050); y = random.randint(-40, 330)
        d.ellipse([x - r, y - r, x + r, y + r], fill=tuple(min(255, int(c * 1.15) + 10) for c in c1))
    d.text((50, 40), h1, font=F(88), fill=fg)
    d.text((54, 160), h2, font=F(54), fill=fg)
    d.text((56, 250), h3, font=F(30), fill=fg)
    im = im.filter(ImageFilter.GaussianBlur(0.6))
    im.save(os.path.join(OUT, f"ad_{i}.png"))

# route map strip (line-2-like green loop unrolled) with station names
W, H = 1800, 240
im = Image.new("RGB", (W, H), (245, 245, 242)); d = ImageDraw.Draw(im)
d.rectangle([0, 0, W, 34], fill=(40, 150, 70)); d.text((20, 2), "2호선  순환선", font=F(24), fill=(255, 255, 255))
d.line([(60, 140), (W - 60, 140)], fill=(40, 150, 70), width=14)
names = ["시청", "을지로입구", "을지로3가", "동대문", "신당", "상왕십리", "왕십리", "한양대", "뚝섬", "성수", "건대입구", "구의", "강변", "잠실나루", "잠실", "삼성", "선릉", "역삼", "강남"]
for k, n in enumerate(names):
    x = 60 + k * (W - 120) / (len(names) - 1)
    d.ellipse([x - 12, 128, x + 12, 152], fill=(255, 255, 255), outline=(40, 150, 70), width=5)
    d.text((x - 9 * len(n), 168 if k % 2 else 64), n, font=F(26), fill=(30, 30, 30))
im.save(os.path.join(OUT, "routemap.png"))

# door LED display (amber dot-matrix look)
W, H = 900, 110
im = Image.new("RGB", (W, H), (8, 6, 4)); d = ImageDraw.Draw(im)
d.text((30, 12), "이번 역은  강남  Gangnam", font=F(62), fill=(255, 150, 30))
im = im.resize((W // 4, H // 4), Image.NEAREST).resize((W, H), Image.NEAREST)
im.save(os.path.join(OUT, "dest_led.png"))

# priority / pregnant-seat sticker
W, H = 420, 140
im = Image.new("RGB", (W, H), (236, 120, 150)); d = ImageDraw.Draw(im)
d.text((26, 18), "임산부 배려석", font=F(54), fill=(255, 255, 255))
d.text((28, 92), "미래를 위한 배려", font=F(28), fill=(255, 235, 240))
im.save(os.path.join(OUT, "sticker_p.png"))
print("textures ->", OUT)
