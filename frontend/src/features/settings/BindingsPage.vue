<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  NButton,
  NCheckbox,
  NForm,
  NFormItem,
  NInput,
  NModal,
  NTabPane,
  NTabs,
  NTag,
  useMessage,
} from 'naive-ui'
import PageHeader from '@/components/ui/PageHeader.vue'
import { api, apiErrorText, ApiError } from '@/api/client'
import type { RemoteBindingDetail } from '@/api/types'

const { t, d } = useI18n()
const message = useMessage()
const bindings = ref<RemoteBindingDetail[]>([])
const loading = ref(false)
const syncingPlatforms = ref<Set<string>>(new Set())
const checkingPlatforms = ref<Set<string>>(new Set())

// Bind modal
const activePlatform = ref<RemoteBindingDetail | null>(null)
const showBindModal = ref(false)
const saving = ref(false)
const authMode = ref<'password' | 'cookie' | 'cf_api'>('password')
const form = ref({
  username: '',
  password: '',
  persist_credentials: true,
  raw_curl: '',
  handle: '',
  api_key: '',
  api_secret: '',
})

async function loadBindings() {
  loading.value = true
  try {
    bindings.value = await api.get<RemoteBindingDetail[]>('/remote/bindings')
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('bindings.loadFailed'))
  } finally {
    loading.value = false
  }
}

function openBind(b: RemoteBindingDetail) {
  activePlatform.value = b
  authMode.value = (b.auth_modes[0] as 'password' | 'cookie' | 'cf_api') || 'password'
  form.value = {
    username: b.handle || '',
    password: '',
    persist_credentials: true,
    raw_curl: '',
    handle: b.handle || '',
    api_key: '',
    api_secret: '',
  }
  showBindModal.value = true
}

async function handleSaveBind() {
  if (!activePlatform.value) return
  saving.value = true
  try {
    await api.post(`/remote/bindings/${activePlatform.value.platform}`, {
      auth_mode: authMode.value,
      ...form.value,
    })
    showBindModal.value = false
    message.success(t('bindings.message.bindSuccess', { label: activePlatform.value.label }))
    await loadBindings()
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('bindings.message.bindFailed'))
  } finally {
    saving.value = false
  }
}

async function handleCheck(b: RemoteBindingDetail) {
  const next = new Set(checkingPlatforms.value)
  next.add(b.platform)
  checkingPlatforms.value = next
  try {
    const updated = await api.post<RemoteBindingDetail>(`/remote/bindings/${b.platform}/check`)
    message[updated.is_valid ? 'success' : 'warning'](
      updated.is_valid
        ? t('bindings.message.checkValid', { label: b.label })
        : t('bindings.message.checkExpired', { label: b.label }),
    )
    await loadBindings()
  } catch (err) {
    message.error(
      err instanceof ApiError
        ? apiErrorText(err)
        : t('bindings.message.checkFailed', { label: b.label }),
    )
  } finally {
    const done = new Set(checkingPlatforms.value)
    done.delete(b.platform)
    checkingPlatforms.value = done
  }
}

async function handleSync(b: RemoteBindingDetail, full = false) {
  const next = new Set(syncingPlatforms.value)
  next.add(b.platform)
  syncingPlatforms.value = next
  try {
    const query = full ? '?full=true' : ''
    const res = await api.post<{ synced_submissions: number }>(
      `/remote/bindings/${b.platform}/sync${query}`,
    )
    const mode = full ? t('bindings.message.syncFull') : t('bindings.message.syncIncremental')
    message.success(
      t('bindings.message.syncDone', { label: b.label, mode, n: res.synced_submissions }),
    )
    await loadBindings()
  } catch (err) {
    message.error(
      err instanceof ApiError
        ? apiErrorText(err)
        : t('bindings.message.syncFailed', { label: b.label }),
    )
  } finally {
    const done = new Set(syncingPlatforms.value)
    done.delete(b.platform)
    syncingPlatforms.value = done
  }
}

async function handleUnbind(b: RemoteBindingDetail) {
  try {
    await api.delete(`/remote/bindings/${b.platform}`)
    message.success(t('bindings.message.unbindSuccess', { label: b.label }))
    await loadBindings()
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('bindings.message.unbindFailed'))
  }
}

