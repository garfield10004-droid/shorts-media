"""트렌드 → 오리지널 에피소드 대본(JSON). 원본 영상을 베끼지 않고 주제/감정만 참고."""
import json, os, re

PROMPT = """너는 한국어 유튜브 쇼츠 작가다. 아래는 오늘/어제/주간 조회수 상위 영상 목록이다.
이 중 소재로 삼기 좋은 주제 1개를 골라, 그 주제의 *분위기와 화제성만 참고*해서
완전히 새로운 오리지널 짧은 에피소드(공감되는 일상 이야기, 반전 포함)를 써라.
규칙:
- 원본 영상의 대본/장면/캐릭터/고유명사를 그대로 쓰지 마라. 실존 인물 비방 금지.
- 총 낭독 시간 35~50초(한국어 약 170~230자). 장면 6~7개.
- 첫 장면은 3초 안에 궁금하게 만드는 후킹 문장.
- 에피소드가 자연스럽게 일상 용품 하나와 연결되게 하되, 광고처럼 들리면 안 된다.
  마지막 장면에서만 '아래 설명란에 그 제품 링크 남겨둘게요' 정도로 가볍게 언급.
- 과장/허위 효능, '최고', '1위', 의학적 주장 금지.
JSON만 출력:
{"topic":"참고한 트렌드 주제","title":"쇼츠 제목(40자 이내, #Shorts 제외)",
 "scenes":[{"narration":"낭독문","caption":"화면 큰 자막(20자 이내)"}],
 "product_keyword":"쿠팡에서 검색할 제품 키워드","hashtags":["#...","#..."]}

트렌드:
"""


def _compact(trends):
    out = []
    for k in ("today", "yesterday", "week"):
        for v in trends.get(k, [])[:12]:
            out.append(f"[{k}] {v['title']} ({v['views']:,}회) 태그:{','.join(v['tags'][:4])}")
    return "\n".join(out)


KINDS = {  # 슬롯별 구성: 1 생활 에피소드 / 2 애니 풍 오리지널 / 3 해설형(원본 영상 미사용)
    1: ("life", "life_angle", "일상 용품 하나와 자연스럽게 연결되는 공감 에피소드"),
    2: ("anime", "anime_angle", "애니 같은 분위기의 완전 오리지널 짧은 이야기(기존 작품·캐릭터 사용 금지)"),
    3: ("react", "life_angle", "화제 소재를 해설하듯 풀어주는 설명형(남의 영상 클립은 쓰지 않음)"),
}


def generate_from_template(tpl, slot):
    """형식 틀(tpl)과 슬롯(1~3)으로 오리지널 대본 생성. trends 입력 대신 분석된 틀을 쓴다."""
    kind, key, desc = KINDS[slot]
    ctx = json.dumps({k: tpl.get(k) for k in ("hook_patterns", "themes", "title_style", "caption_style", key)},
                     ensure_ascii=False)
    rules = PROMPT.split("규칙:")[1].split("JSON만 출력")[0]
    schema = "JSON만 출력" + PROMPT.split("JSON만 출력")[1].split("트렌드:")[0]
    prompt = (f"너는 한국어 유튜브 쇼츠 작가다. 아래는 어제 인기 영상을 분석한 형식 틀이다. "
              f"이 틀의 후킹·소재·톤을 따라 '{desc}'을(를) 완전 오리지널로 써라.\n규칙:{rules}\n{schema}\n틀:\n{ctx}")
    import anthropic
    msg = anthropic.Anthropic().messages.create(
        model=os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5"), max_tokens=2000,
        messages=[{"role": "user", "content": prompt}])
    data = json.loads(re.search(r"\{.*\}", msg.content[0].text, re.S).group(0))
    assert 4 <= len(data["scenes"]) <= 9, "장면 수 이상"
    data["kind"] = kind
    return data


def generate(trends):
    import anthropic
    client = anthropic.Anthropic()
    msg = client.messages.create(
        model=os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5"), max_tokens=2000,
        messages=[{"role": "user", "content": PROMPT + _compact(trends)}])
    text = msg.content[0].text
    m = re.search(r"\{.*\}", text, re.S)
    data = json.loads(m.group(0))
    assert 4 <= len(data["scenes"]) <= 9, "장면 수 이상"
    return data
