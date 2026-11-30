"""Claude 응답에서 JSON 객체를 안전하게 추출. 실패 시 원문을 로그에 남긴다."""
import json, re


def extract(msg):
    text = "".join(getattr(b, "text", "") for b in msg.content)
    t = re.sub(r"```(?:json)?", "", text)
    m = re.search(r"\{.*\}", t, re.S)
    if not m:
        raise RuntimeError(f"JSON 없음 stop_reason={msg.stop_reason} 응답원문={text[:800]!r}")
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError as e:
        raise RuntimeError(f"JSON 파싱 실패: {e} 원문={text[:800]!r}")
