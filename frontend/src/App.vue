<template>
  <div class="app">
    <!-- ========== 左侧：侧边栏（画像/成长/知识库） ========== -->
    <aside v-show="showSidebar" class="sidebar">
      <div class="sidebar-brand">
        <div class="jmu-logo small"><span>1918</span></div>
        <div class="sidebar-brand-text">
          <div class="brand-main">集美大学</div>
          <div class="brand-sub">JIMEI UNIVERSITY</div>
        </div>
      </div>

      <div class="sidebar-tabs">
        <button
          v-for="tab in tabs"
          :key="tab.key"
          :class="{ active: activeTab === tab.key }"
          @click="activeTab = tab.key"
        >
          {{ tab.icon }} {{ tab.label }}
        </button>
      </div>

      <!-- KeepAlive：防止切 tab 组件销毁导致表单数据丢失 -->
      <div class="sidebar-content">
        <KeepAlive>
          <ProfilePanel
            v-if="activeTab === 'profile'"
            :key="'profile'"
            :model-value="profile"
            @save="saveProfile"
            @clear="clearProfile"
          />
          <GrowthPanel
            v-else-if="activeTab === 'growth'"
            :key="'growth'"
            :profile="profile"
          />
          <KnowledgePanel v-else :key="'knowledge'" />
        </KeepAlive>
      </div>
    </aside>

    <!-- ========== 右侧：聊天主区 ========== -->
    <div class="chat-area">
      <header class="chat-header">
        <div class="title">
          <div class="jmu-logo"><span>JMU</span></div>
          <div class="title-text">
            <div class="name">
              集美大学 · 智能思政助手
              <span class="badge">诚毅</span>
            </div>
            <div class="sub">嘉庚精神立校 · 诚毅品格树人 · 政策随问随答</div>
          </div>
        </div>
        <div class="header-actions">
          <button class="btn-ghost" @click="showSidebar = !showSidebar">
            {{ showSidebar ? '›' : '‹' }} 面板
          </button>
          <button class="btn-ghost" @click="clearChat">🗑 清空对话</button>
        </div>
      </header>

      <div ref="scrollEl" class="messages">
        <!-- 欢迎区 -->
        <div v-if="messages.length === 0" class="welcome">
          <div class="welcome-circle">
            <div class="jmu-logo big"><span>诚毅</span></div>
          </div>
          <div class="welcome-title">你好，同学！</div>
          <div class="welcome-sub">
            我可以帮你解答集美大学的奖学金、助学贷款、<br/>入党积极分子培养、保研、就业创业等政策问题。
          </div>
          <div class="suggestions">
            <button v-for="s in suggestions" :key="s" class="chip" @click="ask(s)">
              {{ s }}
            </button>
          </div>
          <div class="disclaimer">
            ⚠️ 答案基于集美大学校内政策知识库生成，仅供参考。关键事项以学工处/辅导员正式通知为准。
          </div>
        </div>

        <MessageBubble
          v-for="(m, i) in messages"
          :key="i"
          :role="m.role"
          :content="m.content"
          :sources="m.sources"
          :chunks-used="m.chunksUsed"
          :min-score="m.minScore"
          :threshold="similarityThreshold"
          :loading="m.loading"
        />
      </div>

      <!-- 输入区 -->
      <div class="input-area">
        <div class="input-wrapper">
          <textarea
            v-model="input"
            ref="inputEl"
            rows="1"
            @keydown="onKeydown"
            @input="autoResize"
            :placeholder="loading ? 'AI 正在思考…' : '向集美大学思政助手提问（Enter 发送，Shift+Enter 换行）'"
            :disabled="loading"
          ></textarea>
          <button
            v-if="loading"
            class="send-btn stop-btn"
            title="停止生成"
            @click="onStop"
          >■</button>
          <button v-else class="send-btn" :disabled="!input.trim()" @click="onSend">➤</button>
        </div>
        <div class="input-hint">
          <span v-if="hasProfile" class="hint-ok">
            ✅ 已关联画像：{{ profile.grade || '—' }} · {{ profile.political_status || '—' }} · {{ profile.major || '—' }}
          </span>
          <span v-else class="hint-tip">
            💡 左侧「👤 画像」填一下，问答和成长路径会更精准
          </span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, nextTick, onMounted, computed } from 'vue'
