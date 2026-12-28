<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import {
  NButton,
  NDrawer,
  NDrawerContent,
  NDropdown,
  NIcon,
  NInput,
  NSelect,
  NTag,
  NTooltip,
  useMessage,
} from 'naive-ui'
import {
  Check,
  ChevronDown,
  ChevronRight,
  Clock,
  Copy,
  MoreHorizontal,
  RefreshCw,
  X,
} from 'lucide-vue-next'
import EmptyState from '@/components/ui/EmptyState.vue'
import LoadingState from '@/components/ui/LoadingState.vue'
import { api, ApiError, apiErrorText } from '@/api/client'
import type {
  MatrixCell,
  MatrixMemberRow,
  MatrixProblemColumn,
  PlanMatrix,
  SubmissionItem,
} from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { problemPath } from '@/utils/problemRoute'
import { normalizeLanguage } from '@/utils/language'

const route = useRoute()
const router = useRouter()
const { t, d } = useI18n()
const auth = useAuthStore()
const message = useMessage()

const planId = computed(() => Number(route.params.planId))
const matrix = ref<PlanMatrix | null>(null)
const loading = ref(true)
const syncing = ref(false)

// Controls
const transposed = ref(false)
const listFilter = ref<number | null>(null)
const specialtyFilter = ref<string | null>(null)
const memberSearch = ref('')
const sortBy = ref<'solved' | 'on_time' | 'student_id'>('solved')
const collapsedGroups = ref<Set<string>>(new Set())

// Cell detail drawer
const drawerOpen = ref(false)
const drawerLoading = ref(false)
const drawerTarget = ref<{ member: MatrixMemberRow; problem: MatrixProblemColumn } | null>(null)
const drawerSubmissions = ref<SubmissionItem[]>([])
const expandedSubId = ref<number | null>(null)

const isAdmin = computed(() => auth.isCurrentOrgAdmin)

const listOptions = computed(() => {
  const seen = new Map<number, string>()
  for (const p of matrix.value?.problems ?? []) {
    if (!seen.has(p.list_id)) seen.set(p.list_id, p.list_title)
  }
  return Array.from(seen.entries()).map(([value, label]) => ({ label, value }))
})

const specialtyOptions = computed(() => {
  const set = new Set<string>()
  for (const p of matrix.value?.problems ?? []) {
    if (listFilter.value && p.list_id !== listFilter.value) continue
    if (p.specialty) set.add(p.specialty)
  }
  return Array.from(set).map((s) => ({ label: s, value: s }))
})

const filteredProblems = computed(() =>
  (matrix.value?.problems ?? []).filter((p) => {
    if (listFilter.value && p.list_id !== listFilter.value) return false
    if (specialtyFilter.value && p.specialty !== specialtyFilter.value) return false
    return true
  }),
)

interface TopicGroup {
  key: string
  label: string
  problems: MatrixProblemColumn[]
}

interface SpecialtyGroup {
  key: string
  label: string
  problems: MatrixProblemColumn[]
  topicGroups: TopicGroup[]
  collapsed: boolean
}

const specialtyGroups = computed<SpecialtyGroup[]>(() => {
  const groups: SpecialtyGroup[] = []
  const map = new Map<string, SpecialtyGroup>()
  for (const p of filteredProblems.value) {
    const label = p.specialty || t('matrix.group.uncategorized')
    const key = `${p.list_id}:${label}`
    if (!map.has(key)) {
      const g: SpecialtyGroup = {
        key,
        label,
        problems: [],
        topicGroups: [],
        collapsed: collapsedGroups.value.has(key),
      }
      map.set(key, g)
      groups.push(g)
    }
    const group = map.get(key)!
    group.problems.push(p)

    const topicLabel = p.topic || t('matrix.group.otherTopic')
    const lastTopic = group.topicGroups[group.topicGroups.length - 1]
    if (lastTopic && lastTopic.label === topicLabel) {
      lastTopic.problems.push(p)
    } else {
      group.topicGroups.push({
        key: `${key}:${topicLabel}:${group.topicGroups.length}`,
        label: topicLabel,
        problems: [p],
      })
    }
  }
  return groups
})

const filteredMembers = computed(() => {
  const q = memberSearch.value.trim().toLowerCase()
  const base = (matrix.value?.members ?? []).filter((m) => {
    if (!q) return true
    return (
      m.display_name.toLowerCase().includes(q) ||
      m.student_id.toLowerCase().includes(q) ||
      m.sdut_username.toLowerCase().includes(q)
    )
  })
  return [...base].sort((a, b) => {
    if (sortBy.value === 'on_time') {
      return b.on_time_count - a.on_time_count || b.solved_count - a.solved_count
    }
    if (sortBy.value === 'student_id') {
      return (a.student_id || a.sdut_username).localeCompare(b.student_id || b.sdut_username)
    }
    return b.solved_count - a.solved_count || b.on_time_count - a.on_time_count
  })
})

