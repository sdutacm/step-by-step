import { defineStore } from 'pinia'
import { computed, ref, watchEffect } from 'vue'
import { darkTheme } from 'naive-ui'
import { darkThemeOverrides, lightThemeOverrides } from '@/styles/naiveTheme'

export type ThemePreference = 'light' | 'dark' | 'system'

const STORAGE_KEY = 'sbs_theme'

function readPreference(): ThemePreference {
  if (typeof localStorage === 'undefined') return 'system'
  const saved = localStorage.getItem(STORAGE_KEY)
  return saved === 'light' || saved === 'dark' ? saved : 'system'
}

export const useThemeStore = defineStore('theme', () => {
  const preference = ref<ThemePreference>(readPreference())

  // Track the OS setting live so "system" mode follows changes without a reload.
  const systemDark = ref(false)
  if (typeof window !== 'undefined' && 'matchMedia' in window) {
    const query = window.matchMedia('(prefers-color-scheme: dark)')
    systemDark.value = query.matches
    query.addEventListener('change', (e) => {
      systemDark.value = e.matches
    })
  }

  const isDark = computed(() =>
    preference.value === 'system' ? systemDark.value : preference.value === 'dark',
  )

  const naiveTheme = computed(() => (isDark.value ? darkTheme : null))
  const naiveOverrides = computed(() =>
    isDark.value ? darkThemeOverrides : lightThemeOverrides,
  )

  function setPreference(next: ThemePreference) {
    preference.value = next
  }

  watchEffect(() => {
    if (typeof document !== 'undefined') {
      document.documentElement.classList.toggle('dark', isDark.value)
    }
    if (typeof localStorage !== 'undefined') {
      localStorage.setItem(STORAGE_KEY, preference.value)
    }
  })

  return { preference, isDark, naiveTheme, naiveOverrides, setPreference }
})
