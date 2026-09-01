# 实验室安全智能问答系统 (Lab Safety System)

基于 RAG（检索增强生成）和 YOLOv8 计算机视觉的实验室安全智能问答与隐患检测系统。

## 功能特性

### 📝 智能问答
- 基于 RAG（检索增强生成）的实验室安全知识问答
- 本地知识库向量检索 + LLM 生成回答（~900 条安全知识库，覆盖 19 个分类）
- 流式输出：打字机效果，首字延迟 < 0.5 秒（/api/qa/ask/stream）
- 自动识别闲聊/知识/紧急问题，动态切换回答模板
- **纯文本输出**：禁止 Markdown 符号，直接显示可读内容

### 🔍 图像隐患识别
- 上传实验室照片，YOLOv8 自动检测物体
- LLM 分析检测结果，推断潜在安全隐患
- 支持 4 类自定义训练目标：气瓶、插板/排插、灭火器、化学品容器

### 📋 安全检查管理
- 创建和跟踪安全检查记录
- 隐患整改全流程管理（待整改 → 整改中 → 已验收）
- 指定责任人和整改期限
- 历史记录查询

### 👤 用户管理
- 用户注册和登录（JWT 认证）
- 普通用户和管理员角色
- 管理员可管理用户列表（增删改查）

## 技术栈

| 组件 | 技术 |
|------|------|
| **后端框架** | FastAPI + Uvicorn (Python 3.11+) |
| **数据库** | MySQL 8+ (SQLAlchemy ORM) |
| **向量数据库** | ChromaDB (PersistentClient) |
| **嵌入模型** | Sentence-BERT BAAI/bge-large-zh-v1.5 (1024 维，中文优化) |
| **大语言模型** | 阿里云 DashScope qwen3.6-plus / SiliconFlow / OpenAI 兼容接口 |
| **视觉检测** | YOLOv8n + 自定义训练模型 (4 类) |
| **前端框架** | Vue 3 (Composition API) + Element Plus + Tailwind CSS |
| **构建工具** | Vite 4.5 |
| **路由模式** | Hash 模式 (createWebHashHistory) |
| **认证方式** | JWT (PyJWT + passlib) |
| **包管理** | uv (Python), npm (Node.js) |

## 项目结构

```
lab-safety-system/
├── backend/                    # FastAPI 后端
│   ├── app/
│   │   ├── routers/            # API 路由
│   │   │   ├── qa.py           #   问答接口（含流式）
│   │   │   ├── user.py         #   用户管理
│   │   │   ├── image_inspect.py # 图片检测
│   │   │   └── inspection.py   #   检查记录
│   │   ├── auth.py             # JWT 认证
│   │   ├── config.py           # 配置加载
│   │   ├── database.py         # 数据库连接
│   │   ├── dataset_loader.py   # 数据集/知识库构建
│   │   ├── embedding.py        # 向量嵌入模型
│   │   ├── llm_client.py       # LLM API 客户端
│   │   ├── main.py             # FastAPI 应用入口
│   │   ├── models.py           # 数据库模型
│   │   └── rag_engine.py       # RAG 检索引擎
│   ├── .env                    # 环境变量配置
│   ├── main.py                 # 启动入口
│   └── run.py                  # 启动入口（备用）
├── frontend/                   # Vue 3 前端
│   ├── src/
│   │   ├── views/              # 页面组件
│   │   │   ├── Home.vue             # 问答页面
│   │   │   ├── ImageInspect.vue     # 图像识别
│   │   │   ├── InspectionManage.vue # 检查管理
│   │   │   ├── UserManage.vue       # 用户管理
│   │   │   ├── Login.vue            # 登录
│   │   │   └── Register.vue         # 注册
│   │   ├── router/index.js     # 路由配置
│   │   ├── App.vue             # 根组件（侧边栏 + 顶栏 + 内容区）
│   │   └── main.js             # 入口（Element Plus + Axios）
│   ├── index.html              # HTML 入口
│   ├── vite.config.js          # Vite 配置（代理 /api → :8001）
│   └── package.json
├── data/                       # 数据目录
│   ├── knowledge/              # 知识库文档（txt/pdf/docx）
│   └── vector_db/              # ChromaDB 持久化向量库
├── models/                     # ML 模型文件
│   ├── yolov8n.pt              # COCO 预训练模型
│   └── yolov8n_custom.pt       # 自定义训练模型（4 类）
├── scripts/                    # 工具脚本
│   └── build_knowledge_base.py # 知识库构建脚本
├── pyproject.toml              # Python 项目配置
├── README.md
└── .gitignore
```

