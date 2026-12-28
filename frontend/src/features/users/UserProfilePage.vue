<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { NAvatar, NTag, useMessage } from 'naive-ui'
import PageHeader from '@/components/ui/PageHeader.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import ContributionHeatmap from '@/components/ui/ContributionHeatmap.vue'
import CodeforcesRatingChart from '@/components/ui/CodeforcesRatingChart.vue'
import { api, apiErrorText, ApiError } from '@/api/client'
import type { UserProfile } from '@/api/types'
import { problemPath } from '@/utils/problemRoute'
import { normalizeLanguage } from '@/utils/language'
import { setEntityTitle } from '@/utils/title'

const { t, d } = useI18n()
const route = useRoute()
const message = useMessage()

const username = computed(() =>
  typeof route.params.username === 'string' ? route.params.username : '',
)
const profile = ref<UserProfile | null>(null)
const loading = ref(false)
const selectedYear = ref<number | null>(null)

const windowSubmissionCount = computed(() =>
  (profile.value?.heatmap_days ?? []).reduce((acc, d) => acc + d.count, 0),
)

function verdictTagType(verdict: string): 'success' | 'warning' | 'error' | 'default' {
  if (verdict === 'AC') return 'success'
  if (verdict === 'PENDING' || verdict === 'JUDGING') return 'warning'
  if (verdict === 'UNKNOWN') return 'default'
  return 'error'
}

async function loadProfile() {
  if (!username.value) return
  loading.value = true
  try {
    const query = selectedYear.value ? `?year=${selectedYear.value}` : ''
    profile.value = await api.get<UserProfile>(
      `/users/${encodeURIComponent(username.value)}/profile${query}`,
    )
  } catch (err) {
    profile.value = null
    message.error(err instanceof ApiError ? apiErrorText(err) : t('users.loadFailed'))
  } finally {
    loading.value = false
  }
}

watch(username, () => {
  selectedYear.value = null
  loadProfile()
}, { immediate: true })

watch(selectedYear, () => {
  loadProfile()
})

watch(
  [() => route.fullPath, username],
  ([fullPath, name]) => {
    if (name) setEntityTitle(fullPath, name)
  },
  { immediate: true },
)
</script>

