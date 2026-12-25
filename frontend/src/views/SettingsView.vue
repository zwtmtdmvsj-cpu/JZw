<template>
  <div class="chat-page">
    <div class="page-head">
      <div>
        <h1 class="page-title">{{ t('settings.title') }}</h1>
        <p class="page-desc">{{ t('settings.desc') }}</p>
      </div>
      <div class="head-tools">
        <el-dropdown trigger="click" @command="changeLang">
          <el-button round>
            <el-icon style="margin-right: 4px"><Switch /></el-icon>{{ currentLang.label }}
            <el-icon style="margin-left: 2px"><ArrowDown /></el-icon>
          </el-button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item
                v-for="l in SUPPORTED_LANGS"
                :key="l.value"
                :command="l.value"
                :disabled="l.value === locale"
              >
                {{ l.label }}
              </el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
        <el-button :loading="loading" @click="load">
          <el-icon style="margin-right: 4px"><Refresh /></el-icon>{{ t('settings.refresh') }}
        </el-button>
      </div>
    </div>

    <div class="kb-scroll">
      <div class="kb-col settings-col">
        <el-alert
          v-if="loadError"
          type="error"
          :closable="false"
          show-icon
          :title="t('settings.loadErrorTitle', { err: loadError })"
        >
          <template #default>{{ t('settings.loadErrorHint') }}</template>
        </el-alert>

        <!-- 当前状态 -->
        <div class="stat-row">
          <div class="stat-card">
            <div class="stat-icon" :class="online ? '' : 'amber'">
              <el-icon><Connection /></el-icon>
            </div>
            <div>
              <div class="stat-value">{{ online ? t('settings.statOnline') : t('settings.statOffline') }}</div>
              <div class="stat-label">{{ online ? t('settings.statOnlineSub') : t('settings.statOfflineSub') }}</div>
            </div>
          </div>
          <div class="stat-card">
            <div class="stat-icon blue"><el-icon><Cpu /></el-icon></div>
            <div>
              <div class="stat-value" style="font-size: 18px">{{ saved.llm_model || t('settings.notSet') }}</div>
              <div class="stat-label">{{ t('settings.statModel') }}</div>
            </div>
          </div>
          <div class="stat-card">
            <div class="stat-icon amber"><el-icon><Key /></el-icon></div>
            <div>
              <div class="stat-value" style="font-size: 18px">
                {{ saved.llm_api_key_set ? saved.llm_api_key_masked : t('settings.notSet') }}
              </div>
              <div class="stat-label">{{ t('settings.statKey') }}</div>
            </div>
          </div>
        </div>

        <!-- 分区切换：通用 / 大模型 API / 系统信息 / 说明 -->
        <div class="settings-tabs" role="tablist">
          <button
            v-for="tab in tabs"
            :key="tab.id"
            type="button"
            role="tab"
            class="settings-tab"
            :class="{ active: activeTab === tab.id }"
            :aria-selected="activeTab === tab.id"
            @click="activeTab = tab.id"
          >
            <el-icon><component :is="tab.icon" /></el-icon>
            <span>{{ t(tab.label) }}</span>
          </button>
        </div>

        <!-- 通用 -->
        <div v-if="activeTab === 'general'" class="panel settings-panel" role="tabpanel">
          <div class="panel-head">
            <div>
              <div class="panel-title">
                <el-icon><Setting /></el-icon>{{ t('settings.generalTitle') }}
              </div>
              <div class="panel-sub">{{ t('settings.generalSub') }}</div>
            </div>
          </div>

          <div class="form-grid">
            <div class="form-row">
              <label class="form-label">{{ t('settings.language') }}</label>
              <div class="form-ctl">
                <el-radio-group v-model="langChoice" class="lang-radio" @change="changeLang">
                  <el-radio-button v-for="l in SUPPORTED_LANGS" :key="l.value" :value="l.value">
                    {{ l.label }}
                  </el-radio-button>
                </el-radio-group>
                <div class="form-hint">{{ t('settings.languageHint') }}</div>
              </div>
            </div>

            <div class="form-row">
              <label class="form-label">{{ t('settings.theme') }}</label>
              <div class="form-ctl">
                <el-radio-group v-model="themeChoice" class="lang-radio theme-radio" @change="changeTheme">
                  <el-radio-button value="light">
                    <el-icon style="margin-right: 4px; vertical-align: -2px"><Sunny /></el-icon>{{ t('settings.themeLight') }}
                  </el-radio-button>
                  <el-radio-button value="dark">
                    <el-icon style="margin-right: 4px; vertical-align: -2px"><Moon /></el-icon>{{ t('settings.themeDark') }}
                  </el-radio-button>
                </el-radio-group>
                <div class="form-hint">{{ t('settings.themeHint') }}</div>
              </div>
            </div>
          </div>
        </div>

        <!-- 大模型 API -->
        <div v-if="activeTab === 'llm'" class="panel settings-panel" role="tabpanel">
          <div class="panel-head">
            <div>
              <div class="panel-title">
                <el-icon><Cpu /></el-icon>{{ t('settings.llmTitle') }}
              </div>
              <div class="panel-sub">{{ t('settings.llmSub') }}</div>
            </div>
            <el-tag :type="online ? 'success' : 'warning'" effect="plain" round>
              {{ online ? t('settings.tagOnline') : t('settings.tagOffline') }}
            </el-tag>
          </div>

          <div class="form-section">
            <div class="form-section-title">{{ t('settings.groupConnection') }}</div>
            <div class="form-grid">
              <div class="form-row">
                <label class="form-label">{{ t('settings.presetLabel') }}</label>
                <div class="form-ctl">
                  <el-select
                    v-model="presetId"
                    :placeholder="t('settings.presetPlaceholder')"
                    style="width: 100%"
                    @change="onPresetChange"
                  >
                    <el-option
                      v-for="p in presets"
                      :key="p.id"
                      :label="presetLabel(p)"
                      :value="p.id"
                    />
                  </el-select>
                  <div class="form-hint">{{ t('settings.presetHint') }}</div>
                  <div v-if="currentPreset && currentPreset.key_url" class="form-hint">
                    {{ t('settings.keyUrl') }}
                    <a :href="currentPreset.key_url" target="_blank" rel="noopener" class="ext-link">{{ currentPreset.key_url }}</a>
                  </div>
                </div>
              </div>

              <div class="form-row">
                <label class="form-label">{{ t('settings.baseUrl') }}</label>
                <div class="form-ctl">
                  <el-input v-model="form.llm_base_url" placeholder="https://api.deepseek.com/v1" clearable maxlength="300" />
                  <div class="form-hint">{{ t('settings.baseUrlHint') }}</div>
                </div>
              </div>

              <div class="form-row">
                <label class="form-label">{{ t('settings.apiKey') }}</label>
                <div class="form-ctl">
                  <div class="key-line">
                    <el-input
                      v-model="form.llm_api_key"
                      type="password"
                      show-password
                      autocomplete="off"
                      maxlength="400"
                      :placeholder="saved.llm_api_key_set
                        ? t('settings.keyPlaceholderSaved', { mask: saved.llm_api_key_masked })
                        : t('settings.keyPlaceholderEmpty')"
                    />
                    <el-button
                      v-if="saved.llm_api_key_set && !clearKey"
                      text
                      type="danger"
                      @click="onClearKey"
                    >{{ t('settings.clearKey') }}</el-button>
                    <el-button v-if="clearKey" text @click="clearKey = false">{{ t('settings.undoClear') }}</el-button>
                  </div>
                  <div v-if="clearKey" class="form-hint danger">{{ t('settings.clearHint') }}</div>
                  <div v-else class="form-hint">{{ t('settings.keyHint') }}</div>
                </div>
              </div>

              <div class="form-row">
                <label class="form-label">{{ t('settings.model') }}</label>
                <div class="form-ctl">
                  <el-input v-model="form.llm_model" placeholder="deepseek-chat" clearable maxlength="120" />
                  <div class="form-hint">{{ t('settings.modelHint') }}</div>
                </div>
              </div>
            </div>
          </div>

          <div class="form-section">
            <div class="form-section-title">{{ t('settings.groupGeneration') }}</div>
            <div class="form-grid">
              <div class="form-row">
                <label class="form-label">{{ t('settings.temperature') }}</label>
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
                  <div class="form-hint">{{ t('settings.temperatureHint') }}</div>
                </div>
              </div>

              <div class="form-row">
                <label class="form-label">{{ t('settings.fallback') }}</label>
                <div class="form-ctl">
                  <div class="switch-line">
                    <el-switch v-model="form.demo_mode" />
                    <span>{{ t('settings.fallbackLabel') }}</span>
                  </div>
                  <div class="form-hint">{{ t('settings.fallbackHint') }}</div>
                </div>
              </div>
            </div>
          </div>

          <div class="form-actions">
            <el-button :loading="testing" @click="onTest">
              <el-icon style="margin-right: 4px"><Promotion /></el-icon>{{ t('settings.test') }}
            </el-button>
            <el-button type="primary" :loading="saving" @click="onSave">
              <el-icon style="margin-right: 4px"><Check /></el-icon>{{ t('settings.save') }}
            </el-button>
            <el-button :disabled="saving || testing" @click="resetForm">{{ t('settings.reset') }}</el-button>
            <span v-if="dirty" class="dirty-tip">{{ t('settings.dirty') }}</span>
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

        <!-- 系统信息 -->
        <div v-if="activeTab === 'system'" class="panel settings-panel" role="tabpanel">
          <div class="panel-head">
            <div>
              <div class="panel-title">
                <el-icon><Monitor /></el-icon>{{ t('settings.systemTitle') }}
              </div>
              <div class="panel-sub">{{ t('settings.systemSub') }}</div>
            </div>
          </div>

          <div class="info-grid">
            <div class="info-item">
              <div class="info-label">{{ t('settings.infoApp') }}</div>
              <div class="info-value">{{ locale === 'en' ? t('app.title') : (saved.app_name || '—') }}</div>
            </div>
            <div class="info-item">
              <div class="info-label">{{ t('settings.infoVersion') }}</div>
              <div class="info-value">{{ saved.app_version || '—' }}</div>
            </div>
            <div class="info-item">
              <div class="info-label">{{ t('settings.infoMode') }}</div>
              <div class="info-value">{{ online ? t('settings.modeOnline') : t('settings.modeOffline') }}</div>
            </div>
            <div class="info-item">
              <div class="info-label">{{ t('settings.infoModel') }}</div>
              <div class="info-value">{{ saved.llm_model || t('settings.notSet') }}</div>
            </div>
            <div class="info-item">
              <div class="info-label">{{ t('settings.infoEmbed') }}</div>
              <div class="info-value">{{ embedText }}</div>
            </div>
            <div class="info-item">
              <div class="info-label">{{ t('settings.infoRetrieval') }}</div>
              <div class="info-value">{{ retrievalText }}</div>
            </div>
            <div class="info-item wide">
              <div class="info-label">{{ t('settings.infoDataDir') }}</div>
              <div class="info-value mono">{{ saved.data_dir || '—' }}</div>
            </div>
            <div class="info-item wide">
              <div class="info-label">{{ t('settings.infoSettingsFile') }}</div>
              <div class="info-value mono">{{ saved.settings_file || '—' }}</div>
            </div>
            <div class="info-item wide">
              <div class="info-label">{{ t('settings.infoDocs') }}</div>
              <div class="info-value">
                <a :href="docsUrl" target="_blank" rel="noopener" class="ext-link">{{ t('settings.openDocs') }}</a>
                <span class="info-url">{{ docsUrl }}</span>
              </div>
            </div>
          </div>
        </div>

        <!-- 说明 -->
        <div v-if="activeTab === 'about'" class="panel settings-panel" role="tabpanel">
          <div class="panel-head">
            <div>
              <div class="panel-title">
                <el-icon><InfoFilled /></el-icon>{{ t('settings.aboutTitle') }}
              </div>
            </div>
          </div>
          <ul class="settings-tips">
            <li>{{ t('settings.tip1') }}</li>
            <li>{{ t('settings.tip2') }}</li>
            <li>{{ t('settings.tip3') }}</li>
            <li>{{ t('settings.tip4') }}</li>
          </ul>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api'
