<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  NButton,
  NDatePicker,
  NForm,
  NFormItem,
  NInput,
  NModal,
  NSelect,
  NSwitch,
  NTag,
  useDialog,
  useMessage,
} from 'naive-ui'
import PageHeader from '@/components/ui/PageHeader.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import { api, ApiError } from '@/api/client'
import type { OrgMemberList, PlanSummary, ProblemListSummary } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const auth = useAuthStore()
const message = useMessage()
const dialog = useDialog()

const orgId = computed(() => auth.currentOrgId)
const plans = ref<PlanSummary[]>([])
const loading = ref(false)

// Create plan modal
const showCreate = ref(false)
const creating = ref(false)
const availableLists = ref<ProblemListSummary[]>([])
const availableMembers = ref<{ label: string; value: number }[]>([])
const form = ref({
  title: '',
  description: '',
  list_ids: [] as number[],
  user_ids: [] as number[],
  start_ts: null as number | null,
  end_ts: null as number | null,
  hide_others_progress: false,
})

async function loadPlans() {
  if (!orgId.value) {
    plans.value = []
    return
  }
  loading.value = true
  try {
    plans.value = await api.get<PlanSummary[]>(`/orgs/${orgId.value}/plans`)
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '加载计划失败')
  } finally {
    loading.value = false
  }
}

watch(orgId, loadPlans, { immediate: true })

async function openCreateModal() {
  if (!orgId.value) return
  try {
    const [lists, memberRes] = await Promise.all([
      api.get<ProblemListSummary[]>(`/problem-lists?org_id=${orgId.value}`),
      api.get<OrgMemberList>(`/orgs/${orgId.value}/members?status=active&page=1&page_size=200`),
    ])
    availableLists.value = lists
    availableMembers.value = memberRes.items.map((m) => ({
      label: `${m.display_name || m.nickname || m.sdut_username}${m.student_id ? ` (${m.student_id})` : ''}`,
      value: m.user_id,
    }))
    form.value = {
      title: '',
      description: '',
      list_ids: [],
      user_ids: [],
      start_ts: null,
      end_ts: null,
      hide_others_progress: false,
    }
    showCreate.value = true
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '加载题单或成员失败')
  }
}

async function handleCreate() {
  if (!orgId.value || !form.value.title.trim() || form.value.list_ids.length === 0) {
    message.warning('请填写计划名称并至少选择一个题单')
    return
  }
  creating.value = true
  try {
    const created = await api.post<{ id: number }>(`/orgs/${orgId.value}/plans`, {
      title: form.value.title.trim(),
      description: form.value.description.trim(),
      list_ids: form.value.list_ids,
      user_ids: form.value.user_ids,
      include_all_members: form.value.user_ids.length === 0,
      start_at: form.value.start_ts ? new Date(form.value.start_ts).toISOString() : null,
      end_at: form.value.end_ts ? new Date(form.value.end_ts).toISOString() : null,
      hide_others_progress: form.value.hide_others_progress,
    })
    showCreate.value = false
    message.success('计划已创建')
    router.push(`/plans/${created.id}`)
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '创建计划失败')
  } finally {
    creating.value = false
  }
}

