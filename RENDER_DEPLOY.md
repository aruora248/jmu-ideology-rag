# 🚀 Render.com 部署指南（5 分钟搞定）

> 本指南用于把「集美大学 · 智能思政 RAG 助手」部署到 Render 云平台，获得公网可访问的 URL。
> Render 免费层每月 750 小时，足够 24×7 跑一个服务（会休眠，第一次请求慢几秒）。

---

## 📋 准备清单

| 步骤 | 做什么 | 耗时 |
|------|--------|------|
| 1 | 把代码推到 **GitHub** | 2 min |
| 2 | 注册 **Render.com**（GitHub OAuth 登录最快） | 1 min |
| 3 | Render Dashboard → New + Blueprint → 选仓库 | 1 min |
| 4 | 在 Render 上填入硅基流动 API Key 和 ADMIN_TOKEN | 30 sec |
| 5 | 等待 Docker build 完成 → 拿到公网 URL | 3~5 min |
| 6 | 访问 `/api/knowledge/rebuild` 重建 numpy 向量索引 | 1~2 min |

---

## 1️⃣ 推送代码到 GitHub

```bash
# 确保 .env 和 node_modules 没被 commit
cd d:\新建文件夹 (2)\123
echo .env >> .gitignore
echo node_modules/ >> .gitignore
echo __pycache__/ >> .gitignore

git init
git add .
git commit -m "feat: 集美大学智能思政RAG助手 v1.0"
git remote add origin https://github.com/<你的用户名>/<仓库名>.git
git push -u origin main
```

> ⚠️ **绝对不要把真实 `.env` 推上 GitHub！** `.dockerignore` 和 `.gitignore` 里已经排除了。

## 2️⃣ 注册 Render

1. 打开 👉 https://render.com
2. 点右上角 **"Get Started Free"** → **"Sign Up with GitHub"**
3. 授权后自动登录

## 3️⃣ 创建 Blueprint 服务（推荐）

Blueprint 方式会读仓库里的 `render.yaml`，配置好所有环境变量。

**Dashboard** → 左侧 **"Blueprints"** → 右上角 **"New Blueprint"**

- **Connect Git**：选你刚才的仓库（如果看不到点 "Configure Render" 给授权）
- **Blueprint 检测**：自动识别到 `render.yaml`，显示 `jmu-ideology-rag` 服务
- **Service Group**：免费层用 `Free`
- **Deploy**：点 **"Apply"**

Render 会自动：
- 读 Dockerfile
- 拉 Python 3.13 slim 镜像
- pip install 依赖
- 复制前端 dist + 后端源码
- 暴露 8000 端口

## 4️⃣ 填入 API Key

render.yaml 里 API Key 标了 `sync: false`（安全），不会自动填。需要手动：

1. 部署完后，Dashboard → **Services** → 点 `jmu-ideology-rag`
2. 左侧 **"Environment"**
3. 找到 `LLM_API_KEY`、`EMBEDDING_API_KEY`、`ADMIN_TOKEN` 三行
4. 点铅笔图标 → 粘贴你的硅基流动 Key（形如 `sk-...`）；`ADMIN_TOKEN` 设一个随机强密码，保护上传/重建/清空三个写接口
5. 保存后 Render 会 **自动重建**（约 2 分钟）

> 前端调用管理接口时会从浏览器 `localStorage.getItem('jmu_admin_token')` 读取令牌。
> 部署后需在浏览器控制台执行一次 `localStorage.setItem('jmu_admin_token','你的令牌')` 才能在页面里点「全量重建索引」/「上传新文档」；否则直接走 `/docs` 带 `X-Admin-Token` 请求头调用。

## 5️⃣ 拿到公网 URL

重建完成后，服务顶部会显示一个绿色的 URL：

```
✅ Live: https://jmu-ideology-rag.onrender.com
```

- 用这个 URL 代替 `localhost:8000`
- 打开就是集美大学主题界面
- Swagger API 文档：`https://xxx.onrender.com/docs`

