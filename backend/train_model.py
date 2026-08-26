import os, sys
sys.path.insert(0, '.')
from ultralytics import YOLO

BASE = "E:/lab-safety-system/dataset"
DATA_YAML = BASE + "/data.yaml"
MODEL_PATH = "./models/yolov8n.pt"
OUTPUT_DIR = BASE + "/runs"

os.makedirs(OUTPUT_DIR, exist_ok=True)

# 检查标注文件
train_lbl = BASE + "/labels/train"
train_img = BASE + "/images/train"
labels = [f for f in os.listdir(train_lbl) if f.endswith('.txt')]
images = [f for f in os.listdir(train_img) if f.lower().endswith(('.jpg','.png','.jpeg'))]

print(f"图片: {len(images)} 张")
print(f"标注: {len(labels)} 个")
annotated = sum(1 for l in labels if os.path.getsize(os.path.join(train_lbl, l)) > 0)
print(f"有标注的: {annotated} 张")

if annotated == 0:
    print("\n❌ 没有标注文件！请先使用标注工具标注图片。")
    print("标注工具: http://localhost:5173/annotator.html")
    sys.exit(1)

print("\n开始训练...")
print("注意: CPU 训练较慢，预计 30-60 分钟")
print(f"YOLO 模型: yolov8n.pt")
print(f"类别: {['gas_cylinder','power_strip','fire_extinguisher','chemical_container']}")

# 加载预训练模型
model = YOLO(MODEL_PATH)

# 训练
model.train(
    data=DATA_YAML,
    epochs=100,
    imgsz=640,
    batch=2,
    device='cpu',
    project=OUTPUT_DIR,
    name='lab_safety',
    exist_ok=True,
    patience=20,
    lr0=0.001,
    augment=True
)

print("\n训练完成！")
print(f"模型保存在: {OUTPUT_DIR}/lab_safety/weights/best.pt")
print("\n使用新模型: YOLO('E:/lab-safety-system/dataset/runs/lab_safety/weights/best.pt')")
