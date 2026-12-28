<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import {
  NButton,
  NDatePicker,
  NForm,
  NFormItem,
  NInput,
  NModal,
  NSelect,
  NSwitch,
  NTag,
  useDialog,
  useMessage,
} from 'naive-ui'
import PageHeader from '@/components/ui/PageHeader.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import LoadingState from '@/components/ui/LoadingState.vue'
import { api, ApiError, apiErrorText } from '@/api/client'
import type { OrgMemberList, PlanSummary, ProblemListSummary } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { orgPath } from '@/utils/orgRoute'

const router = useRouter()
const { t, d } = useI18n()
const auth = useAuthStore()
const message = useMessage()
const dialog = useDialog()

const orgId = computed(() => auth.currentOrgId)
const plans = ref<PlanSummary[]>([])
const loading = ref(false)

// Create plan modal
const showCreate = ref(false)
const creating = ref(false)
const availableLists = ref<ProblemListSummary[]>([])
const availableMembers = ref<{ label: string; value: number }[]>([])
const form = ref({
  title: '',
  description: '',
  list_ids: [] as number[],
  user_ids: [] as number[],
  start_ts: null as number | null,
  end_ts: null as number | null,
  hide_others_progress: false,
})

async function loadPlans() {
  if (!orgId.value) {
    plans.value = []
    return
  }
  loading.value = true
  try {
    plans.value = await api.get<PlanSummary[]>(`/orgs/${orgId.value}/plans`)
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('plans.loadFailed'))
  } finally {
    loading.value = false
  }
}

watch(orgId, loadPlans, { immediate: true })

async function openCreateModal() {
  if (!orgId.value) return
  try {
    const [lists, memberRes] = await Promise.all([
      api.get<ProblemListSummary[]>(`/problem-lists?org_id=${orgId.value}`),
      api.get<OrgMemberList>(`/orgs/${orgId.value}/members?status=active&page=1&page_size=200`),
    ])
    availableLists.value = lists
    availableMembers.value = memberRes.items.map((m) => ({
      label: `${m.display_name || m.nickname || m.sdut_username}${m.student_id ? ` (${m.student_id})` : ''}`,
      value: m.user_id,
    }))
    form.value = {
      title: '',
      description: '',
      list_ids: [],
      user_ids: [],
      start_ts: null,
      end_ts: null,
      hide_others_progress: false,
    }
    showCreate.value = true
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('plans.loadOptionsFailed'))
  }
}

async function handleCreate() {
  if (!orgId.value || !form.value.title.trim() || form.value.list_ids.length === 0) {
    message.warning(t('plans.create.validate'))
    return
  }
  creating.value = true
  try {
    const created = await api.post<{ id: number }>(`/orgs/${orgId.value}/plans`, {
      title: form.value.title.trim(),
      description: form.value.description.trim(),
      list_ids: form.value.list_ids,
      user_ids: form.value.user_ids,
      include_all_members: form.value.user_ids.length === 0,
      start_at: form.value.start_ts ? new Date(form.value.start_ts).toISOString() : null,
      end_at: form.value.end_ts ? new Date(form.value.end_ts).toISOString() : null,
      hide_others_progress: form.value.hide_others_progress,
    })
    showCreate.value = false
    message.success(t('plans.created'))
    router.push(orgPath(auth.currentOrgSlug, `plans/${created.id}`))
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('plans.createFailed'))
  } finally {
    creating.value = false
  }
}

