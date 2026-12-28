import { watch } from 'vue'
import { createI18n } from 'vue-i18n'
import zhCN from './messages/zh-CN'
import en from './messages/en'

export type Locale = 'zh-CN' | 'en'

// Shown in their own language, so they deliberately do not go through t().
export const LOCALE_LABELS: Record<Locale, string> = { 'zh-CN': '中文', en: 'English' }

const STORAGE_KEY = 'sbs_locale'

function detectLocale(): Locale {
  const saved = typeof localStorage !== 'undefined' ? localStorage.getItem(STORAGE_KEY) : null
  if (saved === 'zh-CN' || saved === 'en') return saved
  return navigator.language?.toLowerCase().startsWith('zh') ? 'zh-CN' : 'en'
}

export const i18n = createI18n({
  legacy: false,
  locale: detectLocale(),
  fallbackLocale: 'zh-CN',
  messages: { 'zh-CN': zhCN, en },
  datetimeFormats: {
    'zh-CN': {
      datetime: {
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
      },
      date: { year: 'numeric', month: 'long', day: 'numeric' },
    },
    en: {
      datetime: {
        year: 'numeric',
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
      },
      date: { year: 'numeric', month: 'short', day: 'numeric' },
    },
  },
  missingWarn: import.meta.env.DEV,
  fallbackWarn: import.meta.env.DEV,
})

watch(i18n.global.locale, (locale) => {
  localStorage.setItem(STORAGE_KEY, locale)
  document.documentElement.lang = locale
}, { immediate: true })
