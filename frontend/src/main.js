import { createApp } from 'vue'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import 'element-plus/dist/index.css'
import * as ElementPlusIconsVue from '@element-plus/icons-vue'

import App from './App.vue'
import router from './router'
import { applyTheme } from './theme'
import { applyDocumentLang } from './i18n'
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
