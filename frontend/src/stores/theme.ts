import { defineStore } from 'pinia'
import { computed, ref, watchEffect } from 'vue'
import { darkTheme } from 'naive-ui'
import { darkThemeOverrides, lightThemeOverrides } from '@/styles/naiveTheme'

const STORAGE_KEY = 'sbs_theme'

export const useThemeStore = defineStore('theme', () => {
  const saved = typeof localStorage !== 'undefined' ? localStorage.getItem(STORAGE_KEY) : null
  const isDark = ref(saved === 'dark')

  const naiveTheme = computed(() => (isDark.value ? darkTheme : null))
  const naiveOverrides = computed(() =>
    isDark.value ? darkThemeOverrides : lightThemeOverrides,
  )

  function toggle() {
    isDark.value = !isDark.value
  }

  watchEffect(() => {
    if (typeof document !== 'undefined') {
      document.documentElement.classList.toggle('dark', isDark.value)
    }
    if (typeof localStorage !== 'undefined') {
      localStorage.setItem(STORAGE_KEY, isDark.value ? 'dark' : 'light')
    }
  })

  return { isDark, naiveTheme, naiveOverrides, toggle }
})
