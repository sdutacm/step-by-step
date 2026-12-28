<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  NButton,
  NCheckbox,
  NForm,
  NFormItem,
  NInput,
  NModal,
  NPagination,
  NSelect,
  NTag,
  useDialog,
  useMessage,
} from 'naive-ui'
import PageHeader from '@/components/ui/PageHeader.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import LoadingState from '@/components/ui/LoadingState.vue'
import { api, ApiError, apiErrorText } from '@/api/client'
import type { ImportCommitResult, ImportPreview, OrgMember, OrgMemberList } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const message = useMessage()
const dialog = useDialog()
const { t } = useI18n()

const members = ref<OrgMember[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const search = ref('')
const statusFilter = ref<string | null>(null)

// Add single member / assign org_admin modal
const showAddMember = ref(false)
const addingMember = ref(false)
const addForm = ref({
  sdut_username: '',
  role: 'org_admin' as 'org_admin' | 'member',
  display_name: '',
  student_id: '',
})

// Batch import state
const showImport = ref(false)
const importStep = ref<1 | 2 | 3>(1)
const uploading = ref(false)
const committing = ref(false)
const preview = ref<ImportPreview | null>(null)
const includeExisting = ref(true)
const commitResult = ref<ImportCommitResult | null>(null)

const orgId = computed(() => auth.currentOrgId)

async function loadMembers() {
  if (!orgId.value) return
  loading.value = true
  try {
    const params = new URLSearchParams({
      page: String(page.value),
      page_size: String(pageSize.value),
    })
    if (statusFilter.value) params.set('status', statusFilter.value)
    if (search.value.trim()) params.set('search', search.value.trim())
    const res = await api.get<OrgMemberList>(`/orgs/${orgId.value}/members?${params}`)
    if (res.items.length === 0 && res.total > 0 && page.value > 1) {
      page.value = Math.ceil(res.total / pageSize.value)
      return
    }
    members.value = res.items
    total.value = res.total
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('members.loadFailed'))
  } finally {
    loading.value = false
  }
}

watch(
  [orgId, statusFilter],
  () => {
    if (page.value !== 1) page.value = 1
    else loadMembers()
  },
  { immediate: true },
)
watch([page, pageSize], loadMembers)

function searchMembers() {
  if (page.value === 1) loadMembers()
  else page.value = 1
}

async function updateMember(m: OrgMember, patch: Record<string, unknown>) {
  if (!orgId.value) return
  try {
    await api.patch(`/orgs/${orgId.value}/members/${m.user_id}`, patch)
    await loadMembers()
    message.success(t('members.updated'))
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('members.updateFailed'))
  }
}

function confirmRemove(m: OrgMember) {
  dialog.error({
    title: t('members.remove.title', { name: m.display_name || m.sdut_username }),
    content: t('members.remove.content'),
    positiveText: t('members.remove.confirm'),
    negativeText: t('common.action.cancel'),
    onPositiveClick: async () => {
      if (!orgId.value) return
      try {
        await api.delete(`/orgs/${orgId.value}/members/${m.user_id}`)
        await loadMembers()
        message.success(t('members.removed'))
      } catch (err) {
        message.error(err instanceof ApiError ? apiErrorText(err) : t('members.removeFailed'))
      }
    },
  })
}

function openAddMemberModal() {
  addForm.value = { sdut_username: '', role: 'org_admin', display_name: '', student_id: '' }
  showAddMember.value = true
}

async function handleAddMember() {
  if (!orgId.value || !addForm.value.sdut_username.trim()) {
    message.warning(t('members.addWarning'))
    return
  }
  addingMember.value = true
  try {
    await api.post(`/orgs/${orgId.value}/members`, {
      sdut_username: addForm.value.sdut_username.trim(),
      role: addForm.value.role,
      display_name: addForm.value.display_name.trim(),
      student_id: addForm.value.student_id.trim(),
    })
    showAddMember.value = false
    await loadMembers()
    message.success(t('members.added'))
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('members.addFailed'))
  } finally {
    addingMember.value = false
  }
}

function openImportModal() {
  importStep.value = 1
  preview.value = null
  commitResult.value = null
  includeExisting.value = true
  showImport.value = true
}

