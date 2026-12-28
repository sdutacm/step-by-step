<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  NButton,
  NCheckbox,
  NForm,
  NFormItem,
  NInput,
  NModal,
  NSelect,
  NTag,
  useDialog,
  useMessage,
} from 'naive-ui'
import PageHeader from '@/components/ui/PageHeader.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import { api, ApiError } from '@/api/client'
import type { ImportCommitResult, ImportPreview, OrgMember, OrgMemberList } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const message = useMessage()
const dialog = useDialog()

const members = ref<OrgMember[]>([])
const total = ref(0)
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
    const params = new URLSearchParams({ page: '1', page_size: '200' })
    if (statusFilter.value) params.set('status', statusFilter.value)
    if (search.value.trim()) params.set('search', search.value.trim())
    const res = await api.get<OrgMemberList>(`/orgs/${orgId.value}/members?${params}`)
    members.value = res.items
    total.value = res.total
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '加载成员失败')
  } finally {
    loading.value = false
  }
}

watch([orgId, statusFilter], loadMembers, { immediate: true })

async function updateMember(m: OrgMember, patch: Record<string, unknown>) {
  if (!orgId.value) return
  try {
    await api.patch(`/orgs/${orgId.value}/members/${m.user_id}`, patch)
    await loadMembers()
    message.success('已更新')
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '更新失败')
  }
}

