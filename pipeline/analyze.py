"""조회수 상위 10개(애니 5 + 일반 5)를 분석해 '형식 틀'(JSON)로 저장."""
import json, os, pathlib, re

PROMPT = """아래는 어제 조회수 상위 영상 목록이다 (anime=애니 쇼츠, general=화제성 일반, instagram★=레퍼런스 계정에서 댓글이 가장 많은 릴스: 형식을 가장 비중 있게 참고).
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
    lines = [f"[{k}] {v['title']} ({v['views']:,}회, 좋아요 {v['likes']:,}) 태그:{','.join(v['tags'][:4])}"
             for k in ("anime", "general") for v in d.get(k, [])]
    # 인스타 릴스: 댓글이 많다 = 구매 전환이 많은 영상 → 형식(훅·컷 전환·자막 배치) 분석에 가중
    lines += [f"[instagram★댓글{v.get('comments', 0):,}] {(v.get('title') or v.get('description') or '')[:60]} "
              f"(조회 {v.get('views', 0):,}, 좋아요 {v.get('likes', 0):,}, @{v.get('channel', '')})"
              for v in d.get("instagram", [])[:10]]
    return "\n".join(lines)


def build(trends):
    import anthropic
    msg = anthropic.Anthropic().messages.create(
        model=os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5"), max_tokens=4000,
        messages=[{"role": "user", "content": PROMPT + _compact(trends).replace("\\\\n", "\\n")}])
    from pipeline.jsonutil import extract
    tpl = extract(msg)
    tpl["date"] = trends["date"]
    p = pathlib.Path("data/templates"); p.mkdir(parents=True, exist_ok=True)
    (p / f"{tpl['date']}.json").write_text(json.dumps(tpl, ensure_ascii=False, indent=1))
    return tpl


def load_or_build(trends_fn):
    import datetime as dt
    f = pathlib.Path("data/templates") / f"{dt.date.today().isoformat()}.json"
    return json.loads(f.read_text()) if f.exists() else build(trends_fn())
