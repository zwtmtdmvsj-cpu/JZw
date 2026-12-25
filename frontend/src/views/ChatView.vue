<template>
  <div class="chat-page">
    <div class="chat-top">
      <div class="chat-top-title">
        <span class="chat-dot" :class="{ off: backendOffline }"></span>
        {{ t('chat.title') }}
        <span class="chat-top-sub">{{ currentTitle }}</span>
      </div>
      <div style="display: flex; gap: 8px; align-items: center">
        <el-tag v-if="streaming" type="success" effect="plain" size="small">{{ t('chat.generating') }}</el-tag>
        <el-tag v-if="backendOffline" type="danger" effect="plain" size="small">{{ t('chat.backendOffline') }}</el-tag>
        <el-tag v-else-if="!llmConfigured" type="warning" effect="plain" size="small">
          {{ demoMode ? t('chat.demoNoModel') : t('chat.noModel') }}
        </el-tag>
        <el-tag v-else type="success" effect="plain" size="small">{{ t('chat.onlineTag') }}</el-tag>
      </div>
    </div>

    <div ref="bodyRef" class="chat-body">
      <div class="chat-col">
        <!-- 空状态 -->
        <div v-if="!messages.length" class="hero">
          <div class="hero-badge">
            <el-icon><DataAnalysis /></el-icon>
            {{ t('chat.heroBadge') }}
          </div>
          <h2>{{ t('chat.heroTitle') }}</h2>
          <p>{{ t('chat.heroDesc') }}</p>
          <div class="hero-samples">
            <div v-for="q in samples" :key="q" class="sample-card" @click="send(q)">
              <el-icon><ChatLineSquare /></el-icon>
              <span>{{ q }}</span>
            </div>
          </div>
          <div class="hero-principles">
            <span><el-icon><CircleCheck /></el-icon>{{ t('chat.heroP1') }}</span>
            <span><el-icon><CircleCheck /></el-icon>{{ t('chat.heroP2') }}</span>
            <span><el-icon><CircleCheck /></el-icon>{{ t('chat.heroP3') }}</span>
            <span><el-icon><CircleCheck /></el-icon>{{ t('chat.heroP4') }}</span>
          </div>
        </div>

        <!-- 消息列表 -->
        <template v-for="m in messages" :key="m.key">
          <!-- 用户 -->
          <div v-if="m.role === 'user'" class="msg-row user">
            <div class="msg-main">
              <div class="bubble-user">{{ m.content }}</div>
            </div>
          </div>

          <!-- 助手 -->
          <div v-else class="msg-row assistant">
            <div class="msg-avatar">
              <el-icon :size="18"><Place /></el-icon>
            </div>
            <div class="msg-main">
              <div class="msg-meta-line">
                <span>{{ t('chat.assistant') }}</span>
                <span v-if="m.refused" class="refused-tag">
                  <el-icon><WarningFilled /></el-icon>{{ t('chat.refused') }}
                </span>
                <span v-if="m.answerMode === 'demo' || m.answerMode === 'demo_fallback'" class="demo-tag">
                  <el-icon><MagicStick /></el-icon>{{ m.answerMode === 'demo_fallback' ? t('chat.demoFallback') : t('chat.demo') }}
                </span>
              </div>
              <div class="bubble-assistant">
                <AnswerText v-if="m.content" :content="m.content" :streaming="m.streaming" />
                <div v-else-if="m.streaming" class="answer" style="color: var(--ink-300); font-size: 13px">
                  <span class="cursor-blink"></span>
                  <span style="margin-left: 6px">{{ t('chat.thinking') }}</span>
                </div>

                <el-alert
                  v-if="m.note"
                  class="msg-error"
                  :title="m.note"
                  type="info"
                  :closable="false"
                  show-icon
                />

                <el-alert
                  v-if="m.error"
                  class="msg-error"
                  :title="m.error"
                  type="error"
                  :closable="false"
                  show-icon
                />

                <EvidenceCards v-if="m.evidence && m.evidence.length" :items="m.evidence" />
              </div>
            </div>
          </div>
        </template>
      </div>
    </div>

    <!-- 输入区 -->
    <div class="composer-wrap">
      <div class="composer">
        <el-input
          v-model="draft"
          type="textarea"
          :autosize="{ minRows: 1, maxRows: 6 }"
          resize="none"
          :placeholder="t('chat.placeholder')"
          @keydown="onKeydown"
        />
        <div class="composer-bar">
          <el-select v-model="opt.mode" size="small" class="mini-select" style="width: 112px">
            <el-option :label="t('chat.modeHybrid')" value="hybrid" />
            <el-option :label="t('chat.modeVector')" value="vector" />
            <el-option :label="t('chat.modeBm25')" value="bm25" />
          </el-select>
          <el-select v-model="opt.top_k" size="small" class="mini-select" style="width: 96px">
            <el-option v-for="k in [3, 5, 8, 10]" :key="k" :label="`Top-${k}`" :value="k" />
          </el-select>
          <el-input
            v-model="opt.tag"
            size="small"
            class="tag-input"
            :placeholder="t('chat.tagFilter')"
            clearable
          />
          <span class="grow"></span>
          <span class="composer-hint">{{ t('chat.hint') }}</span>
          <el-button v-if="streaming" type="danger" plain size="small" @click="stop">
            <el-icon style="margin-right: 3px"><VideoPause /></el-icon>{{ t('chat.stop') }}
          </el-button>
          <el-button v-else type="primary" size="small" :disabled="!draft.trim()" @click="send()">
            <el-icon style="margin-right: 3px"><Promotion /></el-icon>{{ t('chat.send') }}
          </el-button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { api, streamChat } from '../api'
