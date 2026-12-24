// 轻量 API 封装：统一解析 FastAPI 的 200 / 错误返回，流式问答单独用 fetch 流读取。
const BASE = '/api'

async function request(path, options = {}) {
  const res = await fetch(BASE + path, options)
  let data = null
  const text = await res.text()
  try {
    data = text ? JSON.parse(text) : null
  } catch {
    data = null
  }
  if (!res.ok) {
    const detail = data && data.detail ? (typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)) : (text || `请求失败（${res.status}）`)
    const err = new Error(detail)
    err.status = res.status
    throw err
  }
  return data
}

const json = (body) => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export const api = {
  health: () => request('/health'),

  // 会话
  listSessions: () => request('/session/list'),
  getSession: (id) => request(`/session/${id}`),
  deleteSession: (id) => request(`/session/${id}`, { method: 'DELETE' }),

  // 知识库文档
  listDocuments: () => request('/document/list'),
  deleteDocument: (id) => request(`/document/${id}`, { method: 'DELETE' }),
  rebuildIndex: () => request('/document/rebuild', { method: 'POST' }),
  ingestDocument: (file, tag = '') => {
    const fd = new FormData()
    fd.append('file', file)
    fd.append('tag', tag)
    return request('/document/ingest', { method: 'POST', body: fd })
  },
  parsePreview: (file, preview = 5) => {
    const fd = new FormData()
    fd.append('file', file)
    return request(`/document/parse?preview=${preview}`, { method: 'POST', body: fd })
  },

  // 检索测试
  retrieve: (payload) => request('/retrieve', json(payload)),

  // 设置（大模型 API）
  getSettings: () => request('/settings'),
  saveSettings: (payload) => request('/settings', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  }),
  testSettings: (payload) => request('/settings/test', json(payload)),
}

/**
 * 流式问答：POST /api/chat/stream（SSE over fetch）
 * onEvent({ event, data }) 会被逐条调用：meta / delta / done / error
 * 返回 Promise，在流结束时 resolve；HTTP 非 2xx 会 throw（带 detail）。
 */
export async function streamChat(payload, onEvent, signal) {
  const res = await fetch(BASE + '/chat/stream', { ...json(payload), signal })
  if (!res.ok) {
    let detail = `请求失败（${res.status}）`
    try {
      const data = await res.json()
      if (data && data.detail) detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)
    } catch { /* ignore */ }
    throw new Error(detail)
  }
  if (!res.body) throw new Error('当前浏览器不支持流式读取')

  const reader = res.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  const flush = (block) => {
    let event = 'message'
    const dataLines = []
    for (const rawLine of block.split('\n')) {
      const line = rawLine.replace(/\r$/, '')
      if (line.startsWith('event:')) event = line.slice(6).trim()
      else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim())
    }
    if (!dataLines.length) return
    let data = null
    try {
      data = JSON.parse(dataLines.join('\n'))
    } catch {
      data = { raw: dataLines.join('\n') }
    }
    onEvent({ event, data })
  }

  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let idx
    while ((idx = buffer.indexOf('\n\n')) !== -1) {
      const block = buffer.slice(0, idx)
      buffer = buffer.slice(idx + 2)
      if (block.trim()) flush(block)
    }
  }
  if (buffer.trim()) flush(buffer)
}
