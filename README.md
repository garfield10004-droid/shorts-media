# shorts-media — 쇼츠 자동 제작 파이프라인

영상 속 워크플로(레퍼런스 수집 → 구조 분석/기획 → 제작 → 완료 체크)를 자동화.
셀렉츠/어사이드 대신: YouTube API + Gemini + pollinations + edge-tts + ffmpeg.
레퍼런스의 **구조만** 참고하고 내용은 새로 만든다(원본 복제 X). 판매/제휴 링크에는 `광고` 표기.

## 사용
    pip install -r requirements.txt   # ffmpeg, 한글 폰트(fonts-nanum) 필요
    export YOUTUBE_API_KEY=... GEMINI_API_KEY=...
    python -m shorts --plan-only              # 전날 상위 5개 수집 + 기획서만
    python -m shorts --limit 2                # 2편 완성 (output/날짜/ID/final.mp4)
    python -m shorts --refs refs.csv          # 인스타/틱톡 등 직접 모은 레퍼런스(id,title,views,comments,url)

`data/channel.json` 으로 니치·제품·판매링크 지정. 이미 만든 레퍼런스는 `data/state.json` 으로 건너뜀.
`.github/workflows/daily.yml` 이 매일 07:00(KST) 자동 실행 (Secrets: YOUTUBE_API_KEY, GEMINI_API_KEY).
업로드(YouTube/IG/TikTok)는 `metadata.json` 까지 생성하며 직접 업로드 단계는 아직 없음.
