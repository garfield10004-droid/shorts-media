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
  마지막 장면에서만 '프로필 링크에 그 제품 모아뒀어요' 정도로 가볍게 언급.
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


RULES = """- 완전 오리지널. 원본 영상의 대본/장면/캐릭터/고유명사/실존 인물은 쓰지 마라. 과장·허위 효능, '최고', '1위', 의학적 주장 금지.
- 구조: 훅 → 상황 → 점점 커지는 문제 → 반전 → 한 줄 공감 결론. 총 낭독 30~45초, 장면 6~8개.
- 첫 장면은 3초 안에 멈추게 만든다: 결과부터 던지는 문장, 충격적인 질문, 의외의 사실 중 하나. 평범한 인사·설명으로 시작 금지.
- narration: 장면당 구어체 한 문장(25자 이내). 군더더기, 접속사 나열 금지. 문장마다 새 정보나 감정 변화가 있어야 한다.
- caption: 화면에 크게 뜨는 핵심 단어/짧은 구절(12자 이내). narration을 그대로 복사하지 말고 핵심만.
- visual: 그 장면에 어울리는 실제 촬영 영상을 찾을 영어 검색어 2~3단어. 눈에 보이는 구체적 사물·행동만(예: messy kitchen, cat window, rain street). 추상어(feeling, idea) 금지.
- 모든 문자열 값 안에 큰따옴표(")와 역슬래시를 쓰지 마라. 인용은 작은따옴표 또는 꺾쇠를 써라.
- 마지막 장면에서만 일상 용품 하나를 가볍게 언급하고 '프로필 링크에 모아뒀어요' 정도로 끝낸다. 광고처럼 들리면 안 된다."""

SCHEMA = ('{"topic":"참고한 주제","title":"쇼츠 제목(40자 이내, 호기심 유발, #Shorts 제외)",'
          '"scenes":[{"narration":"낭독문","caption":"화면 자막","visual":"english stock search"}],'
          '"product_keyword":"쿠팡에서 검색할 제품 키워드","hashtags":["#...","#..."]}')


# 웹툰(그림) 모드: 실사 영상 대신 장면마다 웹툰 컷을 그린다
COMIC_RULES = "\n".join(l for l in RULES.splitlines() if not l.startswith("- visual")) + """
- 영상은 실사 사진·영상 없이 웹툰 컷 그림으로만 만든다. 모든 장면을 한 명의 주인공 중심으로 그릴 수 있게 써라.
- character: 주인공 외형을 영어로 고정 묘사(나이대, 머리 모양, 옷, 특징 1개). 실존 인물·기존 만화 캐릭터 금지.
- image: 그 장면 컷을 그릴 영어 설명 1문장. 주인공은 the main character 로 부르고, 표정·동작·장소·구도(close-up, wide shot)를 구체적으로. 글자·말풍선은 넣지 마라.
- bubble: 주인공이 컷 안에서 하는 짧은 대사(10자 이내). 필요 없으면 빈 문자열. 낭독문을 그대로 복사하지 마라.
- sfx: 만화 의성어·의태어(쾅!, 두둥, 헉, 스윽 등 4자 이내). 극적인 장면 1~3개에만, 나머지는 빈 문자열.
- caption: 내레이션 박스 글자(14자 이내). 가장 중요한 단어 하나를 [대괄호]로 감싼다.
- fx: zoom, pan, shake 중 하나. 반전·충격 장면만 shake."""

COMIC_SCHEMA = ('{"topic":"참고한 주제","title":"쇼츠 제목(40자 이내, 호기심 유발, #Shorts 제외)",'
                '"character":"main character appearance in english",'
                '"scenes":[{"narration":"낭독문","caption":"내레이션 박스","bubble":"대사","sfx":"의성어",'
                '"image":"english panel description","fx":"zoom"}],'
                '"product_keyword":"쿠팡에서 검색할 제품 키워드","hashtags":["#...","#..."]}')


