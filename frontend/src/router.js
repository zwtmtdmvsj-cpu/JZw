import { createRouter, createWebHistory } from 'vue-router'
import ChatView from './views/ChatView.vue'
import KnowledgeView from './views/KnowledgeView.vue'

export default createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'chat', component: ChatView, meta: { title: '智能问答' } },
    { path: '/knowledge', name: 'knowledge', component: KnowledgeView, meta: { title: '知识库管理' } },
  ],
})
