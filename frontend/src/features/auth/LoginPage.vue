<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { NButton, NForm, NFormItem, NInput, useMessage } from 'naive-ui'
import { useAuthStore } from '@/stores/auth'
import { ApiError, apiErrorText } from '@/api/client'
import { defaultOrgHomePath } from '@/utils/orgRoute'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const message = useMessage()
const { t } = useI18n()

const username = ref('')
const password = ref('')
const loading = ref(false)

async function handleSubmit() {
  if (!username.value.trim() || !password.value) {
    message.warning(t('auth.login.warning'))
    return
  }
  loading.value = true
  try {
    await auth.login(username.value.trim(), password.value)
    const invite = typeof route.query.invite === 'string' ? route.query.invite : ''
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : ''
    if (invite) {
      await router.replace(`/join/${encodeURIComponent(invite)}`)
    } else if (redirect && redirect.startsWith('/')) {
      await router.replace(redirect)
    } else {
      await router.replace(defaultOrgHomePath(auth.currentOrgSlug))
    }
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('auth.login.failed'))
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="flex min-h-screen items-center justify-center bg-[var(--sidebar)] px-4">
    <div
      class="w-full max-w-sm rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-6"
    >
      <p class="mb-5 text-sm font-medium text-[var(--foreground)]">
        {{ t('auth.login.subtitle') }}
      </p>

      <NForm @submit.prevent="handleSubmit">
        <NFormItem :label="t('auth.login.usernameLabel')">
          <NInput
            v-model:value="username"
            :placeholder="t('auth.login.usernamePlaceholder')"
            autocomplete="username"
            @keyup.enter="handleSubmit"
          />
        </NFormItem>
        <NFormItem :label="t('auth.login.passwordLabel')">
          <NInput
            v-model:value="password"
            type="password"
            show-password-on="click"
            :placeholder="t('auth.login.passwordPlaceholder')"
            autocomplete="current-password"
            @keyup.enter="handleSubmit"
          />
        </NFormItem>
        <NButton
          type="primary"
          block
          :loading="loading"
          attr-type="submit"
          class="mt-2"
        >
          {{ t('auth.login.submit') }}
        </NButton>
      </NForm>

      <div
        class="mt-5 flex items-center justify-center gap-4 border-t border-[var(--border)] pt-4 text-xs text-[var(--muted-foreground)]"
      >
        <RouterLink to="/stats" class="transition-colors hover:text-[var(--foreground)] hover:underline">
          {{ t('shell.nav.stats') }}
        </RouterLink>
        <span>·</span>
        <RouterLink to="/about" class="transition-colors hover:text-[var(--foreground)] hover:underline">
          {{ t('shell.nav.about') }}
        </RouterLink>
      </div>
    </div>
  </div>
</template>
