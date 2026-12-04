"""쇼츠 첫 장면(훅) 점수 — instagram-agent-skill의 hookscore.py를 한국어용으로 옮긴 것.

다섯 가지 휴리스틱(길이/구체성/긴장감/핵심 앞배치/시청자 지목)을 텍스트만으로 계산한다.
조회수 예측기가 아니다: 인사·군더더기·구체성 없는 약한 훅을 걸러내는 용도다.
기준값은 원본(영어) 설계를 따른 초기값이며 우리 채널 데이터로 검증된 것이 아니다.
"""
import re
import statistics

NUM_RE = re.compile(r"\d[\d,.]*\s?(?:%|원|만원|개|가지|분|초|시간|일|박|명|배|번|위|kg|km)?")
KO_NUM = ("한 ", "두 ", "세 ", "네 ", "다섯", "여섯", "일곱", "열", "백", "천", "만원", "하루", "단 ")
LATIN_RE = re.compile(r"[A-Za-z]{2,}")

STAKES = (
    "절대", "실수", "손해", "후회", "몰랐", "아무도", "비밀", "충격", "알고 보니", "알고보니", "낭비", "위험",
    "큰일", "망했", "망한", "사라", "잃", "놓치", "없어", "못 ", "못해", "안 ", "하지 마", "하지마", "마세요",
    "진짜", "사실", "반전", "공짜", "무료", "숨겨", "함정", "뒤통수", "경고", "난리", "역대", "이럴 수",
    "왜 ", "어떻게", "?", "도대체", "설마", "결국", "갑자기", "그날",
)

WEAK_OPENERS = ("안녕", "여러분", "오늘은", "오늘 ", "이번에는", "이번엔", "자 ", "자,", "혹시", "저는", "제가 오늘",
                "소개", "알아볼", "알아보", "먼저", "우선", "그래서", "음 ", "어 ")

DEALBREAKERS = [
    (re.compile(r"^\s*(?:안녕|여러분)"), "인사로 시작. 첫 문장에서 바로 결과/질문으로 시작하세요."),
    (re.compile(r"(?:알아보겠|알아볼게|소개해|소개할게|설명해 ?드)"), "영상 예고 문구. 내용부터 던지세요."),
    (re.compile(r"#\w+"), "훅에 해시태그가 들어감."),
]


def _clamp(n):
    return max(0.0, min(100.0, n))


def check_length(text):
    n = len(text.strip())
    if 8 <= n <= 22:
        s = 100.0
    elif n < 8:
        s = _clamp(100 - (8 - n) * 12)
    else:
        s = _clamp(100 - (n - 22) * 6)
    return s, f"{n}자 (권장 8~22자, 약 {n / 6:.1f}초)"


def check_specificity(text):
    nums = [m.strip() for m in NUM_RE.findall(text) if m.strip()]
    kn = [w for w in KO_NUM if w in text]
    latin = LATIN_RE.findall(text)
    hits = len(nums) + len(kn) + len(latin)
    s = 15.0 if hits == 0 else _clamp(45 + hits * 30)
    return s, f"구체 요소 {hits}개" + ("" if hits else " - 숫자·고유명사 없음")


def check_stakes(text):
    found = sorted({k.strip() for k in STAKES if k in text})
    s = {0: 20.0, 1: 70.0}.get(len(found), 100.0)
    return s, f"긴장 요소 {len(found)}개" + (f": {', '.join(found[:4])}" if found else " - 걸린 것이 없음")


def check_frontload(text):
    t = text.strip()
    if not t:
        return 0.0, "빈 문장"
    penalty = 30 if any(t.startswith(w) for w in WEAK_OPENERS) else 0
    pos = None
    for m in NUM_RE.finditer(t):
        pos = m.start() if pos is None else min(pos, m.start())
    for k in STAKES:
        i = t.find(k)
        if i >= 0 and (pos is None or i < pos):
            pos = i
    if pos is None:
        base, where = 30.0, "핵심 단어 없음"
    elif pos <= 8:
        base, where = 100.0, f"핵심이 {pos + 1}번째 글자"
    elif pos <= 16:
        base, where = 70.0, f"핵심이 {pos + 1}번째 글자(더 앞으로)"
    else:
        base, where = 40.0, f"핵심이 {pos + 1}번째 글자(너무 늦음)"
    return _clamp(base - penalty), where + ("; 약한 시작" if penalty else "")


def check_address(text):
    if re.search(r"(너|당신|여러분|네가|니가|넌|하세요|해요\?|세요\?|죠\?)", text):
        return 100.0, "시청자에게 말 걸기"
    if "?" in text:
        return 90.0, "질문형"
    if re.search(r"(나는|내가|제가|저는|우리|난 |내 )", text):
        return 70.0, "1인칭, 시청자 지목 없음"
    return 35.0, "3인칭, 시청자 없음"


CHECKS = (("LENGTH", check_length), ("SPECIFICITY", check_specificity), ("STAKES", check_stakes),
          ("FRONTLOAD", check_frontload), ("ADDRESS", check_address))


def score(text):
    """-> {overall, verdict, checks:{name:(score,detail)}, flags:[...]}"""
    results = {name: fn(text) for name, fn in CHECKS}
    flags = [msg for pat, msg in DEALBREAKERS if pat.search(text)]
    vals = [v[0] for v in results.values()]
    overall = _clamp(statistics.mean(vals) * 0.6 + min(vals) * 0.4 - len(flags) * 15)
    verdict = "STRONG" if overall >= 70 and min(vals) >= 55 and not flags else ("OK" if overall >= 50 else "WEAK")
    return {"overall": round(overall, 1), "verdict": verdict, "checks": results, "flags": flags}


def hook_of(script):
    """대본(dict)의 훅 = 첫 장면 낭독문."""
    scenes = script.get("scenes") or []
    return (scenes[0].get("narration") or "") if scenes else ""


def rank(candidates):
    """후보 대본 리스트 → [(overall, verdict, hook, 약점 요약)] 를 점수 내림차순으로."""
    rows = []
    for c in candidates:
        h = hook_of(c)
        r = score(h)
        weak = min(r["checks"].items(), key=lambda kv: kv[1][0])
        rows.append((r["overall"], r["verdict"], h, f"{weak[0]}: {weak[1][1]}"))
    return sorted(rows, key=lambda x: -x[0])


def hints(candidates):
    """최종본 선택 프롬프트에 붙일 후보별 훅 점수 설명(참고용)."""
    return "\n".join(f"- [{v} {o:.0f}점] \"{h}\" (약점 {w})" for o, v, h, w in rank(candidates))
