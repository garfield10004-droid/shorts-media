"""해외 리셀 통합 프로그램 실행: python resale/run.py (메뉴) 또는 python resale/run.py <명령>"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from autolist.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
