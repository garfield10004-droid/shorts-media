"""상품 정보 -> 쇼츠 대본(JSON). ANTHROPIC_API_KEY 가 없으면 dry-run 템플릿 사용."""
import json, os, re

PROMPT = """너는 한국어 쇼츠 영상 작가다. 아래 상품으로 25~40초 분량의 세로 영상 대본을 쓴다.
규칙: 과장·허위 금지(주어진 정보만 사용), 첫 문장은 시선을 끄는 질문이나 한 줄 훅,
마지막은 '설명란 링크 확인' 행동 유도. 장면은 5~6개, 장면당 나레이션 1~2문장.
모드: {mode} (travel=여행 상품, product=일반 제품)
상품 정보: {info}
반드시 아래 JSON 만 출력:
{{"title":"60자 이내 제목 #Shorts 제외","description":"설명 2~3문장","tags":["태그",...],
"scenes":[{{"narration":"읽을 문장","caption":"화면 자막 18자 이내"}}]}}"""

def generate(product, cfg, dry_run=False):
    if dry_run or not os.environ.get("ANTHROPIC_API_KEY"):
        return _template(product)
    import anthropic
    client = anthropic.Anthropic()
    msg = client.messages.create(
        model=cfg["model"], max_tokens=1500,
        messages=[{"role": "user", "content": PROMPT.format(
            mode=product.get("mode", "product"),
            info=json.dumps(product, ensure_ascii=False))}])
    text = msg.content[0].text
    m = re.search(r"\{.*\}", text, re.S)
    return json.loads(m.group(0))

def _template(p):
    pts = p.get("points", [])
    scenes = [{"narration": f"{p['name']}, 아직 모르세요?", "caption": "아직 모르세요?"}]
    for pt in pts[:3]:
        scenes.append({"narration": pt + ".", "caption": pt[:18]})
    if p.get("price"):
        scenes.append({"narration": f"가격은 {p['price']}.", "caption": p["price"][:18]})
    scenes.append({"narration": "자세한 내용은 설명란 링크에서 확인하세요.", "caption": "설명란 링크 확인"})
    return {"title": p["name"][:60], "description": f"{p['name']} 소개 영상입니다.",
            "tags": [p["name"], "여행", "쇼츠"], "scenes": scenes}
