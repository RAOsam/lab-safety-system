"""按场景整组划分验证集，并清掉与训练集重复的图。

为什么必须按场景分：
    data/labshield 里 164 个 bench 实际只有 70 个视觉场景，最像的两张
    MSE 只有 0.6（肉眼不可分，只是压缩过）。如果按图片随机抽 val，
    同一个场景的两张会分到训练和验证两边——等于数据泄漏，mAP 虚高。

难点：
    dataset/images/train 里的图已经改名成 000001.jpg，和原始 bench 编号断开了。
    所以这里用「内容指纹反查」：把训练图缩到 64x64 灰度，去原始池里找
    MSE 最小的那张，取它所属的 bench，再通过 dataset/scene_groups.json
    映射到场景 id。认不出来的图（比如自己拍的 user_lab.jpg）各自算独立场景，
    这样最安全——宁可多分一个场景进 val，也不制造泄漏。

用法：
    ..\\.venv\\Scripts\\python.exe scripts\\split_val.py --by-scene --dry-run
    ..\\.venv\\Scripts\\python.exe scripts\\split_val.py --by-scene --ratio 0.2
"""
import argparse
import collections
import hashlib
import json
import random
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
IMG_DIR = ROOT / "dataset" / "images"
LBL_DIR = ROOT / "dataset" / "labels"
GROUPS_JSON = ROOT / "dataset" / "scene_groups.json"
RAW_DIR = ROOT / "data" / "labshield" / "images"
IMG_SUFFIX = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
N_CLASSES = 4
UNMATCHED_MSE = 25.0  # 反查不到这个水平就认为不属于原始池，单独成场景


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fingerprint(path: Path, n: int = 64):
    return np.asarray(
        Image.open(path).convert("L").resize((n, n), Image.LANCZOS), dtype=np.float32
    ).ravel()


def images_of(split: str):
    d = IMG_DIR / split
    if not d.exists():
        return []
    return sorted(p for p in d.iterdir() if p.suffix.lower() in IMG_SUFFIX)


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


def load_bench_to_scene():
    if not GROUPS_JSON.exists():
        return None
    data = json.loads(GROUPS_JSON.read_text(encoding="utf-8"))
    mapping = {}
    for scene in data["scenes"]:
        for bench in scene["members"]:
            mapping[bench] = scene["scene"]
    return mapping


def load_raw_index():
    """原始池的指纹矩阵与对应的 bench 名。"""
    vecs, benches = [], []
    for p in sorted(RAW_DIR.rglob("*.jpg")):
        try:
            vecs.append(fingerprint(p))
        except Exception:
            continue
        benches.append(p.parent.name)
    if not vecs:
        return None, None
    return np.vstack(vecs), benches


def resolve_scenes(images, bench_to_scene):
    """给每张图找到场景 id。返回 {图片名: 场景 id}。"""
    raw_matrix, raw_benches = load_raw_index()
    result = {}
    unmatched = []

    for img in images:
        if raw_matrix is None or bench_to_scene is None:
            result[img.name] = f"solo:{img.stem}"
            continue
        vec = fingerprint(img)
        mse = ((raw_matrix - vec) ** 2).mean(axis=1)
        idx = int(np.argmin(mse))
        best = float(mse[idx])
        if best > UNMATCHED_MSE:
            unmatched.append((img.name, best))
            result[img.name] = f"solo:{img.stem}"
        else:
            bench = raw_benches[idx]
            result[img.name] = bench_to_scene.get(bench, f"solo:{img.stem}")
    return result, unmatched


def dedupe(train_hashes: dict, dry_run: bool) -> int:
    removed = 0
    for img in images_of("val"):
        if sha(img) in train_hashes:
            print(f"  [重复] val/{img.name} 与训练集同图{'（dry-run 未删）' if dry_run else '，删除'}")
            if not dry_run:
                img.unlink()
                lbl = label_of(img, "val")
                if lbl.exists():
                    lbl.unlink()
            removed += 1
    return removed


