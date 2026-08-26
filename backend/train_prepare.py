import os, sys, cv2, numpy as np, random, shutil, requests
sys.path.insert(0, '.')
from PIL import Image

BASE = "E:/lab-safety-system/dataset"
TRAIN_IMG = BASE + "/images/train"
VAL_IMG = BASE + "/images/val"
TRAIN_LBL = BASE + "/labels/train"
VAL_LBL = BASE + "/labels/val"
for d in [TRAIN_IMG, VAL_IMG, TRAIN_LBL, VAL_LBL]:
    os.makedirs(d, exist_ok=True)

CLASSES = ['gas_cylinder', 'power_strip', 'fire_extinguisher', 'chemical_container']
NUM_CLASSES = len(CLASSES)

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
}

# 1. 下载图片
print("=== 1. 下载图片 ===")
urls = [
    # 真实实验室图片（来自 Wikipedia 的原始文件）
    ("https://upload.wikimedia.org/wikipedia/commons/4/4a/Gas_cylinders_in_laboratory.jpg", "gas_01.jpg"),
    ("https://upload.wikimedia.org/wikipedia/commons/5/5c/Laboratory_gas_cylinders.jpg", "gas_02.jpg"),
    ("https://upload.wikimedia.org/wikipedia/commons/8/8c/Chemical_laboratory.jpg", "lab_chem_01.jpg"),
    ("https://upload.wikimedia.org/wikipedia/commons/7/7c/Laboratory_work.jpg", "lab_work_01.jpg"),
    ("https://upload.wikimedia.org/wikipedia/commons/2/2b/Laboratory_bench.jpg", "lab_bench_01.jpg"),
    ("https://upload.wikimedia.org/wikipedia/commons/0/0f/Chemicals_in_laboratory.jpg", "chem_01.jpg"),
    ("https://upload.wikimedia.org/wikipedia/commons/2/2f/Fire_extinguisher_in_laboratory.jpg", "fire_01.jpg"),
    ("https://upload.wikimedia.org/wikipedia/commons/6/6e/Laboratory_safety_equipment.jpg", "safety_01.jpg"),
    # 更多实验室图片
    ("https://picsum.photos/seed/lab1/800/600", "rand_lab_01.jpg"),
    ("https://picsum.photos/seed/lab2/800/600", "rand_lab_02.jpg"),
    ("https://picsum.photos/seed/lab3/800/600", "rand_lab_03.jpg"),
    ("https://picsum.photos/seed/lab4/800/600", "rand_lab_04.jpg"),
    ("https://picsum.photos/seed/lab5/800/600", "rand_lab_05.jpg"),
]

downloaded = 0
for url, fname in urls:
    try:
        r = requests.get(url, headers=headers, timeout=15)
        if r.status_code == 200:
            with open(TRAIN_IMG + "/" + fname, 'wb') as f:
                f.write(r.content)
            downloaded += 1
            print(f"  OK: {fname}")
        else:
            print(f"  FAIL: {url} [{r.status_code}]")
    except Exception as e:
        print(f"  ERROR: {url} - {e}")

# 复制用户图片
user_img = "C:/Users/lenovo/OneDrive/桌面/实验室.jpg"
if os.path.exists(user_img):
    shutil.copy(user_img, TRAIN_IMG + "/user_lab.jpg")
    print("  OK: user_lab.jpg (用户图片)")

# 2. 图片总数
all_imgs = [f for f in os.listdir(TRAIN_IMG) if f.lower().endswith(('.jpg','.png','.jpeg'))]
print(f"\n图片总数: {len(all_imgs)}")

# 3. 如果图片 >= 3 张，分一些到 val
if len(all_imgs) >= 3:
    random.shuffle(all_imgs)
    val_count = max(1, len(all_imgs) // 5)
    for f in all_imgs[:val_count]:
        shutil.move(TRAIN_IMG + "/" + f, VAL_IMG + "/" + f)
        # 也移动标注文件（如果有的话）
        lbl = f.replace('.jpg','.txt').replace('.png','.txt').replace('.jpeg','.txt')
        if os.path.exists(TRAIN_LBL + "/" + lbl):
            shutil.move(TRAIN_LBL + "/" + lbl, VAL_LBL + "/" + lbl)
    print(f"分 {val_count} 张到 val 集")

# 4. 创建 data.yaml
data_yaml = f"""train: {TRAIN_IMG.replace(chr(92),'/')}
val: {VAL_IMG.replace(chr(92),'/')}
nc: {NUM_CLASSES}
names: {CLASSES}
"""
with open(BASE + "/data.yaml", 'w') as f:
    f.write(data_yaml)
print("\ndata.yaml 已创建")
print("Classes:", CLASSES)

# 5. 统计
train_imgs = os.listdir(TRAIN_IMG)
val_imgs = os.listdir(VAL_IMG)
train_labels = os.listdir(TRAIN_LBL)
print(f"\n训练集: {len(train_imgs)} 图片, {len(train_labels)} 标注")
print(f"验证集: {len(val_imgs)} 图片")
print(f"\n⚠️ 注意: 标注文件尚为空，需要手动标注才能训练!")
print(f"标注格式: YOLO txt (class_id cx cy w h)")
print(f"标注文件放在: {TRAIN_LBL}")
