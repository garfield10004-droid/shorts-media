"""매일 실행: 수집 -> (미제작분) 기획 -> 렌더 -> 업로드용 메타데이터 -> 체크."""
import argparse
import datetime as dt
import json
from . import collect, config, instagram, plan, render, tracker, upload


def load_channel():
    ch = dict(config.DEFAULT_CHANNEL)
    p = config.DATA / "channel.json"
    if p.exists():
        ch.update(json.loads(p.read_text(encoding="utf-8")))
    return ch


def run(args):
    ch = load_channel()
    day = dt.date.today().isoformat()
    if args.ig:
        accts = [a for a in ch.get("ig_accounts", []) if a]
        items = instagram.collect(accts, per_account=args.top, headless=not args.show_browser)
        args.refs = str(instagram.save_csv(items, config.DATA / f"ig_{day}.csv"))
    refs = collect.load_csv(args.refs, args.top, by_comments=bool(args.ig)) if args.refs else \
        collect.fetch_top(ch["search_queries"], ch["region"], args.top)
    print("research ->", collect.save(refs, day))
    todo = tracker.pending(refs)[: args.limit]
    if not todo:
        print("만들 새 레퍼런스가 없습니다 (이미 제작 완료).")
        return
    for ref in todo:
        pl = plan.generate(ref, ch)
        folder = config.OUT / day / ref["id"]
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "plan.json").write_text(json.dumps(pl, ensure_ascii=False, indent=2), encoding="utf-8")
        meta = {"title": pl["title"], "description": pl["description"] + f"\n{ch['landing_url']}",
                "tags": pl["hashtags"], "disclosure": ch["disclosure"], "reference": ref["url"]}
        (folder / "metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        if args.plan_only:
            print("plan ->", folder / "plan.json")
            continue
        video = render.render(pl, folder / "work", folder / "final.mp4")
        info = {"date": day, "video": str(video), "title": pl["title"]}
        if args.upload:
            info["uploads"] = upload.upload_all(video, meta, args.upload.split(","))
            (folder / "uploads.json").write_text(json.dumps(info["uploads"], ensure_ascii=False, indent=2),
                                                 encoding="utf-8")
            for u in info["uploads"]:
                print("upload ->", u)
        tracker.mark_done(ref["id"], info)
        print("video ->", video)


def main(argv=None):
    import sys
    if (argv or sys.argv[1:])[:1] == ["ig-login"]:
        return instagram.login()
    if (argv or sys.argv[1:])[:1] == ["yt-auth"]:
        return upload.yt_auth()
    ap = argparse.ArgumentParser(prog="shorts")
    ap.add_argument("--ig", action="store_true", help="channel.json 의 ig_accounts 릴스 수집(댓글 많은 순)")
    ap.add_argument("--upload", help="쉼표 구분: youtube,instagram,tiktok")
    ap.add_argument("--show-browser", action="store_true")
    ap.add_argument("--refs", help="수동 레퍼런스 CSV (없으면 YouTube API 로 전날 상위 수집)")
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--limit", type=int, default=5, help="하루 제작 편수")
    ap.add_argument("--plan-only", action="store_true", help="기획서/메타데이터만 생성")
    run(ap.parse_args(argv))


if __name__ == "__main__":
    main()
