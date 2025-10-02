#!/usr/bin/env python3
"""
bulk_upload.py
--------------
Twitch チャンネルの既存アーカイブをすべて（または指定件数）
ダウンロード → ASS生成 → 焼き込み → YouTube アップロード する一括処理スクリプト

使い方:
  python bulk_upload.py
"""

import time
import re
import csv
from pathlib import Path
from channel_check import get_all_archives, _extract_login_from_url, DEFAULT_CSV, _ensure_csv, _csv_has_video, _append_archive, _get_user_by_login, _headers, CLIENT_ID, TOKEN
from twitch_dl import fetch_twitch_vod
from ass_gen import comments_to_ass
from video_gen import burn_ass_to_video
from upload import upload_video
from datetime import datetime

# ========== 設定 ==========
CHANNEL_URL = "https://www.twitch.tv/kato_junichi0817"  # 対象チャンネル
MAX_VIDEOS = None  # 処理する最大件数（Noneで全件、数値で制限）
SKIP_EXISTING = True  # CSVに記録済みの動画をスキップするか
MAX_DURATION_MINUTES = 690  # 11時間半 = 690分（これを超える動画はスキップ）
DELAY_BETWEEN_UPLOADS = 10  # アップロード間の待機時間（秒）

# ========== ユーティリティ ==========

def parse_duration(duration_str: str) -> float:
    """
    Twitch の duration 文字列（例: "12h25m37s"）を分単位に変換
    """
    match = re.match(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?", duration_str)
    if not match:
        return 0.0
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    seconds = int(match.group(3) or 0)
    return hours * 60 + minutes + seconds / 60

def check_duration(duration_str: str, max_minutes: float) -> bool:
    """配信時間が制限以内か判定"""
    total_minutes = parse_duration(duration_str)
    return total_minutes < max_minutes
def format_date_from_iso(iso_datetime: str) -> str:
    """
    ISO 8601形式の日時文字列から【YYYY/MM/DD】形式に変換
    例: '2025-09-28T09:40:43Z' → '【2025/09/28】'
    """
    try:
        dt = datetime.fromisoformat(iso_datetime.replace("Z", "+00:00"))
        return f"【{dt.year:04d}/{dt.month:02d}/{dt.day:02d}】"
    except Exception:
        return ""

# ========== メイン処理 ==========

def process_video(video: dict, user: dict) -> bool:
    """
    1本の動画を処理（ダウンロード → ASS → 焼き込み → アップロード）
    
    Returns
    -------
    bool
        成功したら True、スキップまたは失敗なら False
    """
    video_id = video.get("id")
    url = video.get("url")
    title = video.get("title", "無題")
    duration = video.get("duration", "")
    created_at = video.get("created_at", "")
    # タイトルに日付を追加
    date_suffix = format_date_from_iso(created_at)
    title_with_date = f"{title}{date_suffix}"
    
    print(f"\n{'='*60}")
    print(f"処理中: {title_with_date}")
    print(f"URL: {url}")
    print(f"時間: {duration}")
    print(f"{'='*60}")
    
    # 1) 時間チェック
    if not check_duration(duration, MAX_DURATION_MINUTES):
        print(f"⏭️  スキップ: 配信時間が{MAX_DURATION_MINUTES/60:.1f}時間を超えています")
        return False
    
    try:
        # 2) ダウンロード
        print("📥 ダウンロード開始...")
        mp4, chat, basename = fetch_twitch_vod(url)
        out_dir = Path(mp4).parent
        ass_path = out_dir / "overlay.ass"
        out_mp4 = out_dir / "video_with_comments.mp4"
        
        # 3) ASS生成
        print("📝 ASS字幕生成中...")
        comments_to_ass(str(chat), str(ass_path))
        
        # 4) 動画に焼き込み
        print("🔥 字幕焼き込み中...")
        burn_ass_to_video(str(mp4), str(ass_path), str(out_mp4))
        
        # 5) YouTube アップロード
        print("📤 YouTube アップロード中...")
        video_id_yt = upload_video(
            str(out_mp4),
            title=title_with_date,
            description=f"Twitch アーカイブ\n{url}",
            keywords="Twitch,配信アーカイブ",
            privacy_status="private"  # 必要に応じて "public" に変更
        )
        
        print(f"✅ 完了！YouTube ID: {video_id_yt}")
        
        # 6) CSV に記録
        _append_archive(DEFAULT_CSV, video, user)
        
        return True
        
    except Exception as e:
        print(f"❌ エラー: {e}")
        import traceback
        traceback.print_exc()
        return False

def bulk_upload(channel_url: str, max_videos: int = None, skip_existing: bool = True):
    """
    チャンネルの全アーカイブを一括処理
    """
    print(f"🚀 一括アップロード開始: {channel_url}")
    
    # CSV初期化
    _ensure_csv(DEFAULT_CSV)
    
    # ユーザー情報取得（CSV記録用）
    headers = _headers(CLIENT_ID, TOKEN)
    login = _extract_login_from_url(channel_url)
    user = _get_user_by_login(login, headers=headers)
    if not user:
        print("❌ チャンネルが見つかりません")
        return
    
    # 全アーカイブ取得
    print("📋 アーカイブリスト取得中...")
    videos = get_all_archives(channel_url, max_results=max_videos)
    
    if not videos:
        print("⚠️  アーカイブが見つかりませんでした")
        return
    
    print(f"📊 取得件数: {len(videos)}件（古い順）")
    
    # 1件ずつ処理
    success_count = 0
    skip_count = 0
    error_count = 0
    
    for idx, video in enumerate(videos, 1):
        video_id = video.get("id")
        
        print(f"\n[{idx}/{len(videos)}] 動画ID: {video_id}")
        
        # スキップ判定
        if skip_existing and _csv_has_video(DEFAULT_CSV, video_id):
            print("⏭️  スキップ: すでに処理済み")
            skip_count += 1
            continue
        
        # 処理実行
        if process_video(video, user):
            success_count += 1
            # 次の動画まで待機（API制限対策）
            if idx < len(videos):
                print(f"⏳ {DELAY_BETWEEN_UPLOADS}秒待機...")
                time.sleep(DELAY_BETWEEN_UPLOADS)
        else:
            error_count += 1
    
    # サマリー表示
    print(f"\n{'='*60}")
    print(f"🏁 処理完了")
    print(f"✅ 成功: {success_count}件")
    print(f"⏭️  スキップ: {skip_count}件")
    print(f"❌ エラー: {error_count}件")
    print(f"{'='*60}")

# ========== 実行 ==========

if __name__ == "__main__":
    bulk_upload(
        channel_url=CHANNEL_URL,
        max_videos=MAX_VIDEOS,
        skip_existing=SKIP_EXISTING
    )