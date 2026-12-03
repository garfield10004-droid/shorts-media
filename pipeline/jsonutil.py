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


def ask_json(prompt, max_tokens=6000, tries=3, client=None, model=None):
    """프롬프트를 보내 JSON 을 받는다. 응답이 max_tokens 로 잘려 JSON 이 없으면(추론에 토큰을 다 쓴 경우 포함)
    재시도마다 토큰 한도를 2배로 늘린다. 마지막 시도까지 실패하면 예외."""
    import os
    if client is None:
        import anthropic
        client = anthropic.Anthropic()
    model = model or os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")
    for n in range(tries):
        msg = client.messages.create(model=model, max_tokens=max_tokens,
                                     messages=[{"role": "user", "content": prompt}])
        try:
            return extract(msg)
        except RuntimeError as e:
            print(f"JSON 재시도 {n + 1}/{tries} (max_tokens={max_tokens}): {str(e)[:200]}")
            if n == tries - 1:
                raise
            if getattr(msg, "stop_reason", "") == "max_tokens":
                max_tokens = min(max_tokens * 2, 32000)
