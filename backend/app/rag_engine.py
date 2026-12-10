import os
import time
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
os.environ["HUGGINGFACE_HUB_CACHE"] = "./.cache/huggingface"

import chromadb
from chromadb.config import Settings
from .config import CHROMA_PERSIST_DIR, EMBEDDING_MODEL
import os as _os
from .embedding import SentenceTransformerEmbedding

class RAGEngine:
    def __init__(self):
        try:
            em_name = _os.getenv("EMBEDDING_MODEL") or EMBEDDING_MODEL or "BAAI/bge-large-zh-v1.5"
            print(f"[RAG] Loading embedding model: {em_name}")
            self.embedding_fn = SentenceTransformerEmbedding(em_name)
            self.client = chromadb.PersistentClient(
                path=CHROMA_PERSIST_DIR,
                settings=Settings(anonymized_telemetry=False)
            )
            self.collection = self.client.get_or_create_collection(
                name="lab_safety_knowledge"
            )
            print(f"成功连接到向量数据库: {CHROMA_PERSIST_DIR}")
            
            # 预热嵌入模型（避免首次请求冷启动延迟）
            import time
            print("[RAG] Warming up embedding model...")
            warmup_start = time.time()
            self.embedding_fn(["实验室安全"])
            warmup_elapsed = time.time() - warmup_start
            print(f"[RAG] Embedding model warmed up in {warmup_elapsed:.1f}s")
            
            self.embedding_available = True
        except Exception as e:
            print(f"初始化RAG引擎失败: {e}")
            self.client = None
            self.collection = None
            self.embedding_available = False

    def retrieve(self, query: str, top_k: int = 5):
        if not self.collection:
            return []

        t0 = time.perf_counter()
        try:
            embedding = self.embedding_fn([query])[0]
            t_embed = time.perf_counter()

            results = self.collection.query(
                query_embeddings=[embedding],
                n_results=top_k
            )
            documents = results['documents'][0] if results['documents'] else []
            t_query = time.perf_counter()
            print(f"[timing] rag.retrieve embed={t_embed - t0:.2f}s "
                  f"query={t_query - t_embed:.2f}s hits={len(documents)}")
            return documents
        except Exception as e:
            print(f"检索失败: {e}")
            return []

rag = RAGEngine()
