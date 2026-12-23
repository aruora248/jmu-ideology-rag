"""重建向量库 + 端到端问答验证（最终版，路径已修复）。"""
import sys, time, httpx
from pathlib import Path

sys.path.insert(0, r"d:\新建文件夹 (2)\123\backend")

from app.config import settings  # 绝对路径
from app.services.vector_store import get_vector_store
from app.services.document_loader import chunk_directory
from collections import Counter

KB = Path(settings.knowledge_dir)
NPZ = Path(settings.chroma_persist_dir) / f"{settings.collection_name}.npz"
BASE = "http://localhost:8000"

print("=" * 65)
print("🎯 重建向量库 + 问答验证")
print("=" * 65)
print(f"知识库:  {KB}")
print(f"向量库:  {NPZ}")
print(f"绝对?:  {NPZ.is_absolute()}\n")

# ── 1. 重建 ──
print("① 清空旧向量库...")
vs = get_vector_store()
vs.clear()

print("② 扫描文档...")
chunks = chunk_directory(KB)
print(f"   {len(chunks)} chunks")

for name, cnt in Counter(c.doc_name for c in chunks).most_common(5):
    tag = "OCR" if ".ocr" in name else "Word" if "(1)(1)" in name else "   "
    print(f"   {cnt:>4} [{tag}] {name[:45]}")

print(f"\n③ 向量化 → {NPZ} ...")
t0 = time.time()
vs.upsert_chunks(chunks)
dt = time.time() - t0
cnt = vs.count()
print(f"   ✅ {cnt} chunks, {dt:.1f}s, {NPZ.stat().st_size//1024}KB")

# 确认无分叉
wrong = Path(r"d:\新建文件夹 (2)\123\data")
if wrong.exists():
    print(f"   ❌ 分叉残留: {wrong}")
else:
    print(f"   ✅ 路径无分叉")

# ── 2. 确保后端加载新库 ──
print("\n④ 确保后端加载新库...")
import subprocess, os
# 停后端
os.system("taskkill /F /IM python.exe >nul 2>&1")
time.sleep(2)

# 启后端（从 backend/ 目录，继承修复后的 config）
env = os.environ.copy()
env["PYTHONPATH"] = r"d:\新建文件夹 (2)\123\backend"
subprocess.Popen(
    ["py", "-3.13", "-m", "uvicorn", "app.main:app",
     "--host", "127.0.0.1", "--port", "8000"],
    cwd=r"d:\新建文件夹 (2)\123\backend",
    env=env,
    creationflags=0x08000000,  # DETACHED_PROCESS
)

# 等就绪
for _ in range(20):
    try:
        r = httpx.get(f"{BASE}/health", timeout=2)
        if r.json().get("status") == "ok":
            break
    except:
        pass
    time.sleep(1)

stats = httpx.get(f"{BASE}/api/knowledge/stats", timeout=10).json()
print(f"   后端 chunks: {stats['indexed_chunks']} (期望 {cnt})")
assert stats["indexed_chunks"] == cnt, f"后端未加载新库！{stats['indexed_chunks']} != {cnt}"
print(f"   ✅ 后端已加载新向量库")

# ── 3. 问答验证 ──
print(f"\n⑤ 问答验证（{BASE}）...\n")

qs = [
    "入党积极分子的培养考察期是多久？",
    "集美大学学生违纪处分有哪些类型？",
    "发展党员的五个阶段是什么？",
    "预备党员转正需要哪些材料？",
    "集美大学第二课堂成绩单有什么用？",
    "国家助学金申请条件是什么？",
    "航海学院交通运输专业怎么样？",
]

passed, failed = 0, 0
print(f"{'#':<3} {'min_score':>10}  {'状态':>5}  {'命中类型':<18}  问题")
print("─" * 85)

for i, q in enumerate(qs, 1):
    t0 = time.time()
    try:
        r = httpx.post(f"{BASE}/api/chat", json={"question": q, "profile": {}}, timeout=60)
        d = r.json()
        score = d.get("min_score", 0)
        ok = score >= 0.35
        if ok:
            passed += 1
        else:
            failed += 1
        flag = "✅" if ok else "❌"
        srcs = d.get("sources", [])
        types = set()
        for s in srcs:
            dn = s.get("doc_name", "")
            if ".ocr" in dn: types.add("OCR")
            elif "(1)(1)" in dn or "手册" in dn: types.add("Word")
            else: types.add("其他")
        print(f"{i:<3} {score:>10.3f}  {flag:>5}  {'+'.join(sorted(types)):<18}  {q[:35]}  ({time.time()-t0:.0f}s)")
    except Exception as e:
        failed += 1
        print(f"{i:<3} {'ERR':>10}  {'❌':>5}  {'':<18}  {q[:35]}  {e}")

print(f"\n{'='*65}")
print(f"📊 重建 {cnt} chunks | 问答 {passed}/{passed+failed} 通过")
if failed:
    print("❌ 有问题需要排查")
    sys.exit(1)
else:
    print("✅ 全部正常")
