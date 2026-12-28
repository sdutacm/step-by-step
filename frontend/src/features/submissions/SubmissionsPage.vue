<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  NButton,
  NDrawer,
  NDrawerContent,
  NIcon,
  NInput,
  NSelect,
  NSwitch,
  NTag,
  useMessage,
} from 'naive-ui'
import { ChevronLeft, ChevronRight, Copy, ExternalLink, RefreshCw } from 'lucide-vue-next'
import PageHeader from '@/components/ui/PageHeader.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import LoadingState from '@/components/ui/LoadingState.vue'
import { api, ApiError, apiErrorText } from '@/api/client'
import type { SubmissionFeedItem, SubmissionFeedResponse, SubmissionItem } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { problemPath } from '@/utils/problemRoute'
import { normalizeLanguage } from '@/utils/language'

const { t, d } = useI18n()
const auth = useAuthStore()
const message = useMessage()

const items = ref<SubmissionFeedItem[]>([])
const cursorStack = ref<(string | null)[]>([null])
const currentPage = ref(1)
const nextCursor = ref<string | null>(null)
const hasMore = ref(false)
const pageSize = ref(30)
const loading = ref(false)
const scrollContainer = ref<HTMLElement | null>(null)

// Filters
const onlyMine = ref(false)
const platformFilter = ref<string | null>(null)
const verdictFilter = ref<string | null>(null)
const sourceFilter = ref<string | null>(null)
const search = ref('')

// Code detail drawer
const drawerOpen = ref(false)
const drawerLoading = ref(false)
const drawerMeta = ref<SubmissionFeedItem | null>(null)
const drawerDetail = ref<SubmissionItem | null>(null)

const pageSizeOptions = computed(() =>
  [20, 30, 50, 100].map((n) => ({
    label: t('submissions.pagination.perPage', { n }),
    value: n,
  })),
)

const subtitle = computed(() => {
  const scope = onlyMine.value
    ? t('submissions.scope.mine')
    : auth.currentOrg
      ? t('submissions.scope.org', { name: auth.currentOrg.name })
      : t('submissions.scope.all')
  return t('submissions.subtitle', { scope, page: currentPage.value })
})

function verdictTagType(verdict: string): 'success' | 'warning' | 'error' | 'default' {
  if (verdict === 'AC') return 'success'
  if (verdict === 'PENDING' || verdict === 'JUDGING') return 'warning'
  if (verdict === 'UNKNOWN') return 'default'
  return 'error'
}

function shortProblemKey(key: string) {
  return key.replace(/^practice:/, '')
}

async function loadFeed(cursor: string | null = cursorStack.value[currentPage.value - 1] ?? null) {
  loading.value = true
  try {
    const params = new URLSearchParams({
      page_size: String(pageSize.value),
      only_mine: String(onlyMine.value),
    })
    if (cursor) {
      params.set('cursor', cursor)
    }
    if (auth.currentOrgId && !onlyMine.value) {
      params.set('org_id', String(auth.currentOrgId))
    }
    if (platformFilter.value) params.set('platform', platformFilter.value)
    if (verdictFilter.value) params.set('verdict', verdictFilter.value)
    if (sourceFilter.value) params.set('source', sourceFilter.value)
    if (search.value.trim()) params.set('search', search.value.trim())

    const res = await api.get<SubmissionFeedResponse>(`/submissions/feed?${params}`)
    items.value = res.items
    nextCursor.value = res.next_cursor
    hasMore.value = res.has_more
    scrollContainer.value?.scrollTo({ top: 0 })
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('submissions.message.loadFailed'))
  } finally {
    loading.value = false
  }
}

function resetAndLoad() {
  cursorStack.value = [null]
  currentPage.value = 1
  nextCursor.value = null
  hasMore.value = false
  void loadFeed(null)
}

function goFirstPage() {
  if (currentPage.value === 1) return
  resetAndLoad()
}

function goPrevPage() {
  if (currentPage.value <= 1) return
  currentPage.value -= 1
  void loadFeed(cursorStack.value[currentPage.value - 1] ?? null)
}

function goNextPage() {
  if (!hasMore.value || !nextCursor.value) return
  cursorStack.value = [...cursorStack.value.slice(0, currentPage.value), nextCursor.value]
  currentPage.value += 1
  void loadFeed(nextCursor.value)
}

watch(
  [() => auth.currentOrgId, onlyMine, platformFilter, verdictFilter, sourceFilter, pageSize],
  resetAndLoad,
  { immediate: true },
)

async function openCodeDrawer(item: SubmissionFeedItem) {
  drawerMeta.value = item
  drawerDetail.value = null
  drawerOpen.value = true
  drawerLoading.value = true
  try {
    drawerDetail.value = await api.get<SubmissionItem>(`/submissions/${item.id}`)
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('submissions.message.codeLoadFailed'))
  } finally {
    drawerLoading.value = false
  }
}

