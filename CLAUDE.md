# shorts-media 인수인계 (새 세션은 이것부터 읽기)

사용자는 한국어로 소통한다. 목표: 쇼츠·블로그를 **제작+등록까지 자동화**해 유입과 수익(쿠팡 파트너스)을 얻는 것. 사용자 개입은 최소로.

## 구성 (GitHub Actions, main 브랜치에서만 예약 실행)
| 워크플로 | 일정(KST) | 하는 일 |
|---|---|---|
| `daily.yml` (daily-shorts) | 12/18/21시 | 트렌드 웹툰 쇼츠 → YouTube |
| `travel.yml` (travel-shorts) | 16시 | 쿠팡 여행 상품 검색 → 웹툰 쇼츠 → YouTube → `shop/` 상품 모음 갱신 |
| `blog.yml` (blogger-post) | 월·수·금 10시 | 영어 여행 블로그 "Korea On My List"(Blogger) 글 + Pixabay 대표 이미지 |
| `check-tokens.yml` | 매일 08:30 | YT/BLOG refresh token 생존·권한 점검(실패 시 메일) |

- 진입점: `run.py` (`--slot N`, `--travel`, `--dry`, `--no-upload`), 블로그는 `python -m pipeline.blog`.
- 주요 모듈: `pipeline/{script,comic,coupang,travel,shop,upload,blog,blogimage,checktokens}.py`
- 데이터: `data/travel_{queue,done,keywords}.json`, `data/shop.json` → `shop/index.html`
- 공개 페이지(GitHub Pages, main 루트): https://garfield10004-droid.github.io/shorts-media/ , 상품 모음 `/shop/`, 개인정보처리방침 `/privacy.html`(OAuth 동의 화면용)
- 테스트: `python -m pytest -q tests`

## 인증 (자주 막히는 곳)
- Google OAuth 클라이언트 "shorts-youtube"(GCP 프로젝트 korea-blog, ID 끝 `…9g1pgu`). 동의 화면은 **프로덕션 게시**(7일 만료 없음).
- YT_*와 BLOG_*는 **같은 클라이언트·같은 refresh token**(범위 youtube.upload + blogger, 블로그 주인 계정으로 발급).
- 토큰 재발급: OAuth Playground(⚙ 내 자격증명) → 두 범위 → "모두 선택" 체크 → **Exchange** 버튼 → 두 시크릿 모두 교체 → check-tokens 실행.
- `invalid_grant`=토큰 취소/만료. `insufficient scopes`=범위 체크 누락.
- 사용자에게 비밀값을 채팅에 붙여 넣으라고 하지 말 것. Playground 캡처는 왼쪽만.

## 규칙
- 테스트 통과한 변경은 main에 바로 push 해도 됨(사용자 상시 허락). PR은 요청 시에만.
- `garfield10004-droid/shop-links`(신발 상품 페이지)와 PC의 신발 자동화는 **건드리지 않는다**(별도 PC 세션 담당).
- 상품 링크는 쿠팡 파트너스 추적 링크(수익 발생 지점). 대가성 문구 필수. 인포크링크는 쓰지 않음(자체 `shop/` 페이지가 대체).
- 업로드가 한 곳도 안 되면 exit 1(빨간 X)이고 상품은 완료 처리하지 않는다 — 이 동작 유지.

## 남은 일
- TikTok: 코드·워크플로 연결 완료(refresh token 자동 갱신, `pipeline/tiktok_auth.py`). 시크릿 `TIKTOK_CLIENT_KEY/SECRET/REFRESH_TOKEN` 등록 + 앱 심사 통과 후 변수 `TIKTOK_PRIVACY=PUBLIC_TO_EVERYONE` 필요.
- Instagram 업로드 연결(시크릿 미설정).
- 블로그 `BLOG_DRAFT=true` 해제 여부, `YT_PRIVACY` 공개 설정은 사용자 결정.
- 채널에 신발·여행·웹툰이 섞여 있음 → 장기 성장 관점에서 분리 검토.