def _ask(prompt, max_tokens=6000, tries=3):
    from pipeline.jsonutil import ask_json
    return ask_json(prompt, max_tokens=max_tokens, tries=tries)


def _own_perf(kind):
    """우리 채널 조회수 분석 결과(data/insights.json) 문단. 없거나 표본 부족이면 빈 문자열."""
    try:
        from pipeline import perf
        return perf.prompt_block(kind)
    except Exception as e:
        print("성과 분석 불러오기 실패(무시):", e)
        return ""


def _finalize_hook(best, pool):
    """후보별 훅 점수를 선택 프롬프트에 참고로 주고, 최종 훅 점수를 대본에 기록한다."""
    from pipeline import hookscore
    r = hookscore.score(hookscore.hook_of(best))
    best["hook_score"] = {"overall": r["overall"], "verdict": r["verdict"], "flags": r["flags"]}
    print(f"훅 점수 {r['overall']:.0f} {r['verdict']}: {hookscore.hook_of(best)!r}")
    return best


def generate_from_template(tpl, slot, style="stock"):
    """형식 틀 → 후보 3개 작성 → 가장 강한 것 선택·다듬기 (훅과 반전 품질 편차를 줄임)."""
    kind, key, desc = KINDS[slot]
    RULES, SCHEMA = (COMIC_RULES, COMIC_SCHEMA) if style == "comic" else (globals()["RULES"], globals()["SCHEMA"])
    ctx = json.dumps({k: tpl.get(k) for k in ("hook_patterns", "themes", "title_style", "caption_style", key)},
                     ensure_ascii=False)
    own = _own_perf(kind)
    cands = _ask(f"너는 한국어 유튜브 쇼츠 작가다. 어제 인기 영상을 분석한 형식 틀의 후킹·소재·톤을 따라 \'{desc}\'을(를) "
                 f"서로 다른 아이디어로 3개 써라.\n규칙:\n{RULES}\n"
                 f'JSON만 출력: {{"candidates":[{SCHEMA},{SCHEMA},{SCHEMA}]}}\n틀:\n{ctx}{own}')
    pool = cands.get("candidates") or [cands]
    from pipeline import hookscore
    best = _ask("아래 쇼츠 대본 후보 중 첫 3초 훅과 반전이 가장 강한 하나를 골라, 약한 문장과 군더더기를 고쳐 최종본으로 다듬어라. "
                "훅 점수(참고용 자동 채점)가 낮은 후보는 약점을 고쳐서 써라. "
                f"규칙을 그대로 지켜라.\n규칙:\n{RULES}\n훅 점수:\n{hookscore.hints(pool)}\n{own}\n"
                f"JSON만 출력(후보 래퍼 없이 하나): {SCHEMA}\n후보:\n" + json.dumps(pool, ensure_ascii=False))
    assert 4 <= len(best["scenes"]) <= 9, "장면 수 이상"
    _finalize_hook(best, pool)
    best["kind"] = kind
    return best


POOL_SCHEMA = ('{"topic":"주제","title":"쇼츠 제목(40자 이내, 호기심 유발, #Shorts 제외)",'
               '"scenes":[{"clip_id":"카탈로그의 id","narration":"낭독문","caption":"화면 자막"}],'
               '"product_keyword":"쿠팡에서 검색할 제품 키워드","hashtags":["#...","#..."]}')


