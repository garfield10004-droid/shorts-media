#!/usr/bin/env python3
"""사용: python pipeline.py [--dry-run] [--upload] [--limit N] [--id 상품id]"""
import argparse, json, os, shutil, sys, yaml
import state, scriptgen, tts, compose

def run(args):
    here = os.path.dirname(os.path.abspath(__file__)); os.chdir(here)
    cfg = yaml.safe_load(open("config.yaml"))
    products = json.load(open(args.products))
    os.makedirs(cfg["output_dir"], exist_ok=True)
    done = 0
    for p in products:
        if args.id and p["id"] != args.id: continue
        if state.is_done(cfg["state_file"], p["id"]):
            print(f"건너뜀(이미 업로드): {p['id']}"); continue
        if args.limit and done >= args.limit: break
        print(f"== {p['id']} 제작 시작")
        script = scriptgen.generate(p, cfg, args.dry_run)
        work = os.path.join(cfg["output_dir"], p["id"]); os.makedirs(work, exist_ok=True)
        audios, durs = [], []
        for i, sc in enumerate(script["scenes"]):
            ap = os.path.join(work, f"a{i}.mp3")
            tts.synth(sc["narration"], ap, cfg, args.dry_run)
            audios.append(ap); durs.append(tts.duration(ap))
        out = os.path.join(cfg["output_dir"], f"{p['id']}.mp4")
        compose.build(p, script, audios, durs, cfg, work, out)
        desc = f"{script['description']}\n\n상품 보기: {p['link']}\n\n{cfg['disclosure']}"
        json.dump({**script, "description": desc}, open(os.path.join(work, "script.json"), "w"),
                  ensure_ascii=False, indent=2)
        state.mark(cfg["state_file"], p["id"], status="rendered", file=out)
        print(f"   영상 완료: {out} ({sum(durs):.1f}초)")
        if args.upload:
            import uploader
            vid = uploader.upload(out, script["title"], desc, script["tags"], cfg)
            state.mark(cfg["state_file"], p["id"], status="uploaded", youtube_id=vid)
            print(f"   업로드 완료: https://youtube.com/shorts/{vid}")
        done += 1
    print(f"끝. 처리 {done}건")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--products", default="products.json")
    ap.add_argument("--dry-run", action="store_true", help="API 키/네트워크 없이 시험 제작")
    ap.add_argument("--upload", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--id")
    run(ap.parse_args())
