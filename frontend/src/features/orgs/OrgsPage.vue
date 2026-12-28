<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import {
  NButton,
  NForm,
  NFormItem,
  NInput,
  NModal,
  NPagination,
  NSwitch,
  NTag,
  useDialog,
  useMessage,
} from 'naive-ui'
import PageHeader from '@/components/ui/PageHeader.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import LoadingState from '@/components/ui/LoadingState.vue'
import { api, ApiError, apiErrorText } from '@/api/client'
import type { OrgItem, OrgList } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { orgPath } from '@/utils/orgRoute'

const router = useRouter()
const auth = useAuthStore()
const message = useMessage()
const dialog = useDialog()
const { t } = useI18n()

const orgs = ref<OrgItem[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const showCreate = ref(false)
const creating = ref(false)
const form = ref({ slug: '', name: '', description: '' })

async function loadOrgs() {
  loading.value = true
  try {
    const params = new URLSearchParams({
      page: String(page.value),
      page_size: String(pageSize.value),
    })
    const res = await api.get<OrgList>(`/orgs?${params}`)
    if (res.items.length === 0 && res.total > 0 && page.value > 1) {
      page.value = Math.ceil(res.total / pageSize.value)
      return
    }
    orgs.value = res.items
    total.value = res.total
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('orgs.loadFailed'))
  } finally {
    loading.value = false
  }
}

async function handleCreate() {
  if (!form.value.slug.trim() || !form.value.name.trim()) {
    message.warning(t('orgs.createWarning'))
    return
  }
  creating.value = true
  try {
    await api.post('/orgs', {
      slug: form.value.slug.trim().toLowerCase(),
      name: form.value.name.trim(),
      description: form.value.description.trim(),
    })
    showCreate.value = false
    form.value = { slug: '', name: '', description: '' }
    await loadOrgs()
    await auth.fetchMe()
    message.success(t('orgs.created'))
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('orgs.createFailed'))
  } finally {
    creating.value = false
  }
}

async function toggleActive(org: OrgItem, val: boolean) {
  try {
    await api.patch(`/orgs/${org.id}`, { is_active: val })
    org.is_active = val
    message.success(val ? t('orgs.enabled') : t('orgs.disabled'))
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('common.state.operationFailed'))
  }
}

function confirmDelete(org: OrgItem) {
  dialog.error({
    title: t('orgs.delete.title', { name: org.name }),
    content: t('orgs.delete.content'),
    positiveText: t('orgs.delete.confirm'),
    negativeText: t('common.action.cancel'),
    onPositiveClick: async () => {
      try {
        await api.delete(`/orgs/${org.id}`)
        await loadOrgs()
        await auth.fetchMe()
        message.success(t('orgs.deleted'))
      } catch (err) {
        message.error(err instanceof ApiError ? apiErrorText(err) : t('orgs.deleteFailed'))
      }
    },
  })
}

function openOrgMembers(org: OrgItem) {
  auth.setCurrentOrg(org.id)
  router.push(orgPath(org.slug, 'members'))
}

watch([page, pageSize], loadOrgs, { immediate: true })
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeader :title="t('orgs.title')" :subtitle="t('orgs.subtitle')">
      <template #actions>
        <NButton type="primary" size="small" @click="showCreate = true">
          {{ t('orgs.create') }}
        </NButton>
      </template>
    </PageHeader>

    <div class="flex-1 overflow-y-auto px-6 py-4">
      <LoadingState v-if="loading && orgs.length === 0" />

      <EmptyState
        v-else-if="!loading && orgs.length === 0"
        :title="t('orgs.empty.title')"
        :description="t('orgs.empty.description')"
      >
        <template #action>
          <NButton type="primary" size="small" @click="showCreate = true">
            {{ t('orgs.create') }}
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
              <th class="px-4 py-2.5 font-medium">{{ t('orgs.table.name') }}</th>
              <th class="px-4 py-2.5 font-medium">{{ t('orgs.table.slug') }}</th>
              <th class="px-4 py-2.5 text-right font-medium">{{ t('orgs.table.members') }}</th>
              <th class="px-4 py-2.5 text-right font-medium">{{ t('orgs.table.plans') }}</th>
              <th class="px-4 py-2.5 font-medium">{{ t('orgs.table.status') }}</th>
              <th class="px-4 py-2.5 text-right font-medium"></th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="org in orgs"
              :key="org.id"
              class="border-b border-[var(--border)] last:border-b-0 hover:bg-[var(--accent)]/50"
            >
              <td class="px-4 py-2.5">
                <div class="font-medium text-[var(--foreground)]">{{ org.name }}</div>
                <div v-if="org.description" class="text-xs text-[var(--muted-foreground)]">
                  {{ org.description }}
                </div>
              </td>
              <td class="px-4 py-2.5 font-mono text-xs text-[var(--muted-foreground)]">
                {{ org.slug }}
              </td>
              <td class="px-4 py-2.5 text-right tabular-nums">{{ org.member_count }}</td>
              <td class="px-4 py-2.5 text-right tabular-nums">{{ org.plan_count }}</td>
              <td class="px-4 py-2.5">
                <NSwitch
                  :value="org.is_active"
                  size="small"
                  @update:value="(v) => toggleActive(org, v)"
                />
                <NTag v-if="!org.is_active" size="tiny" class="ml-2">
                  {{ t('orgs.statusInactive') }}
                </NTag>
              </td>
              <td class="px-4 py-2.5 text-right">
                <div class="flex justify-end gap-1">
                  <NButton size="tiny" quaternary @click="openOrgMembers(org)">
                    {{ t('orgs.manageMembers') }}
                  </NButton>
                  <NButton size="tiny" quaternary type="error" @click="confirmDelete(org)">
                    {{ t('common.action.delete') }}
                  </NButton>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-if="total > pageSize" class="mt-4 flex justify-end">
        <NPagination
          v-model:page="page"
          v-model:page-size="pageSize"
          :item-count="total"
          size="small"
          show-size-picker
          :page-sizes="[20, 50, 100, 200]"
        />
      </div>
    </div>

    <NModal v-model:show="showCreate" preset="card" :title="t('orgs.create')" class="max-w-md">
      <NForm @submit.prevent="handleCreate">
        <NFormItem :label="t('orgs.form.slug')">
          <NInput v-model:value="form.slug" :placeholder="t('orgs.form.slugPlaceholder')" />
        </NFormItem>
        <NFormItem :label="t('orgs.form.name')">
          <NInput v-model:value="form.name" :placeholder="t('orgs.form.namePlaceholder')" />
        </NFormItem>
        <NFormItem :label="t('orgs.form.description')">
          <NInput v-model:value="form.description" type="textarea" :rows="2" />
        </NFormItem>
        <div class="flex justify-end gap-2">
          <NButton @click="showCreate = false">{{ t('common.action.cancel') }}</NButton>
          <NButton type="primary" :loading="creating" attr-type="submit">
            {{ t('orgs.form.submit') }}
          </NButton>
        </div>
      </NForm>
    </NModal>
  </div>
</template>
