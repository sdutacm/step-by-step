<script setup lang="ts">
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  NButton,
  NDrawer,
  NDrawerContent,
  NIcon,
  NInput,
  NPagination,
  NSelect,
  NTag,
  useDialog,
  useMessage,
} from 'naive-ui'
import { RefreshCw } from 'lucide-vue-next'
import PageHeader from '@/components/ui/PageHeader.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import LoadingState from '@/components/ui/LoadingState.vue'
import { api, apiErrorText, ApiError } from '@/api/client'
import type { ScrapeLogItem, ScrapeLogListResponse } from '@/api/types'

const { t, d } = useI18n()
const message = useMessage()
const dialog = useDialog()

const items = ref<ScrapeLogItem[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(30)
const loading = ref(false)

const categoryFilter = ref<string | null>(null)
const platformFilter = ref<string | null>(null)
const statusFilter = ref<string | null>(null)
const search = ref('')

const drawerOpen = ref(false)
const activeLog = ref<ScrapeLogItem | null>(null)

function categoryLabel(cat: string) {
  switch (cat) {
    case 'problem_fetch':
    case 'remote_submit':
    case 'submission_sync':
    case 'plan_sync':
    case 'steps_sync':
      return t(`admin.category.${cat}`)
    default:
      return cat
  }
}

async function loadLogs() {
  loading.value = true
  try {
    const params = new URLSearchParams({
      page: String(page.value),
      page_size: String(pageSize.value),
    })
    if (categoryFilter.value) params.set('category', categoryFilter.value)
    if (platformFilter.value) params.set('platform', platformFilter.value)
    if (statusFilter.value) params.set('status', statusFilter.value)
    if (search.value.trim()) params.set('search', search.value.trim())

    const res = await api.get<ScrapeLogListResponse>(`/admin/scrape-logs?${params}`)
    items.value = res.items
    total.value = res.total
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('admin.loadFailed'))
  } finally {
    loading.value = false
  }
}

watch(
  [categoryFilter, platformFilter, statusFilter],
  () => {
    page.value = 1
    loadLogs()
  },
  { immediate: true },
)

watch([page, pageSize], loadLogs)

function openDetail(item: ScrapeLogItem) {
  activeLog.value = item
  drawerOpen.value = true
}

function confirmClearOld() {
  dialog.warning({
    title: t('admin.clear.title'),
    content: t('admin.clear.content'),
    positiveText: t('admin.clear.confirm'),
    negativeText: t('admin.clear.cancel'),
    onPositiveClick: async () => {
      try {
        const res = await api.delete<{ deleted_count: number }>(
          '/admin/scrape-logs?older_than_days=30',
        )
        message.success(t('admin.clear.done', { n: res.deleted_count }))
        await loadLogs()
      } catch (err) {
        message.error(err instanceof ApiError ? apiErrorText(err) : t('admin.clear.failed'))
      }
    },
  })
}
</script>

