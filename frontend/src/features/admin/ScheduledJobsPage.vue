<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { NButton, NIcon, NInputNumber, NSwitch, NTag, useMessage } from 'naive-ui'
import { Play, RefreshCw, ScrollText } from 'lucide-vue-next'
import LoadingState from '@/components/ui/LoadingState.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import { api, ApiError, apiErrorText } from '@/api/client'
import type { ScheduledJobItem } from '@/api/types'

const router = useRouter()
const { t, d } = useI18n()
const message = useMessage()

const jobs = ref<ScheduledJobItem[]>([])
const loading = ref(true)
const intervalDrafts = ref<Record<string, number>>({})
const savingKey = ref<string | null>(null)
const triggeringKey = ref<string | null>(null)

let pollTimer: number | null = null

const hasActiveJob = computed(() =>
  jobs.value.some((j) => j.status === 'running' || Boolean(j.run_requested_at)),
)

function syncDrafts(list: ScheduledJobItem[]) {
  const next: Record<string, number> = { ...intervalDrafts.value }
  for (const job of list) {
    if (next[job.job_key] === undefined) {
      next[job.job_key] = Math.max(1, Math.round(job.interval_seconds / 60))
    }
  }
  intervalDrafts.value = next
}

async function loadJobs(silent = false) {
  if (!silent) loading.value = true
  try {
    const res = await api.get<ScheduledJobItem[]>('/admin/jobs')
    jobs.value = res
    syncDrafts(res)
  } catch (err) {
    if (!silent) {
      message.error(err instanceof ApiError ? apiErrorText(err) : t('admin.jobs.loadFailed'))
    }
  } finally {
    if (!silent) loading.value = false
  }
}

async function toggleEnabled(job: ScheduledJobItem, enabled: boolean) {
  savingKey.value = job.job_key
  try {
    const updated = await api.patch<ScheduledJobItem>(
      `/admin/jobs/${encodeURIComponent(job.job_key)}`,
      { enabled },
    )
    jobs.value = jobs.value.map((j) => (j.job_key === updated.job_key ? updated : j))
    message.success(t('admin.jobs.updated'))
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('admin.jobs.updateFailed'))
  } finally {
    savingKey.value = null
  }
}

async function saveInterval(job: ScheduledJobItem) {
  const minutes = intervalDrafts.value[job.job_key]
  if (!minutes || minutes < 1) return
  savingKey.value = job.job_key
  try {
    const updated = await api.patch<ScheduledJobItem>(
      `/admin/jobs/${encodeURIComponent(job.job_key)}`,
      { interval_seconds: Math.round(minutes) * 60 },
    )
    jobs.value = jobs.value.map((j) => (j.job_key === updated.job_key ? updated : j))
    intervalDrafts.value[job.job_key] = Math.max(1, Math.round(updated.interval_seconds / 60))
    message.success(t('admin.jobs.updated'))
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('admin.jobs.updateFailed'))
  } finally {
    savingKey.value = null
  }
}

async function triggerJob(job: ScheduledJobItem) {
  triggeringKey.value = job.job_key
  try {
    const updated = await api.post<ScheduledJobItem>(
      `/admin/jobs/${encodeURIComponent(job.job_key)}/trigger`,
    )
    jobs.value = jobs.value.map((j) => (j.job_key === updated.job_key ? updated : j))
    message.success(t('admin.jobs.triggerDone'))
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('admin.jobs.triggerFailed'))
  } finally {
    triggeringKey.value = null
  }
}

function stopPolling() {
  if (pollTimer !== null) {
    window.clearInterval(pollTimer)
    pollTimer = null
  }
}

watch(hasActiveJob, (active) => {
  stopPolling()
  if (active) {
    pollTimer = window.setInterval(() => {
      void loadJobs(true)
    }, 5000)
  }
})

