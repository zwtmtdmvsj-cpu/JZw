// 界面主题：浅色（液态玻璃）/ 深色（夜间）。
// 通过 <html data-theme="dark"> 切换，样式表中所有颜色令牌在 styles.css 的
// `html[data-theme="dark"]` 块内覆盖；选择持久化到本机 localStorage。
import { ref } from 'vue'

export const THEMES = ['light', 'dark']
export const STORAGE_KEY = 'jzw.theme'

function detectInitial() {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    if (THEMES.includes(saved)) return saved
  } catch {
    /* localStorage 不可用时退回浅色 */
  }
  return 'light'
}

export const theme = ref(detectInitial())

/** 应用当前主题到 <html>（不写存储，用于启动时同步）。 */
export function applyTheme() {
  const value = THEMES.includes(theme.value) ? theme.value : 'light'
  theme.value = value
  const root = document.documentElement
  root.dataset.theme = value
  root.style.colorScheme = value
  // 同步给桌面端 Electron 壳（不存在时静默忽略），便于原生标题栏/窗口背景跟随
  try {
    window.dispatchEvent(new CustomEvent('jzw-theme-change', { detail: value }))
  } catch {
    /* ignore */
  }
  return value
}

/** 切换主题并持久化；立即生效。 */
export function setTheme(value) {
  const next = value === 'dark' ? 'dark' : 'light'
  theme.value = next
  try {
    localStorage.setItem(STORAGE_KEY, next)
  } catch {
    /* ignore */
  }
  applyTheme()
  return next
}
