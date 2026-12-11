"""YOLO 训练入口（带 GPU 检查与结果摘要）。

为什么要这个脚本而不是一行 python -c：
1. Windows 下多进程 spawn 需要真实的脚本路径。用 stdin 或 -c 喂进去时
   `__file__` 是 `<stdin>`，DataLoader worker 会在 `OSError: [Errno 22]` 上崩。
2. 训练完自动读 results.csv，告诉你 box_loss 到底降没降——这是判断
   "标注靠不靠谱"的唯一硬指标，不该靠肉眼看日志。

用法：
    ..\\.venv\\Scripts\\python.exe scripts\\train_yolo.py --epochs 20 --name smoke_gpu
    ..\\.venv\\Scripts\\python.exe scripts\\train_yolo.py --epochs 100 --name lab_safety_v3
"""
import argparse
import csv
import sys
from pathlib import Path

import torch
from ultralytics import YOLO

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]


def summarize(run_dir: Path) -> int:
    """读 results.csv，汇报 loss 走势与 mAP。返回 0 表示 loss 确实在降。"""
    csv_path = run_dir / "results.csv"
    if not csv_path.exists():
        print(f"[warn] 没有 results.csv: {csv_path}")
        return 2

    rows = list(csv.DictReader(open(csv_path, encoding="utf-8")))
    if not rows:
        print("[warn] results.csv 是空的")
        return 2

    def col(row, *names):
        for n in names:
            for key in row:
                if key.strip() == n:
                    return float(row[key])
        return float("nan")

    first, last = rows[0], rows[-1]
    b0, b1 = col(first, "train/box_loss"), col(last, "train/box_loss")
    c0, c1 = col(first, "train/cls_loss"), col(last, "train/cls_loss")
    m0, m1 = col(first, "metrics/mAP50(B)"), col(last, "metrics/mAP50(B)")
    epochs = len(rows)

    box_down = b1 < b0
    cls_down = c1 < c0

    print("\n" + "=" * 58)
    print(f"跑了 {epochs} 个 epoch，输出目录 {run_dir}")
    print(f"  train/box_loss  {b0:.4f} -> {b1:.4f}   {'下降' if box_down else '没降'}")
    print(f"  train/cls_loss  {c0:.4f} -> {c1:.4f}   {'下降' if cls_down else '上升'}")
    print(f"  mAP50(B)        {m0:.4f} -> {m1:.4f}")

    # box_loss 管"框画得准不准"，cls_loss 管"类别猜得对不对"，两者的病根不同。
    # 混在一个结论里会把人送去改本来没问题的标注。
    print()
    if not box_down:
        print("结论：box_loss 没降 —— 标注的几何有问题。先查：坐标是否已归一化到 [0,1]、")
        print("      图片与标签文件名是否配对、是否有空标注文件。别急着标新图。")
        return 1

    print("结论：box_loss 在降 —— 标注格式与坐标没问题，这条路是通的。")

    if cls_down:
        print("      cls_loss 也在降，链路健康，可以开始批量标注。")
        return 0

    print("      但 cls_loss 在升 —— 分类学不动。这不是标注格式的问题，是类别分布的问题：")
    print("      每一类样本太少，或某几类根本没有样本（模型只能在见过的类之间打转）。")
    print("      下一步：跑 scripts/check_dataset.py 看每类框数，把少的类补齐。")
    if m1 > m0 and m1 > 0:
        print(f"      参考：mAP50 已经从 {m0:.3f} 升到 {m1:.3f}，说明确实在学，只是没学全。")
    return 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--device", default="0", help="'0' 用 GPU，'cpu' 用 CPU")
    parser.add_argument("--workers", type=int, default=0, help="Windows 上 0 最稳")
    parser.add_argument("--model", default=str(ROOT / "models" / "yolov8n.pt"))
    parser.add_argument("--data", default=str(ROOT / "dataset" / "data.yaml"))
    parser.add_argument("--name", default="smoke_gpu")
    args = parser.parse_args()

    use_cuda = args.device != "cpu"
    if use_cuda and not torch.cuda.is_available():
        print("[warn] 这个 torch 是 CPU 版，cuda 不可用，自动退回 cpu")
        print("       修法：pip install torch==2.2.0+cu121 torchvision==0.17.0+cu121 \\")
        print("             --index-url https://download.pytorch.org/whl/cu121")
        args.device = "cpu"

    if use_cuda:
        print(f"GPU: {torch.cuda.get_device_name(0)}")

    model = YOLO(args.model)
    model.train(
        data=args.data,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        workers=args.workers,
        project=str(ROOT / "dataset" / "runs"),
        name=args.name,
        exist_ok=True,
        val=True,
        plots=False,
        verbose=False,
    )

    return summarize(ROOT / "dataset" / "runs" / args.name)


if __name__ == "__main__":
    raise SystemExit(main())