## 快速开始

### 环境要求

- Python >= 3.11
- Node.js >= 18
- MySQL 8+
- GPU（可选，用于 YOLO 训练）

### 1. 克隆项目

```bash
git clone https://github.com/RAOsam/lab-safety-system.git
cd lab-safety-system
```

### 2. 后端配置与启动

```bash
# 创建虚拟环境
uv venv
# 或：python -m venv .venv

# 激活虚拟环境
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux/Mac:
source .venv/bin/activate

# 安装依赖
uv sync
# 或：pip install -r requirements.txt

# 配置环境变量
# 编辑 backend/.env：
#   MYSQL_URL=mysql+pymysql://root:root@localhost:3306/lab_safety
#   EMBEDDING_MODEL="BAAI/bge-large-zh-v1.5"  ← 必须使用此中文模型
#   API_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
#   API_KEY=your_api_key_here

# 创建数据库
mysql -u root -p -e "CREATE DATABASE lab_safety CHARACTER SET utf8mb4"

# 构建知识库（可选，首次运行需 ~5 分钟）
cd backend
python -c "from app.dataset_loader import DatasetLoader; loader = DatasetLoader(); loader.add_sample_data()"

# 启动后端（~15 秒冷启动加载嵌入模型）
cd backend
..\.venv\Scripts\python.exe main.py
# 服务地址：http://localhost:8001
# Swagger 文档：http://localhost:8001/docs
```

### 3. 前端配置与启动

```bash
cd frontend
npm install
npm run dev
# 开发服务器：http://localhost:5173
# API 代理：/api/* → http://localhost:8001
```

### 4. 访问系统

- 浏览器打开 http://localhost:5173
- 注册新用户或使用已有账号登录
- 首个注册用户自动成为管理员
- 开始使用安全问答、图像识别、检查管理等功能

## 核心架构

### RAG 检索流程

```
用户提问 → 分类 (闲聊/知识/紧急) → [安全类] → RAG 检索 top5 相关知识
                              ↓                        ↓
                         LLM 生成                     组装 Prompt
                              ↓
                         返回结果
```

### 关键设计决策

1. **嵌入模型**：BAAI/bge-large-zh-v1.5（1024 维），禁用英文模型
2. **流式输出**：SSE 协议 + split('\n') 解析，避免一次性阻塞
3. **冷启动预热**：Embedding 模型在进程启动时加载，避免首次请求卡顿
4. **Prompt 防格式化**：所有模板强制纯文本输出，禁止 Markdown 符号

## API 文档

启动后端后，访问 http://localhost:8001/docs 查看 Swagger 交互式文档。

### 主要端点

| 端点 | 方法 | 说明 | 认证 |
|------|------|------|------|
| /api/qa/ask | POST | 非流式问答 | 否 |
| /api/qa/ask/stream | POST | **流式问答** (SSE) | 否 |
| /api/image/inspect | POST | 图片隐患检测 | 否 |
| /api/inspections | GET/POST | 检查记录 CRUD | 是 |
| /api/user/register | POST | 用户注册 | 否 |
| /api/user/login | POST | 用户登录 | 否 |
| /api/user/list | GET | 用户列表 | 管理员 |

### 流式响应格式

```
HTTP/1.1 200 OK
Content-Type: text/event-stream

data: {"content": "你好呀！"}
data: {"content": "很高兴见到你～"}
data: {"content": "我是..."}
```

## 常见问题

### Q: 问答超时？
A: 检查 .env 中的 API_BASE_URL 和 API_KEY，确保网络可访问 DashScope/SiliconFlow。首次调用约 10 秒（含模型加载），后续响应 < 5 秒。

### Q: 嵌入模型怎么选？
A: 必须使用 BAAI/bge-large-zh-v1.5（中文专用）。不要使用英文模型如 all-MiniLM-L6-v2，检索准确率会大幅下降。

### Q: 如何构建/更新知识库？
A: 将文档放入 data/knowledge/，然后：
```bash
cd backend
python -c "from app.dataset_loader import DatasetLoader; loader = DatasetLoader(); loader.build_vector_db()"
```

### Q: 刷新页面提示未登录？
A: 正常行为。JWT Token 保存在 localStorage[lab_token]，刷新后会自动恢复。如需清除登录状态，手动删除该 key。

### Q: 流式输出偶尔卡顿？
A: 正常现象。DashScope API 按 token 逐块返回，每 token 间隔 ~50-100ms。若需更流畅体验，可增大批量系数或更换更快的模型（如 qwen-turbo）。

## License

MIT