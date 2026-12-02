import os
from pathlib import Path

ROOT = Path(os.environ.get("SHORTS_HOME", Path(__file__).resolve().parent.parent))
DATA = ROOT / "data"
OUT = ROOT / "output"

YOUTUBE_API_KEY = os.environ.get("YOUTUBE_API_KEY", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
TTS_VOICE = os.environ.get("TTS_VOICE", "ko-KR-SunHiNeural")
FONT = os.environ.get("SHORTS_FONT", "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf")

# 채널 설정 (data/channel.json 으로 덮어쓸 수 있음)
DEFAULT_CHANNEL = {
    "niche": "생활용품",
    "product": "",              # 판매 제품명 (비워두면 니치 기준)
    "landing_url": "",          # 판매 페이지 URL
    "region": "KR",
    "language": "ko",
    "search_queries": ["쇼츠 꿀팁", "생활 꿀팁", "살림 꿀팁"],
    "disclosure": "광고",       # 제휴/판매 링크 표기 문구
    "duration_sec": 30,
}
