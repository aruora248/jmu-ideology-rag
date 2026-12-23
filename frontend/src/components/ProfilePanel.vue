<template>
  <div class="panel profile-panel">
    <div class="panel-header">
      <div class="panel-title">👤 学生画像</div>
      <div class="panel-hint">保存后问答和成长路径会更精准</div>
    </div>
    <div class="form-grid">
      <label>
        <span>姓名</span>
        <input v-model="profile.name" placeholder="选填" />
      </label>
      <label>
        <span>年级</span>
        <select v-model="profile.grade">
          <option value="">未选择</option>
          <option>大一</option><option>大二</option><option>大三</option><option>大四</option>
          <option>研一</option><option>研二</option><option>研三</option>
        </select>
      </label>
      <label>
        <span>专业</span>
        <input v-model="profile.major" placeholder="如 计算机科学与技术" />
      </label>
      <label>
        <span>政治面貌</span>
        <select v-model="profile.political_status">
          <option value="">未选择</option>
          <option>群众</option><option>共青团员</option>
          <option>入党积极分子</option><option>预备党员</option><option>正式党员</option>
        </select>
      </label>
      <label>
        <span>家庭情况</span>
        <select v-model="profile.family_status">
          <option value="">未选择</option>
          <option>富裕</option><option>普通</option><option>困难</option>
        </select>
      </label>
      <label>
        <span>学业情况</span>
        <input v-model="profile.academic_status" placeholder="如 年级前10% / 有挂科" />
      </label>
      <label>
        <span>求职意向</span>
        <select v-model="profile.career_intent">
          <option value="">未选择</option>
          <option>直接就业</option><option>考公/考编</option><option>保研（免推研）</option>
          <option>考研</option><option>出国/留学</option><option>创业</option><option>参军入伍</option>
        </select>
      </label>
    </div>
    <div class="actions">
      <button class="btn-secondary" @click="onClear">🗑 清空</button>
      <button class="btn-primary" @click="onSave">✅ 保存画像</button>
    </div>

    <!-- 保存成功提示：停留 3 秒，可手动关闭 -->
    <transition name="fade">
      <div v-if="showSaved" class="saved-toast" role="status">
        <span class="saved-icon">✓</span>
        <span>画像已保存，问答和成长路径将使用新信息</span>
        <button class="saved-close" @click="showSaved = false" aria-label="关闭">×</button>
      </div>
    </transition>

    <!-- 自定义确认弹窗（比浏览器 confirm 好看） -->
    <transition name="fade">
      <div v-if="showConfirm" class="confirm-mask" @click.self="showConfirm = false">
        <div class="confirm-dialog">
          <div class="confirm-icon">⚠️</div>
          <div class="confirm-title">确认清空画像信息？</div>
          <div class="confirm-desc">所有已填写的年级、政治面貌、专业等信息将被清除，且无法恢复。</div>
          <div class="confirm-actions">
            <button class="cancel-btn" @click="showConfirm = false">否</button>
            <button class="confirm-btn" @click="doClear">是，全部清空</button>
          </div>
        </div>
      </div>
    </transition>
  </div>
</template>

<script setup>
import { reactive, watch, ref } from 'vue'

const props = defineProps({ modelValue: { type: Object, default: () => ({}) } })
const emit = defineEmits(['save', 'clear', 'update:modelValue'])

const profile = reactive({
  name: props.modelValue.name || '',
  grade: props.modelValue.grade || '',
  major: props.modelValue.major || '',
  political_status: props.modelValue.political_status || '',
  family_status: props.modelValue.family_status || '',
  academic_status: props.modelValue.academic_status || '',
  career_intent: props.modelValue.career_intent || '',
})

const emptyProfile = () => ({
  name: '', grade: '', major: '',
  political_status: '', family_status: '',
  academic_status: '', career_intent: '',
})

const showConfirm = ref(false)
const showSaved = ref(false)
let savedTimer = null

function onSave() {
  emit('save', { ...profile })
  showSaved.value = true
  clearTimeout(savedTimer)
  savedTimer = setTimeout(() => { showSaved.value = false }, 3000)
}
function onClear() {
  // 只有填了内容才弹确认，全空就直接提示
  const hasContent = Object.values(profile).some(v => v && String(v).trim())
  if (!hasContent) {
    alert('画像已经是空的啦~')
    return
  }
  showConfirm.value = true
}
function doClear() {
  Object.assign(profile, emptyProfile())   // 清空本地表单
  emit('clear')                            // 通知父组件清空画像并移除 localStorage
  showConfirm.value = false
}

