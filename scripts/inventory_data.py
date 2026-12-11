"""全盘清点数据集目录：先看清家底，再谈标什么。

为什么要有这个脚本：
    排查"有没有灭火器素材"时，只看了 data/labshield 就下结论"没有"，
    而 data/fire_extinguisher 下躺着 670 张。漏扫比判断错更难发现。
    以后先跑这个，再说话。

它做什么：
    对 data/ 与 dataset/ 下的每个目录，统计：
      - 图片数、体积、分辨率分布（抽样）
      - 有没有配对标签（同名 .txt）
      - 有没有 classes.txt / data.yaml
      - 目录名像哪一类：gas_cylinder / power_strip / fire_extinguisher / chemical_container
    最后给一张表 + 一句结论。

用法：
    ..\\.venv\\Scripts\\python.exe scripts\\inventory_data.py
    ..\\.venv\\Scripts\\python.exe scripts\\inventory_data.py --dedupe   # 额外算近似重复
    ..\\.venv\\Scripts\\python.exe scripts\\inventory_data.py --root E:\\somewhere
"""
import argparse
import collections
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
IMG_SUFFIX = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

CLASS_HINTS = {
    "gas_cylinder": ["gas", "cylind", "气瓶", "钢瓶"],
    "power_strip": ["power", "strip", "socket", "插板", "插排", "排插"],
    "fire_extinguisher": ["extinguish", "fire", "灭火器", "消防"],
    "chemical_container": ["chemical", "reagent", "bottle", "试剂", "化学", "容器"],
}


def guess_classes(dir_name: str) -> list:
    low = dir_name.lower()
    return [c for c, keys in CLASS_HINTS.items() if any(k in low for k in keys)]


def collect_images(d: Path):
    return sorted(p for p in d.rglob("*") if p.suffix.lower() in IMG_SUFFIX)


def resolution_profile(images, sample=200):
    sizes = collections.Counter()
    for p in images[:sample]:
        try:
            sizes[Image.open(p).size] += 1
        except Exception:
            pass
    return sizes.most_common(3)


def has_pairing(images, sample=50):
    """抽样看有没有同名 .txt 标签。"""
    checked = 0
    paired = 0
    for p in images[:sample]:
        checked += 1
        if p.with_suffix(".txt").exists():
            paired += 1
    return paired, checked


def scene_estimate(images, threshold=5.0, limit=400):
    """粗略估独立场景数（64x64 灰度 MSE 并查集）。图太多只取前 limit 张。"""
    subset = images[:limit]

    def fp(p):
        return np.asarray(
            Image.open(p).convert("L").resize((64, 64), Image.LANCZOS), dtype=np.float32
        ).ravel()

    vecs = []
    kept = []
    for p in subset:
        try:
            vecs.append(fp(p))
            kept.append(p)
        except Exception:
            pass
    if len(vecs) < 2:
        return len(vecs), len(vecs)

    mat = np.vstack(vecs)
    n = len(mat)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i in range(n):
        d = ((mat[i + 1:] - mat[i]) ** 2).mean(axis=1)
        for j in np.where(d < threshold)[0]:
            a, b = find(i), find(i + 1 + int(j))
            if a != b:
                parent[a] = b

    roots = {find(i) for i in range(n)}
    return len(roots), n


def scan_dir(d: Path, want_dedupe: bool):
    imgs = collect_images(d)
    if not imgs:
        return None
    total_mb = sum(p.stat().st_size for p in imgs) / (1024 * 1024)
    paired, checked = has_pairing(imgs)
    rec = {
        "path": str(d.relative_to(ROOT)) if str(d).startswith(str(ROOT)) else str(d),
        "name": d.name,
        "images": len(imgs),
        "mb": round(total_mb, 1),
        "resolutions": resolution_profile(imgs),
        "label_ratio": f"{paired}/{checked}",
        "classes_txt": (d / "classes.txt").exists() or (d.parent / "classes.txt").exists(),
        "classes_guess": guess_classes(d.name) or guess_classes(d.parent.name),
    }
    if want_dedupe:
        scenes, sampled = scene_estimate(imgs)
        rec["scenes"] = scenes
        rec["sampled"] = sampled
    return rec


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=None, help="只扫这一个目录")
    parser.add_argument("--dedupe", action="store_true", help="额外估独立场景数（慢）")
    parser.add_argument("--all", action="store_true", help="展开所有层级（默认只到二级）")
    args = parser.parse_args()

    roots = [Path(args.root)] if args.root else [ROOT / "data", ROOT / "dataset"]
    records = []

    for base in roots:
        if not base.exists():
            continue
        for d in sorted([base] + [p for p in base.rglob("*") if p.is_dir()]):
            if "vector_db" in d.parts or "__pycache__" in d.parts:
                continue
            depth = len(d.relative_to(base).parts)
            # 默认只看到二级目录：再深的（比如 164 个 bench）会刷屏，
            # 而且它们的图已经被上一级的递归统计算进去了。
            if not args.all and depth > 2:
                continue
            rec = scan_dir(d, args.dedupe)
            if rec:
                records.append(rec)

    if not records:
        print("没有找到任何图片目录")
        return 1

    # 去掉被更深的记录完全覆盖的父目录（父目录图片数 == 子目录图片数之和）
    records.sort(key=lambda r: r["path"])
    print(f"{'目录':<46}{'图片':>6}{'MB':>8}{'标签':>9}{'classes':>9}  主分辨率")
    print("-" * 100)
    for r in records:
        res = r["resolutions"][0][0] if r["resolutions"] else "-"
        print(
            f"{r['path']:<46}{r['images']:>6}{r['mb']:>8.1f}"
            f"{r['label_ratio']:>9}{str(r['classes_txt']):>9}  {res}"
        )
        if r["classes_guess"]:
            print(f"{'':<46}疑似类别: {', '.join(r['classes_guess'])}")
        if args.dedupe and "scenes" in r:
            print(f"{'':<46}独立场景约 {r['scenes']}（抽样 {r['sampled']} 张）")

    # 结论：4 类里哪些有素材
    print("\n" + "=" * 100)
    covered = collections.defaultdict(list)
    for r in records:
        for c in r["classes_guess"]:
            covered[c].append(r["path"])

    names = ["gas_cylinder", "power_strip", "fire_extinguisher", "chemical_container"]
    missing = []
    for c in names:
        if covered.get(c):
            print(f"✅ {c:<20} 素材目录: {', '.join(covered[c])}")
        else:
            missing.append(c)
            print(f"❌ {c:<20} 没找到对应素材目录")

    if missing:
        print(f"\n缺素材的类别: {', '.join(missing)} —— 需要拍照或另外获取图片。")
    print("\n提示：目录名只是线索。真有素材但目录名看不出类别时，加 --dedupe 看图片规模，")
    print("      再打开几张肉眼确认，别只凭目录名下结论。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
