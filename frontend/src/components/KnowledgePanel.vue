<template>
  <div class="panel">
    <div class="panel-header">
      <div class="panel-title">📚 集美大学政策知识库</div>
      <div class="panel-hint">支持 PDF / DOCX / MD / TXT</div>
    </div>
    <div class="stats">
      <div class="stat">
        <div class="stat-num">{{ stats.indexed_chunks ?? '—' }}</div>
        <div class="stat-label">已索引 Chunk</div>
      </div>
      <div class="stat">
        <div class="stat-num">{{ stats.knowledge_docs ?? '—' }}</div>
        <div class="stat-label">原始文档</div>
      </div>
    </div>
    <button class="btn-primary full" @click="onRebuild" :disabled="rebuilding">
      {{ rebuilding ? '重建中…' : '🔄 全量重建索引' }}
    </button>
    <input
      type="file" ref="fileRef"
      accept=".txt,.md,.pdf,.docx"
      style="display:none"
      @change="onUpload"
    />
    <button class="btn-secondary full" @click="fileRef?.click()">
      ⬆️ 上传新文档
    </button>
    <div v-if="msg" :class="['msg', msgType]">{{ msg }}</div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { knowledgeStats, rebuildKnowledge } from '../api'

const stats = ref({})
const rebuilding = ref(false)
const msg = ref('')
const msgType = ref('info')
const fileRef = ref(null)

async function refresh() {
  try { stats.value = await knowledgeStats() } catch {}
}

async function onRebuild() {
  rebuilding.value = true
  msg.value = ''
  msgType.value = 'info'
  try {
    const r = await rebuildKnowledge()
    msg.value = `✅ ${r.message}`
    msgType.value = 'success'
    await refresh()
  } catch (e) {
    msg.value = '❌ 重建失败：' + e.message
    msgType.value = 'error'
  } finally {
    rebuilding.value = false
  }
}

async function onUpload(e) {
  const f = e.target.files?.[0]
  if (!f) return
  const fd = new FormData()
  fd.append('file', f)
  msg.value = '上传中…'
  msgType.value = 'info'
  try {
    const res = await fetch('/api/knowledge/upload', { method: 'POST', body: fd })
    const data = await res.json()
    msg.value = `✅ ${data.message}`
    msgType.value = 'success'
    await refresh()
  } catch (e) {
    msg.value = '❌ 上传失败：' + e.message
    msgType.value = 'error'
  }
  e.target.value = ''
}

onMounted(refresh)
</script>

<style scoped>
.panel {
  background: #fff; border: 1px solid var(--jmu-border);
  border-radius: var(--radius-sm); padding: 16px;
}
.panel-title { font-weight: 600; font-size: 14px; color: var(--jmu-ink); }
.panel-hint { font-size: 11px; color: var(--jmu-muted); margin-top: 2px; }
.panel-header { margin-bottom: 12px; }

.stats { display: flex; gap: 10px; margin-bottom: 12px; }
.stat {
  flex: 1; background: #FBF6EC; border-radius: var(--radius-sm);
  padding: 10px; text-align: center;
  border: 1px solid var(--jmu-border);
}
.stat-num { font-size: 20px; font-weight: 700; color: var(--jmu-red); }
.stat-label { font-size: 12px; color: var(--jmu-muted); margin-top: 2px; }

.btn-primary.full, .btn-secondary.full {
  width: 100%; padding: 10px; border-radius: var(--radius-sm);
  font-weight: 500; margin-bottom: 8px; font-size: 13px;
  transition: all 0.15s;
}
.btn-primary {
  background: var(--jmu-red); color: #fff;
  box-shadow: 0 2px 6px rgba(139, 35, 35, 0.2);
}
.btn-primary:hover:not(:disabled) { background: var(--jmu-red-dark); }
.btn-primary:disabled { background: #C8B5A0; cursor: not-allowed; box-shadow: none; }
.btn-secondary {
  background: #FBF6EC; color: var(--jmu-ink-light);
  border: 1px solid var(--jmu-border);
}
.btn-secondary:hover { background: #F0E7D5; }

.msg {
  margin-top: 8px; font-size: 12px;
  padding: 8px 10px; border-radius: var(--radius-sm);
  line-height: 1.5;
}
.msg.success { background: #F0F7F2; color: #2D6A3F; border: 1px solid #C8E0D0; }
.msg.error { background: #FDECEC; color: #9A2D2D; border: 1px solid #F1C7C7; }
.msg.info { background: #FFF8EC; color: #7A5A20; border: 1px solid #F3E1BE; }
</style>
