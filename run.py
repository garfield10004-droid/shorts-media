"""하루 1편 자동 제작·업로드.  python run.py [--dry] [--no-upload]"""
import argparse, datetime as dt, json, os, pathlib, subprocess, sys
from pipeline import research, script as scr, coupang, render, upload

DISCLOSURE = "이 영상은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
ap = argparse.ArgumentParser(); ap.add_argument("--dry", action="store_true")
ap.add_argument("--no-upload", action="store_true"); ap.add_argument("--travel", action="store_true", help="여행 상품 모드(data/travel_queue.json, 비면 쿠팡 검색으로 자동 보충)"); ap.add_argument("--slot", type=int, default=0, help="1~3 하루 3편 중 몇 번째 (0=기존 1편 모드)"); ap.add_argument("--silent", action="store_true")
ap.add_argument("--style", default=os.getenv("SHORTS_STYLE", "comic"), choices=["comic", "stock"],
                help="comic=웹툰 그림 컷(기본, 실사 없음) / stock=실사 스톡 영상")
a = ap.parse_args()

stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M")
out = pathlib.Path("out"); out.mkdir(exist_ok=True)
vid = out / f"{stamp}.mp4"

item = None
if a.travel:
    from pipeline import travel
    item = {"name": "샘플 여행 상품", "link": "", "partner": "coupang"} if a.dry else travel.next_item(coupang.search)
    if not item:
        why = ("COUPANG_ACCESS_KEY/SECRET_KEY 시크릿이 없어 쿠팡 검색을 건너뜀" if not os.getenv("COUPANG_ACCESS_KEY")
               else "쿠팡 검색 결과가 없음")
        print(f"::error::여행 상품 없음: data/travel_queue.json 이 비었고 {why}. 대기열에 상품을 넣거나 쿠팡 키를 등록하세요.")
        sys.exit(1)
    a.style = "comic"

if a.dry:  # 키 없이 렌더만 점검
    s = json.loads(pathlib.Path("data/comic_sample.json" if a.style == "comic" else "data/sample_script.json").read_text())
elif a.travel:
    from pipeline import ready
    s = ready.take("travel", item) or scr.generate_travel(item)
else:
    if a.style == "comic" and not a.slot:
        a.slot = 1  # 웹툰 모드는 형식 틀 기반 대본만 지원
    s = None
    if a.style == "comic":  # 아침 루틴이 미리 써 둔 대본이 있으면 슬롯과 관계없이 API 대신 사용
        from pipeline import ready
        s = ready.take("daily", date=os.getenv("READY_DATE") or None)
        if s:
            try:  # 다음 루틴이 쓸 인기 영상 데이터는 계속 쌓는다
                research.collect_daily()
            except Exception as e:
                print("인기 영상 수집 실패(대본은 미리 쓴 것 사용):", e)
    if a.slot and not s:
        from pipeline import analyze
        tpl = analyze.load_or_build(research.collect_daily)
        if a.slot == 2 and a.style == "stock":  # 허락받은 클립이 3개 이상이면 그걸로, 아니면 스톡으로
            from pipeline import pool
            clips = pool.usable()
            if clips:
                try:
                    s = scr.generate_from_pool(tpl, clips)
                except Exception as e:
                    print("허락 클립 에피소드 실패, 스톡으로 대체:", e)
        s = s or scr.generate_from_template(tpl, a.slot, a.style)
    elif not s:
        s = scr.generate(research.collect())
if item:
    link, pname = item.get("link", ""), item["name"]
    DISCLOSURE = travel.DISCLOSURES.get(item.get("partner", "coupang"), DISCLOSURE)
else:
    info = coupang.product_info(s["product_keyword"])
    link, pname = info["link"], info["name"]
(out / f"{stamp}.json").write_text(json.dumps(s, ensure_ascii=False, indent=1))
if a.style == "comic":
    from pipeline import comic
    s.setdefault("ep", stamp[5:10].replace("-", "."))
    comic.build(s, vid, use_tts=not (a.silent or a.dry))