import { SUPPORTED_LANGS, locale, setLocale, t } from '../i18n'
import { theme, setTheme } from '../theme'

const tabs = [
  { id: 'general', label: 'settings.tabGeneral', icon: 'Setting' },
  { id: 'llm', label: 'settings.tabLlm', icon: 'Cpu' },
  { id: 'system', label: 'settings.tabSystem', icon: 'Monitor' },
  { id: 'about', label: 'settings.tabAbout', icon: 'InfoFilled' },
]

const activeTab = ref('general')
const loading = ref(false)
const saving = ref(false)
const testing = ref(false)
const loadError = ref('')
const langChoice = ref(locale.value)
const themeChoice = ref(theme.value)

const saved = reactive({
  llm_base_url: '',
  llm_model: '',
  llm_api_key_set: false,
  llm_api_key_masked: '',
  llm_temperature: 0.2,
  demo_mode: true,
  llm_configured: false,
  mode: 'offline',
  app_name: '',
  app_version: '',
  data_dir: '',
  settings_file: '',
  embed_mode: 'onnx',
  embed_model_dir: '',
  hybrid_weights: { vector: 0.5, bm25: 0.5 },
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
const currentLang = computed(() => SUPPORTED_LANGS.find((l) => l.value === locale.value) || SUPPORTED_LANGS[0])
const docsUrl = computed(() => `${window.location.origin}/docs`)

const embedText = computed(() => {
  if (saved.embed_mode === 'onnx' || !saved.embed_mode) return t('settings.embedOnnx')
  return `${saved.embed_mode}${saved.embed_model_dir ? ' · ' + saved.embed_model_dir : ''}`
})
const retrievalText = computed(() => {
  const w = saved.hybrid_weights || {}
  const fmt = (n) => Number(n ?? 0.5).toFixed(1)
  return t('settings.retrievalHybrid', { vw: fmt(w.vector), bw: fmt(w.bm25) })
})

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
  if (r.ok) return t('settings.testOkTitle', { ms: r.latency_ms ?? '-' })
  return t('settings.testFailTitle')
})