import MessageBubble from './components/MessageBubble.vue'
import ProfilePanel from './components/ProfilePanel.vue'
import GrowthPanel from './components/GrowthPanel.vue'
import KnowledgePanel from './components/KnowledgePanel.vue'
import { chatStream, knowledgeStats } from './api'

// ---------- 状态 ----------
const messages = ref([])
const input = ref('')
const showSidebar = ref(true)
const activeTab = ref('profile')

const profile = ref({
  name: '', grade: '', major: '',
  political_status: '', family_status: '',
  academic_status: '', career_intent: '',
})

const tabs = [
  { key: 'profile', icon: '👤', label: '画像' },
  { key: 'growth', icon: '🎯', label: '成长' },
  { key: 'knowledge', icon: '📚', label: '知识库' },
]

const suggestions = [
  '集美大学国家奖学金怎么申请？',
  '助学贷款额度是多少？要什么材料？',
  '入党积极分子培养考察期多长？',
  '保研（免推研）条件是什么？',
  '毕业创业有什么补贴？',
]

// 必须用 computed：模板里 v-if="hasProfile" 若绑定的是函数，函数对象恒为 truthy，
// 会导致画像全空时仍误显示"✅ 已关联画像：— · — · —"
const hasProfile = computed(() => Object.values(profile.value).some((v) => v && String(v).trim()))
const scrollEl = ref(null)
const inputEl = ref(null)

// ---------- 输入 ----------
function onKeydown(e) {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); onSend() }
}
function autoResize() {
  nextTick(() => {
    const el = inputEl.value
    if (!el) return
    el.style.height = 'auto'
    el.style.height = Math.min(el.scrollHeight, 140) + 'px'
  })
}

const loading = ref(false)
const similarityThreshold = ref(0.5)  // 由后端 /knowledge/stats 下发，统一口径
let activeController = null

async function onSend() {
  const q = input.value.trim()
  if (!q || loading.value) return
  input.value = ''
  inputEl.value.style.height = 'auto'

  // 取最近 3 轮历史（不含当前问题和正在生成的空气泡）
  const history = messages.value
    .filter((m) => !m.loading && m.content)
    .slice(-6)
    .map((m) => ({ role: m.role, content: m.content }))

  messages.value.push({ role: 'user', content: q })
  const aiIdx = messages.value.length
  messages.value.push({ role: 'ai', content: '', sources: [], loading: true })
  scrollToBottom()

  loading.value = true
  activeController = chatStream(
    q,
    hasProfile.value ? profile.value : null,
    history,
    (delta) => {
      messages.value[aiIdx].content += delta
      scrollToBottom()
    },
    (final) => {
      messages.value[aiIdx].content = final.answer
      messages.value[aiIdx].sources = final.sources
      messages.value[aiIdx].chunksUsed = final.chunks_used
      messages.value[aiIdx].minScore = final.min_score
      messages.value[aiIdx].loading = false
      loading.value = false
      activeController = null
    },
    (err) => {
      messages.value[aiIdx].loading = false
      // 中止是用户主动行为，不写错误文案；其他失败给出明确提示
      if (!messages.value[aiIdx].content && err?.name !== 'AbortError') {
        messages.value[aiIdx].content = '生成失败，请稍后重试或检查网络。'
      }
      loading.value = false
      activeController = null
    }
  )
}

function onStop() {
  activeController?.abort()
  activeController = null
  loading.value = false
  // AbortError 不会触发 chatStream 的 onError，需在这里收尾气泡的 loading 状态，
  // 否则气泡会一直卡在"正在输入"动画
  const last = messages.value[messages.value.length - 1]
  if (last && last.role === 'ai') last.loading = false
}

