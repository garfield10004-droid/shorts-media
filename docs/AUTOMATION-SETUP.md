# 자동화 한 번만 설정하기 (이후엔 사람 개입 없음)

자동 실행은 GitHub Actions가 합니다. 아래 **한 번만** 해두면 이후엔 매일 알아서 돌아갑니다.

## 0. 기본 브랜치 반영 (필수)
GitHub Actions의 예약 실행은 **main 브랜치**에서만 동작합니다. 이 브랜치를 main에 머지해야 시작됩니다.

## 1. 실행 일정
| 워크플로 | 일정(KST) | 하는 일 |
|---|---|---|
| `daily.yml` | 12:00 / 18:00 / 21:00 | 트렌드 기반 웹툰 쇼츠 3편 (기존) |
| `travel.yml` | 16:00 | 여행 상품 쇼츠 1편 → YouTube/TikTok/Instagram + 쿠팡 링크 |
| `blog.yml` | 월·수·금 10:00 | Blogger 글 1편 자동 발행 (기존 글 제목과 겹치지 않게) |

## 2. 시크릿 (Settings → Secrets and variables → Actions)
| 이름 | 용도 | 비고 |
|---|---|---|
| `ANTHROPIC_API_KEY` | 대본/글 작성 | 필수 |
| `COUPANG_ACCESS_KEY`, `COUPANG_SECRET_KEY` | 상품 검색·링크 자동 생성 | 없으면 여행 상품은 `data/travel_queue.json`에 링크를 직접 넣어야 함 |
| `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` | YouTube 업로드 | 기존 설정 그대로 |
| `BLOGGER_BLOG_ID` | Blogger 블로그 ID | 블로그 관리 화면 주소의 `blogID=숫자` |
| `BLOG_CLIENT_ID`, `BLOG_CLIENT_SECRET`, `BLOG_REFRESH_TOKEN` | Blogger 발행 권한 | `python tools/get_blogger_token.py client_secret.json` 으로 1회 발급 (Google Cloud에서 Blogger API 사용 설정 + 데스크톱 OAuth 클라이언트) |

선택 변수(Variables): `BLOG_LANG`(기본 한국어), `BLOG_DRAFT=true`(발행하지 않고 초안으로만 저장), `BLOG_THEMES`(주제 힌트).

## 3. 여행 상품 넣는 법
- **자동**: 대기열(`data/travel_queue.json`)이 비면 `data/travel_keywords.json`의 키워드로 쿠팡 검색 → 새 상품 자동 선택.
- **직접 지정**(선택): `data/travel_queue.json`에 `{"id","name","price","points":[...],"link","partner":"coupang|naver"}` 추가. 네이버는 제휴 링크를 직접 발급해 넣어야 합니다(자동 발급 API 없음).
- 영상에는 상품 정보에 적힌 사실만 쓰도록 프롬프트가 제한합니다. 설명란에는 파트너스별 대가성 문구가 자동으로 들어갑니다.