// 外部同步（始终覆盖，包括空值）
watch(() => props.modelValue, (v) => {
  if (v) Object.assign(profile, emptyProfile(), v)
}, { deep: true })
</script>

<style scoped>
.panel {
  background: #fff;
  border: 1px solid var(--jmu-border);
  border-radius: var(--radius-sm);
  padding: 16px;
}
.panel-header { margin-bottom: 12px; }
.panel-title { font-weight: 600; font-size: 14px; color: var(--jmu-ink); }
.panel-hint { font-size: 11px; color: var(--jmu-muted); margin-top: 2px; }

.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px 12px;
}
.form-grid label { display: flex; flex-direction: column; gap: 4px; }
.form-grid span { font-size: 12px; color: var(--jmu-muted); }
.form-grid input, .form-grid select {
  padding: 8px 10px;
  border: 1px solid var(--jmu-border);
  border-radius: var(--radius-sm);
  background: #FBF8F3;
  font-size: 13px;
  outline: none;
  color: var(--jmu-ink);
  transition: border-color 0.15s, box-shadow 0.15s;
}
.form-grid input:focus, .form-grid select:focus {
  border-color: var(--jmu-red);
  box-shadow: 0 0 0 2px rgba(139, 35, 35, 0.1);
  background: #fff;
}

.actions { display: flex; gap: 8px; justify-content: flex-end; margin-top: 14px; padding-top: 12px; border-top: 1px dashed var(--jmu-border); }
.btn-primary, .btn-secondary {
  padding: 8px 16px; border-radius: var(--radius-sm);
  font-size: 13px; font-weight: 500;
  transition: all 0.15s;
}
.btn-primary {
  background: var(--jmu-red); color: #fff;
  box-shadow: 0 2px 6px rgba(139, 35, 35, 0.2);
}
.btn-primary:hover { background: var(--jmu-red-dark); transform: translateY(-1px); }
.btn-secondary { background: var(--jmu-bg); color: var(--jmu-muted); border: 1px solid var(--jmu-border); }
.btn-secondary:hover { background: #EDE6D8; color: var(--jmu-ink); }

/* ========== 自定义确认弹窗 ========== */
.confirm-mask {
  position: fixed; inset: 0; z-index: 9999;
  background: rgba(0, 0, 0, 0.35);
  display: flex; align-items: center; justify-content: center;
  backdrop-filter: blur(2px);
}
.confirm-dialog {
  background: #fff; border-radius: var(--radius);
  padding: 22px 26px; width: 320px;
  box-shadow: 0 12px 40px rgba(0, 0, 0, 0.18);
  text-align: center;
}
.confirm-icon { font-size: 28px; margin-bottom: 8px; }
.confirm-title {
  font-weight: 700; font-size: 15px; color: var(--jmu-ink);
  margin-bottom: 6px;
}
.confirm-desc {
  font-size: 12px; color: var(--jmu-muted); line-height: 1.6;
  margin-bottom: 18px;
}
.confirm-actions { display: flex; gap: 10px; }
.cancel-btn, .confirm-btn {
  flex: 1; padding: 9px 0; border-radius: var(--radius-sm);
  font-size: 13px; font-weight: 500; transition: all 0.15s;
}
.cancel-btn {
  background: var(--jmu-bg); color: var(--jmu-muted);
  border: 1px solid var(--jmu-border);
}
.cancel-btn:hover { background: #EDE6D8; color: var(--jmu-ink); }
.confirm-btn {
  background: var(--jmu-red); color: #fff;
  box-shadow: 0 2px 6px rgba(139, 35, 35, 0.2);
}
.confirm-btn:hover { background: var(--jmu-red-dark); transform: translateY(-1px); }

/* 保存成功提示条 */
.saved-toast {
  display: flex; align-items: center; gap: 8px;
  margin-top: 10px; padding: 9px 12px;
  background: #F0F7F2; border: 1px solid #C8E0D0;
  border-radius: var(--radius-sm);
  font-size: 12px; color: #2D6A3F; line-height: 1.5;
}
.saved-icon {
  flex-shrink: 0; width: 18px; height: 18px; border-radius: 50%;
  background: #2D6A3F; color: #fff;
  display: flex; align-items: center; justify-content: center;
  font-size: 12px; font-weight: 700;
}
.saved-close {
  margin-left: auto; flex-shrink: 0;
  background: none; border: none; cursor: pointer;
  font-size: 16px; color: #2D6A3F; line-height: 1;
  padding: 0 2px;
}

/* 弹窗过渡动画 */
.fade-enter-active, .fade-leave-active { transition: opacity 0.2s; }
.fade-enter-from, .fade-leave-to { opacity: 0; }
</style>
