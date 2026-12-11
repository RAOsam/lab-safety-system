import os
from pathlib import Path

from dotenv import load_dotenv

# 获取当前文件所在目录的路径
current_dir = Path(__file__).resolve().parent

# 加载 .env 文件（位于 backend 目录下）
env_path = current_dir.parent / ".env"
load_dotenv(dotenv_path=env_path)


def _env_bool(name: str, default: bool = False) -> bool:
    """环境变量里的布尔值。

    只有「完全没写这个变量」才用 default；写了个空值 `KEY=` 视为 off，
    因为那通常是有人手滑把值删了，不该悄悄回落到开。
    """
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


# 调试输出。以前是三行无条件 print，把 .env 路径和 API 地址都刷进生产日志。
LAB_DEBUG = _env_bool("LAB_DEBUG", False)
if LAB_DEBUG:
    print(f"[config] .env: {env_path} (exists={env_path.exists()})")
    print(f"[config] API_BASE_URL={os.getenv('API_BASE_URL')}")

MODEL_PATH = os.getenv("MODEL_PATH")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL")
CHROMA_PERSIST_DIR = os.getenv("CHROMA_PERSIST_DIR")
KNOWLEDGE_DIR = os.getenv("KNOWLEDGE_DIR")
MYSQL_URL = os.getenv("MYSQL_URL")
YOLO_MODEL_PATH = os.getenv("YOLO_MODEL_PATH", "./models/yolov8n.pt")

# 是否让上游模型开启思考（reasoning_content）。
# 关掉的理由是实测出来的：开思考首字要 31~54 秒，其中 85~90% 的 output token
# 花在思考上，而答案正文只多 2~5% 的字数，内容没有实质差别。
# 详见 scripts/ab_thinking_result.json 与 README「已知限制」。
LLM_ENABLE_THINKING = _env_bool("LLM_ENABLE_THINKING", False)

# JWT 签名密钥。以前硬编码在 auth.py 里——公开仓库 + 固定密钥 = 谁都能伪造 token。
# 未配置时 auth 会回落到明确的开发占位值并告警，不静默使用。
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "")

# API 配置
API_BASE_URL = os.getenv("API_BASE_URL", "https://api.together.xyz")
API_KEY = os.getenv("API_KEY", "")
