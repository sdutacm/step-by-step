<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { NButton, NForm, NFormItem, NInput, useMessage } from 'naive-ui'
import PageHeader from '@/components/ui/PageHeader.vue'
import { api, ApiError, apiErrorText } from '@/api/client'
import { useAuthStore } from '@/stores/auth'
import { orgPath } from '@/utils/orgRoute'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const message = useMessage()
const { t } = useI18n()

const code = ref(typeof route.params.code === 'string' ? route.params.code : '')
const displayName = ref('')
const studentId = ref('')
const submitting = ref(false)

watch(
  () => route.params.code,
  (val) => {
    if (typeof val === 'string') code.value = val
  },
)

async function handleJoin() {
  if (!code.value.trim()) {
    message.warning(t('auth.join.warning'))
    return
  }
  submitting.value = true
  try {
    const res = await api.post<{
      org_id: number
      org_name: string
      membership_status: string
    }>(`/invites/${encodeURIComponent(code.value.trim())}/join`, {
      display_name: displayName.value.trim(),
      student_id: studentId.value.trim(),
    })
    await auth.fetchMe()
    if (res.membership_status === 'active') {
      auth.setCurrentOrg(res.org_id)
      message.success(t('auth.join.success', { name: res.org_name }))
      router.push(orgPath(auth.currentOrgSlug, 'plans'))
    } else {
      message.info(t('auth.join.pending', { name: res.org_name }))
    }
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('auth.join.failed'))
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeader :title="t('auth.join.title')" :subtitle="t('auth.join.subtitle')" />
    <div class="flex-1 overflow-y-auto px-6 py-6">
      <div class="max-w-md rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-5">
        <NForm @submit.prevent="handleJoin">
          <NFormItem :label="t('auth.join.codeLabel')">
            <NInput
              v-model:value="code"
              :placeholder="t('auth.join.codePlaceholder')"
              @keyup.enter="handleJoin"
            />
          </NFormItem>
          <NFormItem :label="t('auth.join.displayNameLabel')">
            <NInput
              v-model:value="displayName"
              :placeholder="t('auth.join.displayNamePlaceholder')"
            />
          </NFormItem>
          <NFormItem :label="t('auth.join.studentIdLabel')">
            <NInput v-model:value="studentId" :placeholder="t('auth.join.studentIdPlaceholder')" />
          </NFormItem>
          <NButton type="primary" :loading="submitting" attr-type="submit">
            {{ t('auth.join.submit') }}
          </NButton>
        </NForm>
      </div>
    </div>
  </div>
</template>
