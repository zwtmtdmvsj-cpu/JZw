<template>
  <el-config-provider :locale="elLocale">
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
            <div class="brand-title">{{ t('app.brand1') }}<br />{{ t('app.brand2') }}</div>
            <div class="brand-sub">Evidence-based Fish KB</div>
          </div>
        </div>

        <nav class="nav">
          <router-link to="/" class="nav-item" active-class="router-link-active">
            <el-icon><ChatDotRound /></el-icon>
            <span>{{ t('nav.chat') }}</span>
          </router-link>
          <router-link to="/knowledge" class="nav-item" active-class="router-link-active">
            <el-icon><Collection /></el-icon>
            <span>{{ t('nav.knowledge') }}</span>
          </router-link>
          <router-link to="/settings" class="nav-item" active-class="router-link-active">
            <el-icon><Setting /></el-icon>
            <span>{{ t('nav.settings') }}</span>
          </router-link>
        </nav>

        <el-button class="new-chat-btn" type="primary" @click="onNewChat">
          <el-icon style="margin-right: 4px"><Plus /></el-icon>
          {{ t('shell.newChat') }}
        </el-button>

        <div class="session-head">
          <span>{{ t('shell.history') }}</span>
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
            <span class="s-title" :title="s.title">{{ s.title || t('shell.untitled') }}</span>
            <span class="s-time">{{ shortTime(s.update_time) }}</span>
            <button class="s-del" :title="t('shell.delete')" @click.stop="removeSession(s)">
              <el-icon :size="13"><Delete /></el-icon>
            </button>
          </div>
          <div v-if="!store.sessionsLoading && !store.sessions.length" class="session-empty">
            {{ t('shell.emptySessions') }}<br />{{ t('shell.emptySessionsHint') }}
          </div>
        </div>

        <div class="sidebar-foot">
          {{ t('shell.foot1') }}<br />
          {{ t('shell.foot2') }}
        </div>
      </aside>

      <main class="main">
        <router-view />
      </main>
    </div>
  </el-config-provider>
</template>

<script setup>
import { computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import enLocale from 'element-plus/es/locale/lang/en'
import { api } from './api'
import { store, refreshSessions, newChat } from './store'
import { locale, t } from './i18n'

const route = useRoute()
const router = useRouter()

const elLocale = computed(() => (locale.value === 'en' ? enLocale : zhCn))

// 窗口标题跟随当前页面与界面语言
watch(
  [() => route.name, locale],
  () => {
    const page = route.meta && route.meta.title ? t(`route.${route.name}`) : ''
    document.title = page ? `${page} · ${t('app.title')}` : t('app.title')
  },
  { immediate: true },
)

function shortTime(iso) {
  if (!iso) return ''
  return iso.slice(5, 16).replace('T', ' ')
}

async function onNewChat() {
  newChat()
  if (route.name !== 'chat') router.push('/')
  ElMessage({ message: t('shell.newChatDone'), type: 'success', duration: 1200 })
}

function openSession(id) {
  store.currentSessionId = id
  if (route.name !== 'chat') router.push('/')
}

async function removeSession(s) {
  const title = s.title || t('shell.untitled')
  try {
    await ElMessageBox.confirm(t('shell.deleteConfirm', { title }), t('shell.deleteTitle'), {
      type: 'warning',
      confirmButtonText: t('shell.delete'),
      cancelButtonText: t('shell.cancel'),
    })
  } catch {
    return
  }
  try {
    await api.deleteSession(s.id)
    if (store.currentSessionId === s.id) store.currentSessionId = null
    await refreshSessions()
    ElMessage.success(t('shell.deleted'))
  } catch (e) {
    ElMessage.error(e.message || t('shell.deleteFail'))
  }
}

onMounted(() => {
  refreshSessions().catch(() => {
    /* 后端未启动时侧栏为空，不打断界面 */
  })
})
</script>
