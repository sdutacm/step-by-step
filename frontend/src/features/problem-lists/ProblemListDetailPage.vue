<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { NButton, NInput, NModal, NSelect, NTag, useDialog, useMessage } from 'naive-ui'
import PageHeader from '@/components/ui/PageHeader.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import LoadingState from '@/components/ui/LoadingState.vue'
import { api, ApiError, apiErrorText } from '@/api/client'
import type { ProblemListDetail, ProblemListItem } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { orgPath } from '@/utils/orgRoute'
import { problemPath } from '@/utils/problemRoute'
import { setEntityTitle } from '@/utils/title'

const route = useRoute()
const router = useRouter()
const { t } = useI18n()
const auth = useAuthStore()
const message = useMessage()
const dialog = useDialog()

const listId = computed(() => Number(route.params.listId))
const detail = ref<ProblemListDetail | null>(null)
const loading = ref(true)
const specialtyFilter = ref<string | null>(null)
const search = ref('')

// Edit items modal
const showEdit = ref(false)
const savingItems = ref(false)
const editRows = ref<
  { source: string; problem_id: string; title: string; specialty: string; topic: string }[]
>([])

const canEdit = computed(() => {
  if (!detail.value) return false
  if (auth.user?.is_superadmin) return true
  if (detail.value.org_id === null) return false
  return detail.value.org_id === auth.currentOrgId && auth.isCurrentOrgAdmin
})

const specialtyOptions = computed(() => {
  const set = new Set((detail.value?.items ?? []).map((i) => i.specialty).filter(Boolean))
  return Array.from(set).map((s) => ({ label: s, value: s }))
})

const groupedItems = computed(() => {
  const items = (detail.value?.items ?? []).filter((item) => {
    if (specialtyFilter.value && item.specialty !== specialtyFilter.value) return false
    if (search.value.trim()) {
      const q = search.value.trim().toLowerCase()
      return (
        item.title.toLowerCase().includes(q) ||
        item.remote_problem_key.toLowerCase().includes(q) ||
        item.topic.toLowerCase().includes(q)
      )
    }
    return true
  })

  const groups: { specialty: string; items: ProblemListItem[] }[] = []
  const map = new Map<string, ProblemListItem[]>()
  for (const it of items) {
    const key = it.specialty || t('common.field.uncategorized')
    if (!map.has(key)) {
      map.set(key, [])
      groups.push({ specialty: key, items: map.get(key)! })
    }
    map.get(key)!.push(it)
  }
  return groups
})

async function loadDetail() {
  loading.value = true
  try {
    detail.value = await api.get<ProblemListDetail>(`/problem-lists/${listId.value}`)
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('lists.detail.message.loadFailed'))
  } finally {
    loading.value = false
  }
}

function openEditModal() {
  if (!detail.value) return
  editRows.value = detail.value.items.map((it) => ({
    source: it.source_label,
    problem_id: it.remote_problem_key.replace(/^practice:/, ''),
    title: it.title,
    specialty: it.specialty,
    topic: it.topic,
  }))
  showEdit.value = true
}

function addRow() {
  editRows.value.push({
    source: 'SDUTOJ',
    problem_id: '',
    title: '',
    specialty: '',
    topic: '',
  })
}

async function saveItems() {
  savingItems.value = true
  try {
    const valid = editRows.value.filter((r) => r.problem_id.trim())
    detail.value = await api.put<ProblemListDetail>(`/problem-lists/${listId.value}/items`, {
      items: valid,
    })
    showEdit.value = false
    message.success(t('lists.detail.message.saved'))
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('lists.detail.message.saveFailed'))
  } finally {
    savingItems.value = false
  }
}

function confirmDelete() {
  if (!detail.value) return
  dialog.error({
    title: t('lists.detail.message.deleteTitle', { title: detail.value.title }),
    content: t('lists.detail.message.deleteContent'),
    positiveText: t('lists.detail.message.deleteConfirm'),
    negativeText: t('common.action.cancel'),
    onPositiveClick: async () => {
      try {
        await api.delete(`/problem-lists/${listId.value}`)
        message.success(t('lists.detail.message.deleteDone'))
        router.push(orgPath(auth.currentOrgSlug, 'lists'))
      } catch (err) {
        message.error(
          err instanceof ApiError ? apiErrorText(err) : t('lists.detail.message.deleteFailed'),
        )
      }
    },
  })
}

