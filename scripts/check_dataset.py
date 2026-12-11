"""数据集体检：标完到底够不够，让脚本说话。

判断标准（不要按"标了几张图"算，要按"每类几个框"算）：
    - 每类 ≥ MIN_BOXES_PER_CLASS 个框
    - 有框的图 ≥ MIN_IMAGES 张
    - 验证集 ≥ 20% 且有框，且 4 类都出现过
    - 空标注文件要统计出来（它教模型"这里什么都没有"，不是无害的）

用法：
    ..\\.venv\\Scripts\\python.exe scripts\\check_dataset.py
    ..\\.venv\\Scripts\\python.exe scripts\\check_dataset.py --strict
"""
import argparse
import collections
import hashlib
import sys
from pathlib import Path

import yaml

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
DATA_YAML = ROOT / "dataset" / "data.yaml"

MIN_BOXES_PER_CLASS = 50
MIN_IMAGES = 40
MIN_VAL_RATIO = 0.2

IMG_SUFFIX = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def load_names():
    cfg = yaml.safe_load(DATA_YAML.read_text(encoding="utf-8"))
    return cfg, cfg["names"]


def scan_split(img_dir: Path, label_dir: Path):
    """返回 (图片数, 有框图数, 空标注数, 缺标注数, 每类框数)。"""
    images = [p for p in img_dir.rglob("*") if p.suffix.lower() in IMG_SUFFIX]
    boxes = collections.Counter()
    with_boxes = 0
    empty = 0
    missing = 0

    for img in images:
        label = label_dir / (img.stem + ".txt")
        if not label.exists():
            missing += 1
            continue
        lines = [ln.split() for ln in label.read_text(encoding="utf-8").splitlines() if ln.strip()]
        valid = [p for p in lines if len(p) == 5]
        if not valid:
            empty += 1
            continue
        with_boxes += 1
        for p in valid:
            boxes[int(p[0])] += 1

    return len(images), with_boxes, empty, missing, boxes


def report(split, img_dir, label_dir, names):
    if not img_dir.exists():
        print(f"[{split}] 目录不存在: {img_dir}")
        return None
    total, with_boxes, empty, missing, boxes = scan_split(img_dir, label_dir)
    print(f"\n[{split}] {img_dir}")
    print(f"  图片 {total}  有框 {with_boxes}  空标注 {empty}  缺标注 {missing}")
    for idx, name in enumerate(names):
        n = boxes.get(idx, 0)
        flag = "  << 不足" if n < MIN_BOXES_PER_CLASS else ""
        print(f"    {idx} {name:<20} {n:>4} 框{flag}")
    return {
        "split": split,
        "images": total,
        "with_boxes": with_boxes,
        "empty": empty,
        "missing": missing,
        "boxes": boxes,
    }


def find_duplicates() -> list:
    """按内容哈希找重复图，返回 [(hash, {"train": [...], "val": [...]})]。

    文件名不同不代表不是同一张。已知情况：
      - val/user_lab.jpg 与 train/user_lab.jpg 内容一致 → 数据泄漏，
        模型背完答案再考同一题，mAP 全是自欺。
      - train/user_lab.jpg 与 train/user_lab_01.jpg 也一致，而且两份标签
        框数不同（3 个 vs 4 个）→ 同一张图被喂了两套矛盾的监督信号。
    这类错肉眼看不出来，必须脚本抓。
    """
    groups = {}
    for split in ("train", "val"):
        d = ROOT / "dataset" / "images" / split
        if not d.exists():
            continue
        for p in d.rglob("*"):
            if p.suffix.lower() not in IMG_SUFFIX:
                continue
            h = hashlib.sha256()
            with open(p, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            groups.setdefault(h.hexdigest(), {"train": [], "val": []})[split].append(p.name)

    return [(h, g) for h, g in groups.items() if len(g["train"]) + len(g["val"]) > 1]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--strict", action="store_true", help="不达标就以非零码退出，方便挂 CI")
    parser.add_argument(
        "--deferred",
        default="",
        help="暂缓的类别名，逗号分隔。这些类不参与达标判定，但仍在表里显示",
    )
    args = parser.parse_args()

    deferred = {s.strip() for s in args.deferred.split(",") if s.strip()}
    unknown = deferred - set(load_names()[1])
    if unknown:
        print(f"[warn] --deferred 里有不存在的类别: {sorted(unknown)}")

    cfg, names = load_names()
    print(f"data.yaml: nc={cfg['nc']}  names={names}")

    train = report("train", ROOT / "dataset" / "images" / "train", ROOT / "dataset" / "labels" / "train", names)
    val = report("val", ROOT / "dataset" / "images" / "val", ROOT / "dataset" / "labels" / "val", names)

    if not train or not val:
        return 1

    print("\n" + "=" * 60)
    problems = []

    leaks = find_duplicates()
    for _h, groups in leaks:
        if groups["train"] and groups["val"]:
            problems.append(
                f"数据泄漏：val 的 {groups['val']} 与 train 的 {groups['train']} 是同一张图，mAP 无意义"
            )
        elif len(groups["train"]) > 1:
            problems.append(
                f"训练集内部重复：{groups['train']} 是同一张图的多份拷贝，"
                f"若标签不一致等于喂矛盾监督"
            )
        elif len(groups["val"]) > 1:
            problems.append(f"验证集内部重复：{groups['val']} 是同一张图的拷贝")

    for idx, name in enumerate(names):
        if name in deferred:
            continue
        n = train["boxes"].get(idx, 0)
        if n < MIN_BOXES_PER_CLASS:
            problems.append(f"类别 {name} 训练框只有 {n}，要求 >= {MIN_BOXES_PER_CLASS}")

    if train["with_boxes"] < MIN_IMAGES:
        problems.append(f"有框训练图只有 {train['with_boxes']}，要求 >= {MIN_IMAGES}")

    if train["empty"] or val["empty"]:
        problems.append(f"存在空标注文件 {train['empty'] + val['empty']} 个，建议删除而不是留空")

    if val["with_boxes"] == 0:
        problems.append("验证集一个框都没有，mAP 无法计算")
    else:
        ratio = val["with_boxes"] / max(train["with_boxes"] + val["with_boxes"], 1)
        if ratio < MIN_VAL_RATIO:
            problems.append(f"验证集占比 {ratio:.0%}，要求 >= {MIN_VAL_RATIO:.0%}（现在 {val['with_boxes']} 张，太少）")
        missing_cls = [
            names[i]
            for i in range(len(names))
            if val["boxes"].get(i, 0) == 0 and names[i] not in deferred
        ]
        if missing_cls:
            problems.append(f"验证集缺少这些类别: {missing_cls}")

    if problems:
        print("结论：还不具备训练出可用模型的条件 ——")
        for p in problems:
            print("  -", p)
        if deferred:
            print(f"\n暂缓类别（不参与判定）: {', '.join(sorted(deferred))}")
            print("  这些类训练时 mAP 会是 0 —— 那是没数据，不是模型坏了。")
        return 1 if args.strict else 0

    print("结论：数据量达标，可以开始训练。")
    if deferred:
        print(f"      注意：{', '.join(sorted(deferred))} 仍是暂缓状态，训练后这两类 mAP 为 0。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
