from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from PIL import Image
import io
import cv2
import numpy as np
import os

# 设置环境变量解决PyTorch 2.6+的安全限制
os.environ['TORCH_LOAD_WEIGHTS_ONLY'] = '0'

from ultralytics import YOLO
from ..config import YOLO_MODEL_PATH
from ..llm_client import ApiClient
from ..rag_engine import rag
from ..auth import get_current_user

router = APIRouter(prefix="/api/image", tags=["图像识别"])

_yolo_model = None


def get_yolo_model():
    """首次调用时才加载 YOLO。

    以前是 import 阶段无条件 `YOLO(...)`：模型文件被 .gitignore 排除，
    新机器上根本没有 models/*.pt，于是**整个 FastAPI 进程起不来**——
    一个可选功能拖垮整个服务。
    改成懒加载后，缺模型只有这个接口返回 503，其余功能正常。
    """
    global _yolo_model
    if _yolo_model is not None:
        return _yolo_model

    fallback = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models", "yolov8n.pt"
    )
    last_err = None
    for path in (YOLO_MODEL_PATH, fallback):
        try:
            _yolo_model = YOLO(path)
            print(f"[image] YOLO 已加载: {path}")
            return _yolo_model
        except Exception as e:
            last_err = e
            print(f"[image] 加载失败 {path}: {e}")

    raise HTTPException(
        status_code=503,
        detail=f"视觉模型不可用（{YOLO_MODEL_PATH} 与备用路径均加载失败）: {last_err}。"
               f"把 yolov8n.pt 放到 backend/models/ 后重启。",
    )

# 类别名称中英文映射
CLASS_NAME_MAP = {
    'person': '人员',
    'bottle': '瓶子/容器',
    'wine glass': '玻璃器皿',
    'cup': '杯子',
    'bowl': '碗',
    'fork': '叉子',
    'knife': '刀具',
    'spoon': '勺子',
    'scissors': '剪刀',
    'chair': '椅子',
    'bench': '长椅',
    'couch': '沙发',
    'dining table': '桌子',
    'tv': '显示器',
    'tv_monitor': '显示器',
    'laptop': '笔记本电脑',
    'mouse': '鼠标',
    'keyboard': '键盘',
    'cell phone': '手机',
    'microwave': '微波炉',
    'oven': '烤箱',
    'toaster': '烤面包机',
    'refrigerator': '冰箱',
    'sink': '水槽',
    'gas_cylinder': '气瓶',
    'power_strip': '插板/排插',
    'chemical_container': '化学品容器',
    'fire extinguisher': '灭火器',
    'trash can': '垃圾桶',
    'book': '书籍/文件',
    'clock': '时钟',
    'vase': '花瓶',
    'backpack': '背包',
    'handbag': '手提包',
    'umbrella': '雨伞',
    'tie': '领带',
    'suitcase': '行李箱',
    'potted plant': '盆栽植物',
    'bed': '床',
    'hair drier': '吹风机',
    'toothbrush': '牙刷',
    'remote': '遥控器',
    'cake': '蛋糕',
    'sandwich': '三明治',
    'apple': '苹果',
    'orange': '橙子',
    'banana': '香蕉',
    'carrot': '胡萝卜',
    'broccoli': '西兰花',
    'hot dog': '热狗',
    'pizza': '披萨',
    'donut': '甜甜圈',
}

CONFIDENCE_THRESHOLD = 0.2

# 实验室安全相关类别（使用英文名匹配YOLO输出）
LAB_CATEGORIES = {
    'person', 'bottle', 'wine glass', 'cup', 'bowl', 'fork', 'knife', 'spoon',
    'scissors', 'chair', 'bench', 'couch', 'dining table',
    'tv', 'tv_monitor', 'laptop', 'mouse', 'keyboard', 'cell phone',
    'microwave', 'oven', 'toaster', 'refrigerator', 'sink',
    'fire extinguisher', 'trash can',
    'book', 'clock', 'vase', 'backpack', 'handbag', 'umbrella', 'tie', 'suitcase',
    'potted plant', 'bed', 'hair drier', 'toothbrush', 'remote',
    'gas_cylinder', 'power_strip', 'chemical_container',
    'cake', 'sandwich', 'apple', 'orange', 'banana', 'carrot', 'broccoli',
    'hot dog', 'pizza', 'donut',
}

