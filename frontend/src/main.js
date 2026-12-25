import { createApp } from 'vue'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import 'element-plus/dist/index.css'
import * as ElementPlusIconsVue from '@element-plus/icons-vue'

import App from './App.vue'
import router from './router'
import { applyTheme } from './theme'
import { applyDocumentLang } from './i18n'
import { initLiquidGlass } from './liquid'
import './styles.css'

applyTheme()
applyDocumentLang()

const app = createApp(App)
for (const [name, comp] of Object.entries(ElementPlusIconsVue)) {
  app.component(name, comp)
}
app.use(ElementPlus, { locale: zhCn })
app.use(router)
app.mount('#app')

// 全部按钮的液态玻璃材质：Background（paintComposeRT）→ Glass（WebGL）→ Content（DOM 文字/图标）
// 无 WebGL2 时静默回退 styles.css 中的 CSS 玻璃样式
initLiquidGlass()
