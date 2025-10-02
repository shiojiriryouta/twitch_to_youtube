# twitch_archive_checker.py
# 目的:
#   チャンネルURLを入れると、
#   1) いま配信中なら False を返す
#   2) 配信していなければ最新アーカイブを確認し、
#      - CSVに同じ動画IDがあれば False
#      - なければ CSV に書き足して True と “元のAPIレスポンス(JSON)” を返す
#
# 使いどころ:
#   新しいアーカイブが出たタイミングだけ何か処理したい（ダウンロード・通知など）という用途

import csv
import re
from pathlib import Path
import requests
from urllib.parse import urlparse

# （必要に応じて書き換え）
CLIENT_ID = "0e9785xgx62temgurcgemsjuhqhltw"
TOKEN     = "5gcpph25s6o12pm6wh7gie4pigzkn3"  # App Access Token（Client Credentials でもらうやつ）
DEFAULT_CSV = Path(__file__).parent / "archive_log.csv"  # 同じフォルダにCSVを作成

def _headers(client_id: str, token: str):
    # Twitch API を叩くときに毎回つける名札のようなもの（だれのアプリか・持ってる鍵は？）
    return {"Client-ID": client_id, "Authorization": f"Bearer {token}"}

# ========= CSV 関連（保存ノート的なもの） =========

def _ensure_csv(csv_path: Path):
    """
    CSV（記録ノート）が無ければ作る。
    ここでは「どの動画をもう処理したか」をメモします。
    """
    if not csv_path.exists():
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow([
                "video_id", "stream_id", "user_id", "login", "display_name",
                "title", "url", "created_at", "duration", "view_count"
            ])

def _csv_has_video(csv_path: Path, video_id: str) -> bool:
    """
    その動画IDが、もうCSVに書かれているか？（= もう処理済みか？）をチェック
    """
    if not csv_path.exists():
        return False
    with csv_path.open("r", newline="", encoding="utf-8") as f:
        r = csv.reader(f)
        _ = next(r, None)  # 1行目のヘッダは読み飛ばし
        for row in r:
            if row and row[0] == video_id:  # 1列目が video_id
                return True
    return False

def _append_archive(csv_path: Path, video: dict, user: dict):
    """
    新しい動画をCSVに1行追記する（= “この動画はもう扱ったよ”と記録）
    """
    with csv_path.open("a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow([
            video.get("id"),
            video.get("stream_id"),
            video.get("user_id"),
            user.get("login"),
            user.get("display_name"),
            video.get("title"),
            video.get("url"),
            video.get("created_at"),
            video.get("duration"),
            video.get("view_count"),
        ])

# ========= 便利関数 =========

def _extract_login_from_url(url: str) -> str:
    """
    入力: 例) https://www.twitch.tv/kato_junichi0817
    出力: login名（ここでは "kato_junichi0817"）
    """
    parsed = urlparse(url)
    path = parsed.path.strip("/")
    if not path:
        raise ValueError("チャンネルURLが不正です（/の後ろが空）")
    login = path.split("/")[0]  # 先頭のパーツだけ拾う
    # login は通常 英数字と _ のみ。おかしければ弾く
    if not re.match(r"^[A-Za-z0-9_]+$", login):
        raise ValueError(f"チャンネル名(login)の判定に失敗: {login}")
    return login

# ========= Twitch API 呼び出し =========

def _get_user_by_login(login: str, headers: dict) -> dict | None:
    """
    login名からユーザー情報を1件もらう。
    ここで user_id（=内部のID）が手に入る。
    """
    r = requests.get(
        "https://api.twitch.tv/helix/users",
        headers=headers, params={"login": login}, timeout=30
    )
    r.raise_for_status()
    js = r.json()
    return js["data"][0] if js.get("data") else None

def _is_live(user_id: str, headers: dict) -> bool:
    """
    いま配信中かどうか？（配信中なら data が1件以上ある）
    """
    r = requests.get(
        "https://api.twitch.tv/helix/streams",
        headers=headers, params={"user_id": user_id}, timeout=30
    )
    r.raise_for_status()
    js = r.json()
    return bool(js.get("data"))

def _get_latest_archive_raw(user_id: str, headers: dict) -> dict:
    """
    最新のアーカイブ動画（1件）を “元の形のまま” 返す。
    例: {'data': [ {...} ], 'pagination': {...}}
    """
    r = requests.get(
        "https://api.twitch.tv/helix/videos",
        headers=headers,
        params={"user_id": user_id, "type": "archive", "first": 1},
        timeout=30
    )
    r.raise_for_status()
    return r.json()

# ========= 公開: これだけ呼べばOK！ =========

