"""Check an edited narration timeline using Python 3.9+ (standard library).

python3 check_voice_timeline.py 对时.json 一分钟版.srt 口播.txt --fps 30 --min-gap .30 --ratio 1 --stamps 5

JSON: ids in playback order, frames (zero-based boundaries incl. exclusive end),
blocks (speech start/end pairs in seconds), stamps (shot id -> impact frame),
ratio (post-synthesis duration multiplier). Optional thresholds are project choices.
Checks exported subtitles, not intermediate cues. Listen to the render separately.
"""
import argparse
import json
import math
import re
from pathlib import Path


def check(args):
    data = json.loads(args.timeline.read_text(encoding="utf-8-sig"))
    ids = list(map(str, data["ids"]))
    frames = data["frames"]
    if not ids or len(set(ids)) != len(ids) or len(frames) != len(ids) + 1:
        raise ValueError("镜号重复或镜头边界数不符")
    if frames[0] != 0 or any(type(f) is not int for f in frames) or any(
        a >= b for a, b in zip(frames, frames[1:])
    ):
        raise ValueError("帧边界应从零严格递增")
    if not math.isfinite(args.fps) or args.fps <= 0 or args.min_gap < 0:
        raise ValueError("帧率或间隔参数错误")
    end = frames[-1] / args.fps
    gaps = []
    prev = None
    for i, (start, stop) in enumerate(data["blocks"], 1):
        if not 0 <= start < stop <= end + .001:
            raise ValueError(f"第{i}段人声越界")
        if prev is not None:
            gaps.append(start - prev)
            if gaps[-1] + 1e-8 < args.min_gap:
                raise ValueError(f"第{i}段前间隔不足或重叠")
        prev = stop
    if prev is None:
        raise ValueError("缺人声段")
    if args.ratio is not None and not math.isclose(data["ratio"], args.ratio, abs_tol=.0001):
        raise ValueError("后期时长倍率不符")
    stamps = data.get("stamps", {})
    if args.stamps is not None and len(stamps) != args.stamps:
        raise ValueError("落章数量不符")
    for key, frame in stamps.items():
        i = ids.index(key)
        if type(frame) is not int or not frames[i] <= frame < frames[i + 1]:
            raise ValueError(f"落章越出镜头 {key}")

    def seconds(s):
        if not re.fullmatch(r"\d{2,}:[0-5]\d:[0-5]\d,\d{3}", s):
            raise ValueError("SRT 时码格式错误")
        h, m, sec, ms = map(int, re.split("[:,]", s))
        return 3600*h + 60*m + sec + ms/1000

    texts = []
    last = 0
    for part in re.split(r"\n[ \t]*\n+", args.srt.read_text(encoding="utf-8-sig").strip()):
        num, span, text = part.split("\n", 2)
        start, stop = map(seconds, span.split(" --> "))
        if not text.strip() or not last <= start < stop <= end + .001:
            raise ValueError(f"字幕 {num} 空白、重叠或越界")
        texts.append(text)
        last = stop
    if "".join("".join(texts).split()) != "".join(args.script.read_text(encoding="utf-8-sig").split()):
        raise ValueError("字幕拼回与发布稿不一致（只忽略空白）")
    print(f"{end:.3f}s | {len(ids)}镜 | {len(texts)}条字幕 | {len(stamps)}章 | 间隔秒",
          *(round(gap, 3) for gap in gaps))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("timeline", "srt", "script"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--fps", type=float, required=True)
    parser.add_argument("--min-gap", type=float, default=0)
    parser.add_argument("--ratio", type=float)
    parser.add_argument("--stamps", type=int)
    try:
        check(parser.parse_args())
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        parser.exit(1, f"检查未通过：{exc}\n")
