# shorts-media 인수인계 (새 세션은 이것부터 읽기)

사용자는 한국어로 소통한다. 목표: 쇼츠·블로그를 **제작+등록까지 자동화**해 유입과 수익(쿠팡 파트너스)을 얻는 것. 사용자 개입은 최소로.

## 구성 (GitHub Actions, main 브랜치에서만 예약 실행)
| 워크플로 | 일정(KST) | 하는 일 |
|---|---|---|
| `daily.yml` (daily-shorts) | 13:30시 (18·21시는 12/14 업로드 간격 규칙으로 끔) | 트렌드 웹툰 쇼츠 → YouTube |
| `travel.yml` (travel-shorts) | 16시 | 쿠팡 여행 상품 검색 → 웹툰 쇼츠 → YouTube → `shop/` 상품 모음 갱신 |
| `blog.yml` (blogger-post) | 월·수·금 10시 | 영어 여행 블로그 "Korea On My List"(Blogger) 글 + Pixabay 대표 이미지 |
| `check-tokens.yml` (토큰 관리봇) | 매일 06:30 (실제 7시 반쯤) | YT/BLOG/TikTok/인스타 토큰 + Claude API 크레딧(작은 시험 호출) 점검 → `data/token_status.json` 저장. 실패해도 빨간 X 안 냄(매일 실패 메일 방지). 08:52 채팅 알림 루틴(메인 채팅의 "토큰 점검 알림")이 `alert`가 true인 날만 알림(새 문제, 또는 같은 문제 3일마다) |

- 진입점: `run.py` (`--slot N`, `--travel`, `--dry`, `--no-upload`), 블로그는 `python -m pipeline.blog`.
- 주요 모듈: `pipeline/{script,comic,coupang,travel,shop,upload,blog,blogimage,checktokens}.py`
- 데이터: `data/travel_{queue,done,keywords}.json`, `data/shop.json` → `shop/index.html`
- 공개 페이지(GitHub Pages, main 루트): https://garfield10004-droid.github.io/shorts-media/ , 상품 모음 `/shop/`, 개인정보처리방침 `/privacy.html`(OAuth 동의 화면용)
- 테스트: `python -m pytest -q tests`
- **제미나이에게 바로 묻기 (2026-12-19, 지니 결정)**: 제미나이는 드라이브 대신 API로 바로 부른다 → `python tools/ask_gemini.py "질문"` (`--file`, `--image`, `--title`, `--check`). 키는 환경 변수 `GEMINI_API_KEY`(무료 등급), 문답 기록은 `GEMINI_LOG_DIR`(드라이브 동기화 폴더면 미도리도 봄). 무료 등급 내용은 구글 개선에 쓰이므로 고객 개인정보는 보내지 않는다. 미도리(뮤즈)와는 계속 구글 드라이브 파일로 주고받는다. **PC 없이 쓰는 법(2026-12-20 연결 확인)**: 저장소 시크릿 `GEMINI_API_KEY`가 들어 있어 `ask-gemini` 워크플로를 손 실행(`gh api -X POST repos/garfield10004-droid/shorts-media/actions/workflows/ask-gemini.yml/dispatches -f ref=main -f "inputs[prompt]=질문"`)하고 실행 로그에서 답을 읽는다. 공개 저장소라 로그가 공개됨 → 고객 정보·비공개 계획 금지. API 제미나이는 앱 대화 기억·앱 구독 한도를 모르고, 영상·이미지 생성은 안 함(앱에서). 답에 상품 사실을 지어낼 수 있으니(예: 쿠션 사양) 검수 때 실제 상품 정보와 대조.
- **네이버 데이터랩(2026-12-20 연결)**: NAVER API Hub(네이버 클라우드) 키를 시크릿 `NAVER_CLIENT_ID`/`NAVER_CLIENT_SECRET`에 넣음. 검색어 트렌드 동작 확인, 쇼핑인사이트는 API Hub 앱에서 활성화 필요(12/20 기준 401 "활성화되어 있지 않습니다"). 손 실행: `gh api -X POST repos/garfield10004-droid/shorts-media/actions/workflows/naver-datalab-check.yml/dispatches -f ref=main -f "inputs[keywords]=구두 운동화"` (비우면 연결 점검) → 실행 로그에서 상대값 요약을 읽음. 코드 `pipeline/naver_datalab.py`(API Hub 실패 시 옛 openapi.naver.com 자동 재시도). 값은 기간 최고점=100인 상대값. 월요일 키워드 분석에 사용.
- **미리 쓴 대본(API 크레딧 없이 운영)**: 매일 아침 Claude 루틴(구독 사용량)이 `python -m pipeline.ready prompt daily|travel` 지시문대로 `data/ready/YYYY-MM-DD-{daily,travel}.json`(한국 날짜)을 쓰고 `python -m pipeline.ready check FILE` 통과 후 main 에 push. 봇은 파일이 있으면 API 대신 쓰고(`pipeline/ready.py`), 없거나 형식이 틀리면 기존처럼 API. 업로드까지 끝나야 `data/ready/used/`로 옮김. 여행은 대본의 `item_id`가 대기열 첫 상품과 같아야 쓰므로, 봇이 다음 상품을 `data/travel_queue.json`에 미리 담아 둔다. 블로그는 아직 API 방식(워크플로 꺼져 있음).

