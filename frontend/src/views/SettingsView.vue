<template>
  <div class="chat-page">
    <div class="page-head">
      <div>
        <h1 class="page-title">设置</h1>
        <p class="page-desc">配置大模型 API（任意 OpenAI 兼容接口），保存后立即生效；也可随时切回离线演示模式</p>
      </div>
      <div style="display: flex; gap: 8px">
        <el-button :loading="loading" @click="load">
          <el-icon style="margin-right: 4px"><Refresh /></el-icon>刷新
        </el-button>
      </div>
    </div>

    <div class="kb-scroll">
      <div class="kb-col settings-col">
        <el-alert v-if="loadError" type="error" :closable="false" show-icon :title="`无法读取设置：${loadError}`">
          <template #default>请确认后端服务正在运行，然后点击右上角「刷新」。</template>
        </el-alert>

        <!-- 当前状态 -->
        <div class="stat-row">
          <div class="stat-card">
            <div class="stat-icon" :class="online ? '' : 'amber'">
              <el-icon><Connection /></el-icon>
            </div>
            <div>
              <div class="stat-value">{{ online ? '在线大模型' : '离线演示' }}</div>
              <div class="stat-label">{{ online ? '当前回答模式：调用大模型生成' : '当前回答模式：不调用大模型，抽取原文作答' }}</div>
            </div>
          </div>
          <div class="stat-card">
            <div class="stat-icon blue"><el-icon><Cpu /></el-icon></div>
            <div>
              <div class="stat-value" style="font-size: 18px">{{ saved.llm_model || '未配置' }}</div>
              <div class="stat-label">当前模型</div>
            </div>
          </div>
          <div class="stat-card">
            <div class="stat-icon amber"><el-icon><Key /></el-icon></div>
            <div>
              <div class="stat-value" style="font-size: 18px">
                {{ saved.llm_api_key_set ? saved.llm_api_key_masked : '未配置' }}
              </div>
              <div class="stat-label">API Key（仅显示掩码）</div>
            </div>
          </div>
        </div>

        <!-- 大模型配置 -->
        <div class="panel">
          <div class="panel-head">
            <div>
              <div class="panel-title">
                <el-icon><Setting /></el-icon>大模型 API 配置
              </div>
              <div class="panel-sub">支持任意 OpenAI 兼容接口（/chat/completions）；密钥只保存在本机，页面不回显明文</div>
            </div>
            <el-tag :type="online ? 'success' : 'warning'" effect="plain" round>
              {{ online ? '在线模式' : '离线模式' }}
            </el-tag>
          </div>

          <div class="form-grid">
            <div class="form-row">
              <label class="form-label">服务商预设</label>
              <div class="form-ctl">
                <el-select
                  v-model="presetId"
                  placeholder="选择服务商，自动填入接口地址与模型"
                  style="width: 100%"
                  @change="onPresetChange"
                >
                  <el-option v-for="p in presets" :key="p.id" :label="p.label" :value="p.id" />
                </el-select>
                <div class="form-hint">
                  选择预设只会填写「接口地址 + 模型名称」，不会改动密钥；国内服务商多数需自备账号与密钥。
                </div>
                <div v-if="currentPreset && currentPreset.key_url" class="form-hint">
                  获取密钥：<a :href="currentPreset.key_url" target="_blank" rel="noopener" class="ext-link">{{ currentPreset.key_url }}</a>
                </div>
              </div>
            </div>

            <div class="form-row">
              <label class="form-label">接口地址 Base URL</label>
              <div class="form-ctl">
                <el-input v-model="form.llm_base_url" placeholder="https://api.deepseek.com/v1" clearable maxlength="300" />
                <div class="form-hint">
                  填到 <code>/v1</code> 这一级即可，系统会自动拼接 <code>/chat/completions</code>。
                </div>
              </div>
            </div>

            <div class="form-row">
              <label class="form-label">API Key</label>
              <div class="form-ctl">
                <div class="key-line">
                  <el-input
                    v-model="form.llm_api_key"
                    type="password"
                    show-password
                    autocomplete="off"
                    maxlength="400"
                    :placeholder="saved.llm_api_key_set ? `已保存 ${saved.llm_api_key_masked}，留空表示不修改` : '粘贴您的 API Key，如 sk-...'"
                  />
                  <el-button
                    v-if="saved.llm_api_key_set && !clearKey"
                    text
                    type="danger"
                    @click="onClearKey"
                  >清除密钥</el-button>
                  <el-button v-if="clearKey" text @click="clearKey = false">撤销清除</el-button>
                </div>
                <div v-if="clearKey" class="form-hint danger">保存后将清除本机已保存的密钥，回答切回离线演示模式。</div>
                <div v-else class="form-hint">
                  留空表示沿用已保存的密钥；密钥保存在本机数据目录的 <code>settings.json</code>，接口只返回掩码。
                </div>
              </div>
            </div>

            <div class="form-row">
              <label class="form-label">模型名称</label>
              <div class="form-ctl">
                <el-input v-model="form.llm_model" placeholder="deepseek-chat" clearable maxlength="120" />
                <div class="form-hint">
                  例如 <code>deepseek-chat</code>、<code>qwen-plus</code>、<code>glm-4-flash</code>、<code>gpt-4o-mini</code>。
                </div>
              </div>
            </div>

            <div class="form-row">
              <label class="form-label">温度 Temperature</label>
              <div class="form-ctl">
                <el-input-number
                  v-model="form.llm_temperature"
                  :min="0"
                  :max="2"
                  :step="0.1"
                  :precision="1"
                  controls-position="right"
                  style="width: 180px"
                />
                <div class="form-hint">0 更稳定、2 更发散；知识库问答建议 0.2–0.4。</div>
              </div>
            </div>

            <div class="form-row">
              <label class="form-label">离线兜底</label>
              <div class="form-ctl">
                <div class="switch-line">
                  <el-switch v-model="form.demo_mode" />
                  <span>大模型未配置或调用失败（欠费、限流、断网）时，自动降级为离线抽取式回答</span>
                </div>
                <div class="form-hint">关闭后，未配置密钥或大模型失败将直接提示错误，不再降级。</div>
              </div>
            </div>
          </div>

          <div class="form-actions">
            <el-button :loading="testing" @click="onTest">
              <el-icon style="margin-right: 4px"><Promotion /></el-icon>测试连接
            </el-button>
            <el-button type="primary" :loading="saving" @click="onSave">
              <el-icon style="margin-right: 4px"><Check /></el-icon>保存设置
            </el-button>
            <el-button :disabled="saving || testing" @click="resetForm">还原为已保存</el-button>
            <span v-if="dirty" class="dirty-tip">有未保存的修改</span>
          </div>

          <el-alert
            v-if="testResult"
            :type="testResult.ok ? 'success' : 'error'"
            :closable="false"
            show-icon
            class="test-alert"
            :title="testTitle"
          >
            <template #default>{{ testResult.message }}</template>
          </el-alert>
        </div>

        <!-- 说明 -->
        <div class="panel">
          <div class="panel-head">
            <div>
              <div class="panel-title">
                <el-icon><InfoFilled /></el-icon>说明
              </div>
            </div>
          </div>
          <ul class="settings-tips">
            <li>保存后<strong>立即生效</strong>，无需重启软件；回到「智能问答」页，顶部状态会自动切换为「在线大模型」或「离线演示模式」。</li>
            <li>界面保存的配置写在数据目录的 <code>settings.json</code>（桌面版为 <code>JZwDesk\data\settings.json</code>），<strong>优先于 .env</strong>；桌面版同目录的 <code>.env</code> 仍可作为首次启动时的初始值。</li>
            <li>离线演示模式不调用任何大模型：直接从混合检索命中的原文片段中抽取最相关的 1–3 句并标注 <code>[n]</code> 来源；证据不足仍会拒答，但无法识别「资料里没有这个具体数字」这类问题。</li>
            <li>密钥只保存在本机，请勿把 <code>JZwDesk</code> 文件夹连同 <code>.env</code> 或 <code>data</code> 分发给他人；「测试连接」会产生一次极小的模型调用费用。</li>
          </ul>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api'

