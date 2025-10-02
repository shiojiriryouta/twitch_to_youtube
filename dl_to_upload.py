from twitch_dl import fetch_twitch_vod
from ass_gen import comments_to_ass
from video_gen import burn_ass_to_video
from upload import upload_video
from pathlib import Path

def dl_to_upload(url):
    mp4, chat,basename = fetch_twitch_vod(url)
    out_dir = Path(mp4).parent
    ass_path = out_dir / "overlay.ass"
    out_mp4  = out_dir / "video_with_comments.mp4"

    comments_to_ass(str(chat), str(ass_path))
    burn_ass_to_video(str(mp4), str(ass_path), str(out_mp4))
    upload_video(str(out_mp4))
    
if __name__ == "__main__":
  dl_to_upload("https://www.twitch.tv/videos/2552659242")