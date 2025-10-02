#!/usr/bin/env python3
# twitch_vod_min.py
# ※ 自分の権限のあるコンテンツだけで使ってください（規約・法令順守）

import os, subprocess, json, re
from pathlib import Path

# --- 単体実行用の設定（ここを書き換えるか、環境変数で上書き） ---
DEFAULT_URL      = "https://www.twitch.tv/videos/2552659242"                 # 例: "https://www.twitch.tv/videos/1234567890"
DEFAULT_OUTDIR   = "videos"        # 例: "downloads"
DEFAULT_BASENAME = None               # 例: "my_vod"（None なら自動抽出 or "vod"）
DEFAULT_QUALITY  = "source"           # "source"/"1080p"/"720p"/"480p"/"360p"/"best"
DEFAULT_FMT      = None               # 例: 'bv*[height<=720]+ba/b'（指定時は QUALITY より優先）

def _quality_to_format(q):
    # 人間向け → yt-dlp の format 文字列
    q = (q or "best").lower()
    if q in ("source", "best"): return 'bv*+ba/b'
    if q in ("1080p","1080"):  return 'bv*[height=1080]+ba/bv*[height<=1080]+ba/b'
    if q in ("720p","720"):    return 'bv*[height=720]+ba/bv*[height<=720]+ba/b'
    if q in ("480p","480"):    return 'bv*[height=480]+ba/bv*[height<=480]+ba/b'
    if q in ("360p","360"):    return 'bv*[height=360]+ba/bv*[height<=360]+ba/b'
    return 'bv*+ba/b'  # デフォルト

def fetch_twitch_vod(url, outdir="videos", basename=None, quality="source", fmt=None):
    if not url:
        raise RuntimeError("URL を指定してください")
    print("動画をダウンロード中...")
    outdir = Path(outdir)
    # parents=True：上位ディレクトリが存在しなくても、自動的に全部まとめて作ってくれる。
    # exist_ok=True：すでに同じ名前のディレクトリが存在していてもエラーを出さずスルーする。
    outdir.mkdir(parents=True, exist_ok=True)

    # ベース名（未指定ならVOD ID→なければ"vod"）
    if not basename:
        m = re.search(r"/videos/(\d+)", url)
        basename = m.group(1) if m else "vod"

    # --- ここで専用フォルダを作成 ---
    save_dir = outdir / basename
    save_dir.mkdir(parents=True, exist_ok=True)

    # 保存先ファイル
    out_mp4  = save_dir / "video.mp4"
    out_json = save_dir / "comments.json"
    # fmt が指定されていれば、それを使う。指定されていなければ、quality を使って自動変換する。
    format_str = (fmt or "").strip() or _quality_to_format(quality)

    # 動画ダウンロード
    cmd_vid = [
        "yt-dlp", "-f", format_str, "--merge-output-format", "mp4",
        "-o", str(out_mp4), url
    ]
    #? コマンドを実行，cmd_vid：コマンド文，capture_output=True：標準出力を取得，text=True：標準出力をテキストとして取得
    p = subprocess.run(cmd_vid, capture_output=True, text=True)
    #? 成功失敗を判定：p.returncodeはコマンドの終了コード。成功なら 0、失敗なら 0以外
    if p.returncode != 0:
        raise RuntimeError(f"yt-dlp 失敗:\n{p.stdout}\n{p.stderr}")
    print("動画のダウンロードが終わりました")

    # コメントダウンロード
    print("コメントをダウンロード中...")
    try:
        from chat_downloader import ChatDownloader
        chat = ChatDownloader().get_chat(url)
        msgs = []
        for m in chat:
            msgs.append(m)
        out_json.write_text(json.dumps(msgs, ensure_ascii=False, indent=2), encoding="utf-8")
        print("コメントのダウンロードが終わりました")
    except Exception as e:
        cmd_chat = ["chat_downloader", url, "--output", str(out_json)]
        pc = subprocess.run(cmd_chat, capture_output=True, text=True)
        if pc.returncode != 0:
            raise RuntimeError(f"chat_downloader 失敗: {e}\n{pc.stdout}\n{pc.stderr}")

    return out_mp4, out_json,basename


# --- 単体実行（CLI引数は使わない）：定数 or 環境変数から設定を読む ---
if __name__ == "__main__":
    # 環境変数で上書きできるようにしておく（CLI入力ではない）
    url      = os.environ.get("TWITCH_URL",      DEFAULT_URL)
    outdir   = os.environ.get("TWITCH_OUTDIR",   DEFAULT_OUTDIR)
    basename = os.environ.get("TWITCH_BASENAME", DEFAULT_BASENAME)
    quality  = os.environ.get("TWITCH_QUALITY",  DEFAULT_QUALITY)
    fmt      = os.environ.get("TWITCH_FORMAT",   DEFAULT_FMT)

    # URL 未設定なら案内して終了（引数は受けない方針）
    if not url:
        raise SystemExit(
            "単体実行モードです。\n"
            "1) このファイル上部の DEFAULT_URL を設定するか、\n"
            "2) 環境変数 TWITCH_URL に URL を設定してください。\n"
            "例:  TWITCH_URL=https://www.twitch.tv/videos/1234567890 python twitch_vod_min.py"
        )

    mp4, chat = fetch_twitch_vod(url, outdir=outdir, basename=basename, quality=quality, fmt=fmt)
    print("[done] 完了:", mp4, chat)
