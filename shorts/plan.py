"""레퍼런스 구조를 분석해 '새로운' 에피소드 기획서를 Gemini 로 생성."""
import json
import re
import requests
from . import config

REQUIRED_SCENE = ("narration", "subtitle", "image_prompt", "seconds")


def build_prompt(reference, channel):
    ref = json.dumps({k: reference[k] for k in ("title", "channel", "views", "comments", "description")},
                     ensure_ascii=False)
    return f"""너는 쇼츠 기획자다. 아래 인기 영상의 '구조'(훅 방식, 컷 전환 속도, 자막 배치, 마지막 행동유도)만 참고하고,
내용·문장·인물은 절대 복제하지 말고 완전히 새로운 에피소드를 써라.
채널 니치: {channel['niche']} / 제품: {channel.get('product') or '(니치 관련 일반 제품)'}
목표: 제품 홍보가 아니라 제품과 관련된 흥미로운 에피소드(실화풍 이야기, 의외의 사실, 꿀팁)로 조회수를 얻고
마지막에만 자연스럽게 프로필 링크로 유도한다. 허위 후기·허위 효능 주장 금지.
총 길이 약 {channel['duration_sec']}초, 장면 5~8개, 한국어.
레퍼런스: {ref}

JSON 만 출력:
{{"title":"쇼츠 제목(40자 이내)","hook":"첫 2초 문장","hashtags":["#..."],
 "description":"설명(마지막 줄에 '{channel['disclosure']}' 표기와 링크 안내)",
 "scenes":[{{"narration":"내레이션","subtitle":"화면 자막(짧게)","image_prompt":"영어 이미지 프롬프트, 세로 9:16, 사실적","seconds":4}}]}}"""


def parse_plan(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("JSON 을 찾지 못했습니다")
    plan = json.loads(m.group(0))
    for k in ("title", "scenes"):
        if k not in plan:
            raise ValueError(f"기획서에 '{k}' 가 없습니다")
    if not plan["scenes"]:
        raise ValueError("장면이 비어 있습니다")
    for i, s in enumerate(plan["scenes"]):
        for k in REQUIRED_SCENE:
            if k not in s:
                raise ValueError(f"장면 {i + 1} 에 '{k}' 가 없습니다")
        s["seconds"] = max(2.0, min(10.0, float(s["seconds"])))
    plan.setdefault("hashtags", [])
    plan.setdefault("description", "")
    plan.setdefault("hook", plan["scenes"][0]["narration"])
    return plan


def generate(reference, channel):
    if not config.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY 가 없습니다")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{config.GEMINI_MODEL}:generateContent"
    r = requests.post(url, params={"key": config.GEMINI_API_KEY}, timeout=120, json={
        "contents": [{"parts": [{"text": build_prompt(reference, channel)}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.9}})
    r.raise_for_status()
    text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    return parse_plan(text)