const loading = ref(false)
const saving = ref(false)
const testing = ref(false)
const loadError = ref('')

const saved = reactive({
  llm_base_url: '',
  llm_model: '',
  llm_api_key_set: false,
  llm_api_key_masked: '',
  llm_temperature: 0.2,
  demo_mode: true,
  llm_configured: false,
  mode: 'offline',
})
const presets = ref([])
const presetId = ref('')
const clearKey = ref(false)
const testResult = ref(null)

const form = reactive({
  llm_base_url: '',
  llm_api_key: '',
  llm_model: '',
  llm_temperature: 0.2,
  demo_mode: true,
})

const online = computed(() => saved.mode === 'online')
const currentPreset = computed(() => presets.value.find((p) => p.id === presetId.value) || null)

const dirty = computed(() => (
  form.llm_base_url.trim() !== saved.llm_base_url
  || form.llm_model.trim() !== saved.llm_model
  || !!form.llm_api_key.trim()
  || clearKey.value
  || form.demo_mode !== saved.demo_mode
  || Number(form.llm_temperature) !== Number(saved.llm_temperature)
))

const testTitle = computed(() => {
  const r = testResult.value
  if (!r) return ''
  if (r.ok) return `连接成功（耗时 ${r.latency_ms ?? '-'} ms）`
  return '连接失败'
})