onMounted(loadBindings)
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeader
      :title="t('bindings.title')"
      :subtitle="t('bindings.subtitle')"
    />

    <div class="flex-1 overflow-y-auto px-6 py-5">
      <div
        class="max-w-3xl divide-y divide-[var(--border)] overflow-hidden rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)]"
      >
        <div
          v-for="b in bindings"
          :key="b.platform"
          class="flex items-center justify-between gap-4 px-5 py-4"
        >
          <div class="min-w-0">
            <div class="flex items-center gap-2">
              <span class="text-sm font-medium text-[var(--foreground)]">{{ b.label }}</span>
              <NTag v-if="b.is_bound && b.is_valid" size="tiny" type="success">
                {{ t('bindings.status.bound') }}
              </NTag>
              <NTag v-else-if="b.is_bound && !b.is_valid" size="tiny" type="warning">
                {{ t('bindings.status.expired') }}
              </NTag>
              <NTag v-else size="tiny">{{ t('bindings.status.unbound') }}</NTag>
              <span v-if="!b.supports_direct_submit" class="text-xs text-[var(--muted-foreground)]">
                {{ t('bindings.syncOnly') }}
              </span>
            </div>
            <div class="mt-1 text-xs text-[var(--muted-foreground)]">
              <template v-if="b.is_bound">
                <span>
                  {{ t('bindings.handle') }}:
                  <strong class="font-mono text-[var(--foreground)]">{{ b.handle || '—' }}</strong>
                </span>
                <span class="mx-2">·</span>
                <span>
                  {{
                    t('bindings.lastSync', {
                      time: b.last_synced_at
                        ? d(new Date(b.last_synced_at), 'datetime')
                        : t('bindings.neverSynced'),
                    })
                  }}
                </span>
              </template>
              <span v-else>
                {{
                  t('bindings.unboundHint', {
                    extra: b.supports_direct_submit ? t('bindings.unboundHintSubmit') : '',
                  })
                }}
              </span>
            </div>
            <p v-if="b.last_sync_error" class="mt-1 text-xs text-[var(--destructive)]">
              {{ b.last_sync_error }}
            </p>
          </div>

          <div class="flex shrink-0 items-center gap-1.5">
            <template v-if="b.is_bound">
              <NButton
                size="small"
                :loading="syncingPlatforms.has(b.platform)"
                @click="handleSync(b, false)"
              >
                {{ t('bindings.action.sync') }}
              </NButton>
              <NButton
                size="small"
                quaternary
                :loading="syncingPlatforms.has(b.platform)"
                @click="handleSync(b, true)"
              >
                {{ t('bindings.action.full') }}
              </NButton>
              <NButton
                size="small"
                quaternary
                :loading="checkingPlatforms.has(b.platform)"
                @click="handleCheck(b)"
              >
                {{ t('bindings.action.check') }}
              </NButton>
              <NButton size="small" quaternary @click="openBind(b)">
                {{ t('bindings.action.update') }}
              </NButton>
              <NButton
                v-if="b.platform !== 'sdut'"
                size="small"
                quaternary
                type="error"
                @click="handleUnbind(b)"
              >
                {{ t('bindings.action.unbind') }}
              </NButton>
            </template>
            <NButton v-else size="small" type="primary" @click="openBind(b)">
              {{ t('bindings.action.bind') }}
            </NButton>
          </div>
        </div>
      </div>
    </div>

    <NModal
      v-model:show="showBindModal"
      preset="card"
      :title="t('bindings.bind.title', { label: activePlatform?.label || '' })"
      class="max-w-md"
    >
      <template v-if="activePlatform">
        <NTabs
          v-if="activePlatform.auth_modes.length > 1"
          v-model:value="authMode"
          type="line"
          size="small"
          class="mb-4"
        >
          <NTabPane
            v-if="activePlatform.auth_modes.includes('password')"
            name="password"
            :tab="t('bindings.bind.tabPassword')"
          />
          <NTabPane
            v-if="activePlatform.auth_modes.includes('cookie')"
            name="cookie"
            :tab="t('bindings.bind.tabCookie')"
          />
        </NTabs>

        <NForm @submit.prevent="handleSaveBind">
          <template v-if="authMode === 'password'">
            <NFormItem :label="t('bindings.bind.username')">
              <NInput v-model:value="form.username" :placeholder="t('bindings.bind.usernamePlaceholder')" />
            </NFormItem>
            <NFormItem :label="t('bindings.bind.password')">
              <NInput v-model:value="form.password" type="password" show-password-on="click" />
            </NFormItem>
            <NCheckbox v-model:checked="form.persist_credentials" class="mb-4">
              {{ t('bindings.bind.persist') }}
            </NCheckbox>
          </template>

          <template v-else-if="authMode === 'cookie'">
            <NFormItem :label="t('bindings.bind.curlLabel')">
              <NInput
                v-model:value="form.raw_curl"
                type="textarea"
                :rows="4"
                :placeholder="t('bindings.bind.curlPlaceholder')"
              />
            </NFormItem>
          </template>

          <template v-else-if="authMode === 'cf_api'">
            <p class="mb-3 text-xs text-[var(--muted-foreground)]">
              {{ t('bindings.bind.cfApiHint') }}
              <a
                href="https://codeforces.com/settings/api"
                target="_blank"
                rel="noopener noreferrer"
                class="text-[var(--foreground)] underline hover:opacity-80"
              >https://codeforces.com/settings/api</a>
            </p>
            <NFormItem :label="t('bindings.bind.cfHandle')">
              <NInput v-model:value="form.handle" :placeholder="t('bindings.bind.cfHandlePlaceholder')" />
            </NFormItem>
            <NFormItem :label="t('bindings.bind.apiKey')">
              <NInput v-model:value="form.api_key" />
            </NFormItem>
            <NFormItem :label="t('bindings.bind.apiSecret')">
              <NInput v-model:value="form.api_secret" type="password" show-password-on="click" />
            </NFormItem>
          </template>

          <div class="flex justify-end gap-2">
            <NButton @click="showBindModal = false">{{ t('bindings.bind.cancel') }}</NButton>
            <NButton type="primary" :loading="saving" attr-type="submit">
              {{ t('bindings.bind.submit') }}
            </NButton>
          </div>
        </NForm>
      </template>
    </NModal>
  </div>
</template>
