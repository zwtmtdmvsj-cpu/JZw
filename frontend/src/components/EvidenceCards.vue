<template>
  <div v-if="cards.length" class="evidence">
    <button class="evidence-toggle" @click="open = !open">
      <el-icon><Document /></el-icon>
      {{ t('evidence.title', { n: cards.length }) }}
      <el-icon><ArrowDown v-if="!open" /><ArrowUp v-else /></el-icon>
    </button>
    <div v-if="open" class="evidence-grid">
      <div
        v-for="(c, i) in cards"
        :key="c.chunk_id || i"
        class="evidence-card"
        :class="{ expanded: expanded.has(i) }"
      >
        <div class="ev-head">
          <span class="ev-ref">[{{ c.ref || i + 1 }}]</span>
          <span class="ev-file">{{ c.filename || t('evidence.unknown') }}</span>
        </div>
        <div class="ev-meta">
          <span v-if="c.page > 0" class="ev-pill">{{ t('evidence.page', { page: c.page }) }}</span>
          <span v-if="c.tag" class="ev-pill">{{ c.tag }}</span>
          <span v-if="c.score !== undefined && c.score !== null" class="ev-pill">
            {{ t('evidence.score', { v: Number(c.score).toFixed(3) }) }}
          </span>
          <span v-if="c.chunk_index !== undefined && c.chunk_index !== null" class="ev-pill">
            {{ t('evidence.chunk', { n: c.chunk_index }) }}
          </span>
        </div>
        <div class="ev-text">{{ c.text || c.snippet || t('evidence.empty') }}</div>
        <button class="ev-more" @click="toggle(i)">{{ expanded.has(i) ? t('evidence.collapse') : t('evidence.expand') }}</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, reactive, watch } from 'vue'
import { t } from '../i18n'

const props = defineProps({
  items: { type: Array, default: () => [] },
})

// 默认展开证据卡；父组件可用 v-model:open 控制
const open = defineModel('open', { type: Boolean, default: true })

const expanded = reactive(new Set())

// 把文献片段里的 Markdown 记号（#、>、**、列表符号）清理成适合阅读的纯文本
function plain(text) {
  if (!text) return ''
  return String(text)
    .replace(/\r\n/g, '\n')
    .replace(/!\[[^\]]*\]\([^)]*\)/g, '')
    .replace(/\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/^\s{0,3}#{1,6}\s+/gm, '')
    .replace(/^\s{0,3}>\s?/gm, '')
    .replace(/\*\*([^*\n]+)\*\*/g, '$1')
    .replace(/`([^`\n]+)`/g, '$1')
    .replace(/^\s*[-*+]\s+/gm, '· ')
    .replace(/\n{2,}/g, '\n')
    .trim()
}

const cards = computed(() => {
  const list = Array.isArray(props.items) ? props.items : []
  return list.map((it, i) => ({
    ref: i + 1,
    ...it,
    text: plain(it.text || it.snippet || ''),
  }))
})

watch(
  () => props.items,
  () => expanded.clear(),
)

function toggle(i) {
  if (expanded.has(i)) expanded.delete(i)
  else expanded.add(i)
}
</script>
