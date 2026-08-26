import os, json
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List

router = APIRouter(prefix="/api/dataset", tags=["数据集标注"])

DATASET_DIR = "E:/lab-safety-system/dataset"
TRAIN_IMG = os.path.join(DATASET_DIR, "images", "train")
TRAIN_LBL = os.path.join(DATASET_DIR, "labels", "train")

class Box(BaseModel):
    x: float
    y: float
    w: float
    h: float
    cls: int

class SaveRequest(BaseModel):
    filename: str
    boxes: List[Box]

@router.get("/images")
def list_images():
    if not os.path.exists(TRAIN_IMG):
        return []
    files = [f for f in os.listdir(TRAIN_IMG) if f.lower().endswith(('.jpg','.png','.jpeg'))]
    return files

@router.get("/images/{filename}")
def get_image(filename: str):
    path = os.path.join(TRAIN_IMG, filename)
    if not os.path.exists(path):
        raise HTTPException(404, "图片不存在")
    from fastapi.responses import FileResponse
    return FileResponse(path)

@router.get("/labels/{filename}")
def get_labels(filename: str):
    lbl_name = os.path.splitext(filename)[0] + ".txt"
    lbl_path = os.path.join(TRAIN_LBL, lbl_name)
    boxes = []
    if os.path.exists(lbl_path):
        with open(lbl_path, 'r') as f:
            for line in f:
                parts = line.strip().split()
                if len(parts) == 5:
                    cls, cx, cy, w, h = map(float, parts)
                    boxes.append({"cls": int(cls), "x": cx - w/2, "y": cy - h/2, "w": w, "h": h})
    return {"boxes": boxes}

@router.post("/save")
def save_labels(req: SaveRequest):
    lbl_name = os.path.splitext(req.filename)[0] + ".txt"
    lbl_path = os.path.join(TRAIN_LBL, lbl_name)
    os.makedirs(TRAIN_LBL, exist_ok=True)
    with open(lbl_path, 'w') as f:
        for box in req.boxes:
            cx = box.x + box.w / 2
            cy = box.y + box.h / 2
            f.write(f"{box.cls} {cx:.6f} {cy:.6f} {box.w:.6f} {box.h:.6f}\n")
    return {"ok": True, "count": len(req.boxes)}
