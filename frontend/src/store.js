import { reactive } from 'vue'
import { api } from './api'

// 全局轻量状态：左侧会话列表 + 当前打开的会话
export const store = reactive({
  sessions: [],
  currentSessionId: null,
  sessionsLoading: false,
})

export async function refreshSessions() {
  store.sessionsLoading = true
  try {
    const data = await api.listSessions()
    store.sessions = data.sessions || []
  } finally {
    store.sessionsLoading = false
  }
}

export function newChat() {
  store.currentSessionId = null
}
