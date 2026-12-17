<template>
  <div class="panel growth-panel">
    <div class="panel-header">
      <div class="panel-title">🎯 成长路径规划</div>
      <div class="panel-hint">基于画像和集美大学政策知识库生成</div>
    </div>

    <div class="actions-row">
      <button class="btn-primary" :disabled="loading || !hasProfile" @click="onGenerate">
        {{ loading ? '生成中…' : '✨ 生成成长路径' }}
      </button>
      <span v-if="!hasProfile" class="hint-warn">请先在「画像」标签填写信息</span>
    </div>

    <div v-if="result" class="result">
      <div v-for="(p, i) in result.path" :key="i" class="phase">
        <div class="phase-header">
          <span class="phase-num">{{ i + 1 }}</span>
          <span class="phase-name">{{ p.phase }}</span>
          <span class="phase-goal">🎯 {{ p.goal }}</span>
        </div>
        <div class="phase-actions">
          <div class="action" v-for="(a, j) in p.actions" :key="j">• {{ a }}</div>
        </div>
        <div class="phase-refs" v-if="p.policy_refs && p.policy_refs.length">
          📖 政策依据：{{ p.policy_refs.join('、') }}
        </div>
      </div>

      <div v-if="result.critical_reminders && result.critical_reminders.length" class="reminders">
        <div class="reminders-title">⚠️ 关键提醒</div>
        <div v-for="(r, i) in result.critical_reminders" :key="i" class="reminder">{{ r }}</div>
      </div>
    </div>

    <div v-else class="empty-state">
      <div class="empty-icon">📋</div>
      <div class="empty-text">填写画像后点击上方按钮<br/>即可生成你的个性化成长路径</div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'
import { generateGrowth } from '../api'

const props = defineProps({ profile: { type: Object, default: () => ({}) } })

const loading = ref(false)
const result = ref(null)

const hasProfile = computed(() =>
  Object.values(props.profile).some((v) => v && String(v).trim())
)

async function onGenerate() {
  loading.value = true
  try {
    const data = await generateGrowth(props.profile)
    result.value = data.growth
  } catch (e) {
    alert('生成失败：' + e.message)
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.panel {
  background: #fff; border: 1px solid var(--jmu-border);
  border-radius: var(--radius-sm); padding: 16px;
}
.panel-title { font-weight: 600; font-size: 14px; color: var(--jmu-ink); }
.panel-hint { font-size: 11px; color: var(--jmu-muted); margin-top: 2px; }

.actions-row { display: flex; gap: 8px; align-items: center; margin-bottom: 14px; }
.btn-primary {
  background: var(--jmu-red); color: #fff; padding: 8px 16px;
  border-radius: var(--radius-sm); font-weight: 500; font-size: 13px;
  box-shadow: 0 2px 6px rgba(139, 35, 35, 0.2);
  transition: all 0.15s;
}
.btn-primary:hover:not(:disabled) { background: var(--jmu-red-dark); transform: translateY(-1px); }
.btn-primary:disabled { background: #C8B5A0; cursor: not-allowed; box-shadow: none; }
.hint-warn { font-size: 11px; color: var(--jmu-muted); }

.phase {
  background: #FBF6EC;
  border-radius: var(--radius-sm);
  padding: 12px;
  margin-bottom: 10px;
  border-left: 3px solid var(--jmu-red);
}
.phase-header {
  display: flex; align-items: center; gap: 8px; margin-bottom: 6px;
  flex-wrap: wrap;
}
.phase-num {
  background: var(--jmu-red); color: #fff;
  width: 22px; height: 22px; border-radius: 50%;
  display: flex; align-items: center; justify-content: center;
  font-size: 12px; font-weight: 700;
}
.phase-name { font-weight: 600; color: var(--jmu-ink); }
.phase-goal { font-size: 12px; color: var(--jmu-muted); }

.phase-actions { padding-left: 4px; }
.action { font-size: 13px; padding: 2px 0; color: var(--jmu-ink-light); }
.phase-refs {
  margin-top: 6px; font-size: 11px; color: var(--jmu-red);
  background: rgba(139, 35, 35, 0.06);
  border-radius: 4px; padding: 4px 8px;
}

.reminders {
  background: var(--jmu-warn-bg);
  border-radius: var(--radius-sm); padding: 10px 12px;
  margin-top: 10px; border: 1px solid #F0D9B0;
}
.reminders-title { font-weight: 600; color: var(--jmu-gold); margin-bottom: 4px; font-size: 13px; }
.reminder { font-size: 12px; color: #7A5A20; padding: 2px 0; }

.empty-state {
  text-align: center; padding: 30px 10px;
  color: var(--jmu-muted);
}
.empty-icon { font-size: 36px; margin-bottom: 10px; opacity: 0.5; }
.empty-text { font-size: 12px; line-height: 1.8; }
</style>
