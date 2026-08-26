import os
train_lbl = 'E:/lab-safety-system/dataset/labels/train'
train_img = 'E:/lab-safety-system/dataset/images/train'
val_img = 'E:/lab-safety-system/dataset/images/val'
val_lbl = 'E:/lab-safety-system/dataset/labels/val'

# 清理无效标注
imgs = set(os.path.splitext(f)[0] for f in os.listdir(train_img) if f.lower().endswith(('.jpg', '.png', '.jpeg')))
for f in os.listdir(train_lbl):
    base = os.path.splitext(f)[0]
    if base not in imgs:
        os.remove(os.path.join(train_lbl, f))
        print(f'Removed: {f}')

# 统计
lbls = [f for f in os.listdir(train_lbl) if f.endswith('.txt')]
valid = [l for l in lbls if os.path.getsize(os.path.join(train_lbl, l)) > 0]
train_imgs = [f for f in os.listdir(train_img) if f.lower().endswith(('.jpg', '.png', '.jpeg'))]
val_imgs = [f for f in os.listdir(val_img) if f.lower().endswith(('.jpg', '.png', '.jpeg'))]

print(f'Train images: {len(train_imgs)}')
print(f'Val images: {len(val_imgs)}')
print(f'Annotated labels: {len(valid)}')
print(f'Empty labels: {len(lbls) - len(valid)}')

# 各类别统计
counts = [0, 0, 0, 0]
names = ['gas_cylinder', 'power_strip', 'fire_extinguisher', 'chemical_container']
for f in valid:
    with open(os.path.join(train_lbl, f)) as fh:
        for line in fh:
            if line.strip():
                cls = int(line.split()[0])
                if cls < 4:
                    counts[cls] += 1
print('\nObject counts:')
for i, n in enumerate(names):
    print(f'  {n}: {counts[i]}')
