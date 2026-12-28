<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NButton, NForm, NFormItem, NInput, useMessage } from 'naive-ui'
import { useAuthStore } from '@/stores/auth'
import { ApiError } from '@/api/client'
import BrandMark from '@/components/ui/BrandMark.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const message = useMessage()

const username = ref('')
const password = ref('')
const loading = ref(false)

async function handleSubmit() {
  if (!username.value.trim() || !password.value) {
    message.warning('请输入 SDUTOJ 用户名和密码')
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
      await router.replace('/plans')
    }
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '登录失败，请稍后重试')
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
          使用 SDUTOJ 账号直接登录，首次登录将自动激活并绑定你的 SDUTOJ 会话。
        </p>
      </div>

      <NForm @submit.prevent="handleSubmit">
        <NFormItem label="SDUTOJ 用户名">
          <NInput
            v-model:value="username"
            placeholder="输入 SDUTOJ 用户名"
            autocomplete="username"
            @keyup.enter="handleSubmit"
          />
        </NFormItem>
        <NFormItem label="密码">
          <NInput
            v-model:value="password"
            type="password"
            show-password-on="click"
            placeholder="输入 SDUTOJ 密码"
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
          登录
        </NButton>
      </NForm>
    </div>
  </div>
</template>
