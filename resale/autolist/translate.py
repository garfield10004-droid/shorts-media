"""한국어 상품명 → 쇼피용 영어 제목·큐텐용 일본어 제목 (Claude API, 선택 기능).

쓰려면 PC 에서 `pip install anthropic` 후 `ant auth login`(또는 ANTHROPIC_API_KEY 환경변수).
준비가 안 돼 있으면 제목을 비워 둔 채 넘어가고, 엑셀에서 직접 적어도 된다.
"""
from __future__ import annotations

import json

MODEL = "claude-opus-5-5"

SCHEMA = {
    "type": "object",
    "properties": {"title_en": {"type": "string"}, "title_ja": {"type": "string"}},
    "required": ["title_en", "title_ja"],
    "additionalProperties": False,
}

PROMPT = """다음은 한국 쇼핑몰 상품명입니다. 해외 마켓 등록용 제목을 만들어 주세요.
- title_en: 쇼피 싱가포르용 영어 제목, 120자 이내. 브랜드·상품 종류·용량/수량을 앞쪽에.
- title_ja: 큐텐 재팬용 일본어 제목, 50자 이내. 앞에 【韓国直送】을 붙이기.
- 원문에 없는 효능·인증·할인 문구는 넣지 않기.

상품명: {name}
규격: {spec}"""

_client = None


def _get_client():
    global _client
    if _client is None:
        import anthropic  # 설치 안 돼 있으면 ImportError
        _client = anthropic.Anthropic()
    return _client


def make_titles(name_ko: str, spec: str = "", client=None) -> dict:
    client = client or _get_client()
    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=2000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": PROMPT.format(name=name_ko, spec=spec or "-")}],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("Claude 가 이 상품명 번역을 거절했어요")
    text = next((b.text for b in resp.content if b.type == "text"), "")
    return json.loads(text)


def fill_titles(prod, client=None, log=print) -> bool:
    """빈 영어·일본어 제목만 채운다. 실패해도 등록 흐름은 계속된다."""
    if prod.title_en and prod.title_ja:
        return False
    try:
        t = make_titles(prod.name_ko, getattr(prod, "spec", ""), client=client)
    except ImportError:
        log("  번역 건너뜀: anthropic 패키지가 없어요 (pip install anthropic)")
        return False
    except Exception as e:  # 인증 없음·네트워크 등
        log(f"  번역 건너뜀: {e}")
        return False
    prod.title_en = prod.title_en or t.get("title_en", "").strip()
    prod.title_ja = prod.title_ja or t.get("title_ja", "").strip()
    return True
