<template>
  <div class="bubble" :class="role">
    <div class="avatar" :class="role === 'user' ? 'user-av' : 'ai-av'">
      <span v-if="role === 'user'">👤</span>
      <span v-else class="ai-char">诚</span>
    </div>
    <div class="content">
      <!-- AI 消息 -->
      <template v-if="role === 'ai'">
        <div class="text" v-html="rendered"></div>
        <div v-if="sources && sources.length" class="sources">
          <button class="sources-toggle" @click="showSources = !showSources">
            📖 引用来源（{{ sources.length }}）
            <span class="arrow">{{ showSources ? '▲' : '▼' }}</span>
          </button>
          <div v-if="showSources" class="sources-list">
            <div v-for="(s, i) in sources" :key="i" class="source-item">
              <span class="src-doc">{{ s.doc_name }}</span>
              <span class="src-chapter">{{ s.chapter_path }}</span>
            </div>
          </div>
        </div>
        <div v-if="min_score != null && min_score < threshold" class="low-score-warn">
          ⚠️ 本条回答匹配度较低，建议核实
        </div>
      </template>
      <template v-else>
        <div class="text">{{ content }}</div>
      </template>
      <div v-if="loading" class="typing">
        <span></span><span></span><span></span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'

const props = defineProps({
  role: { type: String, required: true },
  content: { type: String, default: '' },
  sources: { type: Array, default: () => [] },
  chunksUsed: { type: Number, default: 0 },
  minScore: { type: Number, default: null },
  threshold: { type: Number, default: 0.5 },
  loading: { type: Boolean, default: false },
})

const showSources = ref(false)
marked.setOptions({ breaks: true, gfm: true })
// marked 输出可能含恶意标签（知识库文档内容经 LLM 带出），渲染前必须净化
const rendered = computed(() => DOMPurify.sanitize(marked.parse(props.content || '')))
</script>

<style scoped>
.bubble { display: flex; gap: 10px; margin-bottom: 18px; }
.bubble.user { flex-direction: row-reverse; }

.avatar {
  flex-shrink: 0;
  width: 36px; height: 36px; border-radius: 50%;
  display: flex; align-items: center; justify-content: center;
  font-size: 18px; font-weight: 700;
}
.avatar.user-av { background: #F0E7D5; }
.avatar.ai-av {
  background: radial-gradient(circle at 50% 40%, #9C2F2F 0%, #8B2323 60%, #6A1818 100%);
  color: #E0C98A;
  border: 2px solid #C9A962;
  font-size: 14px;
  font-family: "STKaiti", "楷体", serif;
  letter-spacing: 0;
  box-shadow: 0 2px 6px rgba(139,35,35,0.2);
}

.content {
  max-width: 72%;
  background: #FBF8F3;
  border: 1px solid var(--jmu-border);
  border-radius: 12px;
  padding: 12px 16px;
  box-shadow: 0 1px 2px rgba(139,35,35,0.04);
  word-break: break-word;
  line-height: 1.7;
}
.bubble.user .content {
  background: var(--jmu-red); color: #fff;
  border-color: var(--jmu-red);
  box-shadow: 0 2px 8px rgba(139,35,35,0.2);
}

.text :deep(p) { margin-bottom: 6px; }
.text :deep(p:last-child) { margin-bottom: 0; }
.text :deep(strong) { color: var(--jmu-red); }
.bubble.user .text :deep(strong) { color: #FFD9A0; }
.text :deep(code) {
  background: rgba(139,35,35,0.08); padding: 2px 6px; border-radius: 4px; font-size: 12px;
}

.sources { margin-top: 10px; border-top: 1px dashed var(--jmu-border); padding-top: 8px; }
.sources-toggle {
  font-size: 12px; color: #92400e;
  padding: 4px 10px; border-radius: var(--radius-sm);
  background: #FFF8EC; border: 1px solid #F0D9B0;
  transition: all 0.15s;
}
.sources-toggle:hover { background: #FDEDD0; }
.sources-toggle .arrow { margin-left: 4px; font-size: 10px; }
.sources-list { margin-top: 8px; }
.source-item {
  background: #FFF8EC; border-radius: var(--radius-sm);
  padding: 8px 10px; margin-bottom: 6px;
  font-size: 12px; line-height: 1.5;
  border-left: 3px solid var(--jmu-gold);
}
.src-doc { font-weight: 600; color: var(--jmu-red); margin-right: 8px; }
.src-chapter { color: var(--jmu-muted); }

.low-score-warn {
  margin-top: 8px; font-size: 12px;
  color: #7A3E00; background: #FEF3E2;
  border-radius: var(--radius-sm); padding: 6px 10px;
  border-left: 3px solid var(--jmu-gold);
}

.typing { display: flex; gap: 4px; margin-top: 6px; }
.typing span {
  width: 6px; height: 6px; border-radius: 50%;
  background: var(--jmu-muted);
  animation: blink 1.2s infinite;
}
.typing span:nth-child(2) { animation-delay: 0.2s; }
.typing span:nth-child(3) { animation-delay: 0.4s; }
@keyframes blink {
  0%, 80%, 100% { opacity: 0.3; }
  40% { opacity: 1; }
}
</style>
