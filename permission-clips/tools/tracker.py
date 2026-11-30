"""영상 사용 허락 관리표 (permissions/tracker.csv) 도구.

사용 예:
  python tools/tracker.py add --platform tiktok --handle @cat_mochi --url https://... --lang ko
  python tools/tracker.py dm c001                # 요청 DM 문구 출력
  python tools/tracker.py requested c001         # DM 보낸 뒤 기록
  python tools/tracker.py grant c001 --proof permissions/proof/c001.png --file clips/c001.mp4
  python tools/tracker.py deny c001
  python tools/tracker.py revoke c001            # 원작자가 철회 요청 시
  python tools/tracker.py list [--status granted]
  python tools/tracker.py followup               # 재요청 대상
"""
import argparse
import json
import sys
from datetime import date, datetime

from common import (ROOT, STATUS_KO, STATUSES, TEMPLATES, get_row, load_channel,
                    read_tracker, resolve, write_tracker)


def next_id(rows):
    nums = [int(r["id"][1:]) for r in rows if r["id"][1:].isdigit()]
    return f"c{(max(nums) + 1) if nums else 1:03d}"


def cmd_add(a):
    rows = read_tracker()
    if any(r["video_url"] == a.url for r in rows):
        sys.exit(f"이미 등록된 영상입니다: {a.url}")
    handle = a.handle if a.handle.startswith("@") else "@" + a.handle
    row = {
        "id": next_id(rows), "platform": a.platform, "creator_handle": handle,
        "video_url": a.url, "lang": a.lang, "status": "candidate",
        "credit_text": a.credit or f"영상: {handle} ({a.platform})",
        "notes": a.notes or "",
    }
    rows.append(row)
    write_tracker(rows)
    print(f"등록: {row['id']} {handle} {a.url}")


def render_dm(row, channel):
    tpl = (TEMPLATES / f"dm_{row['lang'] or 'ko'}.txt").read_text(encoding="utf-8")
    return tpl.format(
        creator_handle=row["creator_handle"], video_url=row["video_url"],
        credit_text=row["credit_text"], my_channel=channel.get("my_channel", ""),
    )


def cmd_dm(a):
    rows = read_tracker()
    channel = load_channel()
    targets = rows if a.id == "all" else [get_row(rows, a.id)]
    if a.id == "all":
        targets = [r for r in rows if r["status"] == "candidate"]
    for r in targets:
        print(f"===== {r['id']} → {r['creator_handle']} ({r['platform']}) =====")
        print(render_dm(r, channel))


def set_status(clip_id, status, **extra):
    rows = read_tracker()
    row = get_row(rows, clip_id)
    row["status"] = status
    row.update({k: v for k, v in extra.items() if v is not None})
    write_tracker(rows)
    print(f"{clip_id}: {STATUS_KO[status]}")


def cmd_requested(a):
    set_status(a.id, "requested", requested_at=date.today().isoformat())


def cmd_grant(a):
    if not resolve(a.proof).exists():
        sys.exit(f"허락 증거 파일이 없습니다: {a.proof}  (DM 캡처를 먼저 저장해 주세요)")
    if a.file and not resolve(a.file).exists():
        sys.exit(f"영상 파일이 없습니다: {a.file}")
    set_status(a.id, "granted", replied_at=date.today().isoformat(),
               proof=a.proof, local_file=a.file, credit_text=a.credit)


def cmd_deny(a):
    set_status(a.id, "denied", replied_at=date.today().isoformat())


def cmd_revoke(a):
    set_status(a.id, "revoked", replied_at=date.today().isoformat())
    affected = []
    for m in sorted((ROOT / "output").glob("*/manifest.json")):
        if a.id in json.loads(m.read_text(encoding="utf-8")).get("clips", []):
            affected.append(m.parent.name)
    if affected:
        print("※ 아래 영상은 업로드처에서 바로 내려 주세요: " + ", ".join(affected))
    else:
        print("※ 이 클립을 쓴 영상 기록은 없습니다.")


def cmd_noreply(a):
    set_status(a.id, "no_reply")


def cmd_list(a):
    rows = read_tracker()
    if a.status:
        rows = [r for r in rows if r["status"] == a.status]
    for r in rows:
        print(f"{r['id']:6} {STATUS_KO.get(r['status'], r['status']):4} "
              f"{r['platform']:8} {r['creator_handle']:22} {r['video_url']}")
    counts = {}
    for r in read_tracker():
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    print("합계: " + ", ".join(f"{STATUS_KO[s]} {counts.get(s, 0)}" for s in STATUSES))


def cmd_followup(a):
    days = load_channel().get("followup_days", 7)
    today = date.today()
    for r in read_tracker():
        if r["status"] != "requested" or not r["requested_at"]:
            continue
        waited = (today - datetime.strptime(r["requested_at"], "%Y-%m-%d").date()).days
        if waited >= days:
            print(f"{r['id']} {r['creator_handle']} — {waited}일째 답장 없음 "
                  f"(한 번 더 보내거나 'noreply {r['id']}'로 정리)")


def main():
    p = argparse.ArgumentParser(description="영상 사용 허락 관리표")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("add", help="후보 영상 등록")
    s.add_argument("--platform", required=True)
    s.add_argument("--handle", required=True)
    s.add_argument("--url", required=True)
    s.add_argument("--lang", default="ko", choices=["ko", "en", "zh"])
    s.add_argument("--credit")
    s.add_argument("--notes")
    s.set_defaults(fn=cmd_add)

    s = sub.add_parser("dm", help="요청 DM 문구 출력 (id 또는 all)")
    s.add_argument("id")
    s.set_defaults(fn=cmd_dm)

    s = sub.add_parser("requested", help="DM 보냄 기록")
    s.add_argument("id")
    s.set_defaults(fn=cmd_requested)

    s = sub.add_parser("grant", help="허락 받음 기록 (증거 캡처 필수)")
    s.add_argument("id")
    s.add_argument("--proof", required=True, help="허락 DM 캡처 파일 경로")
    s.add_argument("--file", help="받은/내려받은 영상 파일 경로")
    s.add_argument("--credit", help="원작자가 원하는 출처 표기")
    s.set_defaults(fn=cmd_grant)

    for name, fn, h in [("deny", cmd_deny, "거절 기록"), ("revoke", cmd_revoke, "허락 철회 기록"),
                        ("noreply", cmd_noreply, "무응답으로 정리")]:
        s = sub.add_parser(name, help=h)
        s.add_argument("id")
        s.set_defaults(fn=fn)

    s = sub.add_parser("list", help="목록 보기")
    s.add_argument("--status", choices=STATUSES)
    s.set_defaults(fn=cmd_list)

    s = sub.add_parser("followup", help="재요청 대상 보기")
    s.set_defaults(fn=cmd_followup)

    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
