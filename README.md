# 智能思政 RAG 助手

对话式政策问答系统，**检索增强生成 + 答案强制带出处**，面向高校学生碎片化政策咨询场景。

## ✨ 核心能力

| 模块 | 说明 |
|------|------|
| 🔍 双路检索 | Chroma 向量检索 + jieba 关键词检索兜底（断网也能答） |
| 🧩 带章节号切片 | 政策文档按"第X章/节"切片，每片保留章节路径 |
| 📖 强制引用 | Prompt 模板 + 后处理正则 → 答案必须附章节号 + 来源 |
| 🛑 防幻觉 | 相似度阈值过滤，低于阈值直接拒答，不调 LLM |
| 📊 Rerank 重排 | 可选 bge-reranker 精排 topN 候选，提升命中质量 |
| 👤 学生画像 | 关联画像后个性化问答 → 一键生成成长路径 |
| ⚡ SSE 流式 | 打字机效果的流式回复 |

## 🗂 目录结构

```
backend/                         # FastAPI 后端
├── app/
│   ├── main.py                  # FastAPI 入口
│   ├── config.py                # pydantic-settings 配置
│   ├── api/                     # 路由
│   │   ├── chat.py              # POST /api/chat + /chat/stream(SSE)
│   │   ├── knowledge.py         # 重建/上传/清空/统计
│   │   └── profile.py           # 成长路径生成
│   ├── services/                # 业务服务
│   │   ├── llm.py               # 国内大模型统一封装（OpenAI 兼容）
│   │   ├── embeddings.py        # Embedding 封装
│   │   ├── vector_store.py      # Chroma 向量库（延迟初始化 + 持久化）
│   │   ├── document_loader.py   # txt/md/pdf/docx 切片 + 章节识别
│   │   ├── rag.py               # RAG 编排（检索→Rerank→Prompt→生成→引用提取）
│   │   ├── rerank.py            # 可选 CrossEncoder 重排
│   │   └── growth.py            # 画像 → 成长路径
│   └── core/logger.py
├── data/
│   ├── knowledge/               # 原始政策文档（已放 5 份示例）
│   └── storage/vectorstore/     # Chroma 持久化（自动创建）
├── requirements.txt
└── .env.example

frontend/                        # Vue3 + Vite 前端
├── src/
│   ├── App.vue                  # 主布局（聊天 + 侧边栏）
│   ├── api/index.js             # fetch + SSE 封装
│   └── components/
│       ├── MessageBubble.vue    # 消息气泡（Markdown + 出处折叠）
│       ├── ProfilePanel.vue     # 学生画像表单
│       ├── GrowthPanel.vue      # 成长路径可视化
│       └── KnowledgePanel.vue   # 知识库管理
├── vite.config.js               # /api 代理到 localhost:8000
└── package.json

start.bat                        # Windows 一键启动
```

## 🚀 快速开始（Windows）

```bash
# 方式 1：一键启动
start.bat

# 方式 2：分别启动
cd backend && python -m uvicorn app.main:app --reload     # http://localhost:8000
cd frontend && npm install && npm run dev                 # http://localhost:5173
```

### 第 1 步：填 API Key

复制 `backend/.env.example` → `backend/.env`，填入国内模型的 API Key：

```env
# 推荐：硅基流动（https://siliconflow.cn），新用户有免费额度
LLM_API_KEY=sk-xxxxxxxx
EMBEDDING_API_KEY=sk-xxxxxxxx
```

> 支持所有 OpenAI 兼容端点：硅基流动 / 阿里通义 / DeepSeek / 智谱 AI

### 第 2 步：重建知识库

启动服务后，打开前端 http://localhost:5173 → 右侧「知识库」面板 → 点「🔄 全量重建索引」

后端会把 `backend/data/knowledge/` 下 5 份示例政策文档切片 → 向量化 → 写入 Chroma。

### 第 3 步：开始对话

前端中间聊天区直接提问：
- "国家奖学金怎么申请？"
- "助学贷款额度是多少？"
- "入党积极分子培养期多长？"
- "毕业创业有什么补贴？"

## 🧪 API 直接调用

```bash
# 问答
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"question": "国家奖学金标准"}'

# 重建知识库
curl -X POST http://localhost:8000/api/knowledge/rebuild

# 成长路径
curl -X POST http://localhost:8000/api/profile/growth \
  -H "Content-Type: application/json" \
  -d '{"grade":"大二","political_status":"入党积极分子","career_intent":"保研"}'
```

Swagger UI：http://localhost:8000/docs

## 🔬 RAG 防幻觉设计

```
用户问题
  │
  ├─→ Chroma 向量检索 topK
  ├─→ jieba 关键词检索 topK（兜底）
  │
  ├─→ 合并去重 → Rerank 重排 topN
  │
  ├─→ 相似度阈值 < 0.35 ?  ──YES──▶ 直接拒答，不调 LLM
  │         │NO
  │         ▼
  │   组装带【章节号】的上下文
  │         │
  │         ▼
  │   调用 LLM（Prompt 强制标注章节号）
  │         │
  │         ▼
  │   正则提取答案中【第X章】引用 → 从命中片段匹配原始来源
  │         │
  │         ▼
  │   返回答案 + sources + chunks_used + min_score
```

## 🔧 后期可扩展方向

- [ ] 微信小程序（前端结构已按组件拆，移植成本低）
- [ ] 知识库自动更新流水线（OSS/对象存储 watcher + 定时重建）
- [ ] 多轮对话（维护 Session 历史 + 上下文压缩）
- [ ] 主动推送（"大二上 9 月该申请助学金啦"）
- [ ] 接学工系统 API 拉真实学生画像
- [ ] Rerank 开启（`.env` 里 `RERANK_ENABLED=true`）

## 📜 License

MIT