// Exact total pixel width for table-fixed in transposed view so sticky left offsets never drift:
// specialty (112) + topic (96) + problem (208) + passRate (96) + members (80 each).
const transposedTableWidth = computed(() => 112 + 96 + 208 + 96 + filteredMembers.value.length * 80)

function getCell(userId: number, problemId: number): MatrixCell | undefined {
  return matrix.value?.cells[`${userId}:${problemId}`]
}

function groupSolvedForMember(userId: number, group: SpecialtyGroup): number {
  let count = 0
  for (const p of group.problems) {
    const c = getCell(userId, p.problem_id)
    if (c && (c.status === 'ac_on_time' || c.status === 'ac_late')) count++
  }
  return count
}

function toggleGroup(key: string) {
  const next = new Set(collapsedGroups.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  collapsedGroups.value = next
}

function shortProblemKey(key: string) {
  return key.replace(/^practice:/, '')
}

function passRateText(solved: number, total: number) {
  if (total <= 0) return '0%'
  return `${Math.round((solved * 100) / total)}%`
}

async function loadMatrix() {
  loading.value = true
  try {
    matrix.value = await api.get<PlanMatrix>(`/plans/${planId.value}/matrix`)
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('matrix.loadFailed'))
  } finally {
    loading.value = false
  }
}

async function handleSyncPlan() {
  syncing.value = true
  try {
    const res = await api.post<{ synced_users: number; synced_submissions: number }>(
      `/plans/${planId.value}/sync`,
    )
    message.success(
      t('matrix.syncDone', { users: res.synced_users, records: res.synced_submissions }),
    )
    await loadMatrix()
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('matrix.syncFailed'))
  } finally {
    syncing.value = false
  }
}

function triggerExport(format: 'csv' | 'xlsx') {
  const url = `/api/v1/plans/${planId.value}/export?format=${format}&transpose=${transposed.value}`
  window.open(url, '_blank')
}

const moreMenuOptions = computed(() => {
  const opts: { label: string; key: string }[] = [
    { label: t('matrix.menu.collapseAll'), key: 'collapse-all' },
    { label: t('matrix.menu.expandAll'), key: 'expand-all' },
  ]
  if (isAdmin.value) {
    opts.push(
      { label: t('matrix.menu.exportCsv'), key: 'export-csv' },
      { label: t('matrix.menu.exportXlsx'), key: 'export-xlsx' },
    )
  }
  return opts
})

function handleMenuSelect(key: string) {
  if (key === 'collapse-all') {
    collapsedGroups.value = new Set(specialtyGroups.value.map((g) => g.key))
  } else if (key === 'expand-all') {
    collapsedGroups.value = new Set()
  } else if (key === 'export-csv') {
    triggerExport('csv')
  } else if (key === 'export-xlsx') {
    triggerExport('xlsx')
  }
}

async function openCellDrawer(member: MatrixMemberRow, problem: MatrixProblemColumn) {
  drawerTarget.value = { member, problem }
  drawerOpen.value = true
  drawerLoading.value = true
  expandedSubId.value = null
  try {
    drawerSubmissions.value = await api.get<SubmissionItem[]>(
      `/submissions?user_id=${member.user_id}&problem_id=${problem.problem_id}&limit=50`,
    )
  } catch (err) {
    drawerSubmissions.value = []
    message.error(
      err instanceof ApiError ? apiErrorText(err) : t('matrix.drawer.loadSubmissionsFailed'),
    )
  } finally {
    drawerLoading.value = false
  }
}

async function copyCode(code: string) {
  await navigator.clipboard.writeText(code)
  message.success(t('matrix.drawer.codeCopied'))
}

onMounted(loadMatrix)
</script>

