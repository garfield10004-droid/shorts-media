"""조회수 상위 10개(애니 5 + 일반 5)를 분석해 '형식 틀'(JSON)로 저장."""
import json, os, pathlib, re

PROMPT = """아래는 어제 조회수 상위 영상 목록이다 (anime=애니 쇼츠, general=화제성 일반).
메타데이터(제목/태그/조회수/좋아요/게시시각)만으로 반복되는 *형식*을 추정해 틀로 정리하라.
영상 내용을 본 것처럼 단정하지 말고, 제목·태그에서 보이는 패턴만 근거로 삼아라.
JSON만 출력:
{"hook_patterns":["제목/첫 문장에서 반복되는 후킹 방식 3~5개"],
 "themes":["지금 화제인 소재 3~5개"],
 "title_style":"제목 길이·어조·이모지 특징",
 "recommended_length_sec":35,"recommended_scenes":6,
 "caption_style":"자막 톤",
 "anime_angle":"애니 인기 요소를 원본 영상 없이 오리지널로 풀 아이디어",
 "life_angle":"생활용품/일상 에피소드로 풀 아이디어"}

데이터:
"""


def _compact(d):
    return "\n".join(f"[{k}] {v['title']} ({v['views']:,}회, 좋아요 {v['likes']:,}) 태그:{','.join(v['tags'][:4])}"
                     for k in ("anime", "general") for v in d.get(k, []))


def build(trends):
    import anthropic
    msg = anthropic.Anthropic().messages.create(
        model=os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5"), max_tokens=1500,
        messages=[{"role": "user", "content": PROMPT + _compact(trends).replace("\\\\n", "\\n")}])
    tpl = json.loads(re.search(r"\{.*\}", msg.content[0].text, re.S).group(0))
    tpl["date"] = trends["date"]
    p = pathlib.Path("data/templates"); p.mkdir(parents=True, exist_ok=True)
    (p / f"{tpl['date']}.json").write_text(json.dumps(tpl, ensure_ascii=False, indent=1))
    return tpl


def load_or_build(trends_fn):
    import datetime as dt
    f = pathlib.Path("data/templates") / f"{dt.date.today().isoformat()}.json"
    return json.loads(f.read_text()) if f.exists() else build(trends_fn())