async function copyCode(code: string) {
  await navigator.clipboard.writeText(code)
  message.success(t('submissions.message.copiedCode'))
}
</script>

<template>
  <div class="flex h-full flex-col overflow-hidden">
    <PageHeader :title="t('submissions.title')" :subtitle="subtitle">
      <template #actions>
        <label class="flex shrink-0 items-center gap-1.5 whitespace-nowrap text-xs text-[var(--foreground)]">
          <NSwitch v-model:value="onlyMine" size="small" />
          <span class="whitespace-nowrap">{{ t('submissions.filter.onlyMine') }}</span>
        </label>
        <NSelect
          v-model:value="platformFilter"
          size="small"
          clearable
          :consistent-menu-width="false"
          :placeholder="t('submissions.filter.platform')"
          class="!w-24 shrink-0"
          :options="[
            { label: 'SDUTOJ', value: 'sdut' },
            { label: 'OpenJudge', value: 'openjudge' },
            { label: 'Codeforces', value: 'codeforces' },
          ]"
        />
        <NSelect
          v-model:value="verdictFilter"
          size="small"
          clearable
          :consistent-menu-width="false"
          :placeholder="t('submissions.filter.verdict')"
          class="!w-22 shrink-0"
          :options="[
            { label: 'AC', value: 'AC' },
            { label: 'WA', value: 'WA' },
            { label: 'TLE', value: 'TLE' },
            { label: 'MLE', value: 'MLE' },
            { label: 'RE', value: 'RE' },
            { label: 'CE', value: 'CE' },
            { label: 'PENDING', value: 'PENDING' },
          ]"
        />
        <NSelect
          v-model:value="sourceFilter"
          size="small"
          clearable
          :consistent-menu-width="false"
          :placeholder="t('submissions.filter.source')"
          class="!w-22 shrink-0"
          :options="[
            { label: t('submissions.filter.sourceSite'), value: 'site' },
            { label: t('submissions.filter.sourceRemote'), value: 'remote_sync' },
          ]"
        />
        <NInput
          v-model:value="search"
          size="small"
          clearable
          :placeholder="t('submissions.filter.searchPlaceholder')"
          class="!w-36 shrink-0"
          @keyup.enter="resetAndLoad"
          @clear="resetAndLoad"
        />
        <NButton size="small" quaternary :loading="loading" @click="loadFeed()">
          <template #icon><NIcon :size="14"><RefreshCw /></NIcon></template>
        </NButton>
      </template>
    </PageHeader>

    <div ref="scrollContainer" class="flex-1 overflow-y-auto px-6 py-4">
      <LoadingState v-if="loading && items.length === 0" />

      <EmptyState
        v-else-if="!loading && items.length === 0"
        :title="t('submissions.empty.title')"
        :description="t('submissions.empty.description')"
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
              <th class="px-4 py-2 font-medium">{{ t('submissions.table.time') }}</th>
              <th class="px-3 py-2 font-medium">{{ t('submissions.table.member') }}</th>
              <th class="px-3 py-2 font-medium">{{ t('submissions.table.problem') }}</th>
              <th class="px-3 py-2 font-medium">{{ t('submissions.table.verdict') }}</th>
              <th class="px-3 py-2 font-medium">{{ t('submissions.table.language') }}</th>
              <th class="px-3 py-2 text-right font-medium">
                {{ t('submissions.table.timeMemory') }}
              </th>
              <th class="px-3 py-2 font-medium">{{ t('submissions.table.source') }}</th>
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
                {{ d(new Date(item.submitted_at), 'datetime') }}
              </td>
              <td class="px-3 py-2">
                <RouterLink
                  :to="`/users/${encodeURIComponent(item.sdut_username)}`"
                  class="font-medium text-[var(--foreground)] hover:underline"
                >
                  {{ item.display_name }}
                </RouterLink>
                <div class="text-[11px] tabular-nums text-[var(--muted-foreground)]">
                  {{ item.student_id || item.sdut_username }}
                </div>
              </td>
              <td class="max-w-xs px-3 py-2">
                <div class="flex items-center gap-1.5">
                  <NTag size="tiny">{{ item.source_label }}</NTag>
                  <RouterLink
                    :to="problemPath(item.source_label, item.remote_problem_key)"
                    class="truncate font-medium text-[var(--foreground)] hover:underline"
                  >
                    <span class="mr-1 font-mono text-xs text-[var(--muted-foreground)]">
                      {{ shortProblemKey(item.remote_problem_key) }}
                    </span>
                    {{ item.problem_title }}
                  </RouterLink>
                </div>
              </td>
              <td class="px-3 py-2">
                <NTag size="tiny" :type="verdictTagType(item.verdict)">
                  {{ item.verdict }}
                </NTag>
              </td>
              <td
                class="px-3 py-2 text-xs text-[var(--muted-foreground)]"
                :title="item.language || undefined"
              >
                {{ normalizeLanguage(item.language) }}
              </td>
              <td class="whitespace-nowrap px-3 py-2 text-right text-xs tabular-nums text-[var(--muted-foreground)]">
                <span v-if="item.time_ms !== null">{{ item.time_ms }} ms</span>
                <span v-else>—</span>
                <span class="mx-1">/</span>
                <span v-if="item.memory_kb !== null">{{ item.memory_kb }} KB</span>
                <span v-else>—</span>
              </td>
              <td class="px-3 py-2 text-xs text-[var(--muted-foreground)]">
                {{ item.source === 'site' ? t('submissions.table.sourceSite') : t('submissions.table.sourceRemote') }}
              </td>
              <td class="whitespace-nowrap px-4 py-2 text-right">
                <div class="flex items-center justify-end gap-2">
                  <NButton
                    v-if="item.can_view_code"
                    size="tiny"
                    quaternary
                    @click="openCodeDrawer(item)"
                  >
                    {{ t('submissions.table.code') }}
                  </NButton>
                  <a
                    v-if="item.remote_url"
                    :href="item.remote_url"
                    target="_blank"
                    rel="noopener noreferrer"
                    class="inline-flex cursor-pointer items-center text-[var(--muted-foreground)] hover:text-[var(--foreground)]"
                    :title="t('submissions.table.viewRemote')"
                  >
                    <NIcon :size="13"><ExternalLink /></NIcon>
                  </a>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div
        v-if="currentPage > 1 || hasMore || items.length > 0"
        class="mt-4 flex flex-wrap items-center justify-end gap-2"
      >
        <NSelect
          v-model:value="pageSize"
          size="small"
          :consistent-menu-width="false"
          class="!w-28"
          :options="pageSizeOptions"
        />
        <NButton
          size="small"
          :disabled="currentPage === 1 || loading"
          @click="goFirstPage"
        >
          {{ t('submissions.pagination.first') }}
        </NButton>
        <NButton
          size="small"
          :disabled="currentPage === 1 || loading"
          @click="goPrevPage"
        >
          <template #icon><NIcon :size="14"><ChevronLeft /></NIcon></template>
          {{ t('submissions.pagination.prev') }}
        </NButton>
        <span class="px-2 text-xs tabular-nums text-[var(--muted-foreground)]">
          {{ t('submissions.pagination.pageIndicator', { page: currentPage }) }}
        </span>
        <NButton
          size="small"
          :disabled="!hasMore || loading"
          @click="goNextPage"
        >
          {{ t('submissions.pagination.next') }}
          <template #icon><NIcon :size="14"><ChevronRight /></NIcon></template>
        </NButton>
      </div>
    </div>

    <!-- Code Detail Drawer -->
    <NDrawer v-model:show="drawerOpen" :width="520" placement="right">
      <NDrawerContent
        v-if="drawerMeta"
        :title="t('submissions.drawer.title', { name: drawerMeta.display_name, problem: drawerMeta.problem_title })"
        closable
      >
        <div v-if="drawerLoading" class="py-10 text-center text-xs text-[var(--muted-foreground)]">
          {{ t('submissions.drawer.loading') }}
        </div>
        <template v-else-if="drawerDetail">
          <div class="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border)] pb-3 text-xs">
            <div class="flex items-center gap-2">
              <NTag size="tiny" :type="verdictTagType(drawerDetail.verdict)">
                {{ drawerDetail.verdict }}
              </NTag>
              <span
                class="text-[var(--muted-foreground)]"
                :title="drawerDetail.language || undefined"
              >
                {{ normalizeLanguage(drawerDetail.language) }}
              </span>
              <span v-if="drawerDetail.time_ms !== null" class="tabular-nums text-[var(--muted-foreground)]">
                {{ drawerDetail.time_ms }} ms
              </span>
              <span v-if="drawerDetail.memory_kb !== null" class="tabular-nums text-[var(--muted-foreground)]">
                {{ drawerDetail.memory_kb }} KB
              </span>
            </div>
            <NButton
              v-if="drawerDetail.code"
              size="tiny"
              quaternary
              @click="copyCode(drawerDetail.code)"
            >
              <template #icon><NIcon :size="12"><Copy /></NIcon></template>
              {{ t('submissions.drawer.copyCode') }}
            </NButton>
          </div>

          <pre
            v-if="drawerDetail.code"
            class="max-h-[65vh] overflow-auto rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--muted)] p-3 font-mono text-xs leading-relaxed"
          >{{ drawerDetail.code }}</pre>
          <p v-else class="text-xs text-[var(--muted-foreground)]">
            {{ t('submissions.drawer.noCode') }}
          </p>

          <pre
            v-if="drawerDetail.compile_info"
            class="mt-3 max-h-40 overflow-auto rounded-[var(--radius-sm)] border border-[var(--destructive-border)] bg-[var(--destructive-subtle)] p-2.5 font-mono text-xs text-[var(--destructive)]"
          >{{ drawerDetail.compile_info }}</pre>
        </template>
      </NDrawerContent>
    </NDrawer>
  </div>
</template>
