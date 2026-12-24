<template>
  <div class="app-shell">
    <!-- 液态玻璃背景：柔光色斑 + 噪点，透过毛玻璃面板产生折射层次 -->
    <div class="liquid-bg" aria-hidden="true">
      <span class="blob blob-a"></span>
      <span class="blob blob-b"></span>
      <span class="blob blob-c"></span>
      <span class="blob blob-d"></span>
      <span class="glass-noise"></span>
    </div>

    <aside class="sidebar">
      <div class="brand">
        <div class="brand-logo">
          <el-icon :size="22"><Place /></el-icon>
        </div>
        <div>
          <div class="brand-title">金沙江流域特有鱼类<br />保护智能知识库</div>
          <div class="brand-sub">Evidence-based Fish KB</div>
        </div>
      </div>

      <nav class="nav">
        <router-link to="/" class="nav-item" active-class="router-link-active">
          <el-icon><ChatDotRound /></el-icon>
          <span>智能问答</span>
        </router-link>
        <router-link to="/knowledge" class="nav-item" active-class="router-link-active">
          <el-icon><Collection /></el-icon>
          <span>知识库管理</span>
        </router-link>
        <router-link to="/settings" class="nav-item" active-class="router-link-active">
          <el-icon><Setting /></el-icon>
          <span>设置</span>
        </router-link>
      </nav>

      <el-button class="new-chat-btn" type="primary" @click="onNewChat">
        <el-icon style="margin-right: 4px"><Plus /></el-icon>
        新建对话
      </el-button>

      <div class="session-head">
        <span>历史会话</span>
        <span>{{ store.sessions.length }}</span>
      </div>

      <div class="session-list" v-loading="store.sessionsLoading">
        <div
          v-for="s in store.sessions"
          :key="s.id"
          class="session-item"
          :class="{ active: store.currentSessionId === s.id && route.name === 'chat' }"
          @click="openSession(s.id)"
        >
          <el-icon :size="14"><ChatLineRound /></el-icon>
          <span class="s-title" :title="s.title">{{ s.title || '未命名会话' }}</span>
          <span class="s-time">{{ shortTime(s.update_time) }}</span>
          <button class="s-del" title="删除会话" @click.stop="removeSession(s)">
            <el-icon :size="13"><Delete /></el-icon>
          </button>
        </div>
        <div v-if="!store.sessionsLoading && !store.sessions.length" class="session-empty">
          还没有会话<br />从右侧问一个关于金沙江鱼类的问题开始
        </div>
      </div>

      <div class="sidebar-foot">
        仅依据知识库文献作答 · 回答附原文证据<br />
        资料不足时明确拒答，不编造数据
      </div>
    </aside>

    <main class="main">
      <router-view />
    </main>
  </div>
</template>

<script setup>
import { onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from './api'
import { store, refreshSessions, newChat } from './store'

const route = useRoute()
const router = useRouter()

function shortTime(iso) {
  if (!iso) return ''
  return iso.slice(5, 16).replace('T', ' ')
}

async function onNewChat() {
  newChat()
  if (route.name !== 'chat') router.push('/')
  ElMessage({ message: '已开启新对话', type: 'success', duration: 1200 })
}

function openSession(id) {
  store.currentSessionId = id
  if (route.name !== 'chat') router.push('/')
}

async function removeSession(s) {
  try {
    await ElMessageBox.confirm(`确定删除会话「${s.title || '未命名会话'}」吗？该会话内的全部消息将一并删除。`, '删除会话', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await api.deleteSession(s.id)
    if (store.currentSessionId === s.id) store.currentSessionId = null
    await refreshSessions()
    ElMessage.success('会话已删除')
  } catch (e) {
    ElMessage.error(e.message || '删除失败')
  }
}

onMounted(() => {
  refreshSessions().catch(() => {
    /* 后端未启动时侧栏为空，不打断界面 */
  })
})
</script>
