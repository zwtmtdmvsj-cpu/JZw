<template>
  <div class="chat-page">
    <div class="page-head">
      <div>
        <h1 class="page-title">{{ t('kb.title') }}</h1>
        <p class="page-desc">{{ t('kb.desc') }}</p>
      </div>
      <div style="display: flex; gap: 8px">
        <el-button :loading="loading" @click="loadAll">
          <el-icon style="margin-right: 4px"><Refresh /></el-icon>{{ t('kb.refresh') }}
        </el-button>
        <el-button type="warning" plain :loading="rebuilding" @click="onRebuild">
          <el-icon style="margin-right: 4px"><Tools /></el-icon>{{ t('kb.rebuild') }}
        </el-button>
      </div>
    </div>

    <div class="kb-scroll">
      <div class="kb-col">
        <el-alert
          v-if="loadError"
          :title="t('kb.loadErrorTitle', { err: loadError })"
          type="error"
          :closable="false"
          show-icon
        >
          <template #default>
            {{ t('kb.loadErrorHint') }}
          </template>
        </el-alert>

        <!-- 统计 -->
        <div class="stat-row">
          <div class="stat-card">
            <div class="stat-icon"><el-icon><Files /></el-icon></div>
            <div>
              <div class="stat-value">{{ total }}</div>
              <div class="stat-label">{{ t('kb.statDocs') }}</div>
            </div>
          </div>
          <div class="stat-card">
            <div class="stat-icon blue"><el-icon><Grid /></el-icon></div>
            <div>
              <div class="stat-value">{{ vectorCount }}</div>
              <div class="stat-label">{{ t('kb.statChunks') }}</div>
            </div>
          </div>
          <div class="stat-card">
            <div class="stat-icon amber"><el-icon><Cpu /></el-icon></div>
            <div>
              <div class="stat-value" style="font-size: 18px">bge-small-zh</div>
              <div class="stat-label">{{ t('kb.statModel') }}</div>
            </div>
          </div>
        </div>

        <!-- 上传入库 -->
        <div class="panel">
          <div class="panel-head">
            <div>
              <div class="panel-title">
                <el-icon><UploadFilled /></el-icon>{{ t('kb.uploadTitle') }}
              </div>
              <div class="panel-sub">{{ t('kb.uploadSub') }}</div>
            </div>
          </div>

          <div class="upload-row">
            <el-upload
              v-model:file-list="fileList"
              drag
              :auto-upload="false"
              :limit="1"
              accept=".pdf,.docx,.txt,.md"
              :on-change="onFileChange"
              :on-exceed="onExceed"
              style="flex: 1.4; min-width: 280px"
            >
              <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
              <div class="el-upload__text">
                {{ t('kb.dragPrefix') }}<em>{{ t('kb.dragAction') }}</em>
              </div>
              <template #tip>
                <div style="font-size: 12px; color: var(--ink-500); margin-top: 6px">
                  {{ t('kb.uploadTip') }}
                </div>
              </template>
            </el-upload>

            <div class="upload-side">
              <el-input v-model="tag" :placeholder="t('kb.tagPlaceholder')" clearable maxlength="30" />
              <div style="display: flex; gap: 8px; align-items: center">
                <el-button type="primary" :loading="uploading" :disabled="!fileList.length" @click="onIngest">
                  <el-icon style="margin-right: 4px"><Upload /></el-icon>
                  {{ t('kb.uploadBtn') }}
                </el-button>
                <el-button :disabled="uploading || !fileList.length" @click="clearFiles">{{ t('kb.clear') }}</el-button>
              </div>
              <div style="font-size: 12px; color: var(--ink-500); line-height: 1.7">
                {{ t('kb.uploadHint') }}
              </div>
            </div>
          </div>
        </div>

        <!-- 文献列表 -->
        <div class="panel">
          <div class="panel-head">
            <div>
              <div class="panel-title">
                <el-icon><Collection /></el-icon>{{ t('kb.listTitle') }}
              </div>
              <div class="panel-sub">{{ t('kb.listSub') }}</div>
            </div>
            <el-tag type="info" effect="plain" round>{{ t('kb.countBadge', { n: total }) }}</el-tag>
          </div>

          <div class="kb-table">
            <el-table v-loading="loading" :data="documents" style="width: 100%" :empty-text="t('kb.emptyList')">
              <el-table-column :label="t('kb.colFile')" min-width="240">
                <template #default="{ row }">
                  <div style="display: flex; align-items: center; gap: 8px">
                    <el-icon style="color: var(--brand-500); flex-shrink: 0"><Document /></el-icon>
                    <span style="word-break: break-all">{{ row.filename }}</span>
                  </div>
                </template>
              </el-table-column>
              <el-table-column :label="t('kb.colTag')" width="130">
                <template #default="{ row }">
                  <el-tag v-if="row.tag" size="small" effect="plain" round>{{ row.tag }}</el-tag>
                  <span v-else style="color: var(--ink-300)">—</span>
                </template>
              </el-table-column>
              <el-table-column prop="chunk_count" :label="t('kb.colChunks')" width="90" align="center" />
              <el-table-column :label="t('kb.colStatus')" width="100" align="center">
                <template #default="{ row }">
                  <el-tag :type="statusMeta(row.status).type" size="small" effect="light" round>
                    {{ statusMeta(row.status).text }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column :label="t('kb.colTime')" width="160">
                <template #default="{ row }">
                  <span style="color: var(--ink-500); font-size: 12.5px">{{ formatTime(row.upload_time) }}</span>
                </template>
              </el-table-column>
              <el-table-column :label="t('kb.colActions')" width="90" align="center" fixed="right">
                <template #default="{ row }">
                  <el-button type="danger" link size="small" @click="onDeleteDoc(row)">
                    <el-icon style="margin-right: 2px"><Delete /></el-icon>{{ t('kb.delete') }}
                  </el-button>
                </template>
              </el-table-column>
            </el-table>
          </div>
        </div>

        <!-- 检索测试 -->
        <div class="panel">
          <div class="panel-head">
            <div>
              <div class="panel-title">
                <el-icon><Search /></el-icon>{{ t('kb.retrieveTitle') }}
              </div>
              <div class="panel-sub">{{ t('kb.retrieveSub') }}</div>
            </div>
          </div>

          <div style="display: flex; gap: 8px; flex-wrap: wrap; align-items: center">
            <el-input
              v-model="test.query"
              :placeholder="t('kb.retrievePlaceholder')"
              style="flex: 1; min-width: 220px"
              clearable
              @keydown.enter="runRetrieve"
            />
            <el-select v-model="test.mode" style="width: 124px">
              <el-option :label="t('kb.retrieveHybrid')" value="hybrid" />
              <el-option :label="t('kb.retrieveVector')" value="vector" />
              <el-option :label="t('kb.retrieveBm25')" value="bm25" />
            </el-select>
            <el-select v-model="test.top_k" style="width: 108px">
              <el-option v-for="k in [3, 5, 8, 10]" :key="k" :label="`Top-${k}`" :value="k" />
            </el-select>
            <el-input v-model="test.tag" :placeholder="t('kb.tagFilter')" style="width: 130px" clearable />
            <el-button type="primary" :loading="test.loading" :disabled="!test.query.trim()" @click="runRetrieve">
              {{ t('kb.retrieveBtn') }}
            </el-button>
          </div>

          <el-alert
            v-if="test.error"
            style="margin-top: 12px"
            :title="test.error"
            type="error"
            :closable="false"
            show-icon
          />

          <div v-if="test.done && !test.hits.length" class="empty-box">
            {{ t('kb.retrieveEmpty') }}
          </div>

          <div v-if="test.hits.length" class="retrieve-result">
            <div v-for="(h, i) in test.hits" :key="h.chunk_id || i" class="hit-card">
              <div class="hit-head">
                <span class="hit-rank">{{ i + 1 }}</span>
                <span class="hit-file">{{ h.filename }}</span>
                <el-tag v-if="h.page > 0" size="small" effect="plain" round>{{ t('kb.pageTag', { n: h.page }) }}</el-tag>
                <el-tag v-if="h.tag" size="small" type="info" effect="plain" round>{{ h.tag }}</el-tag>
                <el-tag size="small" type="success" effect="light" round>
                  {{ t('kb.scoreOverall', { v: Number(h.score || 0).toFixed(4) }) }}
                </el-tag>
                <el-tag v-if="h.vector_score" size="small" effect="plain" round>
                  {{ t('kb.scoreVector', { v: Number(h.vector_score).toFixed(4) }) }}
                </el-tag>
                <el-tag v-if="h.bm25_score" size="small" type="warning" effect="plain" round>
                  {{ t('kb.scoreBm25', { v: Number(h.bm25_score).toFixed(4) }) }}
                </el-tag>
                <span style="font-size: 11.5px; color: var(--ink-300)">
                  {{ matchedText(h.matched_by) }}
                </span>
              </div>
              <div class="hit-text">{{ h.text }}</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '../api'
import { locale, t } from '../i18n'

const loading = ref(false)
const rebuilding = ref(false)
const uploading = ref(false)
const loadError = ref('')
const documents = ref([])
const total = ref(0)
const vectorCount = ref(0)
const fileList = ref([])
const tag = ref('')

const test = reactive({
  query: '',
  mode: 'hybrid',
  top_k: 5,
  tag: '',
  loading: false,
  done: false,
  hits: [],
  error: '',
})

function formatTime(iso) {
  return iso ? iso.slice(0, 16).replace('T', ' ') : '—'
}

function statusMeta(status) {
  if (status === 'indexed') return { type: 'success', text: t('kb.statusIndexed') }
  if (status === 'indexing') return { type: 'warning', text: t('kb.statusIndexing') }
  if (status === 'failed') return { type: 'danger', text: t('kb.statusFailed') }
  if (status === 'missing') return { type: 'danger', text: t('kb.statusMissing') }
  return { type: 'info', text: status || t('kb.statusUnknown') }
}

function matchedText(matched) {
  if (!matched) return ''
  const key = { vector: 'kb.matchedVector', bm25: 'kb.matchedBm25', hybrid: 'kb.matchedHybrid' }[matched]
  return key ? t(key) : t('kb.matchedOther', { v: matched })
}

async function loadAll() {
  loading.value = true
  loadError.value = ''
  try {
    const data = await api.listDocuments()
    documents.value = data.documents || []
    total.value = data.total || 0
    vectorCount.value = data.vector_count || 0
  } catch (e) {
    loadError.value = e.message || t('kb.requestFail')
  } finally {
    loading.value = false
  }
}

function onFileChange(file, files) {
  // 只保留最后选择的一个文件
  if (files.length > 1) fileList.value = [file]
}

function onExceed(files) {
  fileList.value = []
  const f = files[0]
  if (f) fileList.value = [{ name: f.name, raw: f }]
  ElMessage.info(t('kb.exceed'))
}

function clearFiles() {
  fileList.value = []
}

async function onIngest() {
  const f = fileList.value[0]
  if (!f || !f.raw) return
  uploading.value = true
  try {
    const data = await api.ingestDocument(f.raw, tag.value.trim())
    ElMessage.success(t('kb.ingestOk', { name: data.filename, chunks: data.chunk_count, vec: data.vector_count }))
    fileList.value = []
    await loadAll()
  } catch (e) {
    ElMessage.error(e.message || t('kb.ingestFail'))
  } finally {
    uploading.value = false
  }
}

async function onDeleteDoc(row) {
  try {
    await ElMessageBox.confirm(
      t('kb.deleteConfirm', { name: row.filename, chunks: row.chunk_count }),
      t('kb.deleteTitle'),
      { type: 'warning', confirmButtonText: t('kb.deleteBtn'), cancelButtonText: t('kb.cancel') },
    )
  } catch {
    return
  }
  try {
    await api.deleteDocument(row.id)
    ElMessage.success(t('kb.deleted'))
    await loadAll()
  } catch (e) {
    ElMessage.error(e.message || t('kb.deleteFail'))
  }
}

async function onRebuild() {
  try {
    await ElMessageBox.confirm(
      t('kb.rebuildConfirm'),
      t('kb.rebuildTitle'),
      { type: 'warning', confirmButtonText: t('kb.rebuildStart'), cancelButtonText: t('kb.cancel') },
    )
  } catch {
    return
  }
  rebuilding.value = true
  try {
    const r = await api.rebuildIndex()
    const missing = r.missing_files || []
    const sep = locale.value === 'en' ? ', ' : '、'
    ElMessage.success(
      t('kb.rebuildOk', { ok: r.reindexed ?? 0, all: r.documents ?? documents.value.length }) +
        (missing.length ? t('kb.rebuildMissing', { n: missing.length, names: missing.join(sep) }) : '') +
        t('kb.rebuildVec', { vec: r.vector_count ?? 0 }),
    )
    await loadAll()
  } catch (e) {
    ElMessage.error(e.message || t('kb.rebuildFail'))
  } finally {
    rebuilding.value = false
  }
}

async function runRetrieve() {
  const q = test.query.trim()
  if (!q || test.loading) return
  test.loading = true
  test.error = ''
  test.done = false
  try {
    const res = await api.retrieve({
      query: q,
      mode: test.mode,
      top_k: test.top_k,
      tag: test.tag.trim() || null,
    })
    test.hits = res.hits || []
    test.done = true
  } catch (e) {
    test.error = e.message || t('kb.retrieveFail')
    test.hits = []
  } finally {
    test.loading = false
  }
}

onMounted(loadAll)
</script>
