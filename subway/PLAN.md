# PLAN — 지하철 통로 보행 5초 영상 (bpy + FFmpeg)

| # | 단계 | 통과 기준 |
|---|------|-----------|
| 1 | 환경 탐색 | blender/bpy, ffmpeg, ffprobe, python3 경로 확보, 로컬 venv만 사용 |
| 2 | 입력 분석 | assets/subject.jpg 확인 (glb/fbx 없음 → 경로 B) |
| 3 | prep_subject.py | build/subject_cutout.png 투명 PNG, 흰 테두리 없음 |
| 4 | subway_geo.py | 좌석·봉·손잡이·선반·문·창·바닥 전부 3D 메쉬 |
| 5 | materials_lighting.py | 스테인리스/반광 바닥/발광 패널, 회색 단색 재질 없음 |
| 6 | animate_render.py | 120f@24fps, 인물 전진+바운스, 카메라 후진 트래킹, DOF, AgX |
| 7 | audio_mix.py | build/subway_sfx.wav 5.0s, output_final.mp4 mux |
| 8 | QA 라운드 1·2 | qa_sheet.png 육안 검수, 길이 5.0±0.1s, volumedetect: max<0dB, mean>-90dB |
| 9 | 완료 | DONE.flag |
