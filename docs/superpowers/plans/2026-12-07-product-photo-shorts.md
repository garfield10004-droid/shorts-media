# 상품 사진 슬라이드 쇼츠 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `products/<상품ID>/`의 사진과 `info.json`으로 약 20~25초 세로 쇼츠를 만들어 기존 업로드 흐름으로 올린다.

**Architecture:** 새 모듈 `pipeline/product.py`가 사진 찾기·템플릿 대본·영상 렌더를 맡고, `run.py`에 `--product <상품ID>` 모드를 추가해 기존 설명란·업로드·상품 모음 갱신 코드를 그대로 재사용한다. 대본은 LLM 없이 템플릿으로 만든다(키 없이 동작, 내 선택).

**Tech Stack:** Python, Pillow, ffmpeg/ffprobe, edge-tts(`pipeline/render.py`의 `_tts`, `_dur`, `_run`, `_font`, `_wrap`, `W`, `H` 재사용), pytest.

**Spec:** `docs/superpowers/specs/2026-12-07-product-photo-shorts-design.md`

## Global Constraints

- 영상 1080x1920, 약 20~25초(사진당 약 3초 + 도입 + 마무리), 30fps, H.264 + AAC.
- 하단 고정 문구: `이 영상은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.`
- 마지막 장면에 "설명란 링크" 안내.
- 쿠팡 페이지 접속·판매자 영상 사용 없음. 사진은 로컬 `products/<상품ID>/`만 읽는다.
- 업로드가 한 곳도 안 되면 exit 1이고 완료 처리하지 않는 기존 동작 유지.
- 사용자에게 비밀값을 채팅에 붙이라고 하지 말 것.

## Review Focus

- 사진 0장인 폴더: 영상을 만들지 말고 `::error::`로 폴더 경로를 알리고 exit 1.
- 사진이 7장 이상: 앞의 6장만 쓴다(길이 상한).
- 가로·세로 비율이 제각각이거나 투명 PNG·RGBA: 깨지지 않고 1080x1920에 맞춰 들어간다.
- `info.json`에 `price`가 없거나 `link`가 비어 있음: 가격 자막 생략, 링크 없이도 동작(설명란에는 링크 줄 없음).
- 상품명이 매우 길다: 자막이 화면 밖으로 나가지 않게 줄바꿈하고 최대 2줄로 자른다.
- `--dry`: TTS·업로드 없이 렌더와 설명란 출력까지만.

---

### Task 1: 사진 찾기와 템플릿 대본

**Files:**
- Create: `pipeline/product.py`
- Test: `tests/test_product.py`

**Interfaces:**
- Produces: `MAX_IMAGES = 6`; `load_item(pid: str, root="products") -> dict` (`{"id": "product:<pid>", "name", "price"(없으면 None), "link"(없으면 ""), "partner": "coupang", "images": [Path,...]}`; 폴더 또는 `info.json` 또는 `name` 없으면 `FileNotFoundError`/`ValueError`, 사진 0장이면 `ValueError`); `make_script(item: dict) -> dict` (`{"title", "hashtags", "scenes": [{"narration", "caption"}, ...]}`, 대본 장면 수 = 사진 수 + 2).

- [ ] **Step 1: Write the failing tests** in `tests/test_product.py`: `test_load_item_reads_info_and_sorted_images`(png/jpg/jpeg/webp만, 이름순), `test_load_item_caps_images_at_six`, `test_load_item_no_images_raises_value_error`, `test_load_item_missing_price_and_link`, `test_make_script_scene_count_and_title`(`len(scenes) == len(images) + 2`, 제목에 상품명 포함, 해시태그에 `#쿠팡파트너스`).
- [ ] **Step 2: Run** `python -m pytest -q tests/test_product.py` — Expected: FAIL (module not found).
- [ ] **Step 3: Implement** `load_item`과 `make_script` in `pipeline/product.py`. 첫 장면은 상품명으로 시작하는 도입, 마지막 장면은 "설명란 링크에서 확인하세요" 안내, 가운데는 사진당 한 줄(가격이 있으면 한 장면에 가격 언급). 제목은 60자 이내.
- [ ] **Step 4: Run** `python -m pytest -q tests/test_product.py` — Expected: PASS.
- [ ] **Step 5: Commit** `git add pipeline/product.py tests/test_product.py && git commit -m "feat: 상품 사진 로드와 템플릿 대본"`