function ask(s) { input.value = s; onSend() }
function clearChat() {
  if (messages.value.length && !confirm('确定清空当前对话？')) return
  messages.value = []
}

function saveProfile(p) {
  profile.value = { ...p }
  try { localStorage.setItem('jmu_profile', JSON.stringify(p)) } catch {}
  // 画像变化不影响已有对话：后端已按"画像优先于历史"理解，
  // 因此保存画像时保留聊天记录，不清空。
}
function clearProfile() {
  Object.keys(profile.value).forEach((k) => (profile.value[k] = ''))
  try { localStorage.removeItem('jmu_profile') } catch {}
}

function scrollToBottom() {
  nextTick(() => {
    const el = scrollEl.value
    if (el) el.scrollTop = el.scrollHeight
  })
}

onMounted(async () => {
  try {
    const saved = localStorage.getItem('jmu_profile')
    if (saved) profile.value = { ...profile.value, ...JSON.parse(saved) }
  } catch {}
  // 从后端读取相似度阈值，避免前后端口径不一致
  try {
    const stats = await knowledgeStats()
    if (typeof stats.similarity_threshold === 'number') {
      similarityThreshold.value = stats.similarity_threshold
    }
  } catch {}
  inputEl.value?.focus()
})
</script>

<style scoped>
.app {
  display: flex;
  height: 100vh;
  max-width: 1440px;
  margin: 0 auto;
  padding: 12px;
  gap: 12px;
}

/* ========== 左侧聊天区 ========== */
.chat-area {
  flex: 1;
  display: flex;
  flex-direction: column;
  background: var(--jmu-panel);
  border: 1px solid var(--jmu-border);
  border-radius: var(--radius);
  overflow: hidden;
  min-width: 0;
  box-shadow: 0 2px 12px rgba(139, 35, 35, 0.05);
}

