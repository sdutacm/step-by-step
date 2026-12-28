<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NButton, NForm, NFormItem, NInput, useMessage } from 'naive-ui'
import PageHeader from '@/components/ui/PageHeader.vue'
import { api, ApiError } from '@/api/client'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const message = useMessage()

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
    message.warning('请输入邀请码')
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
      message.success(`已加入组织「${res.org_name}」`)
      router.push('/plans')
    } else {
      message.info(`已提交加入「${res.org_name}」的申请，等待管理员审批`)
    }
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '加入失败')
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeader title="加入组织" subtitle="输入组织管理员提供的邀请码加入对应班级或集训队" />
    <div class="flex-1 overflow-y-auto px-6 py-6">
      <div class="max-w-md rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-5">
        <NForm @submit.prevent="handleJoin">
          <NFormItem label="邀请码">
            <NInput
              v-model:value="code"
              placeholder="例如 A1B2C3D4"
              @keyup.enter="handleJoin"
            />
          </NFormItem>
          <NFormItem label="真实姓名（选填）">
            <NInput v-model:value="displayName" placeholder="在组织进度大表中展示的名称" />
          </NFormItem>
          <NFormItem label="学号 / 编号（选填）">
            <NInput v-model:value="studentId" placeholder="便于管理员按学号排序与核对" />
          </NFormItem>
          <NButton type="primary" :loading="submitting" attr-type="submit">
            加入组织
          </NButton>
        </NForm>
      </div>
    </div>
  </div>
</template>
