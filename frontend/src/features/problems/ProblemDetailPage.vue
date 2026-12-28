<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { NButton, NIcon, NSelect, NTag, useMessage } from 'naive-ui'
import { Copy, ExternalLink, RefreshCw, Send } from 'lucide-vue-next'
import CodeEditor from '@/components/ui/CodeEditor.vue'
import StatementHtml from '@/components/ui/StatementHtml.vue'
import { api, ApiError, apiErrorText } from '@/api/client'
import type { LanguageOption, ProblemDetail, SubmissionItem } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { useThemeStore } from '@/stores/theme'
import { normalizeLanguage } from '@/utils/language'
import { setEntityTitle } from '@/utils/title'

const route = useRoute()
const router = useRouter()
const { t, d } = useI18n()
const auth = useAuthStore()
const theme = useThemeStore()
const message = useMessage()

const problem = ref<ProblemDetail | null>(null)
const problemId = computed(() => problem.value?.id ?? 0)
const problemApiPrefix = computed(() => {
  const sourceParam = typeof route.params.source === 'string' ? route.params.source : ''
  const remoteIdParam = typeof route.params.remoteId === 'string' ? route.params.remoteId : ''
  return `/problems/${encodeURIComponent(sourceParam)}/${encodeURIComponent(remoteIdParam)}`
})
const languages = ref<LanguageOption[]>([])
const languagesLoading = ref(false)
const submissions = ref<SubmissionItem[]>([])
const loading = ref(false)
const refreshing = ref(false)
const syncingRemote = ref(false)
let loadSeq = 0

const selectedLang = ref<string>('')
const code = ref('')
const submitting = ref(false)
const liveStatus = ref<{
  submission_id: number
  verdict: string
  raw_verdict: string
  time_ms: number | null
  memory_kb: number | null
  compile_info: string | null
  is_final: boolean
} | null>(null)

let activeEventSource: EventSource | null = null

const isBound = computed(() => {
  if (!problem.value) return false
  return (auth.user?.remote_bindings ?? []).some(
    (b) => b.platform === problem.value!.platform && b.is_valid,
  )
})

function closeSse() {
  if (activeEventSource) {
    activeEventSource.close()
    activeEventSource = null
  }
}

async function loadLanguages(prob: ProblemDetail, apiPrefix: string, seq: number) {
  if (!prob.supports_direct_submit) {
    languages.value = []
    selectedLang.value = ''
    return
  }
  languagesLoading.value = true
  try {
    const langs = await api.get<LanguageOption[]>(`${apiPrefix}/languages`).catch(() => [])
    if (seq !== loadSeq) return
    languages.value = langs

    const savedLang = localStorage.getItem(`sbs_lang_${prob.platform}`)
    if (savedLang && langs.some((l) => l.id === savedLang)) {
      selectedLang.value = savedLang
    } else if (langs.length > 0) {
      selectedLang.value = langs[0].id
    }
  } finally {
    if (seq === loadSeq) {
      languagesLoading.value = false
    }
  }
}

async function loadAll() {
  const seq = ++loadSeq
  loading.value = true
  problem.value = null
  languages.value = []
  selectedLang.value = ''
  liveStatus.value = null
  closeSse()
  try {
    const apiPrefix = problemApiPrefix.value
    const prob = await api.get<ProblemDetail>(apiPrefix)
    if (seq !== loadSeq) return
    problem.value = prob

    // Load language options independently so slow remote OJ lookups don't block the page.
    void loadLanguages(prob, apiPrefix, seq)

    const subs = await api.get<SubmissionItem[]>(`/submissions?problem_id=${prob.id}&limit=20`)
    if (seq !== loadSeq) return
    submissions.value = subs
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('problems.loadFailed'))
  } finally {
    if (seq === loadSeq) {
      loading.value = false
    }
  }
}

async function handleRefreshStatement() {
  refreshing.value = true
  try {
    problem.value = await api.post<ProblemDetail>(`${problemApiPrefix.value}/refresh-statement`)
    message.success(t('problems.message.refreshDone'))
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('problems.message.refreshFailed'))
  } finally {
    refreshing.value = false
  }
}