function detectPreset() {
  const hit = presets.value.find((p) => p.id !== 'custom' && p.base_url && p.base_url === saved.llm_base_url)
  presetId.value = hit ? hit.id : (saved.llm_base_url ? 'custom' : '')
}

function resetForm() {
  form.llm_base_url = saved.llm_base_url
  form.llm_model = saved.llm_model
  form.llm_api_key = ''
  form.llm_temperature = Number(saved.llm_temperature)
  form.demo_mode = saved.demo_mode
  clearKey.value = false
  testResult.value = null
  detectPreset()
}

function apply(data) {
  saved.llm_base_url = data.llm_base_url || ''
  saved.llm_model = data.llm_model || ''
  saved.llm_api_key_set = !!data.llm_api_key_set
  saved.llm_api_key_masked = data.llm_api_key_masked || ''
  saved.llm_temperature = Number(data.llm_temperature ?? 0.2)
  saved.demo_mode = data.demo_mode !== false
  saved.llm_configured = !!data.llm_configured
  saved.mode = data.mode || 'offline'
  presets.value = data.presets || []
  resetForm()
}

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    apply(await api.getSettings())
  } catch (e) {
    loadError.value = e.message || '请求失败'
  } finally {
    loading.value = false
  }
}

function onPresetChange(id) {
  const p = presets.value.find((x) => x.id === id)
  if (!p || p.id === 'custom') return
  form.llm_base_url = p.base_url
  form.llm_model = p.model
}

function onClearKey() {
  clearKey.value = true
  form.llm_api_key = ''
}

function buildPayload() {
  return {
    llm_base_url: form.llm_base_url.trim(),
    llm_api_key: form.llm_api_key.trim() || null,
    clear_api_key: clearKey.value,
    llm_model: form.llm_model.trim(),
    llm_temperature: Number(form.llm_temperature),
    demo_mode: !!form.demo_mode,
  }
}

async function onTest() {
  testing.value = true
  testResult.value = null
  try {
    testResult.value = await api.testSettings({
      llm_base_url: form.llm_base_url.trim(),
      llm_api_key: form.llm_api_key.trim() || null,
      llm_model: form.llm_model.trim(),
    })
  } catch (e) {
    testResult.value = { ok: false, message: e.message || '测试失败' }
  } finally {
    testing.value = false
  }
}

async function onSave() {
  saving.value = true
  try {
    const data = await api.saveSettings(buildPayload())
    apply(data)
    ElMessage.success(data.mode === 'online' ? '设置已保存，当前为在线大模型模式' : '设置已保存，当前为离线演示模式')
  } catch (e) {
    ElMessage.error(e.message || '保存失败')
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>
