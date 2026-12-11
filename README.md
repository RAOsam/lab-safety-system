# 实验室安全智能问答系统 (Lab Safety System)

基于 RAG（检索增强生成）和 YOLOv8 计算机视觉的实验室安全智能问答与隐患检测系统。

## 功能特性

### 📝 智能问答
- 基于 RAG（检索增强生成）的实验室安全知识问答
- 本地知识库向量检索 + LLM 生成回答（~900 条安全知识库，覆盖 19 个分类）
- 流式输出：SSE 逐字下发（`/api/qa/ask/stream`）。**实测首字 1.0s / 总 9.2s**（`LLM_ENABLE_THINKING=false`）
- 自动识别闲聊/知识/紧急问题，动态切换回答模板
- **纯文本输出**：禁止 Markdown 符号，直接显示可读内容

### 🔍 图像隐患识别
- 上传实验室照片，YOLOv8 自动检测物体
- LLM 分析检测结果，推断潜在安全隐患
- 当前线上模型：YOLOv8n **COCO 预训练 80 类**
- 4 类自定义检测（气瓶 / 插板 / 灭火器 / 化学品容器）**仍在补标注**：656 张原始图中已标 17 张，训练产物 mAP50 = 0，未上线。见「已知限制」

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
| **大语言模型** | 阿里云 DashScope qwen3.6-plus / SiliconFlow / OpenAI 兼容接口（默认关思考，见 `.env.example`） |
| **视觉检测** | YOLOv8n (COCO 80 类预训练)；4 类自定义训练未达标，未上线 |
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
# 编辑 backend/.env（模板见 backend/.env.example）：
#   MYSQL_URL=mysql+pymysql://root:root@localhost:3306/lab_safety
#   EMBEDDING_MODEL="BAAI/bge-large-zh-v1.5"  ← 必须使用此中文模型
#   YOLO_MODEL_PATH="./models/yolov8n.pt"     ← 默认就是 COCO，别指向 _custom
#   API_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
#   API_KEY=your_api_key_here

# 模型文件不进 git（.gitignore 忽略 *.pt），首次运行需自行准备：
#   backend/models/yolov8n.pt          ← COCO 80 类，配置默认走这个
#   backend/models/yolov8n_custom.pt   ← 4 类实验权重（mAP50=0，勿用于生产）
# 下载 COCO 权重：
#   python -c "from ultralytics import YOLO; YOLO('yolov8n.pt')"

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
| /api/qa/ask/stream | POST | **流式问答** (SSE) | 是 |
| /api/image/inspect | POST | 图片隐患检测 | 是 |
| /api/inspection/* | GET/POST/PUT/DELETE | 检查记录 CRUD（后端内部路由） | 是 |
| /api/inspections | GET/POST/PUT/DELETE | 检查记录 CRUD（前端兼容路由） | 是 |
| /api/user/register | POST | 用户注册 | 否 |
| /api/user/login | POST | 用户登录 | 否 |
| /api/user/list | GET | 用户列表 | 管理员 |

> 2026-12-11 修正：`/api/inspection*` 之前 8 个端点全部没有鉴权依赖，
> 不带 token 就能读和删检查记录。现已全部挂上 `get_current_user`，
> 并由 `tests/test_route_auth.py` 逐路由断言，新增端点漏挂会直接红。

### 流式响应格式

```
HTTP/1.1 200 OK
Content-Type: text/event-stream

data: {"content": "你好呀！"}
data: {"content": "很高兴见到你～"}
data: {"content": "我是..."}
data: [DONE]
```

## 常见问题

### Q: 问答超时？
A: 检查 .env 中的 API_BASE_URL 和 API_KEY，确保网络可访问 DashScope/SiliconFlow。
实测（2026-12-11，qwen3.6-plus，本机）：非流式 45.7s，流式首字 30.6s、总 37.9s。
不是网络问题，是模型在思考——见下方「已知限制」。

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
A: 先看 `.env` 里的 `LLM_ENABLE_THINKING`。开着思考时，DashScope 的 qwen3 前 30 秒只下发
`reasoning_content`，`delta.content` 恒为空，而本项目只转发 `content`，于是呈现为
"空白 30 秒然后瞬间出完"。改成 `false` 后首字降到 1 秒内（实测 0.85~1.02s）。

## 开发与测试

```bash
# 单测：43 条，1 秒左右，不联网、不连库、不加载模型
..\.venv\Scripts\python.exe -m pytest

# 延迟分段实测（需后端已在 8001 运行）
..\.venv\Scripts\python.exe scripts\timing_probe.py

# 思考开/关对照（直连上游，不需要后端）
..\.venv\Scripts\python.exe scripts\ab_thinking.py --questions 2
```

CI 见 `.github/workflows/tests.yml`：push / PR 自动跑 pytest。
只装测试必需的包，不装 torch / chromadb / ultralytics（单测里 `rag_engine` 是 stub）。

## 已知限制

诚实记录，别当它不存在：

| 项 | 现状 | 实测依据 |
|---|---|---|
| **首字延迟** | 关思考 **1.0s**；开思考 30.6s / 50.8s | `scripts/timing_result.json`、`scripts/ab_thinking_result.json` |
| **非流式总时长** | 关思考 **11.7s**；开思考 45.7s | 同上，`llm.generate http=11.27s` |
| **关思考的代价** | 答案正文缩短，同 prompt 对照差 2~5% 字数；未做系统化质量评测 | `scripts/ab_thinking_result.json` 的 `answer` 字段 |
| **4 类自定义检测** | 未上线。训练集仅 17 张标注 / 656 张原图，mAP50 = 0，全 epoch 为 0 | `dataset/runs/lab_safety*/results.csv` |
| **自定义模型输出** | 同一张图：custom 0 个框，COCO 7 个框 | `docs/`不可复现时用 `scripts/` 下两类权重各跑一次 |
| **自动化测试** | 26 条，只覆盖分类器 / SSE / 流式管线 / 回写，无端到端 | `pytest` → 26 passed |
| **部署** | 无 Dockerfile、无 CI | `Test-Path .github` = False |

## License

MIT