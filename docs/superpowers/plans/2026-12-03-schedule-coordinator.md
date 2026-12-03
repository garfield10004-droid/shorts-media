# 업로드 시간표 조율 봇 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 모든 업로드 예약 시각을 한곳에 모으고, 서로 60분 안에 겹치면 CI가 실패하게 한다.

**Architecture:** `pipeline/schedule_check.py`가 `.github/workflows/*.yml`의 cron(UTC)을 정규식으로 읽어 KST 요일·시각으로 환산하고, `data/schedule.json`의 외부 항목(PC 등)과 합쳐 주(週) 단위 원형 거리로 간격을 검사한다. PyYAML 같은 새 의존성은 쓰지 않는다.

**Tech Stack:** Python 표준 라이브러리(re, json, argparse, dataclasses), pytest, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-03-schedule-coordinator-design.md`

## Global Constraints

- 최소 간격 기본값 60분(`data/schedule.json`의 `min_gap_minutes`, CLI `--min-gap`으로 덮어쓰기).
- 시각은 모두 KST, 요일은 파이썬 기준 월=0…일=6.
- 기존 워크플로 예약(10시 월·수·금 / 12 / 16 / 18 / 21시 KST)은 옮기지 않는다. 오늘 기준 겹침 없음이 테스트로 고정된다.
- `check-tokens`는 업로드하지 않으므로 등록부 `uploads: false`로 제외한다.
- 새 의존성 추가 금지(`requirements.txt` 변경 없음).
- 테스트 실행: `python -m pytest -q tests`

## Review Focus

- 자정 걸침: UTC 23:30 → KST 다음 날 08:30, 요일도 하루 밀려야 한다 (Task 1 테스트).
- 주 경계: 일요일 23:30과 월요일 00:10은 40분 차이로 겹침으로 잡혀야 한다 (Task 1 테스트).
- 지원하지 않는 cron(`*/15`, `?` 등)은 조용히 넘어가지 말고 어떤 파일의 어떤 줄인지 밝히며 실패해야 한다 (Task 1 테스트).
- PC 항목의 `time_kst`가 null이면 크래시 없이 경고만 낸다 (Task 2 테스트).
- 등록부 JSON이 깨졌거나 없으면 이해 가능한 오류로 실패한다 (Task 2 테스트).

---

### Task 1: 환산·겹침 검사·빈 시각 제안 모듈

**Files:**
- Create: `pipeline/schedule_check.py`
- Test: `tests/test_schedule_check.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class Slot: name: str; minute: int; days: frozenset[int]` (`minute`=KST 하루 중 분, 0~1439)
  - `parse_cron(expr: str, name: str) -> Slot` — 분·시는 숫자, 요일은 `*`/목록/범위(GitHub 기준 0=일)만 지원. 그 외는 `ValueError`(메시지에 `name`과 `expr` 포함). UTC→KST(+9시간), 자정을 넘으면 요일도 +1.
  - `find_conflicts(slots: list[Slot], min_gap: int = 60) -> list[tuple[str, str, int]]` — 서로 다른 슬롯 쌍의 (이름A, 이름B, 간격분). 주 단위(10080분) 원형 거리로 계산하고 `min_gap` 미만만 반환.
  - `suggest(slots: list[Slot], count: int = 3) -> list[str]` — 5분 간격 후보 중, 7일 어느 요일에 넣어도 기존 슬롯과의 최소 거리가 가장 큰 순서대로 `"HH:MM"` KST.

- [ ] **Step 1: 실패하는 테스트 작성** (`tests/test_schedule_check.py`)
  - `test_parse_cron_converts_utc_to_kst`: `parse_cron("0 3 * * *","daily")` → `minute == 12*60`, `days == frozenset(range(7))`.
  - `test_parse_cron_weekdays_mapped`: `parse_cron("0 1 * * 1,3,5","blog")` → `minute == 600`, `days == {0,2,4}`.
  - `test_parse_cron_midnight_shift`: `parse_cron("30 23 * * 1","x")` → `minute == 8*60+30`, `days == {1}`(화).
  - `test_parse_cron_unsupported_raises`: `"*/15 * * * *"`에서 `ValueError`, 메시지에 이름과 식 포함.
  - `test_find_conflicts_detects_close_slots`: 12:00 daily와 12:30 daily → 간격 30의 충돌 1건.
  - `test_find_conflicts_ok_at_exact_gap`: 12:00과 13:00 → 충돌 없음.
  - `test_find_conflicts_week_wrap`: 일요일 23:30 슬롯과 월요일 00:10 슬롯 → 간격 40.
  - `test_find_conflicts_same_slot_not_self_conflict`: 슬롯 하나만 있으면 빈 리스트.
  - `test_suggest_avoids_existing`: 12시·18시 슬롯이 있을 때 첫 제안이 12:00·18:00에서 각각 120분 이상 떨어진 시각.

- [ ] **Step 2: 실행해 실패 확인** — `python -m pytest tests/test_schedule_check.py -q` → ImportError/FAIL.
- [ ] **Step 3: `pipeline/schedule_check.py`에 위 4개 인터페이스 구현.** 슬롯을 `(요일*1440+분)` 주간 시점으로 펼쳐 쌍별 원형 거리 비교. GitHub cron 요일은 0=일이므로 `(d-1) % 7`로 월=0 변환.
- [ ] **Step 4: 통과 확인** — 같은 명령 → 모두 PASS.
- [ ] **Step 5: 커밋** — `git add pipeline/schedule_check.py tests/test_schedule_check.py && git commit -m "feat: 업로드 시각 환산·겹침 검사"`

---

### Task 2: 등록부·워크플로 로딩·CLI

**Files:**
- Create: `data/schedule.json`
- Modify: `pipeline/schedule_check.py`
- Test: `tests/test_schedule_check.py`

**Interfaces:**
- Consumes: `Slot`, `parse_cron`, `find_conflicts`, `suggest` (Task 1).
- Produces:
  - `load_workflow_slots(workflows_dir: str) -> list[Slot]` — `*.yml`에서 `^\s*-\s*cron:\s*"([^"]+)"` 줄마다 `parse_cron(식, 파일명 stem)`. 한 파일에 cron이 여러 개면 이름은 `stem#1`, `stem#2` 식으로 구분한다.
  - `load_registry(path: str) -> dict` — 파일이 없거나 JSON이 깨지면 `SystemExit`(메시지에 경로 포함).
  - `collect_slots(workflows_dir: str, registry: dict) -> tuple[list[Slot], list[str]]` — 워크플로 슬롯(등록부에서 `uploads: false`로 지정된 이름은 제외) + 등록부의 외부 항목(`days`는 `"*"` 또는 월=0 정수 목록, `time_kst`는 `"HH:MM"`). `time_kst`가 null인 항목은 슬롯에서 빼고 경고 문자열 목록으로 반환. 이름 매칭은 `stem` 또는 `stem#N`의 stem 기준.
  - `main(argv: list[str] | None = None) -> int` — `--min-gap N`, `--suggest`, `--workflows DIR`(기본 `.github/workflows`), `--registry PATH`(기본 `data/schedule.json`). 충돌이 있으면 한 줄씩 출력하고 1 반환, 없으면 0. 경고는 항상 출력(종료 코드에 영향 없음). `--suggest`면 제안 시각을 출력하고 0.