## 6️⃣ 重建 numpy 向量索引（重要！）

`.gitignore` 和 `.dockerignore` 排除了 `backend/data/storage/`，所以 6.2 MB 的 `ideology_policy.npz` 不会随镜像上线。
Render **容器每次重启文件系统重置**，因此**首次部署 / 每次重新部署后**必须重建索引：

```bash
# 方式 A：curl（带管理令牌）
curl -X POST https://你的URL.onrender.com/api/knowledge/rebuild \
  -H "X-Admin-Token: 你的ADMIN_TOKEN"

# 方式 B：浏览器 OpenAPI 文档
https://你的URL.onrender.com/docs → "POST /api/knowledge/rebuild" → "Try it out" → 填 X-Admin-Token → "Execute"

# 方式 C：前端页面（先按上面步骤写入 localStorage 令牌）
打开 👉 https://你的URL.onrender.com → 左侧"📚 知识库" → "🔄 全量重建索引"
```

重建过程：切片 23 份文档 → 调 Embedding API → 写入 `/app/data/storage/vectorstore/ideology_policy.npz`，约 1~2 分钟。

> 💡 想避免每次部署后重建，可在 Render 上开 **Persistent Disk**（$5/月起），挂载路径 `/app/data/storage`。

---

## 📊 免费层注意事项

| 项目 | 说明 |
|------|------|
| 休眠 | 15 分钟无请求自动休眠，下次请求冷启动 **15~30 秒** |
| 内存 | 512 MB（够跑 FastAPI + numpy 向量库 + jieba） |
| 构建时间 | 每夜重置，Docker build 不超过 15 分钟；知识库含两个 ~90 MB PDF，镜像约 200 MB |
| 月小时 | 750 小时（一个服务 24×7 会用光，但休眠不算运行时间） |
| 存储 | **Ephemeral**（重启丢），或 **Persistent Disk**（$5/月） |
| 国内访问 | 选 `Singapore` 节点延迟最低 |

## 🛠 本地先验证 Docker（可选）

如果你想本地先测 Dockerfile 能 build：

```bash
cd d:\新建文件夹 (2)\123

# 构建镜像
docker build -t jmu-rag .

# 运行（用本地 .env 里的 Key）
docker run -p 8000:8000 \
  -e LLM_API_KEY=pk-xxx \
  -e EMBEDDING_API_KEY=pk-xxx \
  -e PORT=8000 \
  jmu-rag

# 测试
curl http://localhost:8000/health
```

## 🔁 更新部署（以后改代码后）

**简单推 GitHub 就行**：

```bash
git add .
git commit -m "feat: 新增 X 功能 / 更新政策文档"
git push
```

Render 检测到 push → 自动 pull → Docker rebuild → 重新部署（新容器启动后记得调一次 `/api/knowledge/rebuild` 重建 numpy 索引）。

---

## ❓ 常见问题

**Q: Render 国内访问慢？**  
A: 选 Singapore 节点（render.yaml 已配），比 US 快。如果还是慢，换 Railway.app（香港节点可选）或国内云服务器（腾讯云/阿里云学生机几十块/月）。

**Q: 向量索引每次部署后丢？**  
A: 免费层文件系统是 ephemeral，且 `.npz` 不进镜像。两个解法：① 每次部署后调一次 `/api/knowledge/rebuild`（1~2 分钟）；② 升级 Persistent Disk $5/月。

**Q: 部署后 API 报错 401？**  
A: API Key 没填或填错了。Services → Environment → 确认 Key 正确。

**Q: 构建失败 "Out of memory"？**  
A: 删掉 `backend/requirements-docker.txt` 里的 `sentence-transformers`（已经删了），那个包下载模型要 2GB+。

**Q: 健康检查 404？**  
A: Dockerfile 里 HEALTHCHECK 已配置。如果还是报，确认 `/health` 端点返回 `{"status":"ok"}`。
