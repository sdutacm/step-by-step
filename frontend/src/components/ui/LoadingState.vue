<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { NSpin } from 'naive-ui'

defineProps<{
  label?: string
}>()

const { t } = useI18n()
</script>

<template>
  <div class="flex flex-col items-center justify-center gap-3 py-20 text-center">
    <NSpin size="medium" />
    <span class="text-xs text-[var(--muted-foreground)]">
      {{ label || t('common.state.loading') }}
    </span>
  </div>
</template>
