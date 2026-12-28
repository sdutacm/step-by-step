import { watch } from 'vue'
import { createI18n } from 'vue-i18n'
import zhCN from './messages/zh-CN'
import zhTW from './messages/zh-TW'
import en from './messages/en'

export type Locale = 'zh-CN' | 'zh-TW' | 'en'

// Shown in their own language, so they deliberately do not go through t().
export const LOCALE_LABELS: Record<Locale, string> = {
  'zh-CN': '简体中文',
  'zh-TW': '繁體中文',
  en: 'English',
}

const STORAGE_KEY = 'sbs_locale'

function detectLocale(): Locale {
  const saved = typeof localStorage !== 'undefined' ? localStorage.getItem(STORAGE_KEY) : null
  if (saved && saved in LOCALE_LABELS) return saved as Locale
  const lang = navigator.language?.toLowerCase() ?? ''
  if (/^zh-(tw|hk|mo|hant)/.test(lang)) return 'zh-TW'
  return lang.startsWith('zh') ? 'zh-CN' : 'en'
}

export const i18n = createI18n({
  legacy: false,
  locale: detectLocale(),
  fallbackLocale: 'zh-CN',
  messages: { 'zh-CN': zhCN, 'zh-TW': zhTW, en },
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
    'zh-TW': {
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