def analyze_hazards_with_llm(detections):
    """使用LLM分析检测到的物体，推断安全隐患"""
    detected_objects = [d['class'] for d in detections]
    objects_str = "、".join(detected_objects) if detected_objects else "未检测到特定物体"
    
    prompt = f"""你是一位专业的实验室安全巡检专家。这是一张实验室场景照片。

检测到的物体：{objects_str}

请基于实验室安全规范，从以下几个方面分析照片中可能存在的安全隐患（即使没有检测到特定物体，也要根据实验室场景常识进行分析）：

### 一、用电安全（重中之重）
- **电线/电缆问题**：电线是否杂乱拖地？是否被桌椅挤压导致绝缘层破损？电线是否穿过通道区域被踩踏？是否有电线老化、裸露铜线的情况？电线是否缠绕在金属架上？
- **插板/排插问题**：插板是否放在地面有液体溅入风险？多个大功率电器是否共用一个插板导致过载？插板是否悬挂使用？插板是否有过载保护？
- 电器是否靠近水槽水源？
- 插座附近是否堆放易燃物品？

### 二、气瓶安全
- 气瓶是否固定（使用链条或支架）？
- 气瓶是否远离热源和电源？
- 气瓶是否有明确标识（气体种类、状态）？
- 空瓶和满瓶是否分开存放？

### 三、化学品安全
- 化学品容器是否有明确标签？
- 化学品是否分类存放、远离热源？
- 是否有食品与化学品混放？

### 四、消防安全
- 消防通道是否畅通？
- 灭火器是否可见、未被遮挡？
- 是否有易燃废料堆积？

### 五、环境与行为规范
- 实验台面是否整洁有序？
- 是否有饮食迹象？
- 个人防护装备（护目镜、实验服）是否到位？

请直接输出排查到的安全隐患要点，每条一行，以"- "开头，最多4条。
必须基于照片中可见的内容判断，不要凭空编造。
如果没有发现明显安全隐患，请只输出"未发现明显安全隐患"。
"""

    try:
        llm_client = ApiClient()
        result = llm_client.generate(prompt, max_new_tokens=512)
        
        hazards = []
        for line in result.strip().split('\n'):
            line = line.strip()
            if line.startswith('- ') or line.startswith('• '):
                hazards.append(line[2:])
        
        if not hazards:
            hazards = ["未发现明显安全隐患，请继续保持"]
        return hazards[:3]
    except Exception as e:
        print(f"LLM分析失败: {e}")
        return simple_hazard_inference(detections)


def analyze_hazards_with_llm_v2(detections):
    """合并版：一次LLM调用完成隐患分析+处置建议生成"""
    detected_objects = [d['class'] for d in detections]
    objects_str = "、".join(detected_objects) if detected_objects else "未检测到特定物体"
    
    # 先做一次RAG检索，获取相关上下文
    try:
        rag_context = rag.retrieve(objects_str, top_k=3)
        context_str = "\n".join(rag_context) if rag_context else "无相关资料"
    except Exception as e:
        print(f"RAG检索失败: {e}")
        context_str = "无相关资料"
    
    prompt = f"""你是一位专业的实验室安全巡检专家。照片中检测到：{objects_str}

参考规范：{context_str}

检查要点（用电安全>气瓶安全>化学品安全>消防安全>环境规范）：
- 电线是否拖地/被挤压/裸露？插板是否过载或靠近水源？
- 气瓶是否固定？远离热源？有标识？
- 化学品容器有标签？分类存放？
- 消防通道畅通？灭火器可见？
- 台面整洁？有饮食迹象？有防护装备？

请直接输出JSON：{{"hazards":[{{"hazard":"隐患描述","suggestion":"处置步骤和预防建议"}}]}}
最多3条。无明显隐患则输出：{{"hazards":[{{"hazard":"未发现明显安全隐患","suggestion":"请继续保持"}}]}}
"""

    try:
        llm_client = ApiClient()
        result = llm_client.generate(prompt, max_new_tokens=512)
        
        # 解析JSON
        import json as json_lib
        # 尝试从结果中提取JSON
        json_start = result.find('{')
        json_end = result.rfind('}') + 1
        if json_start >= 0 and json_end > json_start:
            json_str = result[json_start:json_end]
            try:
                data = json_lib.loads(json_str)
                hazards = [item['hazard'] for item in data.get('hazards', [])]
                suggestions = [{"hazard": item['hazard'], "advice": item.get('suggestion', '')} for item in data.get('hazards', [])]
                if hazards:
                    return hazards[:3], suggestions[:3]
            except:
                pass
        
        # 降级：解析文本格式
        hazards = []
        for line in result.strip().split('\n'):
            line = line.strip()
            if line.startswith('- ') or line.startswith('• '):
                hazards.append(line[2:])
        if not hazards:
            hazards = ["未发现明显安全隐患，请继续保持"]
        return hazards[:3], []
    except Exception as e:
        print(f"LLM分析失败: {e}")
        return simple_hazard_inference(detections), []