def plan_by_scene(scene_of, ratio: float, seed: int, blocked: set):
    """按场景整组挑：先把稀有类所在场景塞进 val，再补到比例。"""
    scene_images = collections.defaultdict(list)
    for name, scene in scene_of.items():
        if name in blocked:
            continue
        scene_images[scene].append(name)

    usable = {s: v for s, v in scene_images.items() if any(classes_in(label_of(IMG_DIR / "train" / n, "train")) for n in v)}
    if not usable:
        return {}

    total_imgs = sum(len(v) for v in usable.values())
    target = max(1, round(total_imgs * ratio))

    scenes = sorted(usable)
    random.Random(seed).shuffle(scenes)

    picked = {}
    covered = set()

    # 第一轮：每个类至少进一个场景
    for cls in range(N_CLASSES):
        if cls in covered:
            continue
        for s in scenes:
            if s in picked:
                continue
            cls_here = set()
            for n in usable[s]:
                cls_here |= classes_in(label_of(IMG_DIR / "train" / n, "train"))
            if cls in cls_here:
                picked[s] = usable[s]
                covered |= cls_here
                break

    # 第二轮：补到目标张数，整组进
    for s in scenes:
        if sum(len(v) for v in picked.values()) >= target:
            break
        if s not in picked:
            picked[s] = usable[s]

    return picked


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ratio", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--by-scene", action="store_true", help="按场景整组划分（推荐）")
    parser.add_argument("--dedupe-only", action="store_true")
    args = parser.parse_args()

    train_imgs = images_of("train")
    by_hash = collections.defaultdict(list)
    for p in train_imgs:
        by_hash[sha(p)].append(p.name)

    dup_groups = [names for names in by_hash.values() if len(names) > 1]
    blocked = {n for names in dup_groups for n in names}

    print(f"训练集 {len(train_imgs)} 张，验证集 {len(images_of('val'))} 张\n")

    if dup_groups:
        print("警告：训练集内部有内容相同的图，脚本不会自作主张删：")
        for names in dup_groups:
            print(f"  {names} 是同一张图")
        print("  先人工确认保留哪一份，再跑本脚本。\n")

    print("第一步：清掉 val 里与 train 重复的图")
    removed = dedupe(dict(by_hash), args.dry_run)
    if removed == 0:
        print("  没有重复")

    if args.dedupe_only:
        print(f"\n完成：{'计划删除' if args.dry_run else '删除'} {removed} 张重复图")
        return 0

    print(f"\n第二步：抽验证集（比例 {args.ratio:.0%}，{'按场景整组' if args.by_scene else '按图片随机'}）")

    if args.by_scene:
        bench_to_scene = load_bench_to_scene()
        if bench_to_scene is None:
            print(f"  找不到 {GROUPS_JSON.name}，先跑：python scripts\\dedupe_scenes.py --report")
            return 1
        scene_of, unmatched = resolve_scenes(train_imgs, bench_to_scene)
        if unmatched:
            print("  这些图在原始池里找不到近似来源，按独立场景处理：")
            for name, mse in unmatched:
                print(f"    {name}  (最小 MSE {mse:.1f})")
        print(f"  识别出 {len(set(scene_of.values()))} 个场景")

        picked = plan_by_scene(scene_of, args.ratio, args.seed, blocked)
        picks = [n for names in picked.values() for n in names]
        for scene, names in sorted(picked.items()):
            print(f"  场景 {scene}: {names}")
    else:
        picks = []
        for p in train_imgs:
            if p.name in blocked or not classes_in(label_of(p, "train")):
                continue
            picks.append(p.name)
        target = max(1, round(len(picks) * args.ratio))
        random.Random(args.seed).shuffle(picks)
        picks = picks[:target]
        print("  警告：按图片随机分，同场景的图可能落到两边，等于数据泄漏")
        for name in picks:
            print(f"  -> {name}")

    if not picks:
        print("  没有可用的带框图，先标注")
        return 1

    if not args.dry_run:
        (IMG_DIR / "val").mkdir(parents=True, exist_ok=True)
        (LBL_DIR / "val").mkdir(parents=True, exist_ok=True)
        for name in picks:
            src = IMG_DIR / "train" / name
            shutil.move(str(src), str(IMG_DIR / "val" / name))
            lbl = LBL_DIR / "train" / (src.stem + ".txt")
            if lbl.exists():
                shutil.move(str(lbl), str(LBL_DIR / "val" / lbl.name))

    print(f"\n完成：{'计划' if args.dry_run else '已'}移动 {len(picks)} 张到 val")
    print("接着跑：python scripts\\check_dataset.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
