"""YouTube Data API 업로드. 최초 1회 브라우저 로그인(OAuth) 후 token.json 에 저장."""
import os
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

def _service():
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    creds = None
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file("client_secret.json", SCOPES)
            creds = flow.run_local_server(port=0)
        open("token.json", "w").write(creds.to_json())
    return build("youtube", "v3", credentials=creds)

def upload(path, title, description, tags, cfg):
    from googleapiclient.http import MediaFileUpload
    yt = _service()
    body = {"snippet": {"title": title[:95] + " #Shorts", "description": description,
                        "tags": tags, "categoryId": cfg["category_id"]},
            "status": {"privacyStatus": cfg["privacy"], "selfDeclaredMadeForKids": False}}
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(path, resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return resp["id"]
