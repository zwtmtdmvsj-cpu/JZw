<template>
  <div class="chat-page">
    <div class="chat-top">
      <div class="chat-top-title">
        <span class="chat-dot" :class="{ off: backendOffline }"></span>
        智能问答
        <span class="chat-top-sub">{{ currentTitle }}</span>
      </div>
      <div style="display: flex; gap: 8px; align-items: center">
        <el-tag v-if="streaming" type="success" effect="plain" size="small">生成中…</el-tag>
        <el-tag v-if="backendOffline" type="danger" effect="plain" size="small">后端未连接</el-tag>
        <el-tag v-else-if="!llmConfigured" type="warning" effect="plain" size="small">
          {{ demoMode ? '离线演示模式（未配置大模型）' : '未配置大模型' }}
        </el-tag>
        <el-tag v-else type="success" effect="plain" size="small">混合检索 · 证据可溯源</el-tag>
      </div>
    </div>

    <div ref="bodyRef" class="chat-body">
      <div class="chat-col">
        <!-- 空状态 -->
        <div v-if="!messages.length" class="hero">
          <div class="hero-badge">
            <el-icon><DataAnalysis /></el-icon>
            基于文献证据的鱼类保护问答
          </div>
          <h2>问一问金沙江的鱼</h2>
          <p>
            每个回答都会附上来源文献与原文片段（证据卡）；检索不到依据时，助手会明确回答
            「现有知识库中未包含相关内容」，而不是编造答案。
          </p>
          <div class="hero-samples">
            <div v-for="q in samples" :key="q" class="sample-card" @click="send(q)">
              <el-icon><ChatLineSquare /></el-icon>
              <span>{{ q }}</span>
            </div>
          </div>
          <div class="hero-principles">
            <span><el-icon><CircleCheck /></el-icon>回答逐句标注 [n] 引用</span>
            <span><el-icon><CircleCheck /></el-icon>证据卡可展开原文</span>
            <span><el-icon><CircleCheck /></el-icon>资料不足即拒答</span>
            <span><el-icon><CircleCheck /></el-icon>数字照抄文献原文</span>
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
                <span>鱼类知识助手</span>
                <span v-if="m.refused" class="refused-tag">
                  <el-icon><WarningFilled /></el-icon>资料不足 · 已拒答
                </span>
                <span v-if="m.answerMode === 'demo' || m.answerMode === 'demo_fallback'" class="demo-tag">
                  <el-icon><MagicStick /></el-icon>{{ m.answerMode === 'demo_fallback' ? '离线兜底回答' : '离线演示回答' }}
                </span>
              </div>
              <div class="bubble-assistant">
                <AnswerText v-if="m.content" :content="m.content" :streaming="m.streaming" />
                <div v-else-if="m.streaming" class="answer" style="color: var(--ink-300); font-size: 13px">
                  <span class="cursor-blink"></span>
                  <span style="margin-left: 6px">正在检索文献并组织回答…</span>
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
          placeholder="输入你的问题，例如：圆口铜鱼的产卵场主要分布在哪些江段？"
          @keydown="onKeydown"
        />
        <div class="composer-bar">
          <el-select v-model="opt.mode" size="small" class="mini-select" style="width: 112px">
            <el-option label="混合检索" value="hybrid" />
            <el-option label="仅向量检索" value="vector" />
            <el-option label="仅 BM25" value="bm25" />
          </el-select>
          <el-select v-model="opt.top_k" size="small" class="mini-select" style="width: 96px">
            <el-option v-for="k in [3, 5, 8, 10]" :key="k" :label="`Top-${k}`" :value="k" />
          </el-select>
          <el-input
            v-model="opt.tag"
            size="small"
            class="tag-input"
            placeholder="标签过滤"
            clearable
          />
          <span class="grow"></span>
          <span class="composer-hint">Enter 发送 · Shift+Enter 换行</span>
          <el-button v-if="streaming" type="danger" plain size="small" @click="stop">
            <el-icon style="margin-right: 3px"><VideoPause /></el-icon>停止
          </el-button>
          <el-button v-else type="primary" size="small" :disabled="!draft.trim()" @click="send()">
            <el-icon style="margin-right: 3px"><Promotion /></el-icon>发送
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

const REFUSAL_MARK = '现有知识库中未包含相关内容'
const DEMO_MARK = '（离线演示模式'

const samples = [
  '圆口铜鱼主要分布在金沙江哪些河段？',
  '裂腹鱼和圆口铜鱼的产卵场环境有什么区别？',
  '现有资料里对圆口铜鱼产卵场水温有哪些记录？',
  '金沙江特有鱼类面临哪些主要威胁？',
]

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
  if (!store.currentSessionId) return '新对话'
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
    ElMessage.error(e.message || '加载会话失败')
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
          msg.error = data.detail || '生成失败，请稍后重试'
          msg.streaming = false
        }
      },
      abortCtrl.signal,
    )
  } catch (e) {
    if (e && e.name === 'AbortError') {
      if (!msg.content) msg.error = '已停止生成'
    } else {
      msg.error = (e && e.message) || '请求失败，请确认后端已启动'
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