function confirmDelete(plan: PlanSummary) {
  dialog.error({
    title: `删除计划「${plan.title}」？`,
    content: '将移除该计划的配置与成员关联，不会删除成员已有的提交记录。',
    positiveText: '删除计划',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await api.delete(`/plans/${plan.id}`)
        await loadPlans()
        message.success('计划已删除')
      } catch (err) {
        message.error(err instanceof ApiError ? err.message : '删除失败')
      }
    },
  })
}
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeader
      title="计划"
      :subtitle="auth.currentOrg ? `${auth.currentOrg.name} · 训练计划与进度追踪` : '请先加入或选择组织'"
    >
      <template #actions>
        <NButton
          v-if="orgId && auth.isCurrentOrgAdmin"
          type="primary"
          size="small"
          @click="openCreateModal"
        >
          新建计划
        </NButton>
      </template>
    </PageHeader>

    <div class="flex-1 overflow-y-auto px-6 py-5">
      <EmptyState
        v-if="!orgId"
        title="尚未加入组织"
        description="凭邀请码加入组织后，即可查看参与的训练计划与做题进度矩阵。"
      >
        <template #action>
          <NButton type="primary" size="small" @click="router.push('/join')">加入组织</NButton>
        </template>
      </EmptyState>

      <EmptyState
        v-else-if="!loading && plans.length === 0"
        title="暂无训练计划"
        description="组织管理员可创建计划，绑定一个或多个题单与成员，实时追踪完成矩阵。"
      >
        <template v-if="auth.isCurrentOrgAdmin" #action>
          <NButton type="primary" size="small" @click="openCreateModal">新建计划</NButton>
        </template>
      </EmptyState>

      <div v-else class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <div
          v-for="p in plans"
          :key="p.id"
          class="flex flex-col justify-between rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-4 transition-colors hover:border-[var(--input)]"
        >
          <div>
            <div class="flex items-start justify-between gap-2">
              <RouterLink
                :to="`/plans/${p.id}`"
                class="text-sm font-semibold text-[var(--foreground)] hover:underline"
              >
                {{ p.title }}
              </RouterLink>
              <NTag v-if="p.status === 'archived'" size="tiny">已归档</NTag>
            </div>
            <p v-if="p.description" class="mt-1 line-clamp-2 text-xs text-[var(--muted-foreground)]">
              {{ p.description }}
            </p>
            <div class="mt-3 flex flex-wrap gap-x-3 gap-y-1 text-xs tabular-nums text-[var(--muted-foreground)]">
              <span>{{ p.problem_count }} 题</span>
              <span>{{ p.member_count }} 人</span>
              <span v-if="p.end_at">截止 {{ new Date(p.end_at).toLocaleDateString() }}</span>
            </div>

            <div class="mt-3 grid grid-cols-3 gap-2 rounded-[var(--radius-sm)] bg-[var(--sidebar)] px-3 py-2 text-xs tabular-nums">
              <div>
                <div class="text-[11px] text-[var(--muted-foreground)]">通过</div>
                <div class="font-medium text-[var(--foreground)]">{{ p.solved_pairs }}</div>
              </div>
              <div>
                <div class="text-[11px] text-[var(--muted-foreground)]">提交</div>
                <div class="font-medium text-[var(--foreground)]">{{ p.submission_count }}</div>
              </div>
              <div>
                <div class="text-[11px] text-[var(--muted-foreground)]">通过率</div>
                <div class="font-medium text-[var(--foreground)]">{{ p.pass_rate }}%</div>
              </div>
            </div>
          </div>

          <div class="mt-4 flex items-center justify-between border-t border-[var(--border)] pt-3">
            <RouterLink
              :to="`/plans/${p.id}`"
              class="text-xs font-medium text-[var(--foreground)] hover:underline"
            >
              打开进度大表 →
            </RouterLink>
            <NButton
              v-if="auth.isCurrentOrgAdmin"
              size="tiny"
              quaternary
              type="error"
              @click="confirmDelete(p)"
            >
              删除
            </NButton>
          </div>
        </div>
      </div>
    </div>

    <NModal v-model:show="showCreate" preset="card" title="新建计划" class="max-w-lg">
      <NForm @submit.prevent="handleCreate">
        <NFormItem label="计划名称">
          <NInput v-model:value="form.title" placeholder="例如 2026 春季算法基础训练" />
        </NFormItem>
        <NFormItem label="说明（选填）">
          <NInput v-model:value="form.description" type="textarea" :rows="2" />
        </NFormItem>
        <NFormItem label="绑定题单（可多选）">
          <NSelect
            v-model:value="form.list_ids"
            multiple
            filterable
            placeholder="选择至少一个题单"
            :options="
              availableLists.map((l) => ({
                label: `${l.title} (${l.item_count}题${l.org_id === null ? ' · 全局' : ''})`,
                value: l.id,
              }))
            "
          />
        </NFormItem>
        <NFormItem label="参与成员（留空 = 动态包含本组织全部成员）">
          <NSelect
            v-model:value="form.user_ids"
            multiple
            filterable
            max-tag-count="responsive"
            placeholder="留空表示自动包含组织所有成员（含后续新加入）"
            :options="availableMembers"
          />
        </NFormItem>
        <div class="grid grid-cols-2 gap-3">
          <NFormItem label="开始时间（选填）">
            <NDatePicker v-model:value="form.start_ts" type="datetime" clearable class="w-full" />
          </NFormItem>
          <NFormItem label="截止时间（选填，区分补题）">
            <NDatePicker v-model:value="form.end_ts" type="datetime" clearable class="w-full" />
          </NFormItem>
        </div>
        <NFormItem label="对普通成员隐藏其他人的进度行">
          <NSwitch v-model:value="form.hide_others_progress" />
        </NFormItem>
        <div class="flex justify-end gap-2">
          <NButton @click="showCreate = false">取消</NButton>
          <NButton type="primary" :loading="creating" attr-type="submit">创建计划</NButton>
        </div>
      </NForm>
    </NModal>
  </div>
</template>