async function handleSubmit() {
  if (!problem.value || !selectedLang.value || !code.value.trim()) {
    message.warning(t('problems.message.codeRequired'))
    return
  }
  localStorage.setItem(`sbs_lang_${problem.value.platform}`, selectedLang.value)
  submitting.value = true
  closeSse()
  try {
    const sub = await api.post<SubmissionItem>('/submissions', {
      problem_id: problem.value.id,
      language_id: selectedLang.value,
      code: code.value,
    })
    liveStatus.value = {
      submission_id: sub.id,
      verdict: sub.verdict,
      raw_verdict: sub.raw_verdict,
      time_ms: sub.time_ms,
      memory_kb: sub.memory_kb,
      compile_info: sub.compile_info,
      is_final: false,
    }

    const es = new EventSource(`/api/v1/submissions/${sub.id}/events`, {
      withCredentials: true,
    })
    activeEventSource = es
    es.addEventListener('status', (ev) => {
      try {
        liveStatus.value = JSON.parse((ev as MessageEvent).data)
      } catch {
        // ignore
      }
    })
    es.addEventListener('done', async () => {
      closeSse()
      submissions.value = await api.get<SubmissionItem[]>(
        `/submissions?problem_id=${problemId.value}&limit=20`,
      )
    })
    es.onerror = () => {
      closeSse()
    }
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('problems.message.submitFailed'))
  } finally {
    submitting.value = false
  }
}

async function handleSyncRemote() {
  if (!problem.value) return
  syncingRemote.value = true
  try {
    const res = await api.post<{ synced_submissions: number }>(
      `/remote/bindings/${problem.value.platform}/sync`,
    )
    message.success(t('problems.message.syncDone', { count: res.synced_submissions }))
    submissions.value = await api.get<SubmissionItem[]>(
      `/submissions?problem_id=${problemId.value}&limit=20`,
    )
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('problems.message.syncFailed'))
  } finally {
    syncingRemote.value = false
  }
}

async function copyText(text: string) {
  await navigator.clipboard.writeText(text)
  message.success(t('problems.message.copied'))
}

onMounted(loadAll)
watch(
  () => [route.params.source, route.params.remoteId],
  () => {
    loadAll()
  },
)
watch(
  [() => route.fullPath, () => problem.value?.title],
  ([fullPath, title]) => {
    if (title) setEntityTitle(fullPath, title)
  },
)
onBeforeUnmount(closeSse)
</script>

