import os
import re
import string
import subprocess
import tempfile
import time
from pathlib import Path

import requests

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
if not BOT_TOKEN:
    raise ValueError("TELEGRAM_BOT_TOKEN not set")

API = f"https://api.telegram.org/bot{BOT_TOKEN}"
STATE_FILE = Path("last_update_id.txt")
MAX_FILE_SIZE = 48 * 1024 * 1024
AUDIO_SPEED = os.environ.get("AUDIO_SPEED", "1")
AUDIO_BITRATE = os.environ.get("AUDIO_BITRATE", "128")
AUDIO_QUALITY = f"{AUDIO_BITRATE}K" if AUDIO_BITRATE else AUDIO_SPEED

ALLOWED_USERS_RAW = os.environ.get("ALLOWED_TG_USER_IDS", "")
ALLOWED_USERS = None
if ALLOWED_USERS_RAW:
    ALLOWED_USERS = {int(x.strip()) for x in ALLOWED_USERS_RAW.split(",") if x.strip()}

YOUTUBE_COOKIES = os.environ.get("YOUTUBE_COOKIES", "")

PATTERNS = [
    re.compile(r"(?:https?://)?(?:www\.)?youtube\.com/watch\?v=([\w-]+)"),
    re.compile(r"(?:https?://)?(?:www\.)?youtube\.com/live/(?:v=)?([\w-]+)"),
    re.compile(r"(?:https?://)?youtu\.be/([\w-]+)"),
]


INVALID_CHARS = r'<>:"/\|?*'


def sanitize_title(title: str) -> str:
    for c in INVALID_CHARS:
        title = title.replace(c, "")
    title = "".join(c for c in title if c.isprintable() and ord(c) >= 32)
    title = title[:100].rstrip(" .")
    return title or "audio"


def extract_ids(text: str) -> list[str]:
    ids = []
    for p in PATTERNS:
        ids.extend(p.findall(text))
    return ids


def download_audio(video_id: str, out_dir: str):
    url = f"https://www.youtube.com/watch?v={video_id}"

    # Handle cookies for YouTube bot detection
    cookies_path = None
    if YOUTUBE_COOKIES:
        cookies_path = Path(out_dir) / "cookies.txt"
        cookies_path.write_text(YOUTUBE_COOKIES)

    title = None
    try:
        cmd_title = [
            "yt-dlp",
            "--print", "title",
            "--no-playlist",
            "--extractor-args", "youtube:player_client=android,web_creator",
            url
        ]
        if cookies_path:
            cmd_title.extend(["--cookies", str(cookies_path)])

        title = subprocess.run(
            cmd_title,
            capture_output=True, text=True, check=True, timeout=30
        ).stdout.strip()
    except subprocess.CalledProcessError as e:
        print(f"yt-dlp failed to get title for {video_id}: {e.stderr}")
    except subprocess.TimeoutExpired:
        print(f"yt-dlp timed out getting title for {video_id}")
    except Exception as e:
        print(f"Error fetching title for {video_id}: {e}")

    # Fallback to video_id if title fetching failed
    if not title:
        title = video_id
        print(f"Using fallback title '{video_id}' for downloading")
    
    safe = sanitize_title(title)

    tmpl = os.path.join(out_dir, f"{safe}.%(ext)s")
    cmd = [
        "yt-dlp", "-x", "--audio-format", "mp3",
        "--audio-quality", AUDIO_QUALITY,
        "--no-playlist",
        "--extractor-args", "youtube:player_client=android,web_creator",
        "-o", tmpl,
        url,
    ]
    if cookies_path:
        cmd.extend(["--cookies", str(cookies_path)])
    
    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=300)
    except subprocess.CalledProcessError as e:
        print(f"yt-dlp failed to download {video_id}: {e.stderr}")
        return None
    except subprocess.TimeoutExpired:
        print(f"yt-dlp download timed out for {video_id}")
        return None
    except Exception as e:
        print(f"Error downloading {video_id}: {e}")
        return None
    
    files = list(Path(out_dir).glob("*.mp3"))
    if not files:
        print(f"No MP3 file found for {video_id}")
        return None
    return str(files[0]), title


def send_audio(chat_id: int, path: str, title: str):
    size = os.path.getsize(path)
    if size > MAX_FILE_SIZE:
        print(f"File too large ({size} bytes), skipping: {title}")
        return

    with open(path, "rb") as f:
        r = requests.post(
            f"{API}/sendAudio",
            data={"chat_id": chat_id, "title": title},
            files={"audio": f},
        )

    if r.ok:
        print(f"Sent: {title}")
    else:
        print(f"Send failed: {r.text}")


def main():
    offset = 0
    if STATE_FILE.exists():
        offset = int(STATE_FILE.read_text().strip())
    fetch_offset = offset + 1

    r = requests.get(f"{API}/getUpdates", params={"offset": fetch_offset, "timeout": 30})
    if not r.ok:
        print(f"getUpdates error: {r.text}")
        STATE_FILE.write_text(str(offset))
        return

    updates = r.json().get("result", [])
    now = time.time()
    cutoff = 4 * 3600
    max_id = offset

    for upd in updates:
        uid = upd["update_id"]
        if uid > max_id:
            max_id = uid

        msg = upd.get("message", {})
        chat_id = msg.get("chat", {}).get("id")
        text = msg.get("text", "")
        msg_date = msg.get("date", 0)

        if not chat_id or not text or now - msg_date > cutoff:
            continue

        if ALLOWED_USERS is not None and chat_id not in ALLOWED_USERS:
            print(f"Skipping unauthorized user {chat_id}")
            continue

        ids = extract_ids(text)
        if not ids:
            continue

        print(f"Processing {ids} for chat {chat_id}")

        with tempfile.TemporaryDirectory() as tmp:
            for vid in set(ids):
                res = download_audio(vid, tmp)
                if res:
                    fp, title = res
                    send_audio(chat_id, fp, title)
                    os.remove(fp)

    STATE_FILE.write_text(str(max_id))
    print(f"Updated offset to {max_id}")


if __name__ == "__main__":
    main()
