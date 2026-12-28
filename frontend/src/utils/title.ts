import { watch } from 'vue'
import type { Router } from 'vue-router'
import { i18n } from '@/i18n'

const APP_NAME = 'Step-by-Step'

let activeFullPath = ''
let entityTitle: { fullPath: string; text: string } | null = null

export function resolveTitle(titleKey?: string): string {
  if (titleKey && i18n.global.te(titleKey)) {
    return `${i18n.global.t(titleKey)} - ${APP_NAME}`
  }
  return APP_NAME
}

function titleForRoute(to: { fullPath: string; meta: { titleKey?: string } }): string {
  if (entityTitle && entityTitle.fullPath === to.fullPath) {
    return `${entityTitle.text} - ${APP_NAME}`
  }
  return resolveTitle(to.meta.titleKey)
}

// Overrides the title with a loaded entity name (problem, list, or username) while that
// route is still active. Stale async responses for other routes are ignored.
export function setEntityTitle(fullPath: string, text: string): void {
  const trimmed = text.trim()
  if (!trimmed || fullPath !== activeFullPath) return
  entityTitle = { fullPath, text: trimmed }
  document.title = `${trimmed} - ${APP_NAME}`
}

export function setupDocumentTitle(router: Router): void {
  activeFullPath = router.currentRoute.value.fullPath
  router.afterEach((to) => {
    activeFullPath = to.fullPath
    document.title = titleForRoute(to)
  })
  watch(i18n.global.locale, () => {
    document.title = titleForRoute(router.currentRoute.value)
  })
}
