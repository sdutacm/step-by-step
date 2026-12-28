import type { Router } from 'vue-router'

// GA4 Measurement ID (Admin -> Data Streams -> Web stream -> Measurement ID).
// Production builds only, so local `pnpm dev` never pollutes analytics.
const GA_MEASUREMENT_ID = 'G-G5C80D1R0N'

declare global {
  interface Window {
    dataLayer?: unknown[]
    gtag?: (...args: unknown[]) => void
  }
}

export function setupAnalytics(router: Router): void {
  if (!import.meta.env.PROD || !GA_MEASUREMENT_ID) return

  window.dataLayer = window.dataLayer || []
  window.gtag = function gtag() {
    window.dataLayer?.push(arguments)
  }

  const script = document.createElement('script')
  script.async = true
  script.src = `https://www.googletagmanager.com/gtag/js?id=${GA_MEASUREMENT_ID}`
  document.head.appendChild(script)

  window.gtag('js', new Date())
  // Page views are reported after each resolved route below (send_page_view: false avoids
  // counting the initial URL before auth redirects settle). Requires disabling "Page changes
  // based on browser history events" under GA Enhanced Measurement -> Page views.
  window.gtag('config', GA_MEASUREMENT_ID, { send_page_view: false })

  router.afterEach((to) => {
    window.gtag?.('event', 'page_view', {
      page_title: to.name ? `Step-by-Step - ${String(to.name)}` : document.title,
      page_location: window.location.href,
      page_path: to.fullPath,
    })
  })
}