### Task 2: 영상 렌더

**Files:**
- Modify: `pipeline/product.py`
- Test: `tests/test_product.py`

**Interfaces:**
- Consumes: Task 1의 `load_item`, `make_script`; `pipeline.render`의 `W, H, _font, _wrap, _tts, _dur, _run`.
- Produces: `frame_png(image_path: Path, caption: str, path: Path, price: str | None = None) -> None` (1080x1920, 배경은 같은 사진을 키워 흐리게, 전경은 가로 맞춤, 하단 고정 문구와 자막 포함); `build(item: dict, script: dict, out_path, silent=False) -> Path` (장면마다 사진이 있으면 그 사진, 첫 장면은 첫 사진, 마지막 장면은 마지막 사진을 쓰고 천천히 줌, TTS는 `silent`면 무음).

- [ ] **Step 1: Write the failing tests**: `test_frame_png_size_for_wide_tall_and_rgba_images`(가로·세로·RGBA 입력 모두 결과가 1080x1920), `test_frame_png_long_name_does_not_overflow`(긴 이름으로 예외 없이 저장), `test_build_silent_makes_1080x1920_video`(Pillow로 만든 사진 3장 + `silent=True`, ffprobe로 폭 1080·높이 1920, 길이 8~40초; ffmpeg가 없으면 `pytest.skip`).
- [ ] **Step 2: Run** `python -m pytest -q tests/test_product.py` — Expected: 새 테스트 FAIL.
- [ ] **Step 3: Implement** `frame_png`와 `build`. 프레임은 PIL로 합성한 PNG를 `render.build`처럼 `zoompan`으로 움직인다. 자막은 최대 2줄(넘치면 말줄임), 하단 고정 문구는 작은 글씨 흰색 + 검은 테두리.
- [ ] **Step 4: Run** `python -m pytest -q tests/test_product.py` — Expected: PASS.
- [ ] **Step 5: Commit** `git add pipeline/product.py tests/test_product.py && git commit -m "feat: 상품 사진 슬라이드 쇼츠 렌더"`

### Task 3: run.py `--product` 모드

**Files:**
- Modify: `run.py` (인자 추가, `--travel` 분기 옆에 product 분기)
- Create: `products/README.md`
- Test: `tests/test_product.py` (CLI 점검)

**Interfaces:**
- Consumes: `product.load_item`, `product.make_script`, `product.build`.
- Produces: `python run.py --product <상품ID> [--dry] [--no-upload] [--silent]`.

- [ ] **Step 1: Write the failing test** `test_run_product_dry_prints_description_and_disclosure`: 임시 작업 폴더에 `products/123/`(사진 2장 + `info.json`)를 만들고 `subprocess`로 `python run.py --product 123 --dry` 실행, stdout에 상품명과 파트너스 문구가 있고 `out/*.mp4`가 생성됨. `test_run_product_without_images_exits_1`: 사진 없는 폴더는 exit code 1이고 `::error::` 출력.
- [ ] **Step 2: Run** — Expected: FAIL (알 수 없는 인자).
- [ ] **Step 3: Implement** in `run.py`: `--product` 인자 추가. product 모드에서는 `item = product.load_item(a.product)`, `s = product.make_script(item)`, `a.style = "product"`로 두고 영상은 `product.build(item, s, vid, silent=a.silent or a.dry)`로 만든다. `link, pname`은 item에서 가져오고 나머지(설명란·업로드·`travel.mark_done`·`shop.add`)는 기존 코드를 그대로 쓴다. `mark_done` 대상 id는 `product:<ID>`이므로 `travel`의 done 목록에 같이 기록한다. 로드 실패(`ValueError`/`FileNotFoundError`)는 `::error::메시지` 출력 후 `sys.exit(1)`. `products/README.md`에 `사진 + info.json({"name","price","link"}) 넣는 법`을 적는다.
- [ ] **Step 4: Run** `python -m pytest -q tests` — Expected: 모두 PASS.
- [ ] **Step 5: Commit** `git add run.py products/README.md tests/test_product.py && git commit -m "feat: run.py --product 모드"`
