"""원본 사진에서 인물을 오려낸다 (배경 제거 → 알파 PNG, 여백 자르기)."""
import sys
from PIL import Image
from rembg import remove, new_session

src, out = 'assets/src/', 'assets/'
sess = new_session(sys.argv[1] if len(sys.argv) > 1 else 'isnet-general-use')
sheet = Image.open(src + 'sheet.jpg').convert('RGB')
W, H = sheet.size
jobs = {
    'front': sheet.crop((0, 0, int(W * 0.333), H)),
    'back': sheet.crop((int(W * 0.334), 0, int(W * 0.666), H)),
    'pose': Image.open(src + 'stage_pose.jpg').convert('RGB'),
    'smile': Image.open(src + 'stage_smile.jpg').convert('RGB'),
}
for name, im in jobs.items():
    cut = remove(im, session=sess, post_process_mask=True)
    bbox = cut.getchannel('A').point(lambda a: 255 if a > 20 else 0).getbbox()
    cut = cut.crop(bbox)
    cut.save(out + f'{name}.png')
    print(name, cut.size)
