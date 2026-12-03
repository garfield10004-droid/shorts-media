"""TikTok 업로드 1회 시연/테스트: python -m pipeline.tiktok_post <영상.mp4> ["캡션"]

환경변수: TIKTOK_CLIENT_KEY, TIKTOK_CLIENT_SECRET, TIKTOK_REFRESH_TOKEN (TIKTOK_PRIVACY 없으면 SELF_ONLY=나만 보기)
성공하면 publish_id 와 상태를 출력한다. 영상 파일 크기·상태 조회까지 보여 줘서 심사용 시연 영상에 쓰기 좋다.
"""
import os, sys, time, pathlib
import requests
from pipeline import upload


def status(publish_id):
    tok = upload.tiktok_token()
    r = requests.post(f"{upload.TT_API}/v2/post/publish/status/fetch/", json={"publish_id": publish_id},
                      headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8"},
                      timeout=30).json()
    return (r.get("data") or {}).get("status") or r.get("error", {}).get("code")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    path = pathlib.Path(sys.argv[1])
    cap = sys.argv[2] if len(sys.argv) > 2 else "test upload #shorts"
    print(f"영상: {path.name} ({path.stat().st_size/1e6:.1f} MB) / 공개범위: {os.getenv('TIKTOK_PRIVACY') or 'SELF_ONLY'}")
    res = upload.tiktok(path, cap)
    print("결과:", res)
    if res.startswith("tiktok publish_id="):
        pid = res.split("=", 1)[1]
        for _ in range(10):
            s = status(pid)
            print("처리 상태:", s)
            if s in ("PUBLISH_COMPLETE", "FAILED") or (s and s.startswith("SEND_TO_USER_INBOX")):
                break
            time.sleep(4)
