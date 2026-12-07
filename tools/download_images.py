"""사용: python tools/download_images.py <상품번호> <이미지주소> [<이미지주소> ...]
쿠팡 이미지 서버(https://*.coupangcdn.com) 주소만 받는다. 저장: products/<상품번호>/01.jpg ..."""
import pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from pipeline import imgdl

if len(sys.argv) < 3:
    print(__doc__); sys.exit(2)
try:
    for p in imgdl.download(sys.argv[1], sys.argv[2:]):
        print("saved:", p)
except (ValueError, OSError) as e:
    print(f"::error::{e}"); sys.exit(1)
