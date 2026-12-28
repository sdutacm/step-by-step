<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { NButton, NForm, NFormItem, NInput, useMessage } from 'naive-ui'
import { useAuthStore } from '@/stores/auth'
import { ApiError, apiErrorText } from '@/api/client'
import { defaultOrgHomePath } from '@/utils/orgRoute'
import BrandMark from '@/components/ui/BrandMark.vue'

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
      <div class="mb-6">
        <BrandMark :size="36" class="mb-4 text-[var(--foreground)]" />
        <h1 class="text-lg font-semibold tracking-tight text-[var(--foreground)]">
          Step-by-Step
        </h1>
        <p class="mt-1 text-xs text-[var(--muted-foreground)]">
          {{ t('auth.login.subtitle') }}
        </p>
      </div>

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
    </div>
  </div>
</template>
