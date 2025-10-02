from channel_check import upsert_latest_archive_if_offline
from twitch_dl import fetch_twitch_vod
from ass_gen import comments_to_ass
from video_gen import burn_ass_to_video
from upload import upload_video
from pathlib import Path
import re

# 配信時間が11時間半を超えていないかチェック
def check_duration(duration):
    match =re.match(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?", duration)
    hours   = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    seconds = int(match.group(3) or 0)
    total_minutes = hours * 60 + minutes + seconds / 60
    if total_minutes >= 690:
        return False
    return True

#　チェックからアップロードまで
def check_to_upload(streamer_url):
    ok, info = upsert_latest_archive_if_offline(streamer_url)
    print(ok,info["url"])
    if not ok:
      return
    url = info["url"]
    title = info["title"]
    duration = info["duration"]
    print(url,title,duration)
    if not check_duration(duration):
        print("配信時間が11時間半を超えてるからスキップ")
        return
    mp4, chat,basename = fetch_twitch_vod(url)
    out_dir = Path(mp4).parent
    ass_path = out_dir / "overlay.ass"
    out_mp4  = out_dir / "video_with_comments.mp4"

    comments_to_ass(str(chat), str(ass_path))
    burn_ass_to_video(str(mp4), str(ass_path), str(out_mp4))
    upload_video(str(out_mp4),title=title)
  
if __name__ == "__main__":
    while True:
        url = "https://www.twitch.tv/kato_junichi0817"
        check_to_upload(url)
        time.sleep()