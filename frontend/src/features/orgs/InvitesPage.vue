<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  NButton,
  NForm,
  NFormItem,
  NInputNumber,
  NModal,
  NSwitch,
  NTag,
  useMessage,
} from 'naive-ui'
import PageHeader from '@/components/ui/PageHeader.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import { api, ApiError } from '@/api/client'
import type { OrgInvite } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const message = useMessage()

const orgId = computed(() => auth.currentOrgId)
const invites = ref<OrgInvite[]>([])
const loading = ref(false)
const showCreate = ref(false)
const creating = ref(false)
const form = ref({ require_approval: false, max_uses: null as number | null })

async function loadInvites() {
  if (!orgId.value) return
  loading.value = true
  try {
    invites.value = await api.get<OrgInvite[]>(`/orgs/${orgId.value}/invites`)
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '加载邀请码失败')
  } finally {
    loading.value = false
  }
}

watch(orgId, loadInvites, { immediate: true })

async function handleCreate() {
  if (!orgId.value) return
  creating.value = true
  try {
    await api.post(`/orgs/${orgId.value}/invites`, {
      require_approval: form.value.require_approval,
      max_uses: form.value.max_uses,
    })
    showCreate.value = false
    form.value = { require_approval: false, max_uses: null }
    await loadInvites()
    message.success('邀请码已生成')
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '生成失败')
  } finally {
    creating.value = false
  }
}

async function toggleEnabled(inv: OrgInvite, val: boolean) {
  if (!orgId.value) return
  try {
    await api.patch(`/orgs/${orgId.value}/invites/${inv.id}`, { is_enabled: val })
    inv.is_enabled = val
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '操作失败')
  }
}

async function copyInviteLink(code: string) {
  const url = `${window.location.origin}/join/${code}`
  await navigator.clipboard.writeText(url)
  message.success('已复制邀请链接')
}
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeader title="邀请码" subtitle="生成可开关的邀请码或链接供成员自助加入组织">
      <template #actions>
        <NButton type="primary" size="small" @click="showCreate = true">生成邀请码</NButton>
      </template>
    </PageHeader>

    <div class="flex-1 overflow-y-auto px-6 py-4">
      <EmptyState
        v-if="!loading && invites.length === 0"
        title="暂无邀请码"
        description="生成邀请码后，成员登录后输入邀请码或打开链接即可加入。"
      >
        <template #action>
          <NButton type="primary" size="small" @click="showCreate = true">生成邀请码</NButton>
        </template>
      </EmptyState>

      <div
        v-else
        class="overflow-hidden rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)]"
      >
        <table class="w-full border-collapse text-left text-[13px]">
          <thead>
            <tr class="border-b border-[var(--border)] bg-[var(--sidebar)] text-xs text-[var(--muted-foreground)]">
              <th class="px-4 py-2 font-medium">邀请码</th>
              <th class="px-4 py-2 font-medium">加入方式</th>
              <th class="px-4 py-2 text-right font-medium">已使用 / 上限</th>
              <th class="px-4 py-2 font-medium">启用</th>
              <th class="px-4 py-2 text-right font-medium"></th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="inv in invites"
              :key="inv.id"
              class="border-b border-[var(--border)] last:border-b-0"
            >
              <td class="px-4 py-2.5 font-mono text-sm font-medium">{{ inv.code }}</td>
              <td class="px-4 py-2.5">
                <NTag size="tiny" :type="inv.require_approval ? 'warning' : 'default'">
                  {{ inv.require_approval ? '需管理员审批' : '直接加入' }}
                </NTag>
              </td>
              <td class="px-4 py-2.5 text-right tabular-nums text-xs text-[var(--muted-foreground)]">
                {{ inv.used_count }} / {{ inv.max_uses ?? '不限' }}
              </td>
              <td class="px-4 py-2.5">
                <NSwitch
                  :value="inv.is_enabled"
                  size="small"
                  @update:value="(v) => toggleEnabled(inv, v)"
                />
              </td>
              <td class="px-4 py-2.5 text-right">
                <NButton size="tiny" quaternary @click="copyInviteLink(inv.code)">
                  复制链接
                </NButton>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <NModal v-model:show="showCreate" preset="card" title="生成邀请码" class="max-w-sm">
      <NForm @submit.prevent="handleCreate">
        <NFormItem label="加入后需要管理员审批">
          <NSwitch v-model:value="form.require_approval" />
        </NFormItem>
        <NFormItem label="最大使用次数（留空不限）">
          <NInputNumber v-model:value="form.max_uses" :min="1" clearable class="w-full" />
        </NFormItem>
        <div class="flex justify-end gap-2">
          <NButton @click="showCreate = false">取消</NButton>
          <NButton type="primary" :loading="creating" attr-type="submit">生成</NButton>
        </div>
      </NForm>
    </NModal>
  </div>
</template>
