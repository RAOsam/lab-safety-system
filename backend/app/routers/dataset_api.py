"""标注工具的后端：列出待标图片、读/写 YOLO 标签。

修过三个问题：

1. **路径穿越 + 无鉴权**（严重）
   原来是 `os.path.join(TRAIN_IMG, filename)`，filename 直接来自请求体，
   传 `../../backend/.env` 就能读写到目录外的文件；而且整个 router 没有
   get_current_user，任何人只要知道 8001 端口就能覆盖你的标注。
   现在：文件名只取 basename，再用 resolve() 二次校验必须落在目标目录内，
   并且全部接口要求登录。

2. **硬编码绝对路径** `E:/lab-safety-system/dataset`
   换机器、换目录直接废。改成按本文件位置推导项目根。

3. **标注坐标没校验**
   Box 的 x/y/w/h 期望是 [0,1] 归一化值，但没约束。前端算错一次就会写出
   负坐标或 >1 的框，YOLO 会静默忽略或训歪。现在用 Field 卡死范围。
"""
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from typing import List

from ..auth import get_current_user

router = APIRouter(prefix="/api/dataset", tags=["数据集标注"])

# backend/app/routers/dataset_api.py -> parents[3] 是仓库根
DATASET_DIR = Path(__file__).resolve().parents[3] / "dataset"
TRAIN_IMG = DATASET_DIR / "images" / "train"
TRAIN_LBL = DATASET_DIR / "labels" / "train"


class Box(BaseModel):
    # 归一化坐标 [0,1]：x/y 是左上角，w/h 是宽高
    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    w: float = Field(gt=0.0, le=1.0)
    h: float = Field(gt=0.0, le=1.0)
    cls: int = Field(ge=0, le=3)


class SaveRequest(BaseModel):
    filename: str
    boxes: List[Box]


def _safe_path(base: Path, filename: str) -> Path:
    """只接受纯文件名，挡住 ../ 与绝对路径。

    注意要**显式拒绝**而不是偷偷取 basename：取 basename 虽然也不会穿越，
    但会把恶意请求当正常请求处理（曾经因此写出一个无关的 main.txt）。
    调用方给了非法输入，就该收到 400。
    """
    if not filename or filename in {".", ".."}:
        raise HTTPException(status_code=400, detail="非法文件名")
    if "/" in filename or "\\" in filename or filename != Path(filename).name:
        raise HTTPException(status_code=400, detail=f"文件名不能包含路径: {filename!r}")

    base = base.resolve()
    target = (base / filename).resolve()
    if target.parent != base:
        raise HTTPException(status_code=400, detail="非法文件名")
    return target


@router.get("/images")
def list_images(current_user: dict = Depends(get_current_user)):
    if not TRAIN_IMG.exists():
        return []
    return sorted(
        f.name for f in TRAIN_IMG.iterdir()
        if f.suffix.lower() in (".jpg", ".png", ".jpeg")
    )


@router.get("/images/{filename}")
def get_image(filename: str, current_user: dict = Depends(get_current_user)):
    path = _safe_path(TRAIN_IMG, filename)
    if not path.exists():
        raise HTTPException(status_code=404, detail="图片不存在")
    return FileResponse(path)


@router.get("/labels/{filename}")
def get_labels(filename: str, current_user: dict = Depends(get_current_user)):
    lbl_path = _safe_path(TRAIN_LBL, filename).with_suffix(".txt")
    boxes = []
    if lbl_path.exists():
        for line in lbl_path.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) == 5:
                cls, cx, cy, w, h = map(float, parts)
                boxes.append({"cls": int(cls), "x": cx - w / 2, "y": cy - h / 2, "w": w, "h": h})
    return {"boxes": boxes}


@router.post("/save")
def save_labels(req: SaveRequest, current_user: dict = Depends(get_current_user)):
    lbl_path = _safe_path(TRAIN_LBL, req.filename).with_suffix(".txt")
    TRAIN_LBL.mkdir(parents=True, exist_ok=True)
    lines = []
    for box in req.boxes:
        cx = box.x + box.w / 2
        cy = box.y + box.h / 2
        if not (0.0 <= cx <= 1.0 and 0.0 <= cy <= 1.0):
            raise HTTPException(
                status_code=400,
                detail=f"框 {box.cls} 的中心点落在图外: cx={cx:.3f} cy={cy:.3f}",
            )
        lines.append(f"{box.cls} {cx:.6f} {cy:.6f} {box.w:.6f} {box.h:.6f}\n")
    lbl_path.write_text("".join(lines), encoding="utf-8")
    return {"ok": True, "count": len(lines)}
