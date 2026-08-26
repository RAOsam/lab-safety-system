import os, sys, cv2, numpy as np
sys.path.insert(0, '.')
from PIL import Image
from ultralytics import YOLO
import requests
import random
import shutil

BASE_DIR = "E:/lab-safety-system/dataset"
TRAIN_IMG = BASE_DIR + "/images/train"
VAL_IMG = BASE_DIR + "/images/val"
TRAIN_LBL = BASE_DIR + "/labels/train"
VAL_LBL = BASE_DIR + "/labels/val"

os.makedirs(TRAIN_IMG, exist_ok=True)
os.makedirs(VAL_IMG, exist_ok=True)
os.makedirs(TRAIN_LBL, exist_ok=True)
os.makedirs(VAL_LBL, exist_ok=True)

# 类别定义
CLASSES = ['gas_cylinder', 'power_strip', 'fire_extinguisher', 'chemical_container']
NUM_CLASSES = len(CLASSES)

# 1. 从网络下载实验室图片
print("=== 下载实验室图片 ===")
download_urls = [
    # 实验室气瓶
    ("https://upload.wikimedia.org/wikipedia/commons/thumb/4/4a/Gas_cylinders_in_laboratory.jpg/800px-Gas_cylinders_in_laboratory.jpg", "gas_cylinder_01.jpg"),
    ("https://upload.wikimedia.org/wikipedia/commons/thumb/5/5c/Laboratory_gas_cylinders.jpg/800px-Laboratory_gas_cylinders.jpg", "gas_cylinder_02.jpg"),
    # 实验室整体
    ("https://upload.wikimedia.org/wikipedia/commons/thumb/8/8c/Chemical_laboratory.jpg/800px-Chemical_laboratory.jpg", "lab_general_01.jpg"),
    ("https://upload.wikimedia.org/wikipedia/commons/thumb/7/7c/Laboratory_work.jpg/800px-Laboratory_work.jpg", "lab_general_02.jpg"),
    ("https://upload.wikimedia.org/wikipedia/commons/thumb/2/2b/Laboratory_bench.jpg/800px-Laboratory_bench.jpg", "lab_general_03.jpg"),
    # 灭火器
    ("https://upload.wikimedia.org/wikipedia/commons/thumb/2/2f/Fire_extinguisher_in_laboratory.jpg/800px-Fire_extinguisher_in_laboratory.jpg", "fire_ext_01.jpg"),
    # 实验室化学品
    ("https://upload.wikimedia.org/wikipedia/commons/thumb/0/0f/Chemicals_in_laboratory.jpg/800px-Chemicals_in_laboratory.jpg", "chemical_01.jpg"),
]

downloaded = 0
for url, fname in download_urls:
    try:
        r = requests.get(url, timeout=15)
        if r.status_code == 200:
            with open(TRAIN_IMG + "/" + fname, 'wb') as f:
                f.write(r.content)
            downloaded += 1
            print(f"  OK: {fname}")
        else:
            print(f"  FAIL: {url} - {r.status_code}")
    except Exception as e:
        print(f"  ERROR: {url} - {e}")

print(f"下载了 {downloaded}/{len(download_urls)} 张图片")

# 2. 复制用户图片
user_img = "C:/Users/lenovo/OneDrive/桌面/实验室.jpg"
if os.path.exists(user_img):
    shutil.copy(user_img, TRAIN_IMG + "/user_lab_01.jpg")
    print("用户图片已复制")
else:
    print("用户图片不存在")

# 3. 统计图片
all_images = [f for f in os.listdir(TRAIN_IMG) if f.lower().endswith(('.jpg','.png','.jpeg'))]
print(f"\n训练图片总数: {len(all_images)}")
for f in all_images:
    print(f"  {f}")

# 4. 创建 data.yaml
data_yaml = f"""train: {TRAIN_IMG.replace(chr(92),'/')}
val: {VAL_IMG.replace(chr(92),'/')}
nc: {NUM_CLASSES}
names: {CLASSES}
"""
with open(BASE_DIR + "/data.yaml", 'w') as f:
    f.write(data_yaml)
print(f"\ndata.yaml 已更新: {CLASSES}")

# 5. 创建占位标注文件（空标注，需要手动标注）
print("\n=== 注意: 需要手动标注图片才能训练 ===")
print("标注文件格式: YOLO txt (class x_center y_center width height)")
print("所有值归一化到 0-1")
print(f"\n标注文件放在: {TRAIN_LBL}")
print("图片文件放在:", TRAIN_IMG)
print(f"\n训练命令: YOLO('{BASE_DIR}/models/yolov8n.pt').train(data='{BASE_DIR}/data.yaml', epochs=100, imgsz=640, device='cpu')")
