#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Twitchコメント(JSON) → ニコ動風ASS（最小版）
- 文字数が多いほど速く流す（= 表示時間を短くする）
- 余計な機能は排除（色・縁・影は固定、エモート処理なし、CLIなし）

使い方（例）:
    from comments_to_ass_min import comments_to_ass
    comments_to_ass(
        comments_json="comments.json",
        out_ass="overlay.ass",
        width=1920, height=1080,
        font="Noto Sans CJK JP", fontsize=64,
        base_duration=8.0, shorten_per_char=0.05,
        min_duration=3.0, max_duration=8.0
    )
"""