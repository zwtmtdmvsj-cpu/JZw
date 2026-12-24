<template>
  <div class="chat-page">
    <div class="page-head">
      <div>
        <h1 class="page-title">知识库管理</h1>
        <p class="page-desc">上传鱼类保护相关文献（PDF / DOCX / TXT / MD），系统自动解析、分块、向量化并写入本地向量库</p>
      </div>
      <div style="display: flex; gap: 8px">
        <el-button :loading="loading" @click="loadAll">
          <el-icon style="margin-right: 4px"><Refresh /></el-icon>刷新
        </el-button>
        <el-button type="warning" plain :loading="rebuilding" @click="onRebuild">
          <el-icon style="margin-right: 4px"><Tools /></el-icon>重建索引
        </el-button>
      </div>
    </div>

    <div class="kb-scroll">
      <div class="kb-col">
        <el-alert
          v-if="loadError"
          :title="`无法连接后端服务：${loadError}`"
          type="error"
          :closable="false"
          show-icon
        >
          <template #default>
            请确认已在 <code>backend</code> 目录启动 FastAPI（默认 <code>http://127.0.0.1:8000</code>），然后点击右上角「刷新」。
          </template>
        </el-alert>

        <!-- 统计 -->
        <div class="stat-row">
          <div class="stat-card">
            <div class="stat-icon"><el-icon><Files /></el-icon></div>
            <div>
              <div class="stat-value">{{ total }}</div>
              <div class="stat-label">已入库文献（篇）</div>
            </div>
          </div>
          <div class="stat-card">
            <div class="stat-icon blue"><el-icon><Grid /></el-icon></div>
            <div>
              <div class="stat-value">{{ vectorCount }}</div>
              <div class="stat-label">可检索片段（向量数）</div>
            </div>
          </div>
          <div class="stat-card">
            <div class="stat-icon amber"><el-icon><Cpu /></el-icon></div>
            <div>
              <div class="stat-value" style="font-size: 18px">bge-small-zh</div>
              <div class="stat-label">本地向量模型（ONNX）· 混合检索</div>
            </div>
          </div>
        </div>

        <!-- 上传入库 -->
        <div class="panel">
          <div class="panel-head">
            <div>
              <div class="panel-title">
                <el-icon><UploadFilled /></el-icon>上传文献入库
              </div>
              <div class="panel-sub">解析 → 中文分块（700 字 / 重叠 120）→ 向量化 → 写入 Chroma 与 SQLite</div>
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
                把文献拖到这里，或 <em>点击选择文件</em>
              </div>
              <template #tip>
                <div style="font-size: 12px; color: var(--ink-500); margin-top: 6px">
                  支持 PDF / DOCX / TXT / MD，单文件不超过 20 MB；扫描版 PDF（无文字层）无法解析，会提示错误。
                </div>
              </template>
            </el-upload>

            <div class="upload-side">
              <el-input v-model="tag" placeholder="文献标签（可选），如：圆口铜鱼" clearable maxlength="30" />
              <div style="display: flex; gap: 8px; align-items: center">
                <el-button type="primary" :loading="uploading" :disabled="!fileList.length" @click="onIngest">
                  <el-icon style="margin-right: 4px"><Upload /></el-icon>
                  上传并入库
                </el-button>
                <el-button :disabled="uploading || !fileList.length" @click="clearFiles">清空</el-button>
              </div>
              <div style="font-size: 12px; color: var(--ink-500); line-height: 1.7">
                入库时会调用本地向量模型，较长文献可能需要十几秒，请耐心等待。
              </div>
            </div>
          </div>
        </div>

        <!-- 文献列表 -->
        <div class="panel">
          <div class="panel-head">
            <div>
              <div class="panel-title">
                <el-icon><Collection /></el-icon>已入库文献
              </div>
              <div class="panel-sub">删除文献会同时清理它的向量片段；「重建索引」会清空向量库并按文件重新入库</div>
            </div>
            <el-tag type="info" effect="plain" round>共 {{ total }} 篇</el-tag>
          </div>

          <div class="kb-table">
            <el-table v-loading="loading" :data="documents" style="width: 100%" empty-text="还没有文献，先上传一篇试试">
              <el-table-column label="文件名" min-width="240">
                <template #default="{ row }">
                  <div style="display: flex; align-items: center; gap: 8px">
                    <el-icon style="color: var(--brand-500); flex-shrink: 0"><Document /></el-icon>
                    <span style="word-break: break-all">{{ row.filename }}</span>
                  </div>
                </template>
              </el-table-column>
              <el-table-column label="标签" width="130">
                <template #default="{ row }">
                  <el-tag v-if="row.tag" size="small" effect="plain" round>{{ row.tag }}</el-tag>
                  <span v-else style="color: var(--ink-300)">—</span>
                </template>
              </el-table-column>
              <el-table-column prop="chunk_count" label="分块数" width="90" align="center" />
              <el-table-column label="状态" width="100" align="center">
                <template #default="{ row }">
                  <el-tag :type="statusMeta(row.status).type" size="small" effect="light" round>
                    {{ statusMeta(row.status).text }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column label="上传时间" width="160">
                <template #default="{ row }">
                  <span style="color: var(--ink-500); font-size: 12.5px">{{ formatTime(row.upload_time) }}</span>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="90" align="center" fixed="right">
                <template #default="{ row }">
                  <el-button type="danger" link size="small" @click="onDeleteDoc(row)">
                    <el-icon style="margin-right: 2px"><Delete /></el-icon>删除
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
                <el-icon><Search /></el-icon>检索测试
              </div>
              <div class="panel-sub">不调用大模型，直接查看混合检索召回的片段与各路得分，用于排查「为什么答不上来」</div>
            </div>
          </div>

          <div style="display: flex; gap: 8px; flex-wrap: wrap; align-items: center">
            <el-input
              v-model="test.query"
              placeholder="输入检索问题，如：圆口铜鱼产卵场水温"
              style="flex: 1; min-width: 220px"
              clearable
              @keydown.enter="runRetrieve"
            />
            <el-select v-model="test.mode" style="width: 124px">
              <el-option label="混合检索" value="hybrid" />
              <el-option label="仅向量" value="vector" />
              <el-option label="仅 BM25" value="bm25" />
            </el-select>
            <el-select v-model="test.top_k" style="width: 108px">
              <el-option v-for="k in [3, 5, 8, 10]" :key="k" :label="`Top-${k}`" :value="k" />
            </el-select>
            <el-input v-model="test.tag" placeholder="标签过滤" style="width: 130px" clearable />
            <el-button type="primary" :loading="test.loading" :disabled="!test.query.trim()" @click="runRetrieve">
              检索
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
            没有检索到相关片段——可以检查知识库是否已上传文献、或换一个更具体的关键词 / 取消标签过滤。
          </div>

          <div v-if="test.hits.length" class="retrieve-result">
            <div v-for="(h, i) in test.hits" :key="h.chunk_id || i" class="hit-card">
              <div class="hit-head">
                <span class="hit-rank">{{ i + 1 }}</span>
                <span class="hit-file">{{ h.filename }}</span>
                <el-tag v-if="h.page > 0" size="small" effect="plain" round>第 {{ h.page }} 页</el-tag>
                <el-tag v-if="h.tag" size="small" type="info" effect="plain" round>{{ h.tag }}</el-tag>
                <el-tag size="small" type="success" effect="light" round>
                  综合 {{ Number(h.score || 0).toFixed(4) }}
                </el-tag>
                <el-tag v-if="h.vector_score" size="small" effect="plain" round>
                  向量 {{ Number(h.vector_score).toFixed(4) }}
                </el-tag>
                <el-tag v-if="h.bm25_score" size="small" type="warning" effect="plain" round>
                  BM25 {{ Number(h.bm25_score).toFixed(4) }}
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
  if (status === 'indexed') return { type: 'success', text: '已入库' }
  if (status === 'indexing') return { type: 'warning', text: '处理中' }
  if (status === 'failed') return { type: 'danger', text: '失败' }
  if (status === 'missing') return { type: 'danger', text: '文件缺失' }
  return { type: 'info', text: status || '未知' }
}

