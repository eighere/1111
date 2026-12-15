# 태양계 한 바퀴 — 코드로 지은 3D 공간을 카메라로 촬영한 영상

GPT-6 Astra가 영상을 만든다고 알려진 방식을 그대로 따라 했습니다.
1. 3D 공간을 코드로 짓습니다 (`scene.js`, three.js). 태양, 8개 행성, 달, 소행성대, 별 배경까지 모두 절차적으로 생성합니다. 텍스처도 노이즈로 직접 만듭니다.
2. 공간 안에 카메라를 두고 경로를 코드로 짭니다. 공간이 실제로 존재하기 때문에 카메라가 어디로 움직여도 장면이 성립합니다.
3. 렌더러(`render.mjs`)가 시간 t마다 `renderAt(t)`를 호출합니다. 결정론적으로 그린 프레임을 ffmpeg로 인코딩합니다.
4. 배경음도 코드로 작곡합니다 (`music.py`).
5. 스틸 컷으로 검수하고, 고친 뒤 최종 렌더합니다.

## 실행
```bash
npm install
node render.mjs --stills 10,28,58            # 검수용 스틸 → stills/
node render.mjs --out video_noaudio.mp4       # 전체 렌더 (1920x1080, 30fps, 78초)
python3 music.py music.wav
ffmpeg -i video_noaudio.mp4 -i music.wav -c:v copy -c:a aac -b:a 192k -shortest solar_system_tour.mp4
```
브라우저에서 `index.html?preview` 를 열면 실시간으로 미리 볼 수 있습니다 (로컬 서버 필요).
