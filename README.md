# shorts-media — 트렌드 기반 쇼츠 자동 제작·업로드

매일 1회(GitHub Actions) 아래를 자동 수행합니다.
1. YouTube 인기/어제/주간 조회수 상위 영상 조사 (`pipeline/research.py`)
2. Claude가 **오리지널** 에피소드 대본 작성 — 원본을 베끼지 않고 주제·분위기만 참고 (`pipeline/script.py`)
3. 쿠팡 파트너스 API로 에피소드 연관 상품 링크 생성 (`pipeline/coupang.py`)
4. 한국어 TTS + 자막 카드 → 1080x1920 세로 영상 (`pipeline/render.py`)
5. YouTube Shorts / TikTok / Instagram Reels 업로드 (`pipeline/upload.py`)

설명란에는 쿠팡 파트너스 **대가성 문구**가 자동 삽입됩니다.

## 필요한 GitHub Secrets (Settings → Secrets → Actions)
| 이름 | 용도 | 없으면 |
|---|---|---|
| `ANTHROPIC_API_KEY` | 대본 생성 | 실행 불가(필수) |
| `YOUTUBE_API_KEY` | 트렌드 조사 | 실행 불가(필수) |
| `YT_CLIENT_ID` `YT_CLIENT_SECRET` `YT_REFRESH_TOKEN` | 유튜브 업로드 | 유튜브만 건너뜀 |
| `TIKTOK_ACCESS_TOKEN` | 틱톡 업로드 (앱 심사 전엔 비공개 업로드) | 틱톡만 건너뜀 |
| `IG_USER_ID` `IG_ACCESS_TOKEN` | 인스타 릴스 (비즈니스 계정) | 인스타만 건너뜀 |
| `COUPANG_ACCESS_KEY` `COUPANG_SECRET_KEY` | 상품 검색·링크 | `COUPANG_FALLBACK_URL` 사용 |

인스타는 공개 URL이 필요해 영상을 `videos/`에 올립니다. Settings → Pages 에서 배포 브랜치를 지정하세요.
GitHub Actions의 스케줄은 **기본 브랜치**에서만 동작하므로 이 브랜치를 main에 머지해야 합니다.

## 로컬 점검
`python run.py --dry` (키 없이 샘플 대본 → 무음 영상 렌더)
