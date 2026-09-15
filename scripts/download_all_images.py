
import requests, sys, zipfile, io, os, json, time
sys.stdout.reconfigure(encoding='utf-8')

# 1. 下载 LabShield 全部图片
print("=== 下载 LabShield 图片 ===")
os.makedirs('E:/lab-safety-system/data/labshield/images', exist_ok=True)

api_url = 'https://huggingface.co/api/datasets/LabShield-Review/review'
r = requests.get(api_url, timeout=15)
if r.status_code == 200:
    data = r.json()
    siblings = data.get('siblings', [])
    jpg_files = [s for s in siblings if s.get('rfilename', '').endswith('.jpg')]
    print(f'共 {len(jpg_files)} 张图片')
    
    base = 'https://huggingface.co/datasets/LabShield-Review/review/resolve/main'
    downloaded = 0
    failed = 0
    
    for i, s in enumerate(jpg_files):
        # 保持原始目录结构
        rel_path = s['rfilename'].replace('data/', '')  # 去掉 data/ 前缀
        save_path = f'E:/lab-safety-system/data/labshield/images/{rel_path}'
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        
        # 跳过已下载的
        if os.path.exists(save_path) and os.path.getsize(save_path) > 1000:
            downloaded += 1
            continue
        
        url = f'{base}/{s["rfilename"]}'
        try:
            r2 = requests.get(url, timeout=30)
            if r2.status_code == 200:
                with open(save_path, 'wb') as f:
                    f.write(r2.content)
                downloaded += 1
            else:
                failed += 1
        except:
            failed += 1
        
        if (i+1) % 50 == 0:
            print(f'  [{i+1}/{len(jpg_files)}] 已下载: {downloaded}, 失败: {failed}')
    
    print(f'LabShield 完成: {downloaded} 张, 失败: {failed}')

# 2. 解压灭火器数据集
print("\n=== 解压灭火器数据集 ===")
os.makedirs('E:/lab-safety-system/data/fire_extinguisher/images', exist_ok=True)

dl_url = 'https://data.mendeley.com/public-files/datasets/bzhmmfymsb/files/92d56c88-5631-46fd-b9cb-d2cbe5a0044b/file_downloaded'
zip_path = 'E:/lab-safety-system/data/fire_extinguisher/dataset.zip'

if not os.path.exists(zip_path):
    print('下载灭火器数据集...')
    r = requests.get(dl_url, timeout=60)
    with open(zip_path, 'wb') as f:
        f.write(r.content)
    print(f'下载完成: {len(r.content)/1024/1024:.1f} MB')
else:
    print('ZIP 已存在')

# 解压
print('解压中...')
with zipfile.ZipFile(zip_path, 'r') as z:
    z.extractall('E:/lab-safety-system/data/fire_extinguisher/images')
    # 统计图片
    img_count = len([n for n in z.namelist() if n.lower().endswith('.jpg')])
    print(f'解压完成: {img_count} 张图片')

print("\n完成!")