def upsert_latest_archive_if_offline(
    channel_url: str,
    csv_path: Path = DEFAULT_CSV,
    client_id: str = CLIENT_ID,
    token: str = TOKEN,
) -> tuple[bool, dict | None]:
    """
    入力: チャンネルURL（例: "https://www.twitch.tv/xxxxx"）
    出力: (True/False, JSONまたはNone)
      - 配信中なら (False, None)
      - 配信していなければ最新アーカイブをチェック
          - 既にCSVにあるなら (False, None)
          - CSVに無ければ “CSVに追記して” (True, そのままのJSON)
            ※ JSON は helix/videos のレスポンスそのまま:
               {'data': [ {...動画...} ], 'pagination': {...}}

    イメージ:
      “新しいアーカイブを見つけたら True と中身を返す。
        そうでなければ False（何もしない）”
    """
    headers = _headers(client_id, token)

    # 1) URL から login名を取り出す（例: "kato_junichi0817"）
    login = _extract_login_from_url(channel_url)

    # 2) login からユーザー情報（特に user_id）を取る
    user = _get_user_by_login(login, headers=headers)
    if not user:
        # ユーザーがそもそも存在しない（URLミスの可能性）
        return (False, None)

    user_id = user["id"]

    # 3) いま配信中？ → 配信中なら False
    if _is_live(user_id, headers=headers):
        return (False, None)

    # 4) 配信していなければ、最新のアーカイブを1件もらう
    videos_json = _get_latest_archive_raw(user_id, headers=headers)
    if not videos_json.get("data"):
        # アーカイブそのものが無い
        return (False, None)

    latest = videos_json["data"][0]
    video_id = latest.get("id")

    # 5) CSV（過去の記録帳）を準備し、同じ video_id があるか確認
    _ensure_csv(Path(csv_path))
    # if _csv_has_video(Path(csv_path), video_id):
    #     # すでに記録済み → 何もしない
    #     return (False, None)

    # # 6) 記録が無ければ、新規としてCSVに追記して True を返す
    # _append_archive(Path(csv_path), latest, user)
    return (True, videos_json["data"][0])

# 【独立関数】すべてのアーカイブ情報を取得
def get_all_archives(
    channel_url: str,
    client_id: str = CLIENT_ID,
    token: str = TOKEN,
    max_results: int = 100  # 最大取得件数（Twitch API の制限: 1回20件まで）
) -> list[dict]:
    """
    チャンネルのすべてのアーカイブを取得（ページネーション対応）
    
    Parameters
    ----------
    channel_url : str
        チャンネルURL（例: "https://www.twitch.tv/xxxxx"）
    max_results : int
        最大取得件数（デフォルト100件、Noneで全件）
    
    Returns
    -------
    list[dict]
        アーカイブ動画のリスト（古い順）
    """
    headers = _headers(client_id, token)
    
    # 1) URL から login名を取得
    login = _extract_login_from_url(channel_url)
    
    # 2) ユーザー情報取得
    user = _get_user_by_login(login, headers=headers)
    if not user:
        return []
    
    user_id = user["id"]
    
    # 3) ページネーションでアーカイブを全取得
    all_videos = []
    cursor = None
    
    while True:
        params = {
            "user_id": user_id,
            "type": "archive",
            "first": 20  # Twitch API の1回の最大取得数
        }
        if cursor:
            params["after"] = cursor
        
        r = requests.get(
            "https://api.twitch.tv/helix/videos",
            headers=headers,
            params=params,
            timeout=30
        )
        r.raise_for_status()
        data = r.json()
        
        videos = data.get("data", [])
        if not videos:
            break
        
        all_videos.extend(videos)
        
        # 最大件数チェック
        if max_results and len(all_videos) >= max_results:
            all_videos = all_videos[:max_results]
            break
        
        # 次のページがあるかチェック
        cursor = data.get("pagination", {}).get("cursor")
        if not cursor:
            break
    
    # 古い順に並び替え（created_at の昇順）
    all_videos.sort(key=lambda v: v.get("created_at", ""))
    
    return all_videos

# ========= 単体テスト（このファイルを直接実行したときの動き） =========
if __name__ == "__main__":
    # 例: python twitch_archive_checker.py で軽く動作確認
    test_url = "https://www.twitch.tv/kato_junichi0817"
    try:
        ok, info = upsert_latest_archive_if_offline(test_url)
        print("結果:", ok)
        if ok:
            # True のときだけ “そのままの JSON” を表示
            print("返却JSON:", info)
        else:
            print("配信中 / 既に登録済み / アーカイブなし のいずれかでした。")
    except requests.HTTPError as e:
        print("HTTPエラー:", e)
    except Exception as e:
        print("エラー:", e)
