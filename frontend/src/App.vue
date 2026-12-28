<script setup lang="ts">
import { computed } from 'vue'
import {
  NConfigProvider,
  NDialogProvider,
  NMessageProvider,
  zhCN,
  dateZhCN,
  zhTW,
  dateZhTW,
  enUS,
  dateEnUS,
} from 'naive-ui'
import { useI18n } from 'vue-i18n'
import type { Locale } from '@/i18n'
import { useThemeStore } from '@/stores/theme'

const theme = useThemeStore()
const { locale } = useI18n()
const NAIVE_LOCALES = {
  'zh-CN': { locale: zhCN, dateLocale: dateZhCN },
  'zh-TW': { locale: zhTW, dateLocale: dateZhTW },
  en: { locale: enUS, dateLocale: dateEnUS },
}
const naiveLocale = computed(() => NAIVE_LOCALES[locale.value as Locale] ?? NAIVE_LOCALES.en)
</script>

<template>
  <NConfigProvider
    :theme="theme.naiveTheme"
    :theme-overrides="theme.naiveOverrides"
    :locale="naiveLocale.locale"
    :date-locale="naiveLocale.dateLocale"
  >
    <NDialogProvider>
      <NMessageProvider>
        <RouterView />
      </NMessageProvider>
    </NDialogProvider>
  </NConfigProvider>
</template>