else:
    render.build(s, vid, silent=a.silent or a.dry)
print("영상:", vid)

from pipeline import shop
shop_url = shop.site_url()
desc = (f"{s['title']}\n\n▶ 에피소드에 나온 제품: {pname}\n{link}\n"
        + (f"▶ 여행·생활 상품 모음(프로필 링크): {shop_url}\n" if shop_url else "") + f"\n{DISCLOSURE}\n\n"
        + (f"영상 출처(허락받음): {', '.join(s['credits'])}\n\n" if s.get("credits") else "")
        + " ".join(s["hashtags"]) + " #Shorts")
if a.dry or a.no_upload:
    print(desc); sys.exit()

tags = [h.lstrip("#") for h in s["hashtags"]]
uploaded = []  # 실제로 올라간 플랫폼
results = {}


def _try(name, fn):
    try:
        r = fn()
    except Exception as e:  # 한 플랫폼 실패가 나머지를 막지 않게
        print(f"{name}: 실패 -", str(e)[:600])
        return
    print(f"{name}:", r)
    results[name.strip()] = r
    if r and not str(r).startswith("skip"):
        uploaded.append(name)


_try("YouTube ", lambda: upload.youtube(vid, s["title"], desc, tags))
_try("TikTok  ", lambda: upload.tiktok(vid, s["title"] + " " + " ".join(s["hashtags"])))
# 인스타 Reels는 공개 URL 필요 → videos/ 에 push(GitHub Pages) 후 그 URL 사용
import os, time
pub = os.getenv("PUBLIC_VIDEO_BASE")
if pub and os.getenv("IG_ACCESS_TOKEN"):
    vd = pathlib.Path("videos"); vd.mkdir(exist_ok=True)
    (vd / vid.name).write_bytes(vid.read_bytes())
    for c in (["git", "config", "user.name", "shorts-bot"],
              ["git", "config", "user.email", "bot@users.noreply.github.com"],
              ["git", "add", "videos", "data"], ["git", "commit", "-m", f"video {stamp}"],
              ["git", "push"]):
        subprocess.run(c, check=False)
    url = f"{pub}/{vid.name}"
    if not upload.wait_public(url):  # Pages 반영 대기
        print("Instagram: 실패 - 공개 영상 주소가 열리지 않음", url)
    else:
        _try("Instagram", lambda: upload.instagram(url, s["title"] + "\n" + " ".join(s["hashtags"])))

if not uploaded:  # 아무 데도 못 올렸으면 빨간 X + 메일 알림, 상품은 다음에 다시 시도
    print("::error::업로드 실패: 어느 플랫폼에도 올라가지 않았습니다. 위의 실패 이유를 확인하세요.")
    sys.exit(1)
try:  # 훅 점수 기록(실패해도 업로드 결과는 유지)
    from pipeline import hooklog
    hooklog.add(s, stamp, results)
except Exception as e:
    print("훅 점수 기록 실패:", e)
if item:
    travel.mark_done(item)
    try:  # 다음 상품을 대기열에 미리 넣어 두면 아침 루틴이 그 상품으로 대본을 쓴다
        travel.prefetch(coupang.search)
    except Exception as e:
        print("다음 여행 상품 미리 담기 실패:", e)
if link:
    from pipeline.travel import stable_id
    yt = results.get("YouTube")
    shop.add({"id": stable_id(link), "name": pname, "link": link, "title": s["title"],
              "image": (item or info).get("image"), "price": (item or info).get("price"),
              "partner": (item or {}).get("partner", "coupang"),
              "video": yt if str(yt or "").startswith("http") else None})
    shop.render()
    print("상품 모음 갱신:", shop_url or "shop/index.html")
if s.get("ready_file"):  # 올라간 뒤에만 '사용함'으로 옮긴다(실패하면 다음 실행에서 다시 씀)
    from pipeline import ready
    ready.mark_used(s)
print("업로드 완료:", ", ".join(x.strip() for x in uploaded))
