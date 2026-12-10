"""pytest 根配置：把 backend 挂上 sys.path，并挡掉重量级 RAG 初始化。

真实的 RAGEngine 会加载 1.3GB 的 BGE 嵌入模型并连 ChromaDB。单测不需要它，
也不该为了跑几条断言先等 15 秒冷启动。
"""
import sys
import types
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

if "app.rag_engine" not in sys.modules:
    _stub = types.ModuleType("app.rag_engine")

    class _FakeRagEngine:
        embedding_available = True

        def retrieve(self, query, top_k=5):
            return []

    _stub.RAGEngine = _FakeRagEngine
    _stub.rag = _FakeRagEngine()
    sys.modules["app.rag_engine"] = _stub
