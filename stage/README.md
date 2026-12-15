# STAGE — 코드로 지은 무대에 캐릭터 컷아웃을 세우고 카메라로 촬영한 영상

`../solar`와 같은 방식입니다. 무대를 코드로 짓고, 그 안에 카메라를 두어 촬영합니다.
- `cutout.py`: 원본 사진에서 인물을 오려냅니다 (rembg, isnet-general-use). 결과는 `assets/*.png`에 저장됩니다.
- `scene.js`: 무대를 짓습니다. 반사 바닥, 쉐브론 LED 월, 트러스, 무빙 라이트 빔, 헤이즈, 파티클이 들어가고 캐릭터 컷아웃 카드를 세웁니다.
  카드는 항상 카메라를 향하고, 360° 턴어라운드 구간에서는 카메라가 측면을 지날 때 앞/뒤 사진이 바뀝니다. 바뀌는 순간은 플래시로 가립니다.
- `music.py`: 120 BPM 트랙을 만듭니다. 8초(4마디) 단위 섹션이 영상의 컷과 조명에 맞습니다.
- `render.mjs`: 프레임 렌더러 → ffmpeg

원본 사진과 컷아웃(`assets/`)은 저장소에 올리지 않았습니다. `assets/src/`에 `sheet.jpg`, `stage_pose.jpg`, `stage_smile.jpg`, `portrait.webp`를 넣고 `python3 cutout.py`를 실행하세요.
```bash
npm install && python3 cutout.py
node render.mjs --out video_noaudio.mp4
python3 music.py music.wav
ffmpeg -i video_noaudio.mp4 -i music.wav -c:v copy -c:a aac -b:a 192k -shortest stage_teaser.mp4
```
