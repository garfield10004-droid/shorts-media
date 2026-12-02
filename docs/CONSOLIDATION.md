# 브랜치 통합 기록 (2026-11-30)

통합 브랜치 `claude/consolidated-shorts` = main + 아래 내용. main에는 아직 머지하지 않음.

| 위치 | 출처 브랜치 | 내용 |
|---|---|---|
| `pipeline/`, `run.py` 등 | `claude/anime-content-daily-analysis-2actqt` | 스톡 영상 배경, 후보 3개 대본, 슬롯 2 허락 클립 풀 연결 (`pipeline/pool.py`) |
| `pipeline/illust.py`, `meme.py`, `imagegen.py`, `samples/` | `claude/zealous-goodall-5cj09n` (xiaohongshu 브랜치 포함) | 일러스트/썰 스타일 렌더러, 무료 이미지 생성, 샘플 영상 |
| `permission-clips/` | `claude/tiktok-video-analysis-generation-v0qh8c` | 허락 기반 클립 도구: DM 템플릿, tracker.py, build_episode.py |
| `landing/` | `claude/tiktok-video-9fjyka` | Cloudflare Pages 랜딩 + Workers 클릭 추적 |
| `docs/episode-drafts/` | `claude/china-product-sourcing-vw2rgi` | 생활문제 에피소드 5편 초안과 상세 대본 |

## 합치지 않은 것
- `claude/youtube-tiktok-trend-analysis-odkgtq`: main의 파이프라인(#3, #4)이 이미 이를 대체한 더 새로운 버전이라 제외.
- 루트의 `*.mp4` 테스트 영상.

## 주의
- `permission-clips/clips/`, `permission-clips/permissions/proof/`는 원작자 파일·DM 캡처라 .gitignore로 제외됨. 공개 저장소에 올리지 말 것.
- 원본 브랜치는 삭제하지 않았음.