.chat-header {
  display: flex; align-items: center; justify-content: space-between;
  padding: 14px 18px;
  background: linear-gradient(135deg, #FAF6EF 0%, #FFFFFF 100%);
  border-bottom: 1px solid var(--jmu-border);
}
.title { display: flex; align-items: center; gap: 14px; }
.title-text .name {
  font-weight: 700; font-size: 16px;
  color: var(--jmu-ink);
  display: flex; align-items: center; gap: 10px;
}
.badge {
  font-size: 11px; font-weight: 500;
  color: var(--jmu-gold-light);
  background: var(--jmu-red);
  padding: 2px 10px; border-radius: 999px;
  letter-spacing: 2px;
  box-shadow: 0 1px 3px rgba(139,35,35,0.2);
}
.sub { font-size: 12px; color: var(--jmu-muted); margin-top: 2px; }
.header-actions { display: flex; gap: 8px; }
.btn-ghost {
  padding: 6px 12px; border-radius: var(--radius-sm);
  font-size: 12px; color: var(--jmu-muted);
  background: var(--jmu-bg);
  border: 1px solid var(--jmu-border);
  transition: all 0.15s;
}
.btn-ghost:hover {
  background: var(--jmu-red); color: #fff; border-color: var(--jmu-red);
}

.messages {
  flex: 1; overflow-y: auto;
  padding: 20px 18px;
}

/* ========== 欢迎区 ========== */
.welcome { text-align: center; padding: 30px 10px; }
.welcome-circle { margin-bottom: 14px; }
.welcome-circle .jmu-logo.big { width: 72px; height: 72px; font-size: 16px; }
.welcome-title { font-size: 22px; font-weight: 700; color: var(--jmu-ink); }
.welcome-sub { color: var(--jmu-muted); margin: 8px 0 22px; font-size: 13px; }

.suggestions {
  display: flex; flex-wrap: wrap; gap: 8px;
  justify-content: center; margin-bottom: 22px;
}
.chip {
  padding: 9px 16px; border-radius: 999px;
  background: #FFF5E6; color: var(--jmu-red);
  font-size: 12px; font-weight: 500;
  border: 1px solid #F0D9B0;
  transition: all 0.15s;
}
.chip:hover {
  background: var(--jmu-red); color: #fff;
  border-color: var(--jmu-red);
  transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(139, 35, 35, 0.2);
}

.disclaimer {
  max-width: 480px; margin: 0 auto;
  font-size: 11px; color: #8B6F47;
  background: #FEF7EC; border: 1px solid #F3E1BE;
  border-radius: var(--radius-sm); padding: 10px 14px;
}

/* ========== 输入区 ========== */
.input-area {
  border-top: 1px solid var(--jmu-border);
  padding: 12px 16px 14px;
  background: #FBF8F3;
}
.input-wrapper {
  display: flex; align-items: flex-end; gap: 8px;
  background: #fff; border: 1px solid var(--jmu-border);
  border-radius: var(--radius); padding: 8px 8px 8px 14px;
  transition: border-color 0.15s, box-shadow 0.15s;
}
.input-wrapper:focus-within {
  border-color: var(--jmu-red);
  box-shadow: 0 0 0 3px rgba(139,35,35,0.08);
}
.input-wrapper textarea {
  flex: 1; resize: none; border: none; outline: none;
  background: transparent; max-height: 140px;
  color: var(--jmu-ink);
}
.send-btn {
  width: 36px; height: 36px; border-radius: 50%;
  background: var(--jmu-red); color: #fff; font-size: 16px;
  display: flex; align-items: center; justify-content: center;
  transition: all 0.15s;
}
.send-btn:hover:not(:disabled) {
  background: var(--jmu-red-dark);
  transform: scale(1.05);
}
.send-btn:disabled { opacity: 0.4; cursor: not-allowed; }
.stop-btn { background: #6B7280; font-size: 14px; }
.stop-btn:hover { background: #4B5563; }

.input-hint { margin-top: 6px; font-size: 11px; }
.hint-ok { color: var(--jmu-blue); }
.hint-tip { color: var(--jmu-muted); }

/* ========== 侧边栏 ========== */
.sidebar {
  width: 380px; flex-shrink: 0;
  display: flex; flex-direction: column;
  background: var(--jmu-panel);
  border: 1px solid var(--jmu-border);
  border-radius: var(--radius);
  overflow: hidden;
  box-shadow: 0 2px 12px rgba(139, 35, 35, 0.05);
}
.sidebar-brand {
  display: flex; align-items: center; gap: 12px;
  padding: 16px;
  background: linear-gradient(135deg, var(--jmu-red) 0%, var(--jmu-red-dark) 100%);
  color: #fff;
}
.sidebar-brand .jmu-logo.small {
  width: 40px; height: 40px; font-size: 10px;
  border-color: var(--jmu-gold-light);
}
.sidebar-brand-text .brand-main {
  font-weight: 700; font-size: 15px;
  letter-spacing: 1px;
}
.sidebar-brand-text .brand-sub {
  font-size: 10px; opacity: 0.8;
  letter-spacing: 3px;
}

.sidebar-tabs {
  display: flex;
  background: #FAF6EF;
  border-bottom: 1px solid var(--jmu-border);
}
.sidebar-tabs button {
  flex: 1; padding: 12px;
  font-size: 13px; color: var(--jmu-muted);
  border-bottom: 2px solid transparent;
  transition: all 0.15s;
}
.sidebar-tabs button.active {
  color: var(--jmu-red);
  border-bottom-color: var(--jmu-red);
  font-weight: 600;
  background: rgba(139, 35, 35, 0.04);
}
.sidebar-tabs button:hover { color: var(--jmu-ink); }

.sidebar-content {
  flex: 1; overflow-y: auto;
  padding: 14px;
  background: #FAF8F3;
}

/* ========== 响应式 ========== */
@media (max-width: 900px) {
  .sidebar { width: 320px; }
}
@media (max-width: 700px) {
  .app { flex-direction: column; height: auto; min-height: 100vh; }
  .chat-area { min-height: 70vh; }
  .sidebar { width: 100%; flex-shrink: unset; }
}
</style>
