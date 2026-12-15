"""Assemble build/qa/*.png into build/qa_sheet.png (3x3 grid with labels)."""
import os, sys
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C
d = os.path.join(C.BUILD, "qa")
names = ["f0001", "f0030", "f0060", "f0090", "f0120", "qa_side", "qa_overhead", "qa_feet"]
ims = [(n, Image.open(os.path.join(d, n + ".png")).convert("RGB")) for n in names if os.path.exists(os.path.join(d, n + ".png"))]
w, h = ims[0][1].size
sheet = Image.new("RGB", (w * 3, h * 3), (20, 20, 20))
for i, (n, im) in enumerate(ims):
    x, y = (i % 3) * w, (i // 3) * h
    sheet.paste(im.resize((w, h)), (x, y))
    ImageDraw.Draw(sheet).text((x + 6, y + 4), n, fill=(255, 255, 0))
sheet.save(os.path.join(C.BUILD, "qa_sheet.png"))
print("qa_sheet", sheet.size)