onMounted(loadDetail)
watch(
  [() => route.fullPath, () => detail.value?.title],
  ([fullPath, title]) => {
    if (title) setEntityTitle(fullPath, title)
  },
)
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeader
      :title="detail?.title || t('lists.detail.title')"
      :subtitle="
        detail
          ? t('lists.detail.subtitle', { count: detail.items.length })
          : loading
            ? t('common.state.loading')
            : ''
      "
    >
      <template #actions>
        <NSelect
          v-model:value="specialtyFilter"
          size="small"
          clearable
          :consistent-menu-width="false"
          :placeholder="t('lists.detail.filterSpecialty')"
          class="w-44"
          :options="specialtyOptions"
        />
        <NInput
          v-model:value="search"
          size="small"
          clearable
          :placeholder="t('lists.detail.searchPlaceholder')"
          class="w-48"
        />
        <NButton v-if="canEdit" size="small" @click="openEditModal">
          {{ t('lists.detail.edit') }}
        </NButton>
        <NButton v-if="canEdit && !detail?.is_builtin" size="small" quaternary type="error" @click="confirmDelete">
          {{ t('lists.detail.delete') }}
        </NButton>
      </template>
    </PageHeader>

    <div class="flex-1 space-y-5 overflow-y-auto px-6 py-4">
      <LoadingState v-if="loading && !detail" />

      <EmptyState
        v-else-if="!loading && groupedItems.length === 0"
        :title="t('lists.detail.empty.title')"
        :description="t('lists.detail.empty.description')"
      />

      <section
        v-for="group in groupedItems"
        :key="group.specialty"
        class="overflow-hidden rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)]"
      >
        <div
          class="flex items-center justify-between border-b border-[var(--border)] bg-[var(--sidebar)] px-4 py-2"
        >
          <span class="text-xs font-semibold text-[var(--foreground)]">{{ group.specialty }}</span>
          <span class="text-xs tabular-nums text-[var(--muted-foreground)]">
            {{ t('lists.detail.groupCount', { n: group.items.length }) }}
          </span>
        </div>
        <table class="w-full border-collapse text-left text-[13px]">
          <tbody>
            <tr
              v-for="item in group.items"
              :key="item.id"
              class="border-b border-[var(--border)] last:border-b-0 hover:bg-[var(--accent)]/40"
            >
              <td class="w-28 px-4 py-2 text-xs text-[var(--muted-foreground)]">
                {{ item.topic || '—' }}
              </td>
              <td class="w-24 px-2 py-2">
                <NTag size="tiny">{{ item.source_label }}</NTag>
              </td>
              <td class="w-28 px-2 py-2 font-mono text-xs tabular-nums text-[var(--muted-foreground)]">
                {{ item.remote_problem_key.replace(/^practice:/, '') }}
              </td>
              <td class="px-2 py-2">
                <RouterLink
                  :to="problemPath(item.source_label, item.remote_problem_key)"
                  class="font-medium text-[var(--foreground)] hover:underline"
                >
                  {{ item.title }}
                </RouterLink>
              </td>
              <td class="w-24 px-4 py-2 text-right">
                <a
                  :href="item.source_url"
                  target="_blank"
                  rel="noopener noreferrer"
                  class="cursor-pointer text-xs text-[var(--muted-foreground)] hover:text-[var(--foreground)] hover:underline"
                >
                  {{ t('lists.detail.original') }}
                </a>
              </td>
            </tr>
          </tbody>
        </table>
      </section>
    </div>

    <NModal v-model:show="showEdit" preset="card" :title="t('lists.detail.editModal.title')" class="max-w-4xl">
      <div class="max-h-[60vh] space-y-2 overflow-y-auto pr-1">
        <div
          v-for="(row, idx) in editRows"
          :key="idx"
          class="grid grid-cols-12 items-center gap-2"
        >
          <NSelect
            v-model:value="row.source"
            size="small"
            class="col-span-2"
            :options="[
              { label: 'SDUTOJ', value: 'SDUTOJ' },
              { label: 'OpenJudge', value: 'OpenJudge' },
              { label: 'Codeforces', value: 'Codeforces' },
              { label: 'Gym', value: 'Gym' },
            ]"
          />
          <NInput
            v-model:value="row.problem_id"
            size="small"
            :placeholder="t('lists.detail.editModal.idPlaceholder')"
            class="col-span-2"
          />
          <NInput
            v-model:value="row.title"
            size="small"
            :placeholder="t('lists.detail.editModal.titlePlaceholder')"
            class="col-span-3"
          />
          <NInput
            v-model:value="row.specialty"
            size="small"
            :placeholder="t('lists.detail.editModal.specialtyPlaceholder')"
            class="col-span-2"
          />
          <NInput
            v-model:value="row.topic"
            size="small"
            :placeholder="t('lists.detail.editModal.topicPlaceholder')"
            class="col-span-2"
          />
          <NButton
            size="tiny"
            quaternary
            type="error"
            class="col-span-1"
            @click="editRows.splice(idx, 1)"
          >
            {{ t('lists.detail.editModal.removeRow') }}
          </NButton>
        </div>
      </div>
      <div class="mt-4 flex items-center justify-between">
        <NButton size="small" @click="addRow">{{ t('lists.detail.editModal.addRow') }}</NButton>
        <div class="flex gap-2">
          <NButton size="small" @click="showEdit = false">{{ t('common.action.cancel') }}</NButton>
          <NButton size="small" type="primary" :loading="savingItems" @click="saveItems">
            {{ t('lists.detail.editModal.save') }}
          </NButton>
        </div>
      </div>
    </NModal>
  </div>
</template>
