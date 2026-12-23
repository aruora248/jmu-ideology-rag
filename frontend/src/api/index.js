// API 封装
const BASE = '/api'

// 管理接口令牌（生产环境由登录流程注入；本地开发留空即可）
const adminHeaders = () => {
  const token = localStorage.getItem('jmu_admin_token')
  return token ? { 'X-Admin-Token': token } : {}
}

const checkRes = async (res) => {
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `HTTP ${res.status}`)
  }
  return res.json()
}

export async function chat(question, profile = null, history = []) {
  const res = await fetch(`${BASE}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, profile, history }),
  })
  return checkRes(res)
}

// SSE 流式
export function chatStream(question, profile = null, history = [], onDelta, onDone, onError) {
  const controller = new AbortController()
  fetch(`${BASE}/chat/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, profile, history }),
    signal: controller.signal,
  })
    .then(async (res) => {
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const reader = res.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      while (true) {
        const { value, done } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const events = buffer.split('\n\n')
        buffer = events.pop()
        for (const evt of events) {
          const lines = evt.split('\n')
          const dataLine = lines.find((l) => l.startsWith('data: '))
          if (!dataLine) continue
          const data = dataLine.slice(6)
          if (data === '[DONE]') continue
          try {
            const obj = JSON.parse(data)
            if (obj.type === 'delta' && onDelta) onDelta(obj.delta)
            if (obj.type === 'done' && onDone) onDone(obj)
          } catch (e) {
            console.warn('SSE parse error:', e, data)
          }
        }
      }
    })
    .catch((err) => {
      if (err.name !== 'AbortError' && onError) onError(err)
    })
  return controller
}

export async function rebuildKnowledge() {
  const res = await fetch(`${BASE}/knowledge/rebuild`, {
    method: 'POST', headers: adminHeaders(),
  })
  return checkRes(res)
}

export async function uploadKnowledge(file) {
  const fd = new FormData()
  fd.append('file', file)
  const res = await fetch(`${BASE}/knowledge/upload`, {
    method: 'POST', headers: adminHeaders(), body: fd,
  })
  return checkRes(res)
}

export async function knowledgeStats() {
  const res = await fetch(`${BASE}/knowledge/stats`)
  return checkRes(res)
}

export async function generateGrowth(profile) {
  const res = await fetch(`${BASE}/profile/growth`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(profile),
  })
  return checkRes(res)
}
