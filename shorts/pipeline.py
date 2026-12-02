"""매일 실행: 수집 -> (미제작분) 기획 -> 렌더 -> 업로드용 메타데이터 -> 체크."""
import argparse
import datetime as dt
import json
from . import collect, config, plan, render, tracker


def load_channel():
    ch = dict(config.DEFAULT_CHANNEL)
    p = config.DATA / "channel.json"
    if p.exists():
        ch.update(json.loads(p.read_text(encoding="utf-8")))
    return ch


def run(args):
    ch = load_channel()
    day = dt.date.today().isoformat()
    refs = collect.load_csv(args.refs, args.top) if args.refs else \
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
        tracker.mark_done(ref["id"], {"date": day, "video": str(video), "title": pl["title"]})
        print("video ->", video)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="shorts")
    ap.add_argument("--refs", help="수동 레퍼런스 CSV (없으면 YouTube API 로 전날 상위 수집)")
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--limit", type=int, default=5, help="하루 제작 편수")
    ap.add_argument("--plan-only", action="store_true", help="기획서/메타데이터만 생성")
    run(ap.parse_args(argv))


if __name__ == "__main__":
    main()