<template>
  <div class="flex h-full flex-col overflow-hidden">
    <PageHeader
      :title="profile ? profile.nickname : t('users.title')"
      :subtitle="profile ? `@${profile.sdut_username}` : ''"
    />

    <div class="flex-1 overflow-y-auto px-6 py-5">
      <div v-if="loading && !profile" class="py-16 text-center text-xs text-[var(--muted-foreground)]">
        {{ t('users.loading') }}
      </div>

      <EmptyState
        v-else-if="!profile"
        :title="t('users.notFound.title')"
        :description="t('users.notFound.description')"
      />

      <div v-else class="mx-auto max-w-5xl space-y-5">
        <!-- Profile Header Card -->
        <section
          class="flex flex-col gap-5 rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-5 sm:flex-row sm:items-center sm:justify-between"
        >
          <div class="flex items-center gap-4">
            <NAvatar
              round
              :size="64"
              :src="profile.avatar_url || undefined"
              class="shrink-0 border border-[var(--border)]"
            >
              {{ (profile.nickname || profile.sdut_username).slice(0, 1).toUpperCase() }}
            </NAvatar>

            <div class="min-w-0">
              <div class="flex flex-wrap items-center gap-2">
                <h2 class="text-lg font-semibold text-[var(--foreground)]">
                  {{ profile.nickname }}
                </h2>
                <span class="font-mono text-xs text-[var(--muted-foreground)]">
                  @{{ profile.sdut_username }}
                </span>
              </div>

              <!-- Organizations -->
              <div v-if="profile.organizations.length > 0" class="mt-2 flex flex-wrap gap-1.5">
                <NTag v-for="org in profile.organizations" :key="org.org_id" size="tiny">
                  {{ org.name }}
                  <span v-if="org.display_name" class="ml-1 opacity-75">· {{ org.display_name }}</span>
                </NTag>
              </div>

              <!-- Bound Remote OJ Handles -->
              <div v-if="profile.bindings.length > 0" class="mt-2 flex flex-wrap gap-2 text-xs text-[var(--muted-foreground)]">
                <span v-for="b in profile.bindings" :key="b.platform" class="font-mono">
                  {{ b.platform }}:
                  <strong class="font-medium text-[var(--foreground)]">
                    {{ b.handle || t('users.boundHandleFallback') }}
                  </strong>
                </span>
              </div>
            </div>
          </div>

          <!-- 4-Stat Summary -->
          <div class="grid grid-cols-4 gap-3 rounded-[var(--radius-sm)] bg-[var(--sidebar)] px-4 py-3 text-center tabular-nums">
            <div>
              <div class="text-lg font-semibold text-[var(--foreground)]">{{ profile.total_solved }}</div>
              <div class="text-[11px] text-[var(--muted-foreground)]">{{ t('users.stats.solved') }}</div>
            </div>
            <div>
              <div class="text-lg font-semibold text-[var(--foreground)]">{{ profile.total_submissions }}</div>
              <div class="text-[11px] text-[var(--muted-foreground)]">
                {{ t('users.stats.submissions') }}
              </div>
            </div>
            <div>
              <div class="text-lg font-semibold text-[var(--foreground)]">{{ profile.active_days }}</div>
              <div class="text-[11px] text-[var(--muted-foreground)]">
                {{ t('users.stats.activeDays') }}
              </div>
            </div>
            <div>
              <div class="text-lg font-semibold text-[var(--foreground)]">{{ profile.longest_streak }}</div>
              <div class="text-[11px] text-[var(--muted-foreground)]">
                {{ t('users.stats.longestStreak') }}
              </div>
            </div>
          </div>
        </section>

        <!-- GitHub-Style Submission Heatmap -->
        <section class="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-5">
          <div class="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 class="text-sm font-medium text-[var(--foreground)]">{{ t('users.heatmap.title') }}</h3>
              <p class="mt-0.5 text-xs tabular-nums text-[var(--muted-foreground)]">
                {{
                  t('users.heatmap.summary', {
                    range: selectedYear
                      ? t('users.heatmap.rangeYear', { year: selectedYear })
                      : t('users.heatmap.rangeLastYear'),
                    n: windowSubmissionCount,
                    days: profile.active_days,
                  })
                }}
                <span v-if="profile.current_streak > 0">
                  · {{ t('users.heatmap.currentStreak', { n: profile.current_streak }) }}
                </span>
              </p>
            </div>

            <!-- Year switcher -->
            <div class="flex flex-wrap items-center gap-1">
              <button
                type="button"
                class="rounded-[var(--radius-inset)] px-2.5 py-1 text-xs font-medium transition-colors"
                :class="
                  selectedYear === null
                    ? 'bg-[var(--primary)] text-[var(--primary-foreground)]'
                    : 'text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)]'
                "
                @click="selectedYear = null"
              >
                {{ t('users.heatmap.rangeLastYearButton') }}
              </button>
              <button
                v-for="y in profile.available_years"
                :key="y"
                type="button"
                class="rounded-[var(--radius-inset)] px-2.5 py-1 text-xs font-medium tabular-nums transition-colors"
                :class="
                  selectedYear === y
                    ? 'bg-[var(--primary)] text-[var(--primary-foreground)]'
                    : 'text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)]'
                "
                @click="selectedYear = y"
              >
                {{ y }}
              </button>
            </div>
          </div>

          <ContributionHeatmap
            :start-date="profile.heatmap_start"
            :end-date="profile.heatmap_end"
            :days="profile.heatmap_days"
          />

          <!-- Platform AC Breakdown -->
          <div
            v-if="Object.keys(profile.solved_by_platform).length > 0"
            class="mt-4 flex flex-wrap gap-4 border-t border-[var(--border)] pt-3 text-xs tabular-nums text-[var(--muted-foreground)]"
          >
            <span v-for="(cnt, plat) in profile.solved_by_platform" :key="plat">
              {{ plat }}{{ t('users.heatmap.platformColon')
              }}<strong class="font-medium text-[var(--foreground)]">{{ cnt }}</strong>
              {{ t('users.heatmap.solvedUnit') }}
            </span>
          </div>
        </section>

        <!-- Codeforces Rating & History Chart (when CF API bound) -->
        <section
          v-if="profile.codeforces"
          class="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-5"
        >
          <CodeforcesRatingChart :stats="profile.codeforces" />
        </section>

        <!-- Recent Submissions -->
        <section class="overflow-hidden rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)]">
          <div class="border-b border-[var(--border)] bg-[var(--sidebar)] px-4 py-2.5">
            <h3 class="text-xs font-semibold text-[var(--foreground)]">{{ t('users.recent.title') }}</h3>
          </div>
          <div v-if="profile.recent_submissions.length === 0" class="py-10 text-center text-xs text-[var(--muted-foreground)]">
            {{ t('users.recent.empty') }}
          </div>
          <table v-else class="w-full border-collapse text-left text-[13px]">
            <tbody>
              <tr
                v-for="sub in profile.recent_submissions"
                :key="sub.id"
                class="border-b border-[var(--border)] last:border-b-0 hover:bg-[var(--accent)]/40"
              >
                <td class="w-24 px-4 py-2">
                  <NTag size="tiny" :type="verdictTagType(sub.verdict)">{{ sub.verdict }}</NTag>
                </td>
                <td class="px-2 py-2">
                  <div class="flex items-center gap-1.5">
                    <NTag size="tiny">{{ sub.source_label }}</NTag>
                    <RouterLink
                      :to="problemPath(sub.source_label, sub.remote_problem_key)"
                      class="truncate font-medium text-[var(--foreground)] hover:underline"
                    >
                      <span class="mr-1 font-mono text-xs text-[var(--muted-foreground)]">
                        {{ sub.remote_problem_key.replace(/^practice:/, '') }}
                      </span>
                      {{ sub.problem_title }}
                    </RouterLink>
                  </div>
                </td>
                <td
                  class="w-28 px-2 py-2 text-xs text-[var(--muted-foreground)]"
                  :title="sub.language || undefined"
                >
                  {{ normalizeLanguage(sub.language) }}
                </td>
                <td class="w-40 whitespace-nowrap px-4 py-2 text-right text-xs tabular-nums text-[var(--muted-foreground)]">
                  {{ d(new Date(sub.submitted_at), 'datetime') }}
                </td>
              </tr>
            </tbody>
          </table>
        </section>
      </div>
    </div>
  </div>
</template>
