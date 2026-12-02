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

## 인스타그램 수집 (내 PC 에서 실행)
    pip install -r requirements.txt && playwright install chromium
    python -m shorts ig-login        # 열린 창에서 직접 로그인 -> 세션 저장
    # data/channel.json:  {"ig_accounts": ["living_plus_xxx", ...]}
    python -m shorts --ig --limit 2  # 계정별 댓글 많은 릴스 수집 -> 구조 분석 -> 새 에피소드 제작
약관상 계정 제한 위험이 있으니 느린 간격/소량으로. 클라우드 IP 는 인스타가 막으므로 로컬 실행 전용.
응답 JSON 파싱은 실제 인스타 화면 기준으로 아직 검증하지 못했다 (구조가 바뀌면 `instagram.py` 수정 필요).

`data/channel.json` 으로 니치·제품·판매링크 지정. 이미 만든 레퍼런스는 `data/state.json` 으로 건너뜀.
`.github/workflows/daily.yml` 이 매일 07:00(KST) 자동 실행 (Secrets: YOUTUBE_API_KEY, GEMINI_API_KEY).
업로드(YouTube/IG/TikTok)는 `metadata.json` 까지 생성하며 직접 업로드 단계는 아직 없음.
