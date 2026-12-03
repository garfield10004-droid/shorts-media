"""틱톡 refresh token 최초 발급 도우미 (내 PC 에서 한 번만 실행).

  1) python -m pipeline.tiktok_auth url      -> 로그인·동의 주소 출력 (브라우저에서 열기)
  2) 동의 후 리다이렉트된 주소의 code=... 값을 복사
  3) python -m pipeline.tiktok_auth exchange <code>   -> refresh_token 출력 (GitHub 시크릿 TIKTOK_REFRESH_TOKEN 에 저장)

필요 환경변수: TIKTOK_CLIENT_KEY, TIKTOK_CLIENT_SECRET, TIKTOK_REDIRECT_URI(틱톡 앱에 등록한 값과 정확히 일치)
비밀값은 채팅에 붙여 넣지 말고 PC 터미널에서만 다룰 것.
"""
import os, sys, urllib.parse
import requests

API = "https://open.tiktokapis.com"
SCOPE = os.getenv("TIKTOK_SCOPE") or "user.info.basic,video.publish"  # 바로 게시(Direct Post)만 사용


def auth_url():
    q = {"client_key": os.environ["TIKTOK_CLIENT_KEY"].strip(), "scope": SCOPE, "response_type": "code",
         "redirect_uri": os.environ["TIKTOK_REDIRECT_URI"].strip(), "state": "shorts"}
    return "https://www.tiktok.com/v2/auth/authorize/?" + urllib.parse.urlencode(q)


def exchange(code):
    j = requests.post(f"{API}/v2/oauth/token/", data={
        "client_key": os.environ["TIKTOK_CLIENT_KEY"].strip(), "client_secret": os.environ["TIKTOK_CLIENT_SECRET"].strip(),
        "code": urllib.parse.unquote(code), "grant_type": "authorization_code",
        "redirect_uri": os.environ["TIKTOK_REDIRECT_URI"].strip()},
        headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=30).json()
    if "refresh_token" not in j:
        sys.exit(f"실패: {j.get('error')} / {j.get('error_description')}")
    return j


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "url":
        print(auth_url())
    elif len(sys.argv) >= 3 and sys.argv[1] == "exchange":
        j = exchange(sys.argv[2])
        print("권한:", j.get("scope"), "| refresh_token 유효(초):", j.get("refresh_expires_in"))
        print("TIKTOK_REFRESH_TOKEN =", j["refresh_token"])
    else:
        print(__doc__)
