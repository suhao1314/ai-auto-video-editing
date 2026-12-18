"""Read-only lookup for a local sticker collection. Python 3.9+, no dependencies."""
import argparse
import os
from pathlib import Path
import re

FORMATS = {"PNG": ".png", "MOV": ".mov", "WebP": ".webp", "GIF": ".gif"}
# Hints match file names, never infer an asset from a number in another edition.
HINTS = {
    "指路": "路线指引 指左 指右 快看下面 看上面",
    "提醒": "注意 划重点 仔细看", "隐私": "注意", "截止": "注意 计时开始",
    "操作": "指左 指右 快看下面 看上面 仔细看", "开场": "开讲啦 思考",
    "提问": "思考 你认真的", "反转": "震惊 你认真的 脑子加载中",
    "省钱": "省钱了 拿捏了", "太贵": "钱包空了", "公交": "赶末班车 路线指引",
    "排名": "捧杯 鼓掌 点赞 星星眼 绝了", "成功": "过啦 鼓掌 点赞",
    "抽象": "脑子加载中 灵魂出窍 我很好才怪 裂开了 原地融化 两眼一黑 CPU烧了 脑子进水",
    "片尾": "求评论 拜拜 谢谢", "安慰": "抱抱 加油 送你小花",
}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("query", nargs="*", help="编号、名称片段或用途，可多选")
    p.add_argument("--root", type=Path, help="包含 PNG、MOV 等子目录的本地库")
    p.add_argument("--mode", choices=["still", "motion", "all"], default="all")
    p.add_argument("--check", action="store_true", help="核对四种文件是否成套，不验证解码")
    args = p.parse_args()
    root = args.root or os.getenv("AGUI_STICKER_DIR")
    if not root:
        binding = Path.home()/".config/agui-horizontal-video/stickers.path"
        if binding.is_file():
            root = binding.read_text(encoding="utf-8").strip()
    if not root:
        p.error("未绑定本地表情库，请按资产表提供 --root")
    root = Path(root).expanduser().resolve()
    items = {}
    for fmt, ext in FORMATS.items():
        directory = root / fmt
        if not directory.is_dir():
            continue
        for path in sorted(directory.iterdir()):
            if (path.suffix.lower() == ext and re.match(r"^\d+-.+", path.stem)
                    and path.is_file() and path.stat().st_size):
                row = items.setdefault(path.stem, {})
                if fmt in row:
                    p.error(f"同名冲突 {path.stem} {fmt}")
                row[fmt] = path
    if not items:
        p.error("未找到可读的编号素材，请核对目录层级")
    print("共", len(items), "款", *(f"{f}={sum(f in x for x in items.values())}" for f in FORMATS))
    if args.check:
        seen = set()
        bad = False
        for name, row in items.items():
            number = int(name.split("-", 1)[0])
            if number in seen:
                print("编号重复", name)
                bad = True
            seen.add(number)
            if row.keys() != FORMATS.keys():
                print(name, "缺少", *sorted(FORMATS.keys()-row.keys()))
                bad = True
        if bad:
            return 1
        if not args.query:
            return 0
    missing = False
    for query in args.query or [""]:
        matches = []
        for name in items:
            number, label = name.split("-", 1)
            if query.isdecimal():
                hit = int(number) == int(query)
            else:
                hit = query.casefold() in label.casefold() or label in HINTS.get(query, "").split()
            if hit and name not in matches:
                matches.append(name)
        if not matches:
            print("未命中", query)
            missing = True
        for name in matches:
            row = items[name]
            if args.mode == "all":
                print(name, *(str(row[f]) for f in FORMATS if f in row))
                continue
            order = ["PNG"] if args.mode == "still" else ["MOV", "WebP", "GIF", "PNG"]
            choice = next((f for f in order if f in row), None)
            if choice is None:
                print(name, "无可用静图")
                missing = True
            else:
                print(name, "候选" if choice == order[0] else "备选 "+choice, row[choice])
    return int(missing)


if __name__ == "__main__":
    raise SystemExit(main())