import { store, refreshSessions } from '../store'
import AnswerText from '../components/AnswerText.vue'
import EvidenceCards from '../components/EvidenceCards.vue'
import { t } from '../i18n'

const REFUSAL_MARK = '现有知识库中未包含相关内容'
const DEMO_MARK = '（离线演示模式'

const samples = computed(() => t('chat.samples'))

const bodyRef = ref(null)
const draft = ref('')
const messages = ref([])
const streaming = ref(false)
const backendOffline = ref(false)
const llmConfigured = ref(true)
const demoMode = ref(true)
const opt = reactive({ mode: 'hybrid', top_k: 5, tag: '' })

let abortCtrl = null
let loadedId = null

const currentTitle = computed(() => {
  if (!store.currentSessionId) return t('chat.newChatTitle')
  const s = store.sessions.find((x) => x.id === store.currentSessionId)
  return s ? s.title : ''
})

function isStick() {
  const el = bodyRef.value
  if (!el) return true
  return el.scrollHeight - el.scrollTop - el.clientHeight < 140
}

function scrollBottom(force = false) {
  nextTick(() => {
    const el = bodyRef.value
    if (el && (force || isStick())) el.scrollTop = el.scrollHeight
  })
}

function toViewMessage(m) {
  if (m.role === 'user') {
    return { key: `h${m.id}`, role: 'user', content: m.content }
  }
  const sources = Array.isArray(m.sources) ? m.sources : []
  const evidence = sources.map((s, i) => ({
    ref: s.ref || i + 1,
    chunk_id: s.chunk_id,
    filename: s.filename,
    page: s.page,
    score: s.score,
    text: s.snippet || s.text || '',
  }))
  return {
    key: `h${m.id}`,
    role: 'assistant',
    content: m.content || '',
    sources,
    evidence,
    refused: m.refused !== undefined ? !!m.refused : (m.content || '').includes(REFUSAL_MARK) && (m.content || '').replace(/\s+/g, '').length <= 80,
    answerMode: (m.content || '').startsWith(DEMO_MARK) ? 'demo' : '',
    note: '',
    streaming: false,
    error: '',
  }
}

async function loadSession(id) {
  if (!id) {
    messages.value = []
    loadedId = null
    return
  }
  try {
    const data = await api.getSession(id)
    messages.value = (data.messages || []).map(toViewMessage)
    loadedId = id
    scrollBottom(true)
  } catch (e) {
    messages.value = []
    loadedId = null
    ElMessage.error(e.message || t('chat.loadSessionFail'))
  }
}

watch(
  () => store.currentSessionId,
  async (id) => {
    if (streaming.value) return
    if (id === loadedId) return
    await loadSession(id)
  },
)

function onKeydown(e) {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault()
    send()
  }
}

function stop() {
  if (abortCtrl) abortCtrl.abort()
}

async function send(preset) {
  const q = (typeof preset === 'string' ? preset : draft.value).trim()
  if (!q || streaming.value) return
  draft.value = ''

  messages.value.push({ key: `u${Date.now()}`, role: 'user', content: q })
  const idx = messages.value.length
  messages.value.push({
    key: `a${Date.now()}`,
    role: 'assistant',
    content: '',
    sources: [],
    evidence: [],
    refused: false,
    answerMode: '',
    note: '',
    streaming: true,
    error: '',
  })
  const msg = messages.value[idx]

  streaming.value = true
  abortCtrl = new AbortController()
  scrollBottom(true)

  try {
    await streamChat(
      {
        question: q,
        session_id: store.currentSessionId,
        top_k: opt.top_k,
        mode: opt.mode,
        tag: opt.tag.trim() || null,
      },
      ({ event, data }) => {
        if (event === 'meta') {
          msg.evidence = data.evidence || []
          if (data.answer_mode) msg.answerMode = data.answer_mode
          if (data.session_id) {
            loadedId = data.session_id
            store.currentSessionId = data.session_id
            refreshSessions().catch(() => {})
          }
          scrollBottom(true)
        } else if (event === 'delta') {
          msg.content += data.content || ''
          scrollBottom()
        } else if (event === 'done') {
          if (data.answer !== undefined && data.answer !== null) msg.content = data.answer
          msg.sources = data.sources || []
          msg.refused = !!data.refused
          if (data.answer_mode) msg.answerMode = data.answer_mode
          msg.note = data.note || ''
          msg.streaming = false
          scrollBottom()
        } else if (event === 'error') {
          msg.error = data.detail || t('chat.generateFail')
          msg.streaming = false
        }
      },
      abortCtrl.signal,
    )
  } catch (e) {
    if (e && e.name === 'AbortError') {
      if (!msg.content) msg.error = t('chat.stopped')
    } else {
      msg.error = (e && e.message) || t('chat.requestFail')
    }
    msg.streaming = false
  } finally {
    streaming.value = false
    abortCtrl = null
    if (msg.streaming) msg.streaming = false
    refreshSessions().catch(() => {})
    scrollBottom(true)
  }
}

onMounted(async () => {
  try {
    const h = await api.health()
    backendOffline.value = h.status !== 'ok'
    llmConfigured.value = h.llm_configured !== false
    demoMode.value = h.demo_mode !== false
  } catch {
    backendOffline.value = true
  }
  refreshSessions().catch(() => {})
  if (store.currentSessionId) await loadSession(store.currentSessionId)
})
</script>
