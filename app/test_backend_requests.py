import json
import urllib.request
import urllib.error
from urllib.parse import urlencode

URL = "http://127.0.0.1:8001/api/smart-clip/"

for mode in ["manual", "auto"]:
    data = {
        "source_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "subtitle_style": "bold_yellow",
        "reframe_mode": "ai_auto",
        "auto_mode": "true" if mode == "auto" else "false",
        "auto_clip_count": "1",
        "auto_clip_len_s": "15",
        "thumbnail_title": "ClipAI Test",
        "start_seconds": "0",
        "end_seconds": "15",
        "clips": "[]" if mode == "auto" else json.dumps([{"start": 0, "end": 15}]),
    }
    body = urlencode(data).encode("utf-8")
    req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"})
    print("\nMODE", mode)
    try:
        with urllib.request.urlopen(req, timeout=120) as res:
            print(res.status)
            print(res.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        print("HTTP", e.code)
        print(e.read().decode("utf-8"))
    except Exception as e:
        print("ERROR", type(e).__name__, e)