<template>
  <div class="flex h-full flex-col overflow-hidden">
    <!-- Single-row restrained toolbar -->
    <header
      class="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border)] bg-[var(--background)] px-5 py-3"
    >
      <div class="min-w-0">
        <div class="flex items-center gap-2">
          <h1 class="truncate text-base font-semibold text-[var(--foreground)]">
            {{ matrix?.plan.title || t('matrix.title') }}
          </h1>
          <NTag v-if="matrix?.plan.end_at" size="tiny">
            {{ t('matrix.header.dueDate', { date: d(new Date(matrix.plan.end_at), 'date') }) }}
          </NTag>
          <NTag v-if="matrix?.plan.hide_others_progress" size="tiny" type="warning">
            {{ t('matrix.header.hiddenProgress') }}
          </NTag>
        </div>
        <p class="mt-0.5 text-xs tabular-nums text-[var(--muted-foreground)]">
          <template v-if="matrix">
            {{
              t('matrix.header.stats', {
                members: matrix.plan.total_member_count,
                problems: matrix.problems.length,
              })
            }}
            <span v-if="matrix.plan.last_synced_at">
              {{
                t('matrix.header.lastSync', {
                  time: d(new Date(matrix.plan.last_synced_at), 'datetime'),
                })
              }}
            </span>
          </template>
          <span v-else-if="loading">{{ t('common.state.loading') }}</span>
        </p>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <NSelect
          v-if="listOptions.length > 1"
          v-model:value="listFilter"
          size="small"
          clearable
          :consistent-menu-width="false"
          :placeholder="t('matrix.toolbar.listPlaceholder')"
          class="w-36"
          :options="listOptions"
        />
        <NSelect
          v-if="specialtyOptions.length > 0"
          v-model:value="specialtyFilter"
          size="small"
          clearable
          :consistent-menu-width="false"
          :placeholder="t('matrix.toolbar.specialtyPlaceholder')"
          class="w-36"
          :options="specialtyOptions"
        />
        <NInput
          v-model:value="memberSearch"
          size="small"
          clearable
          :placeholder="t('matrix.toolbar.memberPlaceholder')"
          class="w-36"
        />

        <!-- Segmented transpose toggle -->
        <div
          class="inline-flex rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--muted)] p-0.5 text-xs"
        >
          <button
            type="button"
            class="rounded-[var(--radius-inset)] px-2.5 py-1 font-medium transition-colors"
            :class="
              !transposed
                ? 'bg-[var(--background)] text-[var(--foreground)] shadow-xs'
                : 'text-[var(--muted-foreground)] hover:text-[var(--foreground)]'
            "
            @click="transposed = false"
          >
            {{ t('matrix.toolbar.byMember') }}
          </button>
          <button
            type="button"
            class="rounded-[var(--radius-inset)] px-2.5 py-1 font-medium transition-colors"
            :class="
              transposed
                ? 'bg-[var(--background)] text-[var(--foreground)] shadow-xs'
                : 'text-[var(--muted-foreground)] hover:text-[var(--foreground)]'
            "
            @click="transposed = true"
          >
            {{ t('matrix.toolbar.byProblem') }}
          </button>
        </div>

        <NButton
          v-if="isAdmin"
          size="small"
          :loading="syncing"
          @click="handleSyncPlan"
        >
          <template #icon>
            <NIcon :size="14"><RefreshCw /></NIcon>
          </template>
          {{ t('matrix.toolbar.sync') }}
        </NButton>

        <NDropdown :options="moreMenuOptions" @select="handleMenuSelect">
          <NButton size="small" quaternary>
            <template #icon>
              <NIcon :size="15"><MoreHorizontal /></NIcon>
            </template>
          </NButton>
        </NDropdown>
      </div>
    </header>

    <!-- Matrix Viewport -->
    <div class="relative flex-1 overflow-auto bg-[var(--background)]">
      <LoadingState v-if="loading && !matrix" />

      <EmptyState
        v-else-if="!loading && (!matrix || filteredProblems.length === 0)"
        :title="t('matrix.empty.title')"
        :description="t('matrix.empty.description')"
      />

      <!-- DEFAULT VIEW: Rows = Members, Cols = Problems -->
      <table
        v-else-if="!transposed && matrix"
        class="border-separate border-spacing-0 text-xs"
      >
        <thead>
          <!-- Level 1 Header: Specialty groups -->
          <tr class="h-[30px]">
            <th
              rowspan="3"
              class="sticky left-0 top-0 z-30 w-10 min-w-10 border-b border-r border-[var(--border)] bg-[var(--sidebar)] px-2 py-2 text-center font-medium text-[var(--muted-foreground)]"
            >
              #
            </th>
            <th
              rowspan="3"
              class="sticky left-10 top-0 z-30 w-40 min-w-40 border-b border-r border-[var(--border)] bg-[var(--sidebar)] px-3 py-2 text-left font-medium text-[var(--foreground)]"
            >
              <button
                type="button"
                class="hover:underline"
                @click="sortBy = 'student_id'"
              >
                {{ t('matrix.table.member') }}
              </button>
            </th>
            <th
              rowspan="3"
              class="sticky left-[200px] top-0 z-30 w-24 min-w-24 border-b border-r border-[var(--border)] bg-[var(--sidebar)] px-2.5 py-2 text-right font-medium text-[var(--foreground)]"
            >
              <button
                type="button"
                class="hover:underline"
                @click="sortBy = sortBy === 'solved' ? 'on_time' : 'solved'"
              >
                {{ sortBy === 'on_time' ? t('matrix.table.onTime') : t('matrix.table.solved') }}
              </button>
            </th>

            <template v-for="group in specialtyGroups" :key="group.key">
              <th
                :colspan="group.collapsed ? 1 : group.problems.length"
                class="sticky top-0 z-20 h-[30px] border-b border-r border-[var(--border)] bg-[var(--sidebar)] px-2 text-left font-medium text-[var(--foreground)]"
              >
                <button
                  type="button"
                  class="flex max-w-full items-center gap-1 truncate text-[11px] hover:text-[var(--primary)]"
                  @click="toggleGroup(group.key)"
                >
                  <NIcon :size="12">
                    <ChevronRight v-if="group.collapsed" />
                    <ChevronDown v-else />
                  </NIcon>
                  <span class="truncate">{{ group.label }}</span>
                  <span class="tabular-nums text-[var(--muted-foreground)]">
                    ({{ group.problems.length }})
                  </span>
                </button>
              </th>
            </template>
          </tr>

          <!-- Level 2 Header: Topic subgroups -->
          <tr class="h-[26px]">
            <template v-for="group in specialtyGroups" :key="`${group.key}-topic`">
              <th
                v-if="group.collapsed"
                rowspan="2"
                class="sticky top-[30px] z-20 w-16 min-w-16 border-b border-r border-[var(--border)] bg-[var(--sidebar)] px-1.5 text-center text-[11px] font-normal text-[var(--muted-foreground)]"
              >
                {{ t('matrix.table.subtotal') }}
              </th>
              <template v-else>
                <th
                  v-for="tg in group.topicGroups"
                  :key="tg.key"
                  :colspan="tg.problems.length"
                  class="sticky top-[30px] z-20 h-[26px] border-b border-r border-[var(--border)] bg-[var(--sidebar)] px-1.5 text-center text-[11px] font-normal text-[var(--muted-foreground)]"
                >
                  <div class="truncate" :title="tg.label">{{ tg.label }}</div>
                </th>
              </template>
            </template>
          </tr>

          <!-- Level 3 Header: Individual Problems -->
          <tr class="h-[28px]">
            <template v-for="group in specialtyGroups" :key="`${group.key}-sub`">
              <th
                v-for="p in group.collapsed ? [] : group.problems"
                :key="p.problem_id"
                class="sticky top-[56px] z-20 h-[28px] w-13 min-w-13 border-b border-r border-[var(--border)] bg-[var(--sidebar)] px-1 text-center font-mono text-[11px] font-medium"
              >
                <NTooltip trigger="hover">
                  <template #trigger>
                    <RouterLink
                      :to="problemPath(p.source_label, p.remote_problem_key)"
                      class="block truncate text-[var(--foreground)] hover:underline"
                    >
                      {{ shortProblemKey(p.remote_problem_key) }}
                    </RouterLink>
                  </template>
                  <div class="text-xs">
                    <div class="font-medium">{{ p.title }}</div>
                    <div class="opacity-75">
                      {{ p.source_label }} · {{ p.specialty }} / {{ p.topic || t('matrix.group.otherTopic') }}
                    </div>
                  </div>
                </NTooltip>
              </th>
            </template>
          </tr>
        </thead>

        <tbody>
          <tr
            v-for="(m, idx) in filteredMembers"
            :key="m.user_id"
            class="group h-8"
          >
            <td
              class="sticky left-0 z-10 border-b border-r border-[var(--border)] bg-[var(--background)] px-2 text-center tabular-nums text-[var(--muted-foreground)] group-hover:bg-[var(--accent)]"
            >
              {{ idx + 1 }}
            </td>
            <td
              class="sticky left-10 z-10 border-b border-r border-[var(--border)] bg-[var(--background)] px-3 group-hover:bg-[var(--accent)]"
            >
              <div class="flex items-baseline justify-between gap-2">
                <RouterLink
                  :to="`/users/${encodeURIComponent(m.sdut_username)}`"
                  class="truncate font-medium text-[var(--foreground)] hover:underline"
                >
                  {{ m.display_name }}
                </RouterLink>
                <span
                  v-if="m.student_id"
                  class="shrink-0 font-mono text-[11px] tabular-nums text-[var(--muted-foreground)]"
                >
                  {{ m.student_id }}
                </span>
              </div>
            </td>
            <td
              class="sticky left-[200px] z-10 border-b border-r border-[var(--border)] bg-[var(--background)] px-2.5 text-right tabular-nums group-hover:bg-[var(--accent)]"
            >
              <span class="font-medium text-[var(--foreground)]">{{ m.solved_count }}</span>
              <span class="text-[var(--muted-foreground)]">/{{ matrix.problems.length }}</span>
            </td>

            <template v-for="group in specialtyGroups" :key="`${m.user_id}-${group.key}`">
              <td
                v-if="group.collapsed"
                class="border-b border-r border-[var(--border)] bg-[var(--background)] px-1.5 text-center tabular-nums text-[var(--muted-foreground)]"
              >
                {{ groupSolvedForMember(m.user_id, group) }}/{{ group.problems.length }}
              </td>

              <td
                v-for="p in group.collapsed ? [] : group.problems"
                :key="p.problem_id"
                class="border-b border-r border-[var(--border)] p-0 text-center"
              >
                <button
                  type="button"
                  class="flex h-8 w-full items-center justify-center gap-0.5 tabular-nums transition-colors hover:brightness-95"
                  :class="
                    (() => {
                      const c = getCell(m.user_id, p.problem_id)
                      if (!c) return 'bg-transparent text-[var(--muted-foreground)]/40'
                      if (c.status === 'ac_on_time')
                        return 'bg-[var(--success-subtle)] text-[var(--success)] font-medium'
                      if (c.status === 'ac_late')
                        return 'bg-[var(--warning-subtle)] text-[var(--warning)] font-medium'
                      return 'bg-[var(--destructive-subtle)] text-[var(--destructive)]'
                    })()
                  "
                  @click="openCellDrawer(m, p)"
                >
                  <template v-if="getCell(m.user_id, p.problem_id)?.status === 'ac_on_time'">
                    <NIcon :size="13"><Check /></NIcon>
                    <span
                      v-if="(getCell(m.user_id, p.problem_id)?.attempts ?? 0) > 1"
                      class="text-[11px]"
                    >
                      {{ getCell(m.user_id, p.problem_id)?.attempts }}
                    </span>
                  </template>
                  <template v-else-if="getCell(m.user_id, p.problem_id)?.status === 'ac_late'">
                    <NIcon :size="12"><Clock /></NIcon>
                    <span
                      v-if="(getCell(m.user_id, p.problem_id)?.attempts ?? 0) > 1"
                      class="text-[11px]"
                    >
                      {{ getCell(m.user_id, p.problem_id)?.attempts }}
                    </span>
                  </template>
                  <template v-else-if="getCell(m.user_id, p.problem_id)?.status === 'attempted'">
                    <NIcon :size="12"><X /></NIcon>
                    <span class="text-[11px]">
                      {{ getCell(m.user_id, p.problem_id)?.attempts }}
                    </span>
                  </template>
                  <span v-else class="text-[11px]">·</span>
                </button>
              </td>
            </template>
          </tr>
        </tbody>

        <!-- Sticky bottom pass-rate summary row -->
        <tfoot>
          <tr class="h-8">
            <td
              colspan="3"
              class="sticky bottom-0 left-0 z-30 border-r border-t border-[var(--border)] bg-[var(--sidebar)] px-3 text-right text-[11px] font-medium text-[var(--muted-foreground)]"
            >
              {{ t('matrix.table.passRateSummary') }}
            </td>
            <template v-for="group in specialtyGroups" :key="`foot-${group.key}`">
              <td
                v-if="group.collapsed"
                class="sticky bottom-0 z-20 border-r border-t border-[var(--border)] bg-[var(--sidebar)] px-1 text-center text-[11px] tabular-nums text-[var(--muted-foreground)]"
              >
                —
              </td>
              <td
                v-for="p in group.collapsed ? [] : group.problems"
                :key="`foot-${p.problem_id}`"
                class="sticky bottom-0 z-20 border-r border-t border-[var(--border)] bg-[var(--sidebar)] px-1 text-center text-[11px] tabular-nums text-[var(--muted-foreground)]"
              >
                <div class="font-medium text-[var(--foreground)]">{{ p.solved_count }}</div>
                <div class="text-[10px]">
                  {{ passRateText(p.solved_count, matrix.plan.total_member_count) }}
                </div>
              </td>
            </template>
          </tr>
        </tfoot>
      </table>

      <!-- TRANSPOSED VIEW: Rows = Problems (2-level vertical hierarchy), Cols = Members -->
      <table
        v-else-if="transposed && matrix"
        class="table-fixed border-separate border-spacing-0 text-xs"
        :style="{ width: `${transposedTableWidth}px` }"
      >
        <colgroup>
          <col class="w-[112px]" />
          <col class="w-[96px]" />
          <col class="w-[208px]" />
          <col class="w-[96px]" />
          <col v-for="m in filteredMembers" :key="`col-${m.user_id}`" class="w-[80px]" />
        </colgroup>
        <thead>
          <tr>
            <th
              class="sticky left-0 top-0 z-30 w-[112px] border-b border-r border-[var(--border)] bg-[var(--sidebar)] px-2.5 py-2 text-left font-medium text-[var(--foreground)]"
            >
              {{ t('matrix.table.specialty') }}
            </th>
            <th
              class="sticky left-[112px] top-0 z-30 w-[96px] border-b border-r border-[var(--border)] bg-[var(--sidebar)] px-2.5 py-2 text-left font-medium text-[var(--muted-foreground)]"
            >
              {{ t('matrix.table.topic') }}
            </th>
            <th
              class="sticky left-[208px] top-0 z-30 w-[208px] border-b border-r border-[var(--border)] bg-[var(--sidebar)] px-3 py-2 text-left font-medium text-[var(--foreground)]"
            >
              {{ t('matrix.table.problem') }}
            </th>
            <th
              class="sticky left-[416px] top-0 z-30 w-[96px] border-b border-r border-[var(--border)] bg-[var(--sidebar)] px-2 py-2 text-right font-medium text-[var(--foreground)]"
            >
              {{ t('matrix.table.passRate') }}
            </th>
            <th
              v-for="m in filteredMembers"
              :key="m.user_id"
              class="sticky top-0 z-20 w-[80px] border-b border-r border-[var(--border)] bg-[var(--sidebar)] px-1.5 py-2 text-center font-medium"
            >
              <div class="truncate text-[var(--foreground)]">{{ m.display_name }}</div>
              <div class="text-[10px] font-normal tabular-nums text-[var(--muted-foreground)]">
                {{ m.solved_count }}/{{ matrix.problems.length }}
              </div>
            </th>
          </tr>
        </thead>
        <tbody>
          <template v-for="group in specialtyGroups" :key="`t-${group.key}`">
            <!-- Collapsed specialty summary row -->
            <tr v-if="group.collapsed" class="h-8">
              <td
                class="sticky left-0 z-10 w-28 min-w-28 border-b border-r border-[var(--border)] bg-[var(--sidebar)] px-2 text-left font-medium text-[var(--foreground)]"
              >
                <button
                  type="button"
                  class="flex max-w-full items-center gap-1 truncate text-[11px] hover:text-[var(--primary)]"
                  @click="toggleGroup(group.key)"
                >
                  <NIcon :size="12"><ChevronRight /></NIcon>
                  <span class="truncate">{{ group.label }}</span>
                  <span class="tabular-nums text-[var(--muted-foreground)]">
                    ({{ group.problems.length }})
                  </span>
                </button>
              </td>
              <td
                colspan="3"
                class="sticky left-[112px] z-10 border-b border-r border-[var(--border)] bg-[var(--sidebar)] px-3 text-[11px] text-[var(--muted-foreground)]"
              >
                {{ t('matrix.group.subtotalCollapsed', { count: group.problems.length }) }}
              </td>
              <td
                v-for="m in filteredMembers"
                :key="`t-col-${group.key}-${m.user_id}`"
                class="border-b border-r border-[var(--border)] bg-[var(--background)] px-1.5 text-center tabular-nums text-[var(--muted-foreground)]"
              >
                {{ groupSolvedForMember(m.user_id, group) }}/{{ group.problems.length }}
              </td>
            </tr>

            <!-- Expanded specialty -> topic -> problem rows -->
            <template v-else>
              <template v-for="(tg, tgIdx) in group.topicGroups" :key="`t-${tg.key}`">
                <tr
                  v-for="(p, pIdx) in tg.problems"
                  :key="p.problem_id"
                  class="group h-8"
                >
                  <td
                    v-if="tgIdx === 0 && pIdx === 0"
                    :rowspan="group.problems.length"
                    class="sticky left-0 z-10 w-28 min-w-28 border-b border-r border-[var(--border)] bg-[var(--sidebar)] px-2 py-2 align-top font-medium text-[var(--foreground)]"
                  >
                    <button
                      type="button"
                      class="flex max-w-full items-center gap-1 text-left text-[11px] hover:text-[var(--primary)]"
                      @click="toggleGroup(group.key)"
                    >
                      <NIcon :size="12" class="shrink-0"><ChevronDown /></NIcon>
                      <span class="break-words">{{ group.label }}</span>
                    </button>
                    <div class="mt-0.5 pl-4 text-[10px] tabular-nums text-[var(--muted-foreground)]">
                      {{ t('matrix.group.problemCount', { n: group.problems.length }) }}
                    </div>
                  </td>

                  <td
                    v-if="pIdx === 0"
                    :rowspan="tg.problems.length"
                    class="sticky left-[112px] z-10 w-24 min-w-24 border-b border-r border-[var(--border)] bg-[var(--sidebar)] px-2 py-2 align-top text-[11px] text-[var(--muted-foreground)]"
                  >
                    <div class="break-words">{{ tg.label }}</div>
                  </td>

                  <td
                    class="sticky left-[208px] z-10 w-[208px] overflow-hidden border-b border-r border-[var(--border)] bg-[var(--background)] px-3 group-hover:bg-[var(--accent)]"
                  >
                    <RouterLink
                      :to="problemPath(p.source_label, p.remote_problem_key)"
                      :title="p.title"
                      class="flex min-w-0 items-center gap-1.5 text-[var(--foreground)] hover:underline"
                    >
                      <span class="shrink-0 font-mono text-[11px] text-[var(--muted-foreground)]">
                        {{ shortProblemKey(p.remote_problem_key) }}
                      </span>
                      <span class="truncate font-medium">{{ p.title }}</span>
                    </RouterLink>
                  </td>

                  <td
                    class="sticky left-[416px] z-10 w-[96px] whitespace-nowrap border-b border-r border-[var(--border)] bg-[var(--background)] px-2 text-right tabular-nums text-[var(--muted-foreground)] group-hover:bg-[var(--accent)]"
                  >
                    {{ p.solved_count }} ({{ passRateText(p.solved_count, matrix.plan.total_member_count) }})
                  </td>

                  <td
                    v-for="m in filteredMembers"
                    :key="`${p.problem_id}-${m.user_id}`"
                    class="border-b border-r border-[var(--border)] p-0 text-center"
                  >
                    <button
                      type="button"
                      class="flex h-8 w-full items-center justify-center gap-0.5 tabular-nums transition-colors hover:brightness-95"
                      :class="
                        (() => {
                          const c = getCell(m.user_id, p.problem_id)
                          if (!c) return 'bg-transparent text-[var(--muted-foreground)]/40'
                          if (c.status === 'ac_on_time')
                            return 'bg-[var(--success-subtle)] text-[var(--success)] font-medium'
                          if (c.status === 'ac_late')
                            return 'bg-[var(--warning-subtle)] text-[var(--warning)] font-medium'
                          return 'bg-[var(--destructive-subtle)] text-[var(--destructive)]'
                        })()
                      "
                      @click="openCellDrawer(m, p)"
                    >
                      <template v-if="getCell(m.user_id, p.problem_id)?.status === 'ac_on_time'">
                        <NIcon :size="13"><Check /></NIcon>
                        <span
                          v-if="(getCell(m.user_id, p.problem_id)?.attempts ?? 0) > 1"
                          class="text-[11px]"
                        >
                          {{ getCell(m.user_id, p.problem_id)?.attempts }}
                        </span>
                      </template>
                      <template v-else-if="getCell(m.user_id, p.problem_id)?.status === 'ac_late'">
                        <NIcon :size="12"><Clock /></NIcon>
                        <span
                          v-if="(getCell(m.user_id, p.problem_id)?.attempts ?? 0) > 1"
                          class="text-[11px]"
                        >
                          {{ getCell(m.user_id, p.problem_id)?.attempts }}
                        </span>
                      </template>
                      <template v-else-if="getCell(m.user_id, p.problem_id)?.status === 'attempted'">
                        <NIcon :size="12"><X /></NIcon>
                        <span class="text-[11px]">{{ getCell(m.user_id, p.problem_id)?.attempts }}</span>
                      </template>
                      <span v-else class="text-[11px]">·</span>
                    </button>
                  </td>
                </tr>
              </template>
            </template>
          </template>
        </tbody>
      </table>
    </div>

    <!-- Cell Detail Drawer (Progressive Disclosure) -->
    <NDrawer v-model:show="drawerOpen" :width="440" placement="right">
      <NDrawerContent
        v-if="drawerTarget"
        :title="`${drawerTarget.member.display_name} · ${drawerTarget.problem.title}`"
        closable
      >
        <div class="mb-4 flex items-center justify-between border-b border-[var(--border)] pb-3">
          <div class="text-xs text-[var(--muted-foreground)]">
            {{ drawerTarget.problem.source_label }} ·
            <span class="font-mono">{{ shortProblemKey(drawerTarget.problem.remote_problem_key) }}</span>
          </div>
          <NButton
            size="tiny"
            type="primary"
            @click="
              router.push(
                problemPath(
                  drawerTarget.problem.source_label,
                  drawerTarget.problem.remote_problem_key,
                ),
              )
            "
          >
            {{ t('matrix.drawer.openProblem') }}
          </NButton>
        </div>

        <div v-if="drawerLoading" class="py-8 text-center text-xs text-[var(--muted-foreground)]">
          {{ t('matrix.drawer.loading') }}
        </div>

        <EmptyState
          v-else-if="drawerSubmissions.length === 0"
          :title="t('matrix.drawer.emptyTitle')"
          :description="t('matrix.drawer.emptyDescription')"
        />

        <div v-else class="space-y-2.5">
          <div
            v-for="sub in drawerSubmissions"
            :key="sub.id"
            class="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--card)] p-3 text-xs"
          >
            <div class="flex items-center justify-between gap-2">
              <div class="flex items-center gap-2">
                <NTag
                  size="tiny"
                  :type="
                    sub.verdict === 'AC'
                      ? 'success'
                      : sub.verdict === 'PENDING' || sub.verdict === 'JUDGING'
                        ? 'warning'
                        : 'error'
                  "
                >
                  {{ sub.verdict }}
                </NTag>
                <span class="text-[var(--muted-foreground)]" :title="sub.language || undefined">
                  {{ normalizeLanguage(sub.language) }}
                </span>
                <span v-if="sub.time_ms !== null" class="tabular-nums text-[var(--muted-foreground)]">
                  {{ sub.time_ms }} ms
                </span>
                <span v-if="sub.memory_kb !== null" class="tabular-nums text-[var(--muted-foreground)]">
                  {{ sub.memory_kb }} KB
                </span>
              </div>
              <span class="text-[11px] text-[var(--muted-foreground)]">
                {{ sub.source === 'site' ? t('matrix.drawer.sourceSite') : t('matrix.drawer.sourceSynced') }}
              </span>
            </div>

            <div class="mt-1.5 flex items-center justify-between text-[11px] text-[var(--muted-foreground)]">
              <span>{{ d(new Date(sub.submitted_at), 'datetime') }}</span>
              <div class="flex items-center gap-2">
                <a
                  v-if="sub.remote_url"
                  :href="sub.remote_url"
                  target="_blank"
                  rel="noopener noreferrer"
                  class="cursor-pointer hover:text-[var(--foreground)] hover:underline"
                >
                  {{ t('matrix.drawer.remoteRecord') }}
                </a>
                <button
                  v-if="sub.can_view_code && sub.code"
                  type="button"
                  class="font-medium text-[var(--foreground)] hover:underline"
                  @click="expandedSubId = expandedSubId === sub.id ? null : sub.id"
                >
                  {{ expandedSubId === sub.id ? t('matrix.drawer.hideCode') : t('matrix.drawer.viewCode') }}
                </button>
              </div>
            </div>

            <div
              v-if="expandedSubId === sub.id && sub.code"
              class="mt-2.5 border-t border-[var(--border)] pt-2.5"
            >
              <div class="mb-1.5 flex items-center justify-between">
                <span class="text-[11px] font-medium text-[var(--muted-foreground)]">
                  {{ t('matrix.drawer.sourceCode') }}
                </span>
                <NButton size="tiny" quaternary @click="copyCode(sub.code)">
                  <template #icon>
                    <NIcon :size="12"><Copy /></NIcon>
                  </template>
                  {{ t('matrix.drawer.copy') }}
                </NButton>
              </div>
              <pre
                class="max-h-72 overflow-auto rounded-[var(--radius-inset)] border border-[var(--border)] bg-[var(--muted)] p-2.5 font-mono text-[11px] leading-relaxed"
              >{{ sub.code }}</pre>
              <pre
                v-if="sub.compile_info"
                class="mt-2 max-h-32 overflow-auto rounded-[var(--radius-inset)] border border-[var(--destructive-border)] bg-[var(--destructive-subtle)] p-2 font-mono text-[11px] text-[var(--destructive)]"
              >{{ sub.compile_info }}</pre>
            </div>
          </div>
        </div>
      </NDrawerContent>
    </NDrawer>
  </div>
</template>
