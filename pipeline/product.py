"""상품 사진 슬라이드 쇼츠: products/<상품ID>/ 의 사진 + info.json → 세로 영상.
쿠팡 페이지에는 접속하지 않는다(사진은 사용자가 저장해 둔 것만 사용)."""
import json, pathlib

MAX_IMAGES = 6
EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def load_item(pid, root="products"):
    d = pathlib.Path(root) / str(pid)
    if not d.is_dir():
        raise FileNotFoundError(f"상품 폴더가 없습니다: {d}")
    info_p = d / "info.json"
    if not info_p.exists():
        raise FileNotFoundError(f"info.json 이 없습니다: {info_p}")
    info = json.loads(info_p.read_text())
    if not info.get("name"):
        raise ValueError(f"{info_p} 에 name 이 없습니다")
    imgs = sorted(p for p in d.iterdir() if p.suffix.lower() in EXTS)[:MAX_IMAGES]
    if not imgs:
        raise ValueError(f"사진이 없습니다: {d} (png/jpg/jpeg/webp)")
    return {"id": f"product:{pid}", "name": info["name"], "price": info.get("price"),
            "link": info.get("link") or "", "partner": info.get("partner", "coupang"), "images": imgs}


def _won(price):
    return f"{int(price):,}원"


def make_script(item):
    name, price, n = item["name"], item.get("price"), len(item["images"])
    mid = ["이 각도에서 한번 보세요", "디테일을 가까이서 볼까요", "이렇게 쓰는 분들이 많아요",
           "구성은 이렇게 들어 있어요", "색감과 마감도 확인해 보세요", "실물 느낌 그대로예요"]
    scenes = [{"narration": f"오늘 소개할 상품, {name}입니다.", "caption": name}]
    for i in range(n):
        line = mid[i % len(mid)]
        cap = line
        if i == 0 and price:
            line = f"가격은 {_won(price)}이에요. {line}"; cap = _won(price)
        scenes.append({"narration": line, "caption": cap})
    scenes.append({"narration": "자세한 정보와 구매는 설명란 링크에서 확인하세요.", "caption": "설명란 링크 확인"})
    title = (f"{name} 한눈에 보기")[:60]
    return {"title": title, "hashtags": ["#쿠팡파트너스", "#추천템", "#쇼핑"], "scenes": scenes}
