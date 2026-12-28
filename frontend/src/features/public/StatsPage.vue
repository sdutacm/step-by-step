<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { NButton, NIcon, NSpin, NTooltip, useMessage } from 'naive-ui'
import { RefreshCw } from 'lucide-vue-next'
import PageHeader from '@/components/ui/PageHeader.vue'
import { api, ApiError, apiErrorText } from '@/api/client'
import type { PublicStatsOverview } from '@/api/types'

const { t, d } = useI18n()
const message = useMessage()

const stats = ref<PublicStatsOverview | null>(null)
const loading = ref(false)

const platformLabels: Record<string, string> = {
  sdut: 'SDUTOJ',
  codeforces: 'Codeforces',
  openjudge: 'OpenJudge',
  hdu: 'HDU',
  lightoj: 'LightOJ',
}

const verdictColors: Record<string, string> = {
  AC: 'bg-emerald-500',
  WA: 'bg-rose-500',
  TLE: 'bg-amber-500',
  MLE: 'bg-orange-500',
  RE: 'bg-purple-500',
  CE: 'bg-sky-500',
}

const overallPassRate = computed(() => {
  if (!stats.value || stats.value.total_submissions === 0) return '0.0'
  return ((stats.value.total_ac_submissions / stats.value.total_submissions) * 100).toFixed(1)
})

const maxDailyTotal = computed(() => {
  if (!stats.value || stats.value.daily_submissions.length === 0) return 1
  return Math.max(1, ...stats.value.daily_submissions.map((p) => p.total))
})

const hasTrendData = computed(() =>
  Boolean(stats.value?.daily_submissions.some((p) => p.total > 0)),
)

const totalVerdictCount = computed(() => {
  if (!stats.value) return 0
  return stats.value.verdicts.reduce((acc, item) => acc + item.count, 0)
})

function platformDisplayName(key: string): string {
  return platformLabels[key.toLowerCase()] ?? key.toUpperCase()
}

function platformPassRate(ac: number, total: number): string {
  if (total === 0) return '0.0'
  return ((ac / total) * 100).toFixed(1)
}

const compactNumber = new Intl.NumberFormat('en-US', {
  notation: 'compact',
  maximumFractionDigits: 1,
})

function formatCount(n: number): string {
  return Math.abs(n) >= 10_000 ? compactNumber.format(n) : String(n)
}

function trimDecimal(v: number): string {
  return String(Number(v.toFixed(1)))
}

function formatDuration(ms: number): string {
  if (ms < 1000) return t('stats.duration.ms', { v: ms })
  const s = ms / 1000
  if (s < 60) return t('stats.duration.s', { v: trimDecimal(s) })
  const m = s / 60
  if (m < 60) return t('stats.duration.min', { v: trimDecimal(m) })
  const h = m / 60
  if (h < 24) return t('stats.duration.h', { v: trimDecimal(h) })
  const d = h / 24
  if (d < 365) return t('stats.duration.d', { v: trimDecimal(d) })
  return t('stats.duration.year', { v: trimDecimal(d / 365) })
}

function formatMemory(kb: number): string {
  const units = ['KB', 'MB', 'GB', 'TB', 'PB']
  let value = kb
  let i = 0
  while (value >= 1024 && i < units.length - 1) {
    value /= 1024
    i++
  }
  return `${i === 0 ? value : trimDecimal(value)} ${units[i]}`
}

function barHeightPct(val: number): string {
  if (val <= 0) return '0%'
  return `${Math.max(4, Math.round((val / maxDailyTotal.value) * 100))}%`
}

async function loadStats() {
  loading.value = true
  try {
    stats.value = await api.get<PublicStatsOverview>('/stats/overview')
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('stats.loadFailed'))
  } finally {
    loading.value = false
  }
}

