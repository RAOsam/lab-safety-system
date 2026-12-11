import os
from dotenv import load_dotenv
from pathlib import Path

# 获取当前文件所在目录的路径
current_dir = Path(__file__).resolve().parent

# 加载 .env 文件（位于 backend 目录下）
env_path = current_dir.parent / ".env"
print(f"尝试加载环境变量文件: {env_path}")
print(f"文件是否存在: {env_path.exists()}")
load_dotenv(dotenv_path=env_path)
print(f"加载后 API_BASE_URL: {os.getenv('API_BASE_URL')}")

MODEL_PATH = os.getenv("MODEL_PATH")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL")
CHROMA_PERSIST_DIR = os.getenv("CHROMA_PERSIST_DIR")
KNOWLEDGE_DIR = os.getenv("KNOWLEDGE_DIR")
MYSQL_URL = os.getenv("MYSQL_URL")
YOLO_MODEL_PATH = os.getenv("YOLO_MODEL_PATH", "./models/yolov8n.pt")


def _env_bool(name: str, default: bool = False) -> bool:
    """环境变量里的布尔值。

    只有「完全没写这个变量」才用 default；写了个空值 `KEY=` 视为 off，
    因为那通常是有人手滑把值删了，不该悄悄回落到开。
    """
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


# 是否让上游模型开启思考（reasoning_content）。
# 关掉的理由是实测出来的：开思考首字要 31~54 秒，其中 85~90% 的 output token
# 花在思考上，而答案正文只多 2~5% 的字数，内容没有实质差别。
# 详见 scripts/ab_thinking_result.json 与 README「已知限制」。
LLM_ENABLE_THINKING = _env_bool("LLM_ENABLE_THINKING", False)

# API 配置
API_BASE_URL = os.getenv("API_BASE_URL", "https://api.together.xyz")
API_KEY = os.getenv("API_KEY", "")