<template>
  <div class="flex h-full flex-col overflow-hidden">
    <!-- Top Header -->
    <header
      class="flex items-center justify-between gap-4 border-b border-[var(--border)] bg-[var(--background)] px-5 py-3"
    >
      <div class="min-w-0">
        <div class="flex items-center gap-2">
          <NTag size="tiny">{{ problem?.source_label || '...' }}</NTag>
          <span class="font-mono text-xs text-[var(--muted-foreground)]">
            {{ problem?.remote_problem_key.replace(/^practice:/, '') }}
          </span>
          <h1 class="truncate text-base font-semibold text-[var(--foreground)]">
            {{ problem?.title || t('problems.loadMore') }}
          </h1>
        </div>
        <div
          v-if="problem?.time_limit_ms || problem?.memory_limit_kb"
          class="mt-0.5 flex gap-3 text-xs tabular-nums text-[var(--muted-foreground)]"
        >
          <span v-if="problem.time_limit_ms">
            {{ t('problems.timeLimit', { ms: problem.time_limit_ms }) }}
          </span>
          <span v-if="problem.memory_limit_kb">
            {{ t('problems.memoryLimit', { kb: problem.memory_limit_kb }) }}
          </span>
        </div>
      </div>

      <div class="flex shrink-0 items-center gap-2">
        <NButton
          v-if="auth.isCurrentOrgAdmin"
          size="small"
          quaternary
          :loading="refreshing"
          @click="handleRefreshStatement"
        >
          <template #icon><NIcon :size="14"><RefreshCw /></NIcon></template>
          {{ t('problems.action.refreshStatement') }}
        </NButton>
        <a
          v-if="problem?.source_url"
          :href="problem.source_url"
          target="_blank"
          rel="noopener noreferrer"
          class="inline-flex cursor-pointer items-center gap-1 rounded-[var(--radius-sm)] border border-[var(--border)] px-2.5 py-1 text-xs font-medium text-[var(--foreground)] hover:bg-[var(--accent)]"
        >
          <span>{{ t('problems.action.sourceLink') }}</span>
          <NIcon :size="12"><ExternalLink /></NIcon>
        </a>
      </div>
    </header>

    <!-- Split Workspace: Statement (Left) + Submit & History (Right) -->
    <div class="flex min-h-0 flex-1 flex-col lg:flex-row">
      <!-- Left: Problem Statement -->
      <section class="min-h-0 flex-1 overflow-y-auto border-b border-[var(--border)] px-6 py-5 lg:w-[55%] lg:border-b-0 lg:border-r">
        <div v-if="loading" class="py-12 text-center text-xs text-[var(--muted-foreground)]">
          {{ t('problems.loading') }}
        </div>

        <template v-else-if="problem?.statement && problem.statement_status === 'ready'">
          <div v-if="problem.statement.description_html" class="mb-5">
            <h2 class="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--muted-foreground)]">
              {{ t('problems.statement.description') }}
            </h2>
            <StatementHtml :html="problem.statement.description_html" />
          </div>

          <div v-if="problem.statement.input_html" class="mb-5">
            <h2 class="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--muted-foreground)]">
              {{ t('problems.statement.input') }}
            </h2>
            <StatementHtml :html="problem.statement.input_html" />
          </div>

          <div v-if="problem.statement.output_html" class="mb-5">
            <h2 class="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--muted-foreground)]">
              {{ t('problems.statement.output') }}
            </h2>
            <StatementHtml :html="problem.statement.output_html" />
          </div>

          <div v-if="problem.statement.samples.length > 0" class="mb-5 space-y-3">
            <h2 class="text-xs font-semibold uppercase tracking-wide text-[var(--muted-foreground)]">
              {{ t('problems.statement.samples') }}
            </h2>
            <div
              v-for="(s, idx) in problem.statement.samples"
              :key="idx"
              class="grid gap-3 md:grid-cols-2"
            >
              <div class="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--sidebar)]">
                <div class="flex items-center justify-between border-b border-[var(--border)] px-3 py-1.5 text-[11px] text-[var(--muted-foreground)]">
                  <span>{{ t('problems.statement.sampleInput', { n: idx + 1 }) }}</span>
                  <button type="button" class="hover:text-[var(--foreground)]" @click="copyText(s.input)">
                    <NIcon :size="12"><Copy /></NIcon>
                  </button>
                </div>
                <pre class="overflow-x-auto p-3 font-mono text-xs">{{ s.input }}</pre>
              </div>
              <div class="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--sidebar)]">
                <div class="flex items-center justify-between border-b border-[var(--border)] px-3 py-1.5 text-[11px] text-[var(--muted-foreground)]">
                  <span>{{ t('problems.statement.sampleOutput', { n: idx + 1 }) }}</span>
                  <button type="button" class="hover:text-[var(--foreground)]" @click="copyText(s.output)">
                    <NIcon :size="12"><Copy /></NIcon>
                  </button>
                </div>
                <pre class="overflow-x-auto p-3 font-mono text-xs">{{ s.output }}</pre>
              </div>
            </div>
          </div>

          <div v-if="problem.statement.hint_html" class="mb-4">
            <h2 class="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--muted-foreground)]">
              {{ t('problems.statement.hint') }}
            </h2>
            <StatementHtml :html="problem.statement.hint_html" />
          </div>
        </template>

        <div
          v-else
          class="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--sidebar)] p-5 text-xs text-[var(--muted-foreground)]"
        >
          <p class="font-medium text-[var(--foreground)]">
            {{ t('problems.statement.unavailable') }}
          </p>
          <p v-if="problem?.statement_error" class="mt-1">{{ problem.statement_error }}</p>
          <p class="mt-1">{{ t('problems.statement.unavailableHint') }}</p>
        </div>
      </section>

      <!-- Right: Editor / Track-only + Submissions -->
      <section class="flex min-h-0 flex-col lg:w-[45%]">
        <template v-if="problem?.supports_direct_submit">
          <!-- Editor Toolbar -->
          <div
            class="flex items-center justify-between gap-2 border-b border-[var(--border)] bg-[var(--sidebar)] px-4 py-2"
          >
            <NSelect
              v-model:value="selectedLang"
              size="small"
              :loading="languagesLoading"
              :consistent-menu-width="false"
              :placeholder="t('problems.editor.languagePlaceholder')"
              class="w-48"
              :options="languages.map((l) => ({ label: l.name, value: l.id }))"
            />
            <div class="flex items-center gap-2">
              <NButton
                v-if="!isBound"
                size="small"
                type="warning"
                secondary
                @click="router.push('/bindings')"
              >
                {{ t('problems.action.bindFirst', { platform: problem.source_label }) }}
              </NButton>
              <NButton
                type="primary"
                size="small"
                :loading="submitting"
                :disabled="!isBound"
                @click="handleSubmit"
              >
                <template #icon><NIcon :size="14"><Send /></NIcon></template>
                {{ t('problems.action.submit') }}
              </NButton>
            </div>
          </div>

          <!-- CodeMirror 6 -->
          <div class="min-h-[260px] flex-1 overflow-hidden border-b border-[var(--border)]">
            <CodeEditor
              v-model="code"
              :language="selectedLang"
              :dark="theme.isDark"
              @submit="handleSubmit"
            />
          </div>

          <!-- Live SSE Status Bar -->
          <div
            v-if="liveStatus"
            class="border-b border-[var(--border)] px-4 py-2.5 text-xs"
            :class="
              liveStatus.verdict === 'AC'
                ? 'bg-[var(--success-subtle)] text-[var(--success)]'
                : liveStatus.is_final
                  ? 'bg-[var(--destructive-subtle)] text-[var(--destructive)]'
                  : 'bg-[var(--warning-subtle)] text-[var(--warning)]'
            "
          >
            <div class="flex items-center justify-between">
              <span class="font-medium">
                {{ liveStatus.verdict }}
                <span v-if="liveStatus.raw_verdict" class="font-normal opacity-80">
                  ({{ liveStatus.raw_verdict }})
                </span>
              </span>
              <span class="tabular-nums">
                <template v-if="liveStatus.time_ms !== null">{{ liveStatus.time_ms }} ms</template>
                <template v-if="liveStatus.memory_kb !== null"> · {{ liveStatus.memory_kb }} KB</template>
              </span>
            </div>
            <pre
              v-if="liveStatus.compile_info"
              class="mt-1.5 max-h-24 overflow-auto whitespace-pre-wrap font-mono text-[11px]"
            >{{ liveStatus.compile_info }}</pre>
          </div>
        </template>

        <!-- TRACK_ONLY Card (Codeforces / Gym) -->
        <div
          v-else-if="problem"
          class="border-b border-[var(--border)] bg-[var(--sidebar)] p-5"
        >
          <p class="text-sm font-medium text-[var(--foreground)]">
            {{ t('problems.trackOnly.title', { platform: problem.source_label }) }}
          </p>
          <p class="mt-1 text-xs text-[var(--muted-foreground)]">
            {{ t('problems.trackOnly.description') }}
          </p>
          <div class="mt-3 flex items-center gap-2">
            <a
              :href="problem.source_url"
              target="_blank"
              rel="noopener noreferrer"
              class="inline-flex cursor-pointer items-center gap-1 rounded-[var(--radius-sm)] bg-[var(--primary)] px-3 py-1.5 text-xs font-medium text-[var(--primary-foreground)]"
            >
              {{ t('problems.action.goSubmit', { platform: problem.source_label }) }}
            </a>
            <NButton size="small" :loading="syncingRemote" @click="handleSyncRemote">
              {{ t('problems.action.syncSubmissions') }}
            </NButton>
          </div>
        </div>

        <!-- My Recent Submissions -->
        <div class="h-48 shrink-0 overflow-y-auto px-4 py-3">
          <div class="mb-2 text-xs font-medium text-[var(--muted-foreground)]">
            {{ t('problems.submissions.title', { count: submissions.length }) }}
          </div>
          <div v-if="submissions.length === 0" class="py-4 text-center text-xs text-[var(--muted-foreground)]">
            {{ t('problems.submissions.empty') }}
          </div>
          <div v-else class="space-y-1.5">
            <div
              v-for="sub in submissions"
              :key="sub.id"
              class="flex items-center justify-between rounded-[var(--radius-inset)] border border-[var(--border)] px-2.5 py-1.5 text-xs"
            >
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
              </div>
              <div class="flex items-center gap-3 tabular-nums text-[11px] text-[var(--muted-foreground)]">
                <span v-if="sub.time_ms !== null">{{ sub.time_ms }} ms</span>
                <span>{{ d(new Date(sub.submitted_at), 'datetime') }}</span>
              </div>
            </div>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>
