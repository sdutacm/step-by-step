<script setup lang="ts">
import { onMounted, ref } from 'vue'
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
import { api, ApiError } from '@/api/client'
import type { RemoteBindingDetail } from '@/api/types'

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
    message.error(err instanceof ApiError ? err.message : '加载绑定状态失败')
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
    message.success(`${activePlatform.value.label} 绑定成功`)
    await loadBindings()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '绑定失败')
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
      updated.is_valid ? `${b.label} 会话有效` : `${b.label} 会话已过期，请重新绑定`,
    )
    await loadBindings()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : `${b.label} 检测失败`)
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
    message.success(
      `${b.label} ${full ? '全量' : '增量'}同步完成，新增/更新 ${res.synced_submissions} 条记录`,
    )
    await loadBindings()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : `${b.label} 同步失败`)
  } finally {
    const done = new Set(syncingPlatforms.value)
    done.delete(b.platform)
    syncingPlatforms.value = done
  }
}

async function handleUnbind(b: RemoteBindingDetail) {
  try {
    await api.delete(`/remote/bindings/${b.platform}`)
    message.success(`已解绑 ${b.label}`)
    await loadBindings()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '解绑失败')
  }
}

onMounted(loadBindings)
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeader
      title="账号绑定"
      subtitle="配置远程 OJ 账号以支持站内直接提交与自动同步站外做题进度"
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
              <NTag v-if="b.is_bound && b.is_valid" size="tiny" type="success">已绑定</NTag>
              <NTag v-else-if="b.is_bound && !b.is_valid" size="tiny" type="warning">会话过期</NTag>
              <NTag v-else size="tiny">未绑定</NTag>
              <span v-if="!b.supports_direct_submit" class="text-xs text-[var(--muted-foreground)]">
                仅同步记录
              </span>
            </div>
            <div class="mt-1 text-xs text-[var(--muted-foreground)]">
              <template v-if="b.is_bound">
                <span>Handle: <strong class="font-mono text-[var(--foreground)]">{{ b.handle || '—' }}</strong></span>
                <span class="mx-2">·</span>
                <span>
                  上次同步：{{ b.last_synced_at ? new Date(b.last_synced_at).toLocaleString() : '尚未同步' }}
                </span>
              </template>
              <span v-else>绑定后可自动同步该平台的 AC 记录{{ b.supports_direct_submit ? '并支持站内提交' : '' }}。</span>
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
                同步记录
              </NButton>
              <NButton
                size="small"
                quaternary
                :loading="syncingPlatforms.has(b.platform)"
                @click="handleSync(b, true)"
              >
                全量
              </NButton>
              <NButton
                size="small"
                quaternary
                :loading="checkingPlatforms.has(b.platform)"
                @click="handleCheck(b)"
              >
                检测
              </NButton>
              <NButton size="small" quaternary @click="openBind(b)">更新</NButton>
              <NButton
                v-if="b.platform !== 'sdut'"
                size="small"
                quaternary
                type="error"
                @click="handleUnbind(b)"
              >
                解绑
              </NButton>
            </template>
            <NButton v-else size="small" type="primary" @click="openBind(b)">绑定账号</NButton>
          </div>
        </div>
      </div>
    </div>

    <NModal
      v-model:show="showBindModal"
      preset="card"
      :title="`绑定 ${activePlatform?.label || ''}`"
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
          <NTabPane v-if="activePlatform.auth_modes.includes('password')" name="password" tab="账密登录" />
          <NTabPane v-if="activePlatform.auth_modes.includes('cookie')" name="cookie" tab="Cookie / cURL" />
        </NTabs>

        <NForm @submit.prevent="handleSaveBind">
          <template v-if="authMode === 'password'">
            <NFormItem label="用户名">
              <NInput v-model:value="form.username" placeholder="远程 OJ 用户名" />
            </NFormItem>
            <NFormItem label="密码">
              <NInput v-model:value="form.password" type="password" show-password-on="click" />
            </NFormItem>
            <NCheckbox v-model:checked="form.persist_credentials" class="mb-4">
              加密保存凭据以便会话过期时自动重登
            </NCheckbox>
          </template>

          <template v-else-if="authMode === 'cookie'">
            <NFormItem label="从浏览器复制的 cURL 命令">
              <NInput
                v-model:value="form.raw_curl"
                type="textarea"
                :rows="4"
                placeholder="在开发者工具中 Copy as cURL 后粘贴到此处"
              />
            </NFormItem>
          </template>

          <template v-else-if="authMode === 'cf_api'">
            <p class="mb-3 text-xs text-[var(--muted-foreground)]">
              请在 Codeforces 的 Settings → API 页面生成 API Key 与 Secret。
            </p>
            <NFormItem label="Codeforces Handle">
              <NInput v-model:value="form.handle" placeholder="例如 tourist" />
            </NFormItem>
            <NFormItem label="API Key">
              <NInput v-model:value="form.api_key" />
            </NFormItem>
            <NFormItem label="API Secret">
              <NInput v-model:value="form.api_secret" type="password" show-password-on="click" />
            </NFormItem>
          </template>

          <div class="flex justify-end gap-2">
            <NButton @click="showBindModal = false">取消</NButton>
            <NButton type="primary" :loading="saving" attr-type="submit">验证并保存</NButton>
          </div>
        </NForm>
      </template>
    </NModal>
  </div>
</template>