function downloadTemplate() {
  const csv = t('members.importModal.template')
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = 'members_template.csv'
  a.click()
  URL.revokeObjectURL(url)
}

async function handleFileSelect(ev: Event) {
  const input = ev.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file || !orgId.value) return
  uploading.value = true
  try {
    const fd = new FormData()
    fd.append('file', file)
    preview.value = await api.post<ImportPreview>(
      `/orgs/${orgId.value}/members/import/preview`,
      fd,
    )
    importStep.value = 2
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('members.importModal.parseFailed'))
  } finally {
    uploading.value = false
    input.value = ''
  }
}

async function handleCommitImport() {
  if (!orgId.value || !preview.value) return
  committing.value = true
  try {
    commitResult.value = await api.post<ImportCommitResult>(
      `/orgs/${orgId.value}/members/import/commit`,
      {
        preview_token: preview.value.preview_token,
        include_existing: includeExisting.value,
      },
    )
    importStep.value = 3
    await loadMembers()
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('members.importModal.commitFailed'))
  } finally {
    committing.value = false
  }
}
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeader :title="t('members.title')" :subtitle="t('members.total', { n: total })">
      <template #actions>
        <NInput
          v-model:value="search"
          size="small"
          :placeholder="t('members.searchPlaceholder')"
          clearable
          class="w-52"
          @keyup.enter="searchMembers"
          @clear="searchMembers"
        />
        <NSelect
          v-model:value="statusFilter"
          size="small"
          clearable
          :consistent-menu-width="false"
          :placeholder="t('members.statusAll')"
          class="w-28"
          :options="[
            { label: t('members.status.active'), value: 'active' },
            { label: t('members.status.pending'), value: 'pending' },
          ]"
        />
        <NButton size="small" @click="openImportModal">{{ t('members.import') }}</NButton>
        <NButton type="primary" size="small" @click="openAddMemberModal">
          {{ t('members.add') }}
        </NButton>
      </template>
    </PageHeader>

    <div class="flex-1 overflow-y-auto px-6 py-4">
      <LoadingState v-if="loading && members.length === 0" />

      <EmptyState
        v-else-if="!loading && members.length === 0"
        :title="t('members.empty.title')"
        :description="t('members.empty.description')"
      >
        <template #action>
          <NButton type="primary" size="small" @click="openImportModal">
            {{ t('members.import') }}
          </NButton>
        </template>
      </EmptyState>

      <div
        v-else
        class="overflow-hidden rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)]"
      >
        <table class="w-full border-collapse text-left text-[13px]">
          <thead>
            <tr class="border-b border-[var(--border)] bg-[var(--sidebar)] text-xs text-[var(--muted-foreground)]">
              <th class="px-4 py-2 font-medium">{{ t('members.table.name') }}</th>
              <th class="px-4 py-2 font-medium">SDUTOJ</th>
              <th class="px-4 py-2 font-medium">{{ t('members.table.accountStatus') }}</th>
              <th class="px-4 py-2 font-medium">{{ t('members.table.platforms') }}</th>
              <th class="px-4 py-2 font-medium">{{ t('members.table.role') }}</th>
              <th class="px-4 py-2 text-right font-medium"></th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="m in members"
              :key="m.user_id"
              class="border-b border-[var(--border)] last:border-b-0 hover:bg-[var(--accent)]/40"
            >
              <td class="px-4 py-2">
                <RouterLink
                  :to="`/users/${encodeURIComponent(m.sdut_username)}`"
                  class="font-medium text-[var(--foreground)] hover:underline"
                >
                  {{ m.display_name || m.nickname || m.sdut_username }}
                </RouterLink>
                <div v-if="m.student_id" class="text-xs tabular-nums text-[var(--muted-foreground)]">
                  {{ m.student_id }}
                </div>
              </td>
              <td class="px-4 py-2 font-mono text-xs text-[var(--muted-foreground)]">
                {{ m.sdut_username }}
              </td>
              <td class="px-4 py-2">
                <NTag v-if="m.status === 'pending'" size="tiny" type="warning">
                  {{ t('members.status.pending') }}
                </NTag>
                <NTag v-else-if="m.user_status === 'placeholder'" size="tiny">
                  {{ t('members.accountStatus.placeholder') }}
                </NTag>
                <span v-else class="text-xs text-[var(--muted-foreground)]">
                  {{ t('members.accountStatus.active') }}
                </span>
              </td>
              <td class="px-4 py-2">
                <div class="flex flex-wrap gap-1">
                  <NTag
                    v-for="b in m.bindings"
                    :key="b.platform"
                    size="tiny"
                    :type="b.is_valid ? 'default' : 'warning'"
                  >
                    {{ b.platform }}: {{ b.handle || t('members.binding.bound') }}
                  </NTag>
                  <span v-if="m.bindings.length === 0" class="text-xs text-[var(--muted-foreground)]">
                    —
                  </span>
                </div>
              </td>
              <td class="px-4 py-2">
                <NTag v-if="m.role === 'org_admin'" size="tiny" type="info">
                  {{ t('members.role.admin') }}
                </NTag>
                <span v-else class="text-xs text-[var(--muted-foreground)]">
                  {{ t('members.role.member') }}
                </span>
              </td>
              <td class="px-4 py-2 text-right">
                <div class="flex justify-end gap-1">
                  <template v-if="m.status === 'pending'">
                    <NButton
                      size="tiny"
                      type="primary"
                      @click="updateMember(m, { status: 'active' })"
                    >
                      {{ t('members.action.approve') }}
                    </NButton>
                    <NButton
                      size="tiny"
                      quaternary
                      type="error"
                      @click="updateMember(m, { status: 'rejected' })"
                    >
                      {{ t('members.action.reject') }}
                    </NButton>
                  </template>
                  <template v-else>
                    <NButton
                      size="tiny"
                      quaternary
                      @click="
                        updateMember(m, {
                          role: m.role === 'org_admin' ? 'member' : 'org_admin',
                        })
                      "
                    >
                      {{
                        m.role === 'org_admin'
                          ? t('members.action.revokeAdmin')
                          : t('members.action.makeAdmin')
                      }}
                    </NButton>
                    <NButton size="tiny" quaternary type="error" @click="confirmRemove(m)">
                      {{ t('common.action.remove') }}
                    </NButton>
                  </template>
                </div>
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
          :page-sizes="[20, 50, 100, 200]"
        />
      </div>
    </div>

    <!-- Add Single Member / Assign OrgAdmin Modal -->
    <NModal
      v-model:show="showAddMember"
      preset="card"
      :title="t('members.addModal.title')"
      class="max-w-md"
    >
      <NForm @submit.prevent="handleAddMember">
        <NFormItem :label="t('members.addModal.usernameLabel')">
          <NInput
            v-model:value="addForm.sdut_username"
            :placeholder="t('members.addModal.usernamePlaceholder')"
          />
        </NFormItem>
        <NFormItem :label="t('members.addModal.roleLabel')">
          <NSelect
            v-model:value="addForm.role"
            :options="[
              { label: t('members.addModal.roleAdmin'), value: 'org_admin' },
              { label: t('members.addModal.roleMember'), value: 'member' },
            ]"
          />
        </NFormItem>
        <div class="grid grid-cols-2 gap-3">
          <NFormItem :label="t('members.addModal.displayNameLabel')">
            <NInput
              v-model:value="addForm.display_name"
              :placeholder="t('members.addModal.displayNamePlaceholder')"
            />
          </NFormItem>
          <NFormItem :label="t('members.addModal.studentIdLabel')">
            <NInput
              v-model:value="addForm.student_id"
              :placeholder="t('members.addModal.studentIdPlaceholder')"
            />
          </NFormItem>
        </div>
        <div class="flex justify-end gap-2">
          <NButton @click="showAddMember = false">{{ t('common.action.cancel') }}</NButton>
          <NButton type="primary" :loading="addingMember" attr-type="submit">
            {{ t('members.addModal.submit') }}
          </NButton>
        </div>
      </NForm>
    </NModal>

    <!-- 3-Step Batch Import Modal -->
    <NModal
      v-model:show="showImport"
      preset="card"
      :title="t('members.importModal.title')"
      class="max-w-xl"
    >
      <div v-if="importStep === 1" class="space-y-4">
        <p class="text-xs text-[var(--muted-foreground)]">
          <i18n-t keypath="members.importModal.desc" tag="span">
            <template #username><code>sdut_username</code></template>
            <template #name><code>{{ t('members.importModal.colName') }}</code></template>
            <template #studentId>
              <code>{{ t('members.importModal.colStudentId') }}</code>
            </template>
          </i18n-t>
        </p>
        <div class="flex items-center gap-3">
          <label
            class="inline-flex items-center rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--primary)] px-3 py-1.5 text-xs font-medium text-[var(--primary-foreground)]"
          >
            <span>
              {{ uploading ? t('members.importModal.parsing') : t('members.importModal.chooseFile') }}
            </span>
            <input
              type="file"
              accept=".csv,.xlsx"
              class="hidden"
              :disabled="uploading"
              @change="handleFileSelect"
            />
          </label>
          <NButton size="small" quaternary @click="downloadTemplate">
            {{ t('members.importModal.downloadTemplate') }}
          </NButton>
        </div>
      </div>

      <div v-else-if="importStep === 2 && preview" class="space-y-4">
        <div class="grid grid-cols-3 gap-3 text-center">
          <div class="rounded-[var(--radius-sm)] border border-[var(--border)] p-3">
            <div class="text-lg font-semibold tabular-nums">{{ preview.to_create.length }}</div>
            <div class="text-xs text-[var(--muted-foreground)]">
              {{ t('members.importModal.toCreate') }}
            </div>
          </div>
          <div class="rounded-[var(--radius-sm)] border border-[var(--border)] p-3">
            <div class="text-lg font-semibold tabular-nums">{{ preview.to_link.length }}</div>
            <div class="text-xs text-[var(--muted-foreground)]">
              {{ t('members.importModal.toLink') }}
            </div>
          </div>
          <div class="rounded-[var(--radius-sm)] border border-[var(--border)] p-3">
            <div class="text-lg font-semibold tabular-nums">{{ preview.skipped.length }}</div>
            <div class="text-xs text-[var(--muted-foreground)]">
              {{ t('members.importModal.skipped') }}
            </div>
          </div>
        </div>

        <NCheckbox v-if="preview.to_link.length > 0" v-model:checked="includeExisting">
          {{ t('members.importModal.linkExisting', { count: preview.to_link.length }) }}
        </NCheckbox>

        <div
          v-if="preview.skipped.length > 0"
          class="max-h-36 overflow-y-auto rounded-[var(--radius-sm)] border border-[var(--border)] p-2.5 text-xs"
        >
          <div class="mb-1 font-medium text-[var(--muted-foreground)]">
            {{ t('members.importModal.skippedTitle') }}
          </div>
          <div v-for="s in preview.skipped" :key="s.row_number" class="py-0.5 text-[var(--muted-foreground)]">
            {{
              t('members.importModal.skippedRow', {
                row: s.row_number,
                username: s.sdut_username || t('members.importModal.emptyUsername'),
                reason: s.reason,
              })
            }}
          </div>
        </div>

        <div class="flex justify-end gap-2">
          <NButton @click="importStep = 1">{{ t('members.importModal.reselect') }}</NButton>
          <NButton type="primary" :loading="committing" @click="handleCommitImport">
            {{ t('members.importModal.confirm') }}
          </NButton>
        </div>
      </div>

      <div v-else-if="importStep === 3 && commitResult" class="space-y-4">
        <p class="text-sm text-[var(--foreground)]">
          <i18n-t keypath="members.importModal.done" tag="span">
            <template #created>
              <strong class="tabular-nums">{{ commitResult.created_count }}</strong>
            </template>
            <template #linked>
              <strong class="tabular-nums">{{ commitResult.linked_count }}</strong>
            </template>
            <template #skipped>
              <strong class="tabular-nums">{{ commitResult.skipped_count }}</strong>
            </template>
          </i18n-t>
        </p>
        <div class="flex justify-end">
          <NButton type="primary" @click="showImport = false">
            {{ t('members.importModal.finish') }}
          </NButton>
        </div>
      </div>
    </NModal>
  </div>
</template>
