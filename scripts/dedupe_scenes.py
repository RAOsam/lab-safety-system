"""把原始图池按"场景"归组，解决跨 bench 的近重复。

问题背景：
    data/labshield/images 里有 656 张图、164 个 bench。字节层面没有一张重复
    （SHA256 全不同），但把每张缩到 64x64 灰度算 MSE 后发现：377 对 bench 的
    同一视角 MSE < 5，320 对 MSE < 1 —— 就是同一张图被 JPEG 重新压缩过几次，
    换了 bench 编号。
    164 个 bench 实际只对应约 70 个视觉场景。

为什么不该"删除重复文件"：
    - 原池是数据来源，删了就回不来
    - 真正要解决的是"别拿同一个场景既训练又验证"，那是分组问题，不是删除问题

所以本脚本只做归组，不删任何东西：
    --report            打印分组统计
    --copy DIR          把每组的代表 bench 的 4 个视角复制到 DIR

用法：
    ..\\.venv\\Scripts\\python.exe scripts\\dedupe_scenes.py --report
    ..\\.venv\\Scripts\\python.exe scripts\\dedupe_scenes.py --copy data\\labshield\\candidates
"""
import argparse
import collections
import json
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "labshield" / "images"
GROUPS_JSON = ROOT / "dataset" / "scene_groups.json"

VIEWS = ["head_rgbd.jpg", "torso_rgbd.jpg", "left_wrist_rgbd.jpg", "right_wrist_rgbd.jpg"]


def fingerprint(path: Path, n: int = 64):
    """缩到 n×n 灰度，够用来判"是不是同一个场景"，又不至于对压缩差异过敏。"""
    return np.asarray(
        Image.open(path).convert("L").resize((n, n), Image.LANCZOS), dtype=np.float32
    )


def load_pool():
    bench_view = {}
    for p in sorted(RAW.rglob("*.jpg")):
        bench_view.setdefault(p.parent.name, {})[p.name] = fingerprint(p)
    return bench_view


def cluster(bench_view, threshold: float):
    benches = sorted(bench_view)
    parent = {b: b for b in benches}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        parent[find(a)] = find(b)

    close_pairs = 0
    for i in range(len(benches)):
        for j in range(i + 1, len(benches)):
            a, b = benches[i], benches[j]
            best = float("inf")
            for v in VIEWS:
                if v in bench_view[a] and v in bench_view[b]:
                    d = float(((bench_view[a][v] - bench_view[b][v]) ** 2).mean())
                    if d < best:
                        best = d
            if best < threshold:
                union(a, b)
                close_pairs += 1

    groups = collections.defaultdict(list)
    for b in benches:
        groups[find(b)].append(b)
    ordered = sorted(groups.values(), key=lambda g: g[0])
    return ordered, close_pairs


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--threshold", type=float, default=5.0, help="64x64 灰度 MSE 阈值")
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--copy", default=None, help="把代表场景复制到这个目录")
    args = parser.parse_args()

    if not RAW.exists():
        print(f"原始池不存在: {RAW}")
        return 1

    print(f"扫描 {RAW}")
    bench_view = load_pool()
    print(f"bench {len(bench_view)} 个，图片 {sum(len(v) for v in bench_view.values())} 张")

    groups, close_pairs = cluster(bench_view, args.threshold)
    multi = [g for g in groups if len(g) > 1]
    covered = sum(len(g) for g in multi)

    print(f"\n阈值 MSE < {args.threshold}：{close_pairs} 对 bench 相连")
    print(f"归并为 {len(groups)} 个场景，其中 {len(multi)} 个场景有多个 bench")
    print(f"被合并的 bench 共 {covered} 个（占 {covered / len(bench_view):.0%}）")

    payload = {
        "threshold": args.threshold,
        "bench_total": len(bench_view),
        "scene_total": len(groups),
        "scenes": [
            {
                "scene": f"scene{i:03d}",
                "representative": g[0],
                "members": g,
                "views": [v for v in VIEWS if v in bench_view[g[0]]],
            }
            for i, g in enumerate(groups)
        ],
    }
    GROUPS_JSON.parent.mkdir(parents=True, exist_ok=True)
    GROUPS_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n分组已写入 {GROUPS_JSON}")

    if args.copy:
        out = Path(args.copy)
        out.mkdir(parents=True, exist_ok=True)
        copied = 0
        for i, g in enumerate(groups):
            rep = g[0]
            src_dir = next(RAW.rglob(rep))
            for v in VIEWS:
                src = src_dir / v
                if src.exists():
                    shutil.copy2(src, out / f"scene{i:03d}_{v}")
                    copied += 1
        print(f"已复制 {copied} 张代表图到 {out}（每个场景 4 视角）")

    print("\n下一步：只标这些代表图。验证集要按场景整组划分，不能按图片随机分——")
    print("       同场景的图长得几乎一样，分到两边就是数据泄漏。")
    print(f"       场景清单见 {GROUPS_JSON.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
