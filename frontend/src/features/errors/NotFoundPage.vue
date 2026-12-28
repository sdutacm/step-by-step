<script setup lang="ts">
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { NButton } from 'naive-ui'
import { useAuthStore } from '@/stores/auth'
import { defaultOrgHomePath } from '@/utils/orgRoute'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const { t } = useI18n()

function goHome() {
  router.push(auth.user ? defaultOrgHomePath(auth.currentOrgSlug) : '/stats')
}

function goBack() {
  if (window.history.length > 1) {
    router.back()
  } else {
    goHome()
  }
}
</script>

<template>
  <div class="flex h-full items-center justify-center p-6">
    <div
      class="flex max-w-md flex-col items-center justify-center rounded-[var(--radius)] border border-dashed border-[var(--border)] bg-[var(--card)] px-8 py-12 text-center"
    >
      <div class="text-4xl font-semibold tracking-tight tabular-nums text-[var(--muted-foreground)]">
        404
      </div>
      <h1 class="mt-3 text-base font-semibold text-[var(--foreground)]">
        {{ t('shell.notFound.title') }}
      </h1>
      <p class="mt-1.5 text-xs text-[var(--muted-foreground)]">
        {{ t('shell.notFound.description', { path: route.fullPath }) }}
      </p>
      <div class="mt-6 flex items-center gap-2">
        <NButton size="small" @click="goBack">
          {{ t('shell.notFound.backAction') }}
        </NButton>
        <NButton type="primary" size="small" @click="goHome">
          {{ t('shell.notFound.homeAction') }}
        </NButton>
      </div>
    </div>
  </div>
</template>
