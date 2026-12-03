"""Blogger 발행용 refresh token 을 1회 발급 (내 PC에서 실행).
사용: pip install google-auth-oauthlib && python tools/get_blogger_token.py client_secret.json
브라우저에서 로그인·허용하면 BLOG_CLIENT_ID / BLOG_CLIENT_SECRET / BLOG_REFRESH_TOKEN 값을 출력한다."""
import json, sys
from google_auth_oauthlib.flow import InstalledAppFlow

flow = InstalledAppFlow.from_client_secrets_file(sys.argv[1], ["https://www.googleapis.com/auth/blogger"])
c = flow.run_local_server(port=0, access_type="offline", prompt="consent")
print("BLOG_CLIENT_ID    =", c.client_id)
print("BLOG_CLIENT_SECRET=", c.client_secret)
print("BLOG_REFRESH_TOKEN=", c.refresh_token)
