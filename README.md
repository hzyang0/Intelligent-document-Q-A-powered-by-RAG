# DocuChat - 智能文档问答助手

> 基于 RAG（检索增强生成）的企业级文档问答系统，支持多格式文档上传、混合检索、流式问答、来源引用。

![Python](https://img.shields.io/badge/Python-3.11-blue) ![Next.js](https://img.shields.io/badge/Next.js-14-black) ![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688) ![License](https://img.shields.io/badge/license-MIT-green)

## ✨ 特性

- 📄 **多格式支持**：PDF / Word / Markdown / TXT
- 🔍 **混合检索**：向量检索 (BGE-M3) + BM25 关键词检索 + RRF 融合
- 💬 **流式问答**：NDJSON 流式输出，实时显示生成过程
- 📎 **来源引用**：每个答案标注 `[1][2]` 引用，可点击查看原文
- 🔄 **多模型切换**：支持 OpenAI / Anthropic / DeepSeek 一键切换
- 🐳 **一键部署**：Docker Compose 启动整个系统
- 🎯 **文档过滤**：可指定在特定文档中检索

## 🏗️ 架构

```
┌──────────────┐       ┌──────────────────────────────────┐
│   Next.js    │ HTTP  │           FastAPI                │
│  (Frontend)  │ ────▶ │  ┌─────────┐  ┌──────────────┐  │
│              │       │  │  RAG    │  │  Document    │  │
│  - 文档管理  │       │  │ Service │  │  Parser      │  │
│  - 流式聊天  │       │  └────┬────┘  └──────────────┘  │
│  - 引用展示  │       │       │                          │
└──────────────┘       │  ┌────▼────────┐  ┌──────────┐  │
                       │  │  Hybrid     │  │   LLM    │  │
                       │  │  Retriever  │  │ Provider │  │
                       │  └────┬────────┘  └──────────┘  │
                       │       │                          │
                       │  ┌────▼──────┐  ┌────────────┐  │
                       │  │ ChromaDB  │  │ Embedding  │  │
                       │  │ (Vector)  │  │  (BGE-M3)  │  │
                       │  └───────────┘  └────────────┘  │
                       └──────────────────────────────────┘
```

## 🚀 快速开始

### 方式一：Docker Compose（推荐）

```bash
# 1. 克隆仓库
git clone https://github.com/YOUR_USERNAME/docuchat.git
cd docuchat

# 2. 配置环境变量
cp .env.example .env
# 编辑 .env 填入 API Key

# 3. 启动
docker-compose up -d

# 4. 访问
# 前端：http://localhost:3000
# API 文档：http://localhost:8000/docs
```

### 方式二：本地开发

**后端：**
```bash
cd backend
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt

# 设置环境变量
export LLM_PROVIDER=deepseek
export DEEPSEEK_API_KEY=your-key

uvicorn app.main:app --reload
```

**前端：**
```bash
cd frontend
npm install
npm run dev
```

## ⚙️ 配置说明

所有配置都在 `.env` 文件中，主要项：

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `LLM_PROVIDER` | LLM 提供商 (openai/anthropic/deepseek) | `deepseek` |
| `CHUNK_SIZE` | 文档切分大小 | 500 |
| `CHUNK_OVERLAP` | 切分重叠字符数 | 50 |
| `TOP_K_VECTOR` | 向量检索召回数 | 10 |
| `TOP_K_FINAL` | 最终保留分片数 | 5 |
| `EMBEDDING_MODEL` | Embedding 模型 | `BAAI/bge-m3` |

## 🔧 技术栈

**后端：**
- FastAPI - 高性能异步 Web 框架
- ChromaDB - 向量数据库
- Sentence Transformers (BGE-M3) - Embedding 模型
- rank-bm25 + jieba - 关键词检索与中文分词
- OpenAI / Anthropic SDK - LLM 调用

**前端：**
- Next.js 14 (App Router) - React 全栈框架
- TypeScript - 类型安全
- Tailwind CSS - 原子化 CSS
- React Markdown - Markdown 渲染

## 📊 核心实现

### 混合检索（Hybrid Retrieval）

工业界 RAG 系统标配——向量检索擅长语义匹配，BM25 擅长关键词精确匹配，两者互补：

```python
# 1. 向量召回 Top-10
vector_hits = vector_store.search(query, top_k=10)

# 2. BM25 重排
bm25_hits = bm25_rerank(query, vector_hits)

# 3. RRF 融合（Reciprocal Rank Fusion）
# score = sum(1 / (k + rank_i)), k=60 论文推荐值
fused = rrf_fusion(vector_hits, bm25_hits)
```

### 流式输出（NDJSON）

后端使用 NDJSON（每行一个 JSON）格式流式输出，前端用 async generator 逐行解析：

```typescript
for await (const event of api.streamChat(query, history)) {
  if (event.type === 'sources') { /* 展示引用 */ }
  if (event.type === 'delta') { /* 追加文本 */ }
}
```

### Prompt 工程

使用 XML 标签结构化输入，提升模型理解稳定性：

```
<context>
[1] 来源：xxx.pdf
...
</context>

<question>
用户问题
</question>
```

## 📈 性能优化方向

- [ ] Embedding 模型 GPU 加速
- [ ] Redis 缓存重复查询
- [ ] Rerank 模型（如 bge-reranker-v2）替代 BM25
- [ ] 流式 chunk 渲染优化
- [ ] 文档异步索引（避免上传阻塞）

## 📝 License

MIT


**后端：**

```powershell
cd D:\User\Desktop\project\docuchat\backend
.\venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
下载模型期间（首次）可以不用 --reload，改成：uvicorn app.main:app --host 0.0.0.0 --port 8000

首次启动会加载本地 Embedding（默认 `BAAI/bge-m3`），在终端出现 **All services initialized** / **Application startup complete** 后再访问 http://localhost:8000/docs。

**前端：**

```powershell
cd D:\User\Desktop\project\docuchat\frontend
npm run dev
```

在 `backend\.env`（从 `backend` 目录启动时读该文件）中填入真实的 `DEEPSEEK_API_KEY`（或按 `LLM_PROVIDER` 配置 OpenAI / Anthropic），否则对话接口会失败。