<template>
  <div class="answer">
    <template v-for="(b, bi) in blocks" :key="bi">
      <div v-if="b.type === 'heading'" class="a-h">
        <template v-for="(seg, si) in b.segments" :key="si">
          <span v-if="seg.type === 'cite'" class="cite">{{ seg.text }}</span>
          <strong v-else-if="seg.type === 'bold'">{{ seg.text }}</strong>
          <em v-else-if="seg.type === 'ital'">{{ seg.text }}</em>
          <template v-else>{{ seg.text }}</template>
        </template>
      </div>
      <div v-else-if="b.type === 'li'" class="a-li">
        <span class="a-marker">{{ b.marker }}</span>
        <div>
          <template v-for="(seg, si) in b.segments" :key="si">
            <span v-if="seg.type === 'cite'" class="cite">{{ seg.text }}</span>
            <strong v-else-if="seg.type === 'bold'">{{ seg.text }}</strong>
            <em v-else-if="seg.type === 'ital'">{{ seg.text }}</em>
            <template v-else>{{ seg.text }}</template>
          </template>
        </div>
      </div>
      <p v-else class="a-p">
        <template v-for="(seg, si) in b.segments" :key="si">
          <span v-if="seg.type === 'cite'" class="cite">{{ seg.text }}</span>
          <strong v-else-if="seg.type === 'bold'">{{ seg.text }}</strong>
          <em v-else-if="seg.type === 'ital'">{{ seg.text }}</em>
          <template v-else>{{ seg.text }}</template>
        </template>
      </p>
    </template>
    <span v-if="streaming" class="cursor-blink"></span>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  content: { type: String, default: '' },
  streaming: { type: Boolean, default: false },
})

// 不引入重型 Markdown 依赖：按行识别标题 / 列表 / 段落，行内识别 **加粗** 与 [n] 引用角标，
// 全程用纯文本节点渲染（不用 v-html），从根上避免模型输出带来的 XSS。
function inlineSegments(text) {
  const segs = []
  const re = /(\*\*[^*\n]+\*\*|\*[^*\n]+\*|\[\d{1,2}\])/g
  let last = 0
  let m
  while ((m = re.exec(text)) !== null) {
    if (m.index > last) segs.push({ type: 'text', text: text.slice(last, m.index) })
    const tok = m[0]
    if (tok.startsWith('**')) {
      segs.push({ type: 'bold', text: tok.slice(2, -2) })
    } else if (tok.startsWith('*')) {
      segs.push({ type: 'ital', text: tok.slice(1, -1) })
    } else {
      segs.push({ type: 'cite', text: tok.slice(1, -1) })
    }
    last = m.index + tok.length
  }
  if (last < text.length) segs.push({ type: 'text', text: text.slice(last) })
  return segs.length ? segs : [{ type: 'text', text }]
}

const blocks = computed(() => {
  const raw = (props.content || '').replace(/\r\n/g, '\n')
  const lines = raw.split('\n')
  const out = []
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i].trimEnd()
    if (!line.trim()) continue
    const heading = line.match(/^\s*#{1,6}\s+(.*)$/)
    if (heading) {
      out.push({ type: 'heading', segments: inlineSegments(heading[1]) })
      continue
    }
    const bullet = line.match(/^\s*[-*•]\s+(.*)$/)
    if (bullet) {
      out.push({ type: 'li', marker: '•', segments: inlineSegments(bullet[1]) })
      continue
    }
    const ordered = line.match(/^\s*(\d{1,2})[.、)]\s+(.*)$/)
    if (ordered) {
      out.push({ type: 'li', marker: `${ordered[1]}.`, segments: inlineSegments(ordered[2]) })
      continue
    }
    out.push({ type: 'p', segments: inlineSegments(line) })
  }
  return out
})
</script>