def simple_hazard_inference(detections):
    """简单的规则推理（作为LLM的降级方案）"""
    hazards = []
    detected_classes = set()
    
    for det in detections:
        cls = det['class']
        if cls in detected_classes:
            continue
        detected_classes.add(cls)
        
        # === 用电安全与插座/插板管理 ===
        if cls in ['显示器', '笔记本电脑', 'tv', 'laptop', 'tv_monitor']:
            hazards.append("电器设备需检查插板是否过载、电线是否杂乱拖地、是否靠近水源，长时间不用需断电")
        elif cls in ['微波炉', '烤箱', 'microwave', 'oven']:
            hazards.append("大功率加热设备需使用专用插座，避免与其他电器共用插板导致过载，使用后及时断电")
        elif cls in ['烤面包机', 'toaster']:
            hazards.append("烤面包机功率较大，需单独使用插座，远离易燃物，使用后及时拔掉电源")
        elif cls in ['吹风机', 'hair drier']:
            hazards.append("吹风机需远离水源使用，插板应配备漏电保护，使用后及时拔掉电源")
        elif cls in ['冰箱', 'refrigerator']:
            hazards.append("冰箱需使用独立插座，确保接地良好，周围保持通风散热，禁止食品与化学品混放")
        elif cls in ['手机', 'cell phone']:
            hazards.append("实验区域内禁止使用手机充电，充电器长期插在插板上存在火灾隐患")
        
        # === 化学品安全 ===
        elif cls in ['瓶子/容器', 'bottle']:
            hazards.append("化学品容器需有明确标签，分类存放，远离热源和电源插板")
        elif cls in ['玻璃器皿', 'wine glass']:
            hazards.append("玻璃器皿易碎，使用时应戴防护手套，破损后需妥善处理")
        elif cls in ['水槽', 'sink']:
            hazards.append("水槽区域应配备洗眼器，废液需按规定分类处理，禁止直接倒入下水道")
        
        # === 消防安全 ===
        elif cls in ['灭火器', 'fire extinguisher']:
            hazards.append("灭火器需定期检查压力表，确保在有效期内，周围不得堆放杂物遮挡")
        elif cls in ['垃圾桶', 'trash can']:
            hazards.append("垃圾桶需及时清理，易燃废料（如纸巾、包装纸）不得堆积过多")
        
        # === 通道安全 ===
        elif cls in ['椅子', '沙发', '长椅', 'chair', 'couch', 'bench']:
            hazards.append("家具不得阻塞安全通道和紧急出口，保持通道畅通")
        elif cls in ['床', 'bed']:
            hazards.append("实验室内严禁放置床铺，存在严重安全隐患")
        
        # === 行为规范 ===
        elif cls == '人员':
            hazards.append("人员未佩戴护目镜或实验服（需进一步确认）")
        elif cls in ['刀具', '剪刀', 'knife', 'scissors']:
            hazards.append("锐器需妥善保管，使用后放回专用容器，避免划伤")
        elif cls in ['杯子', '碗', 'cup', 'bowl', '蛋糕', 'cake', '三明治', 'sandwich', '苹果', 'apple', '橙子', 'orange', '香蕉', 'banana', '披萨', 'pizza', '热狗', 'hot dog', '甜甜圈', 'donut']:
            hazards.append("实验区域禁止饮食，食物和餐具不得带入实验室")
    
    if not hazards:
        hazards.append("未发现明显安全隐患，请继续保持")
    return hazards

def clean_detections(detections):
    """清理检测结果：去重、过滤不相关类别并转换为中文"""
    seen_classes = {}
    cleaned = []
    
    for det in detections:
        cls = det['class']
        conf = det['confidence']
        
        if conf < CONFIDENCE_THRESHOLD:
            continue
        
        if cls not in LAB_CATEGORIES:
            print(f"过滤掉不相关类别: {cls} ({conf:.2f})")
            continue
        
        if cls not in seen_classes or conf > seen_classes[cls]['confidence']:
            seen_classes[cls] = {
                'class': CLASS_NAME_MAP.get(cls, cls),
                'confidence': conf
            }
    
    cleaned = sorted(seen_classes.values(), key=lambda x: -x['confidence'])
    return cleaned

@router.post("/inspect")
async def inspect_image(file: UploadFile = File(...), current_user: dict = Depends(get_current_user)):
    try:
        if file.content_type is not None and not file.content_type.startswith('image/'):
            raise HTTPException(status_code=400, detail="请上传图片文件")
        contents = await file.read()
        img = Image.open(io.BytesIO(contents)).convert('RGB')
        img_cv = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)

        # YOLO检测（首次调用才加载模型，缺模型返回 503）
        model = get_yolo_model()
        results = model(img_cv, verbose=False)
        detections = []
        for r in results:
            boxes = r.boxes
            if boxes is not None:
                for box in boxes:
                    cls = int(box.cls[0])
                    conf = float(box.conf[0])
                    class_name = model.names[cls]
                    detections.append({"class": class_name, "confidence": conf})

        # 清理检测结果
        cleaned_detections = clean_detections(detections)
        print(f"YOLO检测到 {len(detections)} 个物体，清理后 {len(cleaned_detections)} 个")

        # 使用LLM一次性分析隐患并生成处置建议
        hazards, suggestions = analyze_hazards_with_llm_v2(cleaned_detections)

        return {
            "has_hazard": len([h for h in hazards if "未发现" not in h]) > 0,
            "detections": cleaned_detections,
            "hazards": hazards,
            "suggestions": suggestions
        }
    except HTTPException:
        raise
    except Exception as e:
        import traceback
        print(f"inspect_image 错误: {e}")
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e) or "处理图片时发生未知错误")