def generate_from_pool(tpl, clips):
    """허락받은 클립 카탈로그(notes=클립 내용)로 대본 작성. 클립 내용에 없는 장면은 지어내지 않는다."""
    ctx = json.dumps({k: tpl.get(k) for k in ("hook_patterns", "title_style", "caption_style", "life_angle")},
                     ensure_ascii=False)
    catalog = "\n".join(f"- {c['id']}: {c['notes']}" for c in clips)
    rules = "\n".join(l for l in RULES.splitlines() if not l.startswith("- visual"))
    data = _ask("너는 한국어 유튜브 쇼츠 작가다. 아래 '클립 카탈로그'의 영상만 사용해 짧은 에피소드를 만든다. "
                "각 장면은 카탈로그 클립 하나에 대응하며 3~6개 클립을 고른다(같은 클립 반복 금지). "
                "클립 설명에 없는 내용을 화면에서 벌어진 일처럼 말하지 마라. 장면 순서는 훅 → 전개 → 반전.\n"
                f"규칙:\n{rules}\nJSON만 출력: {POOL_SCHEMA}\n형식 틀:\n{ctx}\n클립 카탈로그:\n{catalog}")
    by = {c["id"]: c for c in clips}
    assert 3 <= len(data["scenes"]) <= 6 and all(s["clip_id"] in by for s in data["scenes"]), "클립 선택 이상"
    for s in data["scenes"]:
        s["clip"] = str(by[s["clip_id"]]["file"]); s["credit"] = by[s["clip_id"]]["credit"]
    data["credits"] = sorted({by[s["clip_id"]]["credit"] for s in data["scenes"] if by[s["clip_id"]]["credit"]})
    data["kind"] = "pool"
    return data


def generate(trends):
    import anthropic
    client = anthropic.Anthropic()
    msg = client.messages.create(
        model=os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5"), max_tokens=4000,
        messages=[{"role": "user", "content": PROMPT + _compact(trends)}])
    text = msg.content[0].text
    m = re.search(r"\{.*\}", text, re.S)
    data = json.loads(m.group(0))
    assert 4 <= len(data["scenes"]) <= 9, "장면 수 이상"
    return data


# ---------- 여행 상품 모드 ----------
TRAVEL_EXTRA = """- 이 영상은 아래 '상품 정보'에 있는 사실만 근거로 한다. 가격·할인·포함 항목·일정은 정보에 적힌 것만 말하고, 없는 혜택·후기·수치를 지어내지 마라.
- 구성: 여행자가 겪는 고민(숙소/일정/교통) → 그 상품이 풀어 주는 점 2~3개(정보에 있는 것만) → 마지막 장면에서 '프로필 링크에서 확인' 으로 마무리.
- '최저가', '무조건', '1위', '마감 임박' 같은 단정·압박 표현 금지."""


def generate_travel(item, style="comic"):
    """여행 상품 1개 → 웹툰 컷 대본. item: {name, price, points[], partner, ...}"""
    rules = "\n".join(l for l in COMIC_RULES.splitlines()
                      if not l.startswith("- 마지막 장면에서만")) + "\n" + TRAVEL_EXTRA
    facts = json.dumps({k: item.get(k) for k in ("name", "price", "points", "region", "desc") if item.get(k)},
                       ensure_ascii=False)
    own = _own_perf("travel")
    cands = _ask("너는 한국어 여행 상품 쇼츠 작가다. 아래 상품을 소개하는 쇼츠 대본 후보를 서로 다른 훅으로 3개 써라.\n"
                 f"규칙:\n{rules}\nJSON만 출력: {{\"candidates\":[{COMIC_SCHEMA},{COMIC_SCHEMA},{COMIC_SCHEMA}]}}\n상품 정보:\n{facts}{own}")
    pool = cands.get("candidates") or [cands]
    from pipeline import hookscore
    best = _ask("아래 후보 중 첫 3초 훅이 가장 강한 하나를 골라 다듬되, 상품 정보에 없는 사실이 있으면 삭제하라. "
                "훅 점수(참고용 자동 채점)가 낮은 후보는 약점을 고치되 새 사실을 만들지 마라. "
                f"규칙:\n{rules}\n훅 점수:\n{hookscore.hints(pool)}\n{own}\n"
                f"JSON만 출력(래퍼 없이 하나): {COMIC_SCHEMA}\n상품 정보:\n{facts}\n후보:\n"
                + json.dumps(pool, ensure_ascii=False))
    assert 4 <= len(best["scenes"]) <= 9, "장면 수 이상"
    _finalize_hook(best, pool)
    best["kind"] = "travel"
    best["product_keyword"] = item.get("keyword") or item["name"]
    return best
