#!/usr/bin/env python3

import os
import sys
import time
import random
from json import loads

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
import argparse

# ===================== 設定（デフォルト値・必要に応じて編集） =====================
CLIENT_SECRETS_FILE = "client_secrets.json"
TOKEN_FILE = "token.json"
YOUTUBE_UPLOAD_SCOPE = ["https://www.googleapis.com/auth/youtube.upload"]
YOUTUBE_API_SERVICE_NAME = "youtube"
YOUTUBE_API_VERSION = "v3"

# CLI で未指定のときに使うデフォルト（単体実行の簡易モード用）
DEFAULTS = {
    "file": "test/jun_clip.mp4",                 # 例: "example.mp4"
    "title": "テスト動画2",
    "description": "説明文です\nこれは2行目です．\nリンクも貼れますhttps://www.twitch.tv/videos/2552659242",
    "category": "24",             # 22 = People & Blogs
    "keywords": "加藤純一,python,upload",
    "privacyStatus": "public",  # public / private / unlisted
    "chunk_size": -1,             # -1: 一括送信（レジューム可）
    "show_progress": True,
}

# リトライ系
MAX_RETRIES = 3
RETRIABLE_STATUS_CODES = [429, 500, 502, 503, 504]
RETRIABLE_REASONS = {
    "rateLimitExceeded",
    "userRateLimitExceeded",
    "quotaExceeded",
    "backendError",
    "internalError",
}
RETRIABLE_EXCEPTIONS = (IOError, ConnectionError)


# ===================== 認証・サービス生成 =====================
def get_authenticated_service(client_secrets_file=CLIENT_SECRETS_FILE,
                              token_file=TOKEN_FILE,
                              scopes=YOUTUBE_UPLOAD_SCOPE):
    creds = None
    if os.path.exists(token_file):
        creds = Credentials.from_authorized_user_file(token_file, scopes)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(client_secrets_file, scopes)
            creds = flow.run_local_server(port=0)
        with open(token_file, "w") as f:
            f.write(creds.to_json())

    return build(YOUTUBE_API_SERVICE_NAME, YOUTUBE_API_VERSION, credentials=creds)


# ===================== アップロード本体（外部から呼び出し可） =====================
def upload_video(file,
                 title="Test Title",
                 description="Test Description",
                 category="22",
                 keywords="",
                 privacy_status="public",
                 youtube=None,
                 client_secrets_file=CLIENT_SECRETS_FILE,
                 token_file=TOKEN_FILE,
                 chunk_size=100*1024*1024,
                 show_progress=True):
    """
    外部モジュールとして使うための関数。
    戻り値: 成功時はアップロードされた YouTube の videoId（文字列）
    """
    print("アップロード中...")
    if not file or not os.path.exists(file):
        raise FileNotFoundError("動画ファイルが見つかりません: {}".format(file))

    # youtube サービスを外部から渡されなければここで作る
    if youtube is None:
        youtube = get_authenticated_service(
            client_secrets_file=client_secrets_file,
            token_file=token_file,
            scopes=YOUTUBE_UPLOAD_SCOPE
        )

    tags = None
    if keywords:
        tags = [t.strip() for t in keywords.split(",") if t.strip()]

    body = dict(
        snippet=dict(
            title=title,
            description=description,
            tags=tags,
            categoryId=category
        ),
        status=dict(
            privacyStatus=privacy_status,
            selfDeclaredMadeForKids=False   # ✅ 常に「子供向けではない」に設定
        )
    )

    media = MediaFileUpload(file, chunksize=chunk_size, resumable=True)

    insert_request = youtube.videos().insert(
        part=",".join(body.keys()),
        body=body,
        media_body=media
    )

    video_id = _resumable_upload(insert_request, show_progress=show_progress)
    print("アップロードが完了しました")
    return video_id