onMounted(() => {
  void loadJobs()
})
onBeforeUnmount(stopPolling)
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeader :title="t('admin.jobs.title')" :subtitle="t('admin.jobs.subtitle')">
      <template #actions>
        <NButton size="small" quaternary @click="router.push('/admin/logs')">
          <template #icon><NIcon :size="14"><ScrollText /></NIcon></template>
          {{ t('admin.jobs.viewLogs') }}
        </NButton>
        <NButton size="small" :loading="loading" @click="loadJobs()">
          <template #icon><NIcon :size="14"><RefreshCw /></NIcon></template>
          {{ t('common.action.refresh') }}
        </NButton>
      </template>
    </PageHeader>

    <div class="flex-1 overflow-y-auto px-6 py-5">
      <LoadingState v-if="loading && jobs.length === 0" />

      <div v-else class="mx-auto max-w-5xl space-y-4">
        <div
          v-for="job in jobs"
          :key="job.job_key"
          class="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-5"
        >
          <div class="flex flex-wrap items-start justify-between gap-4">
            <div class="min-w-0 flex-1">
              <div class="flex flex-wrap items-center gap-2">
                <h2 class="text-sm font-semibold text-[var(--foreground)]">{{ job.name }}</h2>
                <span class="font-mono text-[11px] text-[var(--muted-foreground)]">
                  {{ job.job_key }}
                </span>
                <NTag
                  v-if="job.status === 'running'"
                  size="tiny"
                  type="info"
                >
                  {{ t('admin.jobs.statusRunning') }}
                </NTag>
                <NTag
                  v-else-if="job.run_requested_at"
                  size="tiny"
                  type="warning"
                >
                  {{ t('admin.jobs.statusQueued') }}
                </NTag>
                <NTag v-else size="tiny">
                  {{ t('admin.jobs.statusIdle') }}
                </NTag>
                <NTag
                  v-if="job.last_status === 'success'"
                  size="tiny"
                  type="success"
                >
                  {{ t('admin.jobs.lastSuccess') }}
                </NTag>
                <NTag
                  v-else-if="job.last_status === 'failed'"
                  size="tiny"
                  type="error"
                >
                  {{ t('admin.jobs.lastFailed') }}
                </NTag>
              </div>
              <p class="mt-1 text-xs text-[var(--muted-foreground)]">
                {{ job.description }}
              </p>
            </div>

            <div class="flex items-center gap-3">
              <div class="flex items-center gap-2 text-xs text-[var(--muted-foreground)]">
                <span>{{ job.enabled ? t('admin.jobs.enabled') : t('admin.jobs.disabled') }}</span>
                <NSwitch
                  size="small"
                  :value="job.enabled"
                  :loading="savingKey === job.job_key"
                  @update:value="(val: boolean) => toggleEnabled(job, val)"
                />
              </div>
              <NButton
                size="small"
                type="primary"
                secondary
                :loading="triggeringKey === job.job_key || job.status === 'running'"
                :disabled="job.status === 'running'"
                @click="triggerJob(job)"
              >
                <template #icon><NIcon :size="13"><Play /></NIcon></template>
                {{ t('admin.jobs.triggerNow') }}
              </NButton>
            </div>
          </div>

          <div
            class="mt-4 flex flex-wrap items-center justify-between gap-4 border-t border-[var(--border)] pt-3.5 text-xs"
          >
            <div class="flex flex-wrap items-center gap-x-5 gap-y-1.5 text-[var(--muted-foreground)]">
              <span class="tabular-nums">
                {{ t('admin.jobs.lastRun') }}:
                <strong class="font-medium text-[var(--foreground)]">
                  {{
                    job.last_run_at
                      ? d(new Date(job.last_run_at), 'datetime')
                      : t('admin.jobs.neverRun')
                  }}
                </strong>
                <template v-if="job.last_duration_ms !== null">
                  ({{ t('admin.jobs.duration', { ms: job.last_duration_ms }) }})
                </template>
              </span>
              <span v-if="job.enabled && job.next_run_at" class="tabular-nums">
                {{ t('admin.jobs.nextRun') }}:
                <strong class="font-medium text-[var(--foreground)]">
                  {{ d(new Date(job.next_run_at), 'datetime') }}
                </strong>
              </span>
            </div>

            <div class="flex items-center gap-2">
              <span class="text-[var(--muted-foreground)]">{{ t('admin.jobs.intervalLabel') }}</span>
              <NInputNumber
                v-model:value="intervalDrafts[job.job_key]"
                size="tiny"
                :min="1"
                :max="10080"
                class="w-24"
              />
              <NButton
                size="tiny"
                :loading="savingKey === job.job_key"
                :disabled="
                  Math.round((intervalDrafts[job.job_key] || 0) * 60) === job.interval_seconds
                "
                @click="saveInterval(job)"
              >
                {{ t('admin.jobs.saveInterval') }}
              </NButton>
            </div>
          </div>

          <div
            v-if="job.last_summary || job.last_error"
            class="mt-3 rounded-[var(--radius-sm)] bg-[var(--sidebar)] px-3 py-2 text-xs"
          >
            <p v-if="job.last_summary" class="text-[var(--foreground)]">{{ job.last_summary }}</p>
            <pre
              v-if="job.last_error"
              class="mt-1.5 max-h-28 overflow-auto whitespace-pre-wrap font-mono text-[11px] text-rose-500"
            >{{ job.last_error }}</pre>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