- `data/schedule.json` 초기 내용: `min_gap_minutes: 60`, `entries`에 `{"name":"check-tokens","owner":"workflow","uploads":false}`와 `{"name":"pc-automation","owner":"pc","days":"*","time_kst":null,"note":"PC 자동화의 실제 업로드 시각을 알면 채울 것"}`.

- [ ] **Step 1: 실패하는 테스트 작성** (`tmp_path`에 가짜 워크플로·등록부 생성)
  - `test_load_workflow_slots_reads_all_crons`: 두 개의 cron을 가진 yml → 슬롯 2개.
  - `test_collect_excludes_non_upload_workflow`: `uploads:false` 항목의 워크플로는 슬롯에 없음.
  - `test_null_time_gives_warning_not_crash`: `time_kst: null` → 경고 1건, 슬롯 목록에는 없음.
  - `test_main_returns_1_on_conflict` / `test_main_returns_0_when_clear`: 가짜 워크플로로 종료 코드 확인.
  - `test_load_registry_bad_json_exits`: 깨진 JSON → `SystemExit`.
  - `test_repo_schedule_has_no_conflicts`: 실제 저장소 기본 경로로 `main([])` → 0 (오늘 예약이 안 겹침을 고정).
- [ ] **Step 2: 실행해 실패 확인.**
- [ ] **Step 3: 위 인터페이스 구현 및 `data/schedule.json` 작성.** `python -m pipeline.schedule_check`로 실행되도록 `if __name__ == "__main__": raise SystemExit(main())` 추가.
- [ ] **Step 4: 통과 확인** — `python -m pytest -q tests` (기존 테스트 포함 전부 PASS), 그리고 `python -m pipeline.schedule_check --suggest`가 제안 시각을 출력하는지 확인.
- [ ] **Step 5: 커밋** — `git add data/schedule.json pipeline/schedule_check.py tests/test_schedule_check.py && git commit -m "feat: 업로드 등록부와 검사 CLI"`

---

### Task 3: CI 연결과 세션 규칙

**Files:**
- Create: `.github/workflows/schedule-check.yml`
- Modify: `CLAUDE.md` (규칙 섹션에 한 줄)

**Interfaces:**
- Consumes: `python -m pipeline.schedule_check` (Task 2, 충돌 시 종료 코드 1).

- [ ] **Step 1: 워크플로 작성.** 이름 `schedule-check`, 트리거는 `push`/`pull_request`에서 paths `.github/workflows/**`, `data/schedule.json`, `pipeline/schedule_check.py`, 그리고 `workflow_dispatch`. `permissions: contents: read`, `actions/checkout@v4` + `actions/setup-python@v5`(3.11) 후 `python -m pipeline.schedule_check` 실행. 이 워크플로 자체는 cron이 없으므로 `concurrency: media-push` 그룹에 넣지 않는다(저장소에 쓰지 않음).
- [ ] **Step 2: `CLAUDE.md`의 "## 규칙"에 추가:** "업로드 예약(워크플로 cron·PC 자동화)을 추가·변경하기 전에 `python -m pipeline.schedule_check --suggest`로 빈 시각을 확인하고 `data/schedule.json`에 적는다. 서로 60분 안에 겹치면 CI(`schedule-check`)가 실패한다."
- [ ] **Step 3: 로컬 검증** — `python -c "import yaml"` 없이도 되도록 YAML 문법은 `python - <<<` 대신 `git diff`로 육안 확인하고, `python -m pytest -q tests`가 PASS인지 다시 확인.
- [ ] **Step 4: 커밋 및 푸시** — `git add .github/workflows/schedule-check.yml CLAUDE.md && git commit -m "ci: 업로드 시각 겹침 검사 워크플로와 세션 규칙"`. 테스트 통과 후 CLAUDE.md의 상시 허락에 따라 main에 push(일반 push, force 금지). 푸시 뒤 Actions에서 `schedule-check`가 초록인지 `gh api repos/garfield10004-droid/shorts-media/actions/runs?per_page=3`로 확인.