# ===================== レジューム対応アップロード（内部関数） =====================
def _is_retriable_http_error(e):
    try:
        if hasattr(e, "resp") and getattr(e.resp, "status", None) in RETRIABLE_STATUS_CODES:
            return True
        payload = loads(e.content.decode("utf-8", errors="ignore"))
        reasons = {
            err.get("reason")
            for err in payload.get("error", {}).get("errors", [])
            if isinstance(err, dict)
        }
        return bool(RETRIABLE_REASONS & reasons)
    except Exception:
        return False


def _resumable_upload(insert_request, show_progress=True):
    response = None
    error = None
    retry = 0
    last_prog = -1

    while response is None:
        try:
            status, response = insert_request.next_chunk()
            if status and show_progress:
                prog = int(status.progress() * 100)
                if prog != last_prog:
                    print(f"Progress: {prog}%")
                    last_prog = prog

            if response is not None:
                vid = response.get("id")
                if vid:
                    print(f"✅ Upload success. Video ID: {vid}")
                    return vid
                else:
                    sys.exit(f"Unexpected response: {response}")

        except HttpError as e:
            if _is_retriable_http_error(e):
                error = f"Retriable HTTP error {getattr(e.resp, 'status', '?')}: {e}"
            else:
                # リトライ不可のエラーはそのまま投げる
                raise
        except RETRIABLE_EXCEPTIONS as e:
            error = f"Retriable error: {e}"

        if error:
            print(error)
            retry += 1
            if retry > MAX_RETRIES:
                sys.exit("❌ Max retries exceeded.")
            sleep_seconds = random.uniform(0, 2 ** retry)
            print(f"⏳ Sleep {sleep_seconds:.1f}s and retry...")
            time.sleep(sleep_seconds)
            error = None


# ===================== 単体実行（CLI）用エントリ =====================
def main():
    parser = argparse.ArgumentParser(description="YouTube uploader (CLI & module)")
    parser.add_argument("--file", help="Video file to upload")
    parser.add_argument("--title", default=None, help="Video title")
    parser.add_argument("--description", default=None, help="Video description")
    parser.add_argument("--category", default=None, help="Numeric video category (e.g., 22)")
    parser.add_argument("--keywords", default=None, help="Comma-separated tags")
    parser.add_argument("--privacyStatus", choices=("public", "private", "unlisted"), default=None,
                        help="Video privacy status")
    parser.add_argument("--chunk-size", type=int, default=None, help="Upload chunk size bytes (-1 for single request)")
    parser.add_argument("--no-progress", action="store_true", help="Hide progress output")
    args = parser.parse_args()

    # CLI指定が無い項目は DEFAULTS を補完
    cfg = {
        "file": args.file if args.file is not None else DEFAULTS["file"],
        "title": args.title if args.title is not None else DEFAULTS["title"],
        "description": args.description if args.description is not None else DEFAULTS["description"],
        "category": args.category if args.category is not None else DEFAULTS["category"],
        "keywords": args.keywords if args.keywords is not None else DEFAULTS["keywords"],
        "privacyStatus": args.privacyStatus if args.privacyStatus is not None else DEFAULTS["privacyStatus"],
        "chunk_size": args.chunk_size if args.chunk_size is not None else DEFAULTS["chunk_size"],
        "show_progress": not args.no_progress if args.no_progress is not None else DEFAULTS["show_progress"],
    }

    if not cfg["file"]:
        sys.exit("アップロードするファイルを指定してください。例: --file=example.mp4（または DEFAULTS['file'] を設定）")
    if not os.path.exists(cfg["file"]):
        sys.exit("指定された動画ファイルが存在しません: {}".format(cfg["file"]))

    youtube = get_authenticated_service()
    try:
        vid = upload_video(
            file=cfg["file"],
            title=cfg["title"],
            description=cfg["description"],
            category=cfg["category"],
            keywords=cfg["keywords"],
            privacy_status=cfg["privacyStatus"],
            youtube=youtube,
            client_secrets_file=CLIENT_SECRETS_FILE,
            token_file=TOKEN_FILE,
            chunk_size=cfg["chunk_size"],
            show_progress=cfg["show_progress"],
        )
        print("Video ID:", vid)
    except HttpError as e:
        print(f"HTTP error {getattr(e.resp, 'status', '?')}: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
