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

## DANCE: 코드로 모델링한 캐릭터가 무대에서 춤추는 영상 (`dance.html`)
첨부 사진은 3D 모델을 만드는 재료로 썼습니다.
- `character.js`: 캐릭터 모델과 리그
  - 몸: 단면 로프트와 팔다리 튜브를 하나의 스키닝 메시로 만듭니다.
  - 의상: 파란 스티치 크롭티, 하늘색 커프스 소매, 주름 스커트, 그로밋 벨트, 체인, 목걸이, 양말, 워커입니다.
  - 머리카락: 두개골을 따라 흘러내리는 가닥 리본으로 단발과 앞머리를 만듭니다.
  - 얼굴: 인물 사진을 평면 투영합니다.
  - 뼈대: 16개 뼈. 팔과 다리는 2본 IK로 움직이고, 머리카락과 스커트에는 스프링 2차 모션과 허벅지 충돌이 들어갑니다.
- `choreo.js`: 100 BPM, 80박 안무. 키프레임에 바디웨이브, 힙롤, 스웨이, 쉬미 레이어를 더합니다. 피벗 턴과 캣워크에서 발은 바닥에 고정됩니다.
- `dance.js`: 무대, 실제 조명(키, 필, 림, 그림자), 박자에 맞춘 카메라 샷 목록
- `dance_music.py`: 100 BPM D단조 R&B/트랩 트랙
- `model.html`: 모델 검수 페이지 (정면, 측면, 후면, 얼굴, 포즈)
```bash
node render.mjs --page dance.html --out dance_noaudio.mp4
python3 dance_music.py dance_music.wav
ffmpeg -i dance_noaudio.mp4 -i dance_music.wav -c:v copy -c:a aac -b:a 192k -shortest dance_idol.mp4
```

## 얼굴·손·머리카락 재구축 (v2)

- `landmarks.html` — 브라우저(로컬 headless Chromium)에서 MediaPipe Face Landmarker로 `assets/portrait.png`의 478개 랜드마크를 뽑는다 (사진은 외부로 전송되지 않음).
  모델: `assets/mp/face_landmarker.task` (storage.googleapis.com), 삼각형: `assets/mp/canonical.obj` (google-ai-edge/mediapipe의 canonical_face_model.obj).
- `build_head.py` — 랜드마크를 정면 자세로 회전 보정해 얼굴 메시(UV = 사진 픽셀)를 만들고, 얼굴 외곽선 36점에서 뒤통수까지 쓸어 두개골을 붙인다(정점 공유로 이음매 없음) → `assets/head.json`, `assets/face_tex.jpg`.
- `parts.js` — 머리 메시, 마디 손가락·손톱·핑거리스 장갑 손, 덩어리 카드 머리카락 + 시스루 앞머리(이마 표면 레이캐스트) + 두피 캡, 피부 셰이더(랩 라이팅 산란 + 모공 노멀).
