import { watch } from 'vue'
import type { Router } from 'vue-router'
import { i18n } from '@/i18n'

const APP_NAME = 'Step-by-Step'

export function resolveTitle(titleKey?: string): string {
  if (titleKey && i18n.global.te(titleKey)) {
    return `${i18n.global.t(titleKey)} - ${APP_NAME}`
  }
  return APP_NAME
}

export function setupDocumentTitle(router: Router): void {
  router.afterEach((to) => {
    document.title = resolveTitle(to.meta.titleKey)
  })
  watch(i18n.global.locale, () => {
    document.title = resolveTitle(router.currentRoute.value.meta.titleKey)
  })
}