function confirmRemove(m: OrgMember) {
  dialog.error({
    title: `移除成员「${m.display_name || m.sdut_username}」？`,
    content: '该成员将被移出当前组织及其下的所有训练计划，已有提交记录不受影响。',
    positiveText: '移除成员',
    negativeText: '取消',
    onPositiveClick: async () => {
      if (!orgId.value) return
      try {
        await api.delete(`/orgs/${orgId.value}/members/${m.user_id}`)
        await loadMembers()
        message.success('已移除成员')
      } catch (err) {
        message.error(err instanceof ApiError ? err.message : '移除失败')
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
    message.warning('请输入 SDUTOJ 用户名')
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
    message.success('成员已添加')
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '添加失败')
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
  const csv = '\ufeffsdut_username,姓名,学号\n20260001,张三,20260001\n'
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
    message.error(err instanceof ApiError ? err.message : '解析文件失败')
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
    message.error(err instanceof ApiError ? err.message : '导入失败')
  } finally {
    committing.value = false
  }
}
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeader title="成员" :subtitle="`共 ${total} 人`">
      <template #actions>
        <NInput
          v-model:value="search"
          size="small"
          placeholder="搜索姓名 / 学号 / 用户名"
          clearable
          class="w-52"
          @keyup.enter="loadMembers"
          @clear="loadMembers"
        />
        <NSelect
          v-model:value="statusFilter"
          size="small"
          clearable
          :consistent-menu-width="false"
          placeholder="全部状态"
          class="w-28"
          :options="[
            { label: '正式成员', value: 'active' },
            { label: '待审批', value: 'pending' },
          ]"
        />
        <NButton size="small" @click="openImportModal">批量导入</NButton>
        <NButton type="primary" size="small" @click="openAddMemberModal">添加成员</NButton>
      </template>
    </PageHeader>

    <div class="flex-1 overflow-y-auto px-6 py-4">
      <EmptyState
        v-if="!loading && members.length === 0"
        title="暂无成员"
        description="你可以批量导入 SDUTOJ 用户名，或创建邀请码让成员自行加入。"
      >
        <template #action>
          <NButton type="primary" size="small" @click="openImportModal">批量导入</NButton>
        </template>
      </EmptyState>

      <div
        v-else
        class="overflow-hidden rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)]"
      >
        <table class="w-full border-collapse text-left text-[13px]">
          <thead>
            <tr class="border-b border-[var(--border)] bg-[var(--sidebar)] text-xs text-[var(--muted-foreground)]">
              <th class="px-4 py-2 font-medium">姓名 / 学号</th>
              <th class="px-4 py-2 font-medium">SDUTOJ</th>
              <th class="px-4 py-2 font-medium">账号状态</th>
              <th class="px-4 py-2 font-medium">已绑平台</th>
              <th class="px-4 py-2 font-medium">角色</th>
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
                <NTag v-if="m.status === 'pending'" size="tiny" type="warning">待审批</NTag>
                <NTag v-else-if="m.user_status === 'placeholder'" size="tiny">未登录占位</NTag>
                <span v-else class="text-xs text-[var(--muted-foreground)]">已激活</span>
              </td>
              <td class="px-4 py-2">
                <div class="flex flex-wrap gap-1">
                  <NTag
                    v-for="b in m.bindings"
                    :key="b.platform"
                    size="tiny"
                    :type="b.is_valid ? 'default' : 'warning'"
                  >
                    {{ b.platform }}: {{ b.handle || '已绑' }}
                  </NTag>
                  <span v-if="m.bindings.length === 0" class="text-xs text-[var(--muted-foreground)]">
                    —
                  </span>
                </div>
              </td>
              <td class="px-4 py-2">
                <NTag v-if="m.role === 'org_admin'" size="tiny" type="info">管理员</NTag>
                <span v-else class="text-xs text-[var(--muted-foreground)]">成员</span>
              </td>
              <td class="px-4 py-2 text-right">
                <div class="flex justify-end gap-1">
                  <template v-if="m.status === 'pending'">
                    <NButton
                      size="tiny"
                      type="primary"
                      @click="updateMember(m, { status: 'active' })"
                    >
                      通过
                    </NButton>
                    <NButton
                      size="tiny"
                      quaternary
                      type="error"
                      @click="updateMember(m, { status: 'rejected' })"
                    >
                      拒绝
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
                      {{ m.role === 'org_admin' ? '取消管理员' : '设为管理员' }}
                    </NButton>
                    <NButton size="tiny" quaternary type="error" @click="confirmRemove(m)">
                      移除
                    </NButton>
                  </template>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Add Single Member / Assign OrgAdmin Modal -->
    <NModal v-model:show="showAddMember" preset="card" title="添加成员 / 指定管理员" class="max-w-md">
      <NForm @submit.prevent="handleAddMember">
        <NFormItem label="SDUTOJ 用户名">
          <NInput
            v-model:value="addForm.sdut_username"
            placeholder="未登录过本站的用户将自动创建占位账号"
          />
        </NFormItem>
        <NFormItem label="组织内角色">
          <NSelect
            v-model:value="addForm.role"
            :options="[
              { label: '组织管理员', value: 'org_admin' },
              { label: '普通成员', value: 'member' },
            ]"
          />
        </NFormItem>
        <div class="grid grid-cols-2 gap-3">
          <NFormItem label="姓名（选填）">
            <NInput v-model:value="addForm.display_name" placeholder="备注名" />
          </NFormItem>
          <NFormItem label="学号（选填）">
            <NInput v-model:value="addForm.student_id" placeholder="学号 / 编号" />
          </NFormItem>
        </div>
        <div class="flex justify-end gap-2">
          <NButton @click="showAddMember = false">取消</NButton>
          <NButton type="primary" :loading="addingMember" attr-type="submit">添加</NButton>
        </div>
      </NForm>
    </NModal>

    <!-- 3-Step Batch Import Modal -->
    <NModal v-model:show="showImport" preset="card" title="批量导入成员" class="max-w-xl">
      <div v-if="importStep === 1" class="space-y-4">
        <p class="text-xs text-[var(--muted-foreground)]">
          上传 CSV 或 Excel（.xlsx）文件，包含列：<code>sdut_username</code>（必填）、<code>姓名</code>（选填）、<code>学号</code>（选填）。新用户将创建占位账号，首次用 SDUTOJ 账密登录即自动激活。
        </p>
        <div class="flex items-center gap-3">
          <label
            class="inline-flex items-center rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--primary)] px-3 py-1.5 text-xs font-medium text-[var(--primary-foreground)]"
          >
            <span>{{ uploading ? '解析中...' : '选择文件 (.csv / .xlsx)' }}</span>
            <input
              type="file"
              accept=".csv,.xlsx"
              class="hidden"
              :disabled="uploading"
              @change="handleFileSelect"
            />
          </label>
          <NButton size="small" quaternary @click="downloadTemplate">下载 CSV 模板</NButton>
        </div>
      </div>

      <div v-else-if="importStep === 2 && preview" class="space-y-4">
        <div class="grid grid-cols-3 gap-3 text-center">
          <div class="rounded-[var(--radius-sm)] border border-[var(--border)] p-3">
            <div class="text-lg font-semibold tabular-nums">{{ preview.to_create.length }}</div>
            <div class="text-xs text-[var(--muted-foreground)]">新建占位账号</div>
          </div>
          <div class="rounded-[var(--radius-sm)] border border-[var(--border)] p-3">
            <div class="text-lg font-semibold tabular-nums">{{ preview.to_link.length }}</div>
            <div class="text-xs text-[var(--muted-foreground)]">关联已有账号</div>
          </div>
          <div class="rounded-[var(--radius-sm)] border border-[var(--border)] p-3">
            <div class="text-lg font-semibold tabular-nums">{{ preview.skipped.length }}</div>
            <div class="text-xs text-[var(--muted-foreground)]">跳过 / 错误行</div>
          </div>
        </div>

        <NCheckbox v-if="preview.to_link.length > 0" v-model:checked="includeExisting">
          将 {{ preview.to_link.length }} 个系统已有账号直接关联到当前组织
        </NCheckbox>

        <div
          v-if="preview.skipped.length > 0"
          class="max-h-36 overflow-y-auto rounded-[var(--radius-sm)] border border-[var(--border)] p-2.5 text-xs"
        >
          <div class="mb-1 font-medium text-[var(--muted-foreground)]">跳过明细</div>
          <div v-for="s in preview.skipped" :key="s.row_number" class="py-0.5 text-[var(--muted-foreground)]">
            第 {{ s.row_number }} 行（{{ s.sdut_username || '空' }}）：{{ s.reason }}
          </div>
        </div>

        <div class="flex justify-end gap-2">
          <NButton @click="importStep = 1">重新选择</NButton>
          <NButton type="primary" :loading="committing" @click="handleCommitImport">
            确认导入
          </NButton>
        </div>
      </div>

      <div v-else-if="importStep === 3 && commitResult" class="space-y-4">
        <p class="text-sm text-[var(--foreground)]">
          导入完成：新建占位账号 <strong class="tabular-nums">{{ commitResult.created_count }}</strong> 人，关联已有账号 <strong class="tabular-nums">{{ commitResult.linked_count }}</strong> 人，跳过 <strong class="tabular-nums">{{ commitResult.skipped_count }}</strong> 行。
        </p>
        <div class="flex justify-end">
          <NButton type="primary" @click="showImport = false">完成</NButton>
        </div>
      </div>
    </NModal>
  </div>
</template>