watch(locale, (v) => {
  langChoice.value = v
})

watch(theme, (v) => {
  themeChoice.value = v
})

function presetLabel(p) {
  const key = `settings.preset.${p.id}`
  const text = t(key)
  return text === key ? p.label : text
}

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
  saved.app_name = data.app_name || ''
  saved.app_version = data.app_version || ''
  saved.data_dir = data.data_dir || ''
  saved.settings_file = data.settings_file || ''
  saved.embed_mode = data.embed_mode || 'onnx'
  saved.embed_model_dir = data.embed_model_dir || ''
  saved.hybrid_weights = data.hybrid_weights || { vector: 0.5, bm25: 0.5 }
  presets.value = data.presets || []
  resetForm()
}

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    apply(await api.getSettings())
  } catch (e) {
    loadError.value = e.message || 'request failed'
  } finally {
    loading.value = false
  }
}

function changeLang(v) {
  if (!v || v === locale.value) return
  setLocale(v)
  ElMessage.success(t('settings.languageChanged'))
}

function changeTheme(v) {
  if (!v || v === theme.value) return
  setTheme(v)
  const name = v === 'dark' ? t('settings.themeDark') : t('settings.themeLight')
  ElMessage.success(t('settings.themeChanged', { name }))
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
    testResult.value = { ok: false, message: e.message || t('settings.testFallbackFail') }
  } finally {
    testing.value = false
  }
}

async function onSave() {
  saving.value = true
  try {
    const data = await api.saveSettings(buildPayload())
    apply(data)
    ElMessage.success(data.mode === 'online' ? t('settings.toastOnline') : t('settings.toastOffline'))
  } catch (e) {
    ElMessage.error(e.message || t('settings.saveFail'))
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>