onMounted(loadStats)
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeader :title="t('stats.title')" :subtitle="t('stats.subtitle')">
      <template #actions>
        <span
          v-if="stats?.generated_at"
          class="hidden text-xs tabular-nums text-[var(--muted-foreground)] sm:inline"
        >
          {{ t('stats.updatedAt', { time: d(new Date(stats.generated_at), 'short') }) }}
        </span>
        <NButton size="small" :loading="loading" @click="loadStats">
          <template #icon>
            <NIcon :size="14"><RefreshCw /></NIcon>
          </template>
          {{ t('common.action.refresh') }}
        </NButton>
      </template>
    </PageHeader>

    <div class="flex-1 overflow-y-auto px-6 py-5">
      <NSpin :show="loading && !stats">
        <div v-if="stats" class="mx-auto max-w-6xl space-y-6">
          <!-- KPI Grid -->
          <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <div class="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-4">
              <div class="text-xs text-[var(--muted-foreground)]">{{ t('stats.kpi.users') }}</div>
              <div class="mt-1 text-2xl font-semibold tabular-nums text-[var(--foreground)]">
                {{ formatCount(stats.total_users) }}
              </div>
              <div class="mt-1 text-xs tabular-nums text-[var(--muted-foreground)]">
                {{ t('stats.kpi.active7d', { n: formatCount(stats.active_users_7d) }) }}
              </div>
            </div>

            <div class="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-4">
              <div class="text-xs text-[var(--muted-foreground)]">
                {{ t('stats.kpi.orgsAndPlans') }}
              </div>
              <div class="mt-1 text-2xl font-semibold tabular-nums text-[var(--foreground)]">
                {{ formatCount(stats.total_organizations) }}
              </div>
              <div class="mt-1 text-xs tabular-nums text-[var(--muted-foreground)]">
                {{ t('stats.kpi.plansCount', { n: formatCount(stats.total_plans) }) }}
              </div>
            </div>

            <div class="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-4">
              <div class="text-xs text-[var(--muted-foreground)]">
                {{ t('stats.kpi.problemsAndLists') }}
              </div>
              <div class="mt-1 text-2xl font-semibold tabular-nums text-[var(--foreground)]">
                {{ formatCount(stats.total_problems) }}
              </div>
              <div class="mt-1 text-xs tabular-nums text-[var(--muted-foreground)]">
                {{ t('stats.kpi.listsCount', { n: formatCount(stats.total_problem_lists) }) }}
              </div>
            </div>

            <div class="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-4">
              <div class="text-xs text-[var(--muted-foreground)]">
                {{ t('stats.kpi.submissions') }}
              </div>
              <div class="mt-1 text-2xl font-semibold tabular-nums text-[var(--foreground)]">
                {{ formatCount(stats.total_submissions) }}
              </div>
              <div class="mt-1 text-xs tabular-nums text-[var(--muted-foreground)]">
                {{
                  t('stats.kpi.acAndRate', {
                    ac: formatCount(stats.total_ac_submissions),
                    rate: overallPassRate,
                  })
                }}
              </div>
            </div>

            <div class="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-4">
              <div class="text-xs text-[var(--muted-foreground)]">
                {{ t('stats.kpi.solvedPairs') }}
              </div>
              <div class="mt-1 text-2xl font-semibold tabular-nums text-[var(--foreground)]">
                {{ formatCount(stats.total_solved_pairs) }}
              </div>
              <div class="mt-1 text-xs text-[var(--muted-foreground)]">
                {{ t('stats.kpi.solvedPairsSub') }}
              </div>
            </div>

            <div class="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-4">
              <div class="text-xs text-[var(--muted-foreground)]">
                {{ t('stats.kpi.recentSubmissions') }}
              </div>
              <div class="mt-1 text-2xl font-semibold tabular-nums text-[var(--foreground)]">
                {{ formatCount(stats.submissions_7d) }}
              </div>
              <div class="mt-1 text-xs tabular-nums text-[var(--muted-foreground)]">
                {{ t('stats.kpi.recent30d', { n: formatCount(stats.submissions_30d) }) }}
              </div>
            </div>

            <div class="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-4">
              <div class="text-xs text-[var(--muted-foreground)]">{{ t('stats.kpi.totalTime') }}</div>
              <div class="mt-1 text-2xl font-semibold tabular-nums text-[var(--foreground)]">
                {{ formatDuration(stats.total_time_ms) }}
              </div>
              <div class="mt-1 text-xs text-[var(--muted-foreground)]">
                {{ t('stats.kpi.totalTimeSub') }}
              </div>
            </div>

            <div class="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-4">
              <div class="text-xs text-[var(--muted-foreground)]">{{ t('stats.kpi.totalMemory') }}</div>
              <div class="mt-1 text-2xl font-semibold tabular-nums text-[var(--foreground)]">
                {{ formatMemory(stats.total_memory_kb) }}
              </div>
              <div class="mt-1 text-xs text-[var(--muted-foreground)]">
                {{ t('stats.kpi.totalMemorySub') }}
              </div>
            </div>
          </div>

          <!-- 30-Day Trend -->
          <section
            class="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-5"
          >
            <div class="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 class="text-sm font-semibold text-[var(--foreground)]">
                  {{ t('stats.trend.title') }}
                </h2>
                <p class="mt-0.5 text-xs text-[var(--muted-foreground)]">
                  {{ t('stats.trend.subtitle') }}
                </p>
              </div>
              <div class="flex items-center gap-4 text-xs text-[var(--muted-foreground)]">
                <span class="flex items-center gap-1.5">
                  <span class="inline-block h-2.5 w-2.5 rounded-xs bg-[var(--muted-foreground)]/30" />
                  {{ t('stats.trend.totalLegend') }}
                </span>
                <span class="flex items-center gap-1.5">
                  <span class="inline-block h-2.5 w-2.5 rounded-xs bg-emerald-500" />
                  {{ t('stats.trend.acLegend') }}
                </span>
              </div>
            </div>

            <div
              v-if="!hasTrendData"
              class="mt-6 rounded-[var(--radius-sm)] border border-dashed border-[var(--border)] py-10 text-center text-xs text-[var(--muted-foreground)]"
            >
              {{ t('stats.trend.empty') }}
            </div>

            <div v-else class="mt-5">
              <div class="flex h-40 items-end gap-1 border-b border-[var(--border)] pb-1">
                <NTooltip
                  v-for="point in stats.daily_submissions"
                  :key="point.date"
                  trigger="hover"
                >
                  <template #trigger>
                    <div
                      class="relative flex h-full flex-1 flex-col justify-end rounded-t-xs transition-colors hover:bg-[var(--accent)]"
                    >
                      <div
                        class="w-full rounded-t-xs bg-[var(--muted-foreground)]/25 transition-all"
                        :style="{ height: barHeightPct(point.total) }"
                      />
                      <div
                        class="absolute inset-x-0 bottom-0 rounded-t-xs bg-emerald-500/85 transition-all"
                        :style="{ height: barHeightPct(point.ac) }"
                      />
                    </div>
                  </template>
                  {{
                    t('stats.trend.tooltip', {
                      date: point.date,
                      total: formatCount(point.total),
                      ac: formatCount(point.ac),
                    })
                  }}
                </NTooltip>
              </div>
              <div
                class="mt-1.5 flex justify-between text-[11px] tabular-nums text-[var(--muted-foreground)]"
              >
                <span>{{ stats.daily_submissions[0]?.date }}</span>
                <span>
                  {{
                    stats.daily_submissions[Math.floor(stats.daily_submissions.length / 2)]?.date
                  }}
                </span>
                <span>{{ stats.daily_submissions[stats.daily_submissions.length - 1]?.date }}</span>
              </div>
            </div>
          </section>

          <!-- Platform & Verdict Breakdown -->
          <div class="grid gap-4 lg:grid-cols-2">
            <!-- Platforms -->
            <section
              class="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-5"
            >
              <h2 class="text-sm font-semibold text-[var(--foreground)]">
                {{ t('stats.platforms.title') }}
              </h2>
              <div
                v-if="stats.platforms.length === 0"
                class="mt-4 py-6 text-center text-xs text-[var(--muted-foreground)]"
              >
                {{ t('stats.platforms.empty') }}
              </div>
              <div v-else class="mt-4 space-y-3.5">
                <div v-for="item in stats.platforms" :key="item.platform">
                  <div class="flex items-center justify-between text-xs">
                    <span class="font-medium text-[var(--foreground)]">
                      {{ platformDisplayName(item.platform) }}
                    </span>
                    <span class="tabular-nums text-[var(--muted-foreground)]">
                      {{ t('stats.platforms.problems', { n: formatCount(item.problem_count) }) }} ·
                      {{
                        t('stats.platforms.submissions', {
                          n: formatCount(item.submission_count),
                        })
                      }}
                      ·
                      {{
                        t('stats.platforms.passRate', {
                          rate: platformPassRate(item.ac_count, item.submission_count),
                        })
                      }}
                    </span>
                  </div>
                  <div class="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-[var(--muted)]">
                    <div
                      class="h-full rounded-full bg-emerald-500 transition-all"
                      :style="{
                        width: `${item.submission_count > 0 ? Math.round((item.ac_count / item.submission_count) * 100) : 0}%`,
                      }"
                    />
                  </div>
                </div>
              </div>
            </section>

            <!-- Verdicts -->
            <section
              class="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-5"
            >
              <h2 class="text-sm font-semibold text-[var(--foreground)]">
                {{ t('stats.verdicts.title') }}
              </h2>
              <div
                v-if="stats.verdicts.length === 0"
                class="mt-4 py-6 text-center text-xs text-[var(--muted-foreground)]"
              >
                {{ t('stats.verdicts.empty') }}
              </div>
              <div v-else class="mt-4 space-y-3">
                <div v-for="item in stats.verdicts" :key="item.verdict">
                  <div class="flex items-center justify-between text-xs">
                    <span class="font-mono font-medium text-[var(--foreground)]">
                      {{ item.verdict }}
                    </span>
                    <span class="tabular-nums text-[var(--muted-foreground)]">
                      {{ formatCount(item.count) }} ({{
                        totalVerdictCount > 0
                          ? ((item.count / totalVerdictCount) * 100).toFixed(1)
                          : '0.0'
                      }}%)
                    </span>
                  </div>
                  <div class="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-[var(--muted)]">
                    <div
                      class="h-full rounded-full transition-all"
                      :class="verdictColors[item.verdict] || 'bg-[var(--muted-foreground)]'"
                      :style="{
                        width: `${totalVerdictCount > 0 ? Math.round((item.count / totalVerdictCount) * 100) : 0}%`,
                      }"
                    />
                  </div>
                </div>
              </div>
            </section>
          </div>
        </div>
      </NSpin>
    </div>
  </div>
</template>