function confirmDelete(plan: PlanSummary) {
  dialog.error({
    title: t('plans.delete.title', { title: plan.title }),
    content: t('plans.delete.content'),
    positiveText: t('plans.delete.confirm'),
    negativeText: t('plans.delete.cancel'),
    onPositiveClick: async () => {
      try {
        await api.delete(`/plans/${plan.id}`)
        await loadPlans()
        message.success(t('plans.deleted'))
      } catch (err) {
        message.error(err instanceof ApiError ? apiErrorText(err) : t('plans.deleteFailed'))
      }
    },
  })
}
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeader
      :title="t('plans.title')"
      :subtitle="
        auth.currentOrg
          ? t('plans.subtitle', { name: auth.currentOrg.name })
          : t('plans.noOrgSubtitle')
      "
    >
      <template #actions>
        <NButton
          v-if="orgId && auth.isCurrentOrgAdmin"
          type="primary"
          size="small"
          @click="openCreateModal"
        >
          {{ t('plans.create.button') }}
        </NButton>
      </template>
    </PageHeader>

    <div class="flex-1 overflow-y-auto px-6 py-5">
      <EmptyState
        v-if="!orgId"
        :title="t('plans.noOrg.title')"
        :description="t('plans.noOrg.description')"
      >
        <template #action>
          <NButton type="primary" size="small" @click="router.push('/join')">
            {{ t('plans.noOrg.action') }}
          </NButton>
        </template>
      </EmptyState>

      <LoadingState v-else-if="loading && plans.length === 0" />

      <EmptyState
        v-else-if="!loading && plans.length === 0"
        :title="t('plans.empty.title')"
        :description="t('plans.empty.description')"
      >
        <template v-if="auth.isCurrentOrgAdmin" #action>
          <NButton type="primary" size="small" @click="openCreateModal">
            {{ t('plans.create.button') }}
          </NButton>
        </template>
      </EmptyState>

      <div v-else class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <div
          v-for="p in plans"
          :key="p.id"
          class="flex flex-col justify-between rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-4 transition-colors hover:border-[var(--input)]"
        >
          <div>
            <div class="flex items-start justify-between gap-2">
              <RouterLink
                :to="orgPath(auth.currentOrgSlug, `plans/${p.id}`)"
                class="text-sm font-semibold text-[var(--foreground)] hover:underline"
              >
                {{ p.title }}
              </RouterLink>
              <NTag v-if="p.status === 'archived'" size="tiny">{{ t('plans.card.archived') }}</NTag>
            </div>
            <p v-if="p.description" class="mt-1 line-clamp-2 text-xs text-[var(--muted-foreground)]">
              {{ p.description }}
            </p>
            <div class="mt-3 flex flex-wrap gap-x-3 gap-y-1 text-xs tabular-nums text-[var(--muted-foreground)]">
              <span>{{ t('plans.card.problemCount', { n: p.problem_count }) }}</span>
              <span>{{ t('plans.card.memberCount', { n: p.member_count }) }}</span>
              <span v-if="p.end_at">
                {{ t('plans.card.dueDate', { date: d(new Date(p.end_at), 'date') }) }}
              </span>
            </div>

            <div class="mt-3 grid grid-cols-3 gap-2 rounded-[var(--radius-sm)] bg-[var(--sidebar)] px-3 py-2 text-xs tabular-nums">
              <div>
                <div class="text-[11px] text-[var(--muted-foreground)]">
                  {{ t('plans.card.solved') }}
                </div>
                <div class="font-medium text-[var(--foreground)]">{{ p.solved_pairs }}</div>
              </div>
              <div>
                <div class="text-[11px] text-[var(--muted-foreground)]">
                  {{ t('plans.card.submitted') }}
                </div>
                <div class="font-medium text-[var(--foreground)]">{{ p.submission_count }}</div>
              </div>
              <div>
                <div class="text-[11px] text-[var(--muted-foreground)]">
                  {{ t('plans.card.passRate') }}
                </div>
                <div class="font-medium text-[var(--foreground)]">{{ p.pass_rate }}%</div>
              </div>
            </div>
          </div>

          <div class="mt-4 flex items-center justify-between border-t border-[var(--border)] pt-3">
            <RouterLink
              :to="orgPath(auth.currentOrgSlug, `plans/${p.id}`)"
              class="text-xs font-medium text-[var(--foreground)] hover:underline"
            >
              {{ t('plans.card.openMatrix') }}
            </RouterLink>
            <NButton
              v-if="auth.isCurrentOrgAdmin"
              size="tiny"
              quaternary
              type="error"
              @click="confirmDelete(p)"
            >
              {{ t('plans.card.delete') }}
            </NButton>
          </div>
        </div>
      </div>
    </div>

    <NModal
      v-model:show="showCreate"
      preset="card"
      :title="t('plans.create.title')"
      class="max-w-lg"
    >
      <NForm @submit.prevent="handleCreate">
        <NFormItem :label="t('plans.create.nameLabel')">
          <NInput v-model:value="form.title" :placeholder="t('plans.create.namePlaceholder')" />
        </NFormItem>
        <NFormItem :label="t('plans.create.descriptionLabel')">
          <NInput v-model:value="form.description" type="textarea" :rows="2" />
        </NFormItem>
        <NFormItem :label="t('plans.create.listsLabel')">
          <NSelect
            v-model:value="form.list_ids"
            multiple
            filterable
            :placeholder="t('plans.create.listsPlaceholder')"
            :options="
              availableLists.map((l) => ({
                label: `${t('plans.create.listOption', {
                  title: l.title,
                  count: l.item_count,
                })}${l.org_id === null ? t('plans.create.listGlobalSuffix') : ''}`,
                value: l.id,
              }))
            "
          />
        </NFormItem>
        <NFormItem :label="t('plans.create.membersLabel')">
          <NSelect
            v-model:value="form.user_ids"
            multiple
            filterable
            max-tag-count="responsive"
            :placeholder="t('plans.create.membersPlaceholder')"
            :options="availableMembers"
          />
        </NFormItem>
        <div class="grid grid-cols-2 gap-3">
          <NFormItem :label="t('plans.create.startLabel')">
            <NDatePicker v-model:value="form.start_ts" type="datetime" clearable class="w-full" />
          </NFormItem>
          <NFormItem :label="t('plans.create.endLabel')">
            <NDatePicker v-model:value="form.end_ts" type="datetime" clearable class="w-full" />
          </NFormItem>
        </div>
        <NFormItem :label="t('plans.create.hideOthersLabel')">
          <NSwitch v-model:value="form.hide_others_progress" />
        </NFormItem>
        <div class="flex justify-end gap-2">
          <NButton @click="showCreate = false">{{ t('plans.cancel') }}</NButton>
          <NButton type="primary" :loading="creating" attr-type="submit">
            {{ t('plans.create.submit') }}
          </NButton>
        </div>
      </NForm>
    </NModal>
  </div>
</template>