## 인증 (자주 막히는 곳)
- Google OAuth 클라이언트 "shorts-youtube"(GCP 프로젝트 korea-blog, ID 끝 `…9g1pgu`). 동의 화면은 **프로덕션 게시**(7일 만료 없음).
- YT_*와 BLOG_*는 **같은 클라이언트·같은 refresh token**(범위 youtube.upload + blogger, 블로그 주인 계정으로 발급).
- 토큰 재발급: OAuth Playground(⚙ 내 자격증명) → 두 범위 → "모두 선택" 체크 → **Exchange** 버튼 → 두 시크릿 모두 교체 → check-tokens 실행.
- `invalid_grant`=토큰 취소/만료. `insufficient scopes`=범위 체크 누락.
- 사용자에게 비밀값을 채팅에 붙여 넣으라고 하지 말 것. Playground 캡처는 왼쪽만.

## 규칙
- 업로드 예약(워크플로 cron·PC 자동화)을 추가·변경하기 전에 `python -m pipeline.schedule_check --suggest`로 빈 시각을 확인하고 `data/schedule.json`에 적는다. 서로 60분 안에 겹치면 CI(`schedule-check`)가 실패한다. PC 신발 업로드(약 12:10·19:40 KST)는 `pc-shoes-*`로 등록돼 있다(실제 시각이 바뀌면 고칠 것).
- 테스트 통과한 변경은 main에 바로 push 해도 됨(사용자 상시 허락). PR은 요청 시에만.
- `garfield10004-droid/shop-links`(신발 상품 페이지)와 PC의 신발 자동화는 **건드리지 않는다**(별도 PC 세션 담당).
- 상품 링크는 쿠팡 파트너스 추적 링크(수익 발생 지점). 대가성 문구 필수. 인포크링크는 쓰지 않음(자체 `shop/` 페이지가 대체).
- 업로드가 한 곳도 안 되면 exit 1(빨간 X)이고 상품은 완료 처리하지 않는다 — 이 동작 유지.

## 남은 일
- TikTok: 코드·워크플로 연결 완료(refresh token 자동 갱신). 개발자 앱 `garfield`(Sandbox 키로 로그인→업로드 시연 성공) **2026-12-03 심사 제출함(결과 대기)**. URL 접두사 `https://garfield10004-droid.github.io/shorts-media/` 소유 인증 완료(서명 파일 `tiktok*.txt`·`terms.html`·`privacy.html`이 사이트에 계속 있어야 함). 도구: `python -m pipeline.tiktok_auth url|exchange <code>`, `python -m pipeline.tiktok_post samples/demo.mp4`. 승인되면 ① Production 키로 토큰 재발급 ② 시크릿 `TIKTOK_CLIENT_KEY/SECRET/REFRESH_TOKEN` 등록 ③ 변수 `TIKTOK_PRIVACY=PUBLIC_TO_EVERYONE` ④ check-tokens 실행. 반려되면 사유를 보고 영상·설명 수정(대안: video.upload 초안 방식). 심사 전에는 계정을 비공개로 해야 업로드됨.
- ⚠ **main 덮어쓰기 사고**: 작성자 `garfield10004-droid`가 `video YYYY-MM-DD_HHMM` 커밋(부모 없음, mp4 1개)으로 main을 통째로 갈아엎는 일이 반복됨(11/30, 12/1, 12/2, 12/3 두 번). 그러면 코드·워크플로·공개 페이지가 사라진다. 출처는 사용자 PC의 자동화(작성자가 사용자 계정, 시각대 +0900, 루트에 `.nojekyll`+mp4만 올림)로 추정되며 이 저장소 코드(`run.py`는 shorts-bot 이름으로 `videos/`에만 push)는 아님. 12/3 13:03Z에 규칙 세트 "mail 보호"(force push·삭제 금지, 우회 없음)가 main에 걸려 이후 덮어쓰기는 막힘 — PC 자동화는 push 가 거부되므로 그 PC 쪽 대상 저장소 설정을 고쳐야 함(루트의 `2026-*_00*.mp4` 4개는 사고 잔재). 복구는 force 없이 현재 main 위에 일반 커밋으로 파일을 되살리는 방식(12/3 두 번 수행).
- Instagram: 코드 준비 완료(2026-12-07). 토큰 하나면 됨: 형식 자동 판별(graph.instagram.com 먼저, 안 되면 페북 방식으로 연결 페이지의 인스타 계정 탐색, `IG_USER_ID` 선택). 12/7 사용자가 IGAA 아닌 토큰으로 등록(계정 jongil.lee.794). check-tokens 가 매일 연장·남은 일수 점검. 시험: `instagram-test` 워크플로(publish 비우면 점검만). 영상은 `videos/`(Pages) 공개 URL로 넘김. 사용자 시크릿 등록 대기.
- 블로그 `BLOG_DRAFT=true` 해제 여부, `YT_PRIVACY` 공개 설정은 사용자 결정.
- 채널에 신발·여행·웹툰이 섞여 있음 → 장기 성장 관점에서 분리 검토.
