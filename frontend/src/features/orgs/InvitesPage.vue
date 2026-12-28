<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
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
import LoadingState from '@/components/ui/LoadingState.vue'
import { api, ApiError, apiErrorText } from '@/api/client'
import type { OrgInvite } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const message = useMessage()
const { t } = useI18n()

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
    message.error(err instanceof ApiError ? apiErrorText(err) : t('invites.loadFailed'))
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
    message.success(t('invites.generated'))
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('invites.generateFailed'))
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
    message.error(err instanceof ApiError ? apiErrorText(err) : t('common.state.operationFailed'))
  }
}

async function copyInviteLink(code: string) {
  const url = `${window.location.origin}/join/${code}`
  await navigator.clipboard.writeText(url)
  message.success(t('invites.copied'))
}
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeader :title="t('invites.title')" :subtitle="t('invites.subtitle')">
      <template #actions>
        <NButton type="primary" size="small" @click="showCreate = true">
          {{ t('invites.generate') }}
        </NButton>
      </template>
    </PageHeader>

    <div class="flex-1 overflow-y-auto px-6 py-4">
      <LoadingState v-if="loading && invites.length === 0" />

      <EmptyState
        v-else-if="!loading && invites.length === 0"
        :title="t('invites.empty.title')"
        :description="t('invites.empty.description')"
      >
        <template #action>
          <NButton type="primary" size="small" @click="showCreate = true">
            {{ t('invites.generate') }}
          </NButton>
        </template>
      </EmptyState>

      <div
        v-else
        class="overflow-hidden rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)]"
      >
        <table class="w-full border-collapse text-left text-[13px]">
          <thead>
            <tr class="border-b border-[var(--border)] bg-[var(--sidebar)] text-xs text-[var(--muted-foreground)]">
              <th class="px-4 py-2 font-medium">{{ t('invites.table.code') }}</th>
              <th class="px-4 py-2 font-medium">{{ t('invites.table.joinMode') }}</th>
              <th class="px-4 py-2 text-right font-medium">{{ t('invites.table.usage') }}</th>
              <th class="px-4 py-2 font-medium">{{ t('invites.table.enabled') }}</th>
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
                  {{
                    inv.require_approval ? t('invites.mode.approval') : t('invites.mode.direct')
                  }}
                </NTag>
              </td>
              <td class="px-4 py-2.5 text-right tabular-nums text-xs text-[var(--muted-foreground)]">
                {{ inv.used_count }} / {{ inv.max_uses ?? t('invites.unlimited') }}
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
                  {{ t('invites.copyLink') }}
                </NButton>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <NModal v-model:show="showCreate" preset="card" :title="t('invites.generate')" class="max-w-sm">
      <NForm @submit.prevent="handleCreate">
        <NFormItem :label="t('invites.form.requireApproval')">
          <NSwitch v-model:value="form.require_approval" />
        </NFormItem>
        <NFormItem :label="t('invites.form.maxUses')">
          <NInputNumber v-model:value="form.max_uses" :min="1" clearable class="w-full" />
        </NFormItem>
        <div class="flex justify-end gap-2">
          <NButton @click="showCreate = false">{{ t('common.action.cancel') }}</NButton>
          <NButton type="primary" :loading="creating" attr-type="submit">
            {{ t('invites.form.submit') }}
          </NButton>
        </div>
      </NForm>
    </NModal>
  </div>
</template>
