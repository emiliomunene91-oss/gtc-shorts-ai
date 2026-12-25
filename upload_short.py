import json
import subprocess
import sys
from pathlib import Path
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

def probe(path: str):
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,duration", "-of", "json", path,
    ], text=True)
    s = json.loads(out)["streams"][0]
    return int(s["width"]), int(s["height"]), float(s["duration"])

def upload_short(mp4_path: str, title: str, secrets_path: str, token_path: str):
    w, h, dur = probe(mp4_path)
    if h < w or dur > 180.0:
        raise ValueError(f"Rejected {mp4_path}: {w}x{h}, {dur:.1f}s is not valid for Shorts.")

    if "#shorts" not in title.lower():
        title = f"{title.strip()} #Shorts"

    flow = InstalledAppFlow.from_client_secrets_file(secrets_path, SCOPES)
    creds = None
    token_file = Path(token_path)
    if token_file.exists():
        from google.oauth2.credentials import Credentials
        creds = Credentials.from_authorized_user_file(str(token_file), SCOPES)
    if not creds or not creds.valid:
        creds = flow.run_local_server(port=0)
        token_file.write_text(creds.to_json())

    yt = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": title[:100],
            "description": "Clipped automatically for YouTube Shorts.\n\n#Shorts",
            "categoryId": "28",
        },
        "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False},
    }
    media = MediaFileUpload(mp4_path, mimetype="video/mp4", resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    res = None
    while res is None:
        _, res = req.next_chunk()
    print(f"Uploaded video ID: {res['id']}")

if __name__ == "__main__":
    upload_short(sys.argv[1], sys.argv[2], "secrets/client_secret.json", "secrets/token.json")