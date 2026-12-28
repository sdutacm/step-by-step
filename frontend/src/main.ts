import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import { router } from './router'
import { i18n } from './i18n'
import { setupAnalytics } from './utils/analytics'
import { setupDocumentTitle } from './utils/title'
import './styles/base.css'

const app = createApp(App)
app.use(createPinia())
app.use(i18n)
setupDocumentTitle(router)
setupAnalytics(router)
app.use(router)
app.mount('#app')