<template>
  <div class="flex h-full flex-col overflow-hidden">
    <PageHeader :title="t('admin.title')" :subtitle="t('admin.subtitle', { n: total })">
      <template #actions>
        <NSelect
          v-model:value="categoryFilter"
          size="small"
          clearable
          :consistent-menu-width="false"
          :placeholder="t('admin.filter.category')"
          class="!w-24 shrink-0"
          :options="[
            { label: t('admin.category.problem_fetch'), value: 'problem_fetch' },
            { label: t('admin.category.remote_submit'), value: 'remote_submit' },
            { label: t('admin.category.submission_sync'), value: 'submission_sync' },
            { label: t('admin.category.plan_sync'), value: 'plan_sync' },
            { label: t('admin.category.steps_sync'), value: 'steps_sync' },
          ]"
        />
        <NSelect
          v-model:value="platformFilter"
          size="small"
          clearable
          :consistent-menu-width="false"
          :placeholder="t('admin.filter.platform')"
          class="!w-24 shrink-0"
          :options="[
            { label: 'SDUTOJ', value: 'sdut' },
            { label: 'OpenJudge', value: 'openjudge' },
            { label: 'Codeforces', value: 'codeforces' },
            { label: t('admin.platform.all'), value: 'all' },
            { label: t('admin.platform.local'), value: 'local' },
          ]"
        />
        <NSelect
          v-model:value="statusFilter"
          size="small"
          clearable
          :consistent-menu-width="false"
          :placeholder="t('admin.filter.status')"
          class="!w-20 shrink-0"
          :options="[
            { label: t('admin.status.success'), value: 'success' },
            { label: t('admin.status.failed'), value: 'failed' },
          ]"
        />
        <NInput
          v-model:value="search"
          size="small"
          clearable
          :placeholder="t('admin.filter.search')"
          class="!w-40 shrink-0"
          @keyup.enter="
            () => {
              page = 1
              loadLogs()
            }
          "
          @clear="
            () => {
              page = 1
              loadLogs()
            }
          "
        />
        <NButton size="small" quaternary @click="confirmClearOld">
          {{ t('admin.action.clearOld') }}
        </NButton>
        <NButton size="small" quaternary :loading="loading" @click="loadLogs">
          <template #icon><NIcon :size="14"><RefreshCw /></NIcon></template>
        </NButton>
      </template>
    </PageHeader>

    <div class="flex-1 overflow-y-auto px-6 py-4">
      <LoadingState v-if="loading && items.length === 0" />

      <EmptyState
        v-else-if="!loading && items.length === 0"
        :title="t('admin.empty.title')"
        :description="t('admin.empty.description')"
      />

      <div
        v-else
        class="overflow-hidden rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)]"
      >
        <table class="w-full border-collapse text-left text-[13px]">
          <thead>
            <tr
              class="border-b border-[var(--border)] bg-[var(--sidebar)] text-xs text-[var(--muted-foreground)]"
            >
              <th class="px-4 py-2 font-medium">{{ t('admin.table.time') }}</th>
              <th class="px-3 py-2 font-medium">{{ t('admin.table.type') }}</th>
              <th class="px-3 py-2 font-medium">{{ t('admin.table.platform') }}</th>
              <th class="px-3 py-2 font-medium">{{ t('admin.table.target') }}</th>
              <th class="px-3 py-2 font-medium">{{ t('admin.table.status') }}</th>
              <th class="px-3 py-2 text-right font-medium">{{ t('admin.table.duration') }}</th>
              <th class="px-3 py-2 font-medium">{{ t('admin.table.user') }}</th>
              <th class="px-3 py-2 font-medium">{{ t('admin.table.summary') }}</th>
              <th class="px-4 py-2 text-right font-medium"></th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="item in items"
              :key="item.id"
              class="border-b border-[var(--border)] last:border-b-0 hover:bg-[var(--accent)]/40"
            >
              <td class="whitespace-nowrap px-4 py-2 text-xs tabular-nums text-[var(--muted-foreground)]">
                {{ d(new Date(item.created_at), 'datetime') }}
              </td>
              <td class="whitespace-nowrap px-3 py-2">
                <NTag size="tiny">{{ categoryLabel(item.category) }}</NTag>
              </td>
              <td class="whitespace-nowrap px-3 py-2 font-mono text-xs text-[var(--muted-foreground)]">
                {{ item.platform }}
              </td>
              <td class="max-w-[180px] truncate px-3 py-2 font-mono text-xs text-[var(--foreground)]">
                {{ item.target || '—' }}
              </td>
              <td class="whitespace-nowrap px-3 py-2">
                <NTag size="tiny" :type="item.status === 'success' ? 'success' : 'error'">
                  {{ t(item.status === 'success' ? 'admin.status.success' : 'admin.status.failed') }}
                </NTag>
              </td>
              <td class="whitespace-nowrap px-3 py-2 text-right text-xs tabular-nums text-[var(--muted-foreground)]">
                {{ item.duration_ms !== null ? `${item.duration_ms} ms` : '—' }}
              </td>
              <td class="whitespace-nowrap px-3 py-2 font-mono text-xs text-[var(--muted-foreground)]">
                {{ item.sdut_username || 'system' }}
              </td>
              <td class="max-w-md truncate px-3 py-2 text-xs text-[var(--foreground)]">
                {{ item.summary || item.error || '—' }}
              </td>
              <td class="whitespace-nowrap px-4 py-2 text-right">
                <NButton size="tiny" quaternary @click="openDetail(item)">
                  {{ t('admin.action.detail') }}
                </NButton>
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
          :page-sizes="[20, 30, 50, 100]"
        />
      </div>
    </div>

    <NDrawer v-model:show="drawerOpen" :width="500" placement="right">
      <NDrawerContent
        v-if="activeLog"
        :title="`${categoryLabel(activeLog.category)} · ${activeLog.target}`"
        closable
      >
        <div class="space-y-4 text-xs">
          <div class="grid grid-cols-2 gap-2 rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--sidebar)] p-3">
            <div>
              <span class="text-[var(--muted-foreground)]">{{ t('admin.detail.status') }}</span>
              <NTag size="tiny" :type="activeLog.status === 'success' ? 'success' : 'error'">
                {{ t(activeLog.status === 'success' ? 'admin.status.success' : 'admin.status.failed') }}
              </NTag>
            </div>
            <div>
              <span class="text-[var(--muted-foreground)]">{{ t('admin.detail.platform') }}</span>
              <span class="font-mono">{{ activeLog.platform }}</span>
            </div>
            <div>
              <span class="text-[var(--muted-foreground)]">{{ t('admin.detail.duration') }}</span>
              <span class="tabular-nums">
                {{ activeLog.duration_ms !== null ? `${activeLog.duration_ms} ms` : '—' }}
              </span>
            </div>
            <div>
              <span class="text-[var(--muted-foreground)]">{{ t('admin.detail.user') }}</span>
              <span class="font-mono">{{ activeLog.sdut_username || 'system' }}</span>
            </div>
          </div>

          <div>
            <div class="mb-1 font-medium text-[var(--muted-foreground)]">
              {{ t('admin.detail.summary') }}
            </div>
            <p class="text-[var(--foreground)]">{{ activeLog.summary || '—' }}</p>
          </div>

          <div v-if="activeLog.error">
            <div class="mb-1 font-medium text-[var(--destructive)]">{{ t('admin.detail.error') }}</div>
            <pre
              class="max-h-56 overflow-auto whitespace-pre-wrap rounded-[var(--radius-sm)] border border-[var(--destructive-border)] bg-[var(--destructive-subtle)] p-2.5 font-mono text-[11px] text-[var(--destructive)]"
            >{{ activeLog.error }}</pre>
          </div>

          <div v-if="activeLog.detail_json">
            <div class="mb-1 font-medium text-[var(--muted-foreground)]">{{ t('admin.detail.json') }}</div>
            <pre
              class="max-h-72 overflow-auto rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--muted)] p-2.5 font-mono text-[11px]"
            >{{ JSON.stringify(activeLog.detail_json, null, 2) }}</pre>
          </div>
        </div>
      </NDrawerContent>
    </NDrawer>
  </div>
</template>