function matchedText(matched) {
  const map = { vector: '向量召回', bm25: 'BM25 召回', hybrid: '向量 + BM25 共同召回' }
  return map[matched] || (matched ? `来源：${matched}` : '')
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
    loadError.value = e.message || '请求失败'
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
  ElMessage.info('一次只能上传一篇文献，已替换为最新选择的文件')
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
    ElMessage.success(`入库成功：${data.filename}，共 ${data.chunk_count} 个片段（当前向量总数 ${data.vector_count}）`)
    fileList.value = []
    await loadAll()
  } catch (e) {
    ElMessage.error(e.message || '入库失败')
  } finally {
    uploading.value = false
  }
}

async function onDeleteDoc(row) {
  try {
    await ElMessageBox.confirm(
      `确定删除文献「${row.filename}」吗？它的 ${row.chunk_count} 个片段会一并从向量库中移除。`,
      '删除文献',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await api.deleteDocument(row.id)
    ElMessage.success('文献已删除')
    await loadAll()
  } catch (e) {
    ElMessage.error(e.message || '删除失败')
  }
}

async function onRebuild() {
  try {
    await ElMessageBox.confirm(
      '重建索引会清空向量库，并按磁盘上的文献文件重新解析、分块、向量化。文献较多时耗时较长，确定继续吗？',
      '重建索引',
      { type: 'warning', confirmButtonText: '开始重建', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  rebuilding.value = true
  try {
    const r = await api.rebuildIndex()
    const missing = r.missing_files || []
    ElMessage.success(
      `重建完成：成功 ${r.reindexed ?? 0} / ${r.documents ?? documents.value.length} 篇` +
        (missing.length ? `，文件缺失 ${missing.length} 篇（${missing.join('、')}）` : '') +
        `，当前向量总数 ${r.vector_count ?? 0}`,
    )
    await loadAll()
  } catch (e) {
    ElMessage.error(e.message || '重建失败')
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
    test.error = e.message || '检索失败'
    test.hits = []
  } finally {
    test.loading = false
  }
}

onMounted(loadAll)
</script>
