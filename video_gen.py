#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
動画 + ASS字幕(弾幕) を結合して新しい動画を作成するツール

前提:
  - ffmpeg がインストールされていること
  - input.mp4 と overlay.ass があること
"""

import subprocess
from pathlib import Path

def burn_ass_to_video(input_video, input_ass, output_video):
    """
    ASS字幕を動画に焼き込む（再エンコード）
    - input_video: 元動画ファイル
    - input_ass  : ASS字幕ファイル
    - output_video: 出力動画ファイル
    """
    print("ASSを動画に焼き込んでいます")
    input_video = Path(input_video)
    input_ass = Path(input_ass)
    output_video = Path(output_video)

    if not input_video.exists():
        raise FileNotFoundError(f"動画が見つかりません: {input_video}")
    if not input_ass.exists():
        raise FileNotFoundError(f"ASSファイルが見つかりません: {input_ass}")

    cmd = [
        "ffmpeg",
        "-i", str(input_video),
        "-vf", f"ass={input_ass}",
        "-c:a", "copy",   # 音声は再エンコードせずコピー
        str(output_video)
    ]

    print("[run]", " ".join(cmd))
    subprocess.run(cmd, check=True)
    print(f"[done] {output_video} を生成しました")

# デモ実行
if __name__ == "__main__":
    burn_ass_to_video(
        input_video="videos/2552659242/video.mp4",
        input_ass="videos/2552659242/overlay.ass",
        output_video="videos/2552659242/video_with_comments.mp4"
    )
