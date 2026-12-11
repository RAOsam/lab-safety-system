"""从 train 里按比例抽验证集，保证 4 类都出现，并清掉与训练集重复的图。

为什么需要它：现在 dataset/images/val 只有 1 张图，而且和 train 里的
user_lab.jpg 是同一个文件（SHA256 一致）。等于模型在背答案、然后考同一道题，
mAP 没有意义。

用法：
    # 先看它会干什么，不动文件
    ..\\.venv\\Scripts\\python.exe scripts\\split_val.py --dry-run

    # 真的搬
    ..\\.venv\\Scripts\\python.exe scripts\\split_val.py --ratio 0.2

    # 只清重复，不重新划分
    ..\\.venv\\Scripts\\python.exe scripts\\split_val.py --dedupe-only
"""
import argparse
import hashlib
import random
import shutil
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
IMG_DIR = ROOT / "dataset" / "images"
LBL_DIR = ROOT / "dataset" / "labels"
IMG_SUFFIX = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
N_CLASSES = 4


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def label_of(img: Path, split: str) -> Path:
    return LBL_DIR / split / (img.stem + ".txt")


def classes_in(label: Path) -> set:
    if not label.exists():
        return set()
    out = set()
    for line in label.read_text(encoding="utf-8").splitlines():
        p = line.split()
        if len(p) == 5:
            out.add(int(p[0]))
    return out


def images_of(split: str):
    d = IMG_DIR / split
    if not d.exists():
        return []
    return sorted(p for p in d.iterdir() if p.suffix.lower() in IMG_SUFFIX)


def dedupe(train_hashes: dict) -> int:
    """删掉 val 里与 train 同内容的图（连同标签）。返回删除数量。"""
    removed = 0
    for img in images_of("val"):
        if sha(img) in train_hashes:
            print(f"  [重复] val/{img.name} 与训练集同图，删除")
            img.unlink()
            lbl = label_of(img, "val")
            if lbl.exists():
                lbl.unlink()
            removed += 1
    return removed


def plan_split(ratio: float, seed: int, blocked: set):
    """挑出要搬到 val 的图：先保证覆盖所有类，再按比例补足。

    blocked 里面是"训练集里有同内容副本"的图——不许挑走，否则等于刚从 val
    清掉泄漏又在 train 里造一个。这种情况必须先人工决定留哪一份。
    """
    candidates = []
    for img in images_of("train"):
        if img.name in blocked:
            continue
        lbl = label_of(img, "train")
        cls = classes_in(lbl)
        if not cls:
            continue  # 没有框的图不参与划分
        candidates.append((img, cls))

    if not candidates:
        return []

    rng = random.Random(seed)
    rng.shuffle(candidates)

    target = max(1, round(len(candidates) * ratio))
    picked = []

    # 第一轮：优先保证每类都进 val —— 按"含该类的图有多少"从少到多挑
    for cls in range(N_CLASSES):
        if cls in {c for _, cs in picked for c in cs}:
            continue
        same = [c for c in candidates if cls in c[1] and c not in picked]
        if same:
            picked.append(same[0])

    # 第二轮：补到目标数量
    for cand in candidates:
        if len(picked) >= target:
            break
        if cand not in picked:
            picked.append(cand)

    return [p for p, _ in picked]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ratio", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--dedupe-only", action="store_true")
    args = parser.parse_args()

    train_imgs = images_of("train")
    by_hash = {}
    for p in train_imgs:
        by_hash.setdefault(sha(p), []).append(p.name)

    dup_groups = [names for names in by_hash.values() if len(names) > 1]
    blocked = {n for names in dup_groups for n in names}
    train_hashes = dict(by_hash)

    print(f"训练集 {len(train_imgs)} 张，验证集 {len(images_of('val'))} 张\n")

    if dup_groups:
        print("警告：训练集内部有内容相同的图，脚本不会自作主张删：")
        for names in dup_groups:
            print(f"  {names} 是同一张图")
        print("  先人工确认保留哪一份（标签框数多的一般更完整），再跑本脚本。\n")

    print("第一步：清掉 val 里与 train 重复的图")
    removed = 0 if args.dry_run else dedupe(train_hashes)
    if args.dry_run:
        dup = [p for p in images_of("val") if sha(p) in train_hashes]
        for p in dup:
            print(f"  [重复] val/{p.name}（dry-run 未删除）")
        removed = len(dup)
    if removed == 0:
        print("  没有重复")

    if args.dedupe_only:
        print(f"\n完成：删除 {removed} 张重复图")
        return 0

    print(f"\n第二步：按 {args.ratio:.0%} 从训练集抽验证集（保证 {N_CLASSES} 类都覆盖）")
    picks = plan_split(args.ratio, args.seed, blocked)
    if not picks:
        print("  训练集里没有带框的图，先标注")
        return 1

    for img in picks:
        cls = sorted(classes_in(label_of(img, "train")))
        print(f"  -> val/{img.name}  类别 {cls}")

    if not args.dry_run:
        (IMG_DIR / "val").mkdir(parents=True, exist_ok=True)
        (LBL_DIR / "val").mkdir(parents=True, exist_ok=True)
        for img in picks:
            shutil.move(str(img), str(IMG_DIR / "val" / img.name))
            lbl = label_of(img, "train")
            if lbl.exists():
                shutil.move(str(lbl), str(LBL_DIR / "val" / lbl.name))

    print(f"\n完成：{'计划' if args.dry_run else '已'}移动 {len(picks)} 张到 val")
    print("接着跑：python scripts\\check_dataset.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
