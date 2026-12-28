<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { NButton, NForm, NFormItem, NInput, NModal, NTag, useMessage } from 'naive-ui'
import PageHeader from '@/components/ui/PageHeader.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import { api, ApiError } from '@/api/client'
import type { ProblemListSummary } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const auth = useAuthStore()
const message = useMessage()

const lists = ref<ProblemListSummary[]>([])
const loading = ref(false)
const syncingSteps = ref(false)
const showCreate = ref(false)
const creating = ref(false)
const createForm = ref({ title: '', description: '', isGlobal: false })

const canCreate = computed(
  () => auth.user?.is_superadmin || (auth.currentOrgId !== null && auth.isCurrentOrgAdmin),
)

const globalLists = computed(() => lists.value.filter((l) => l.org_id === null))
const orgLists = computed(() =>
  lists.value.filter((l) => l.org_id !== null && l.org_id === auth.currentOrgId),
)

async function loadLists() {
  loading.value = true
  try {
    const query = auth.currentOrgId ? `?org_id=${auth.currentOrgId}` : ''
    lists.value = await api.get<ProblemListSummary[]>(`/problem-lists${query}`)
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '加载题单失败')
  } finally {
    loading.value = false
  }
}

watch(() => auth.currentOrgId, loadLists, { immediate: true })

async function handleSyncSteps() {
  syncingSteps.value = true
  try {
    const res = await api.post<{
      lists_synced: number
      items_synced: number
      problems_created: number
    }>('/admin/steps/sync')
    message.success(
      `已同步 ${res.lists_synced} 份内置题单（${res.items_synced} 题，新增 ${res.problems_created} 题）`,
    )
    await loadLists()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '同步失败')
  } finally {
    syncingSteps.value = false
  }
}

async function handleCreate() {
  if (!createForm.value.title.trim()) {
    message.warning('请输入题单名称')
    return
  }
  creating.value = true
  try {
    const targetOrgId =
      createForm.value.isGlobal && auth.user?.is_superadmin ? null : auth.currentOrgId
    const created = await api.post<{ id: number }>('/problem-lists', {
      org_id: targetOrgId,
      title: createForm.value.title.trim(),
      description: createForm.value.description.trim(),
    })
    showCreate.value = false
    createForm.value = { title: '', description: '', isGlobal: false }
    await loadLists()
    router.push(`/lists/${created.id}`)
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '创建失败')
  } finally {
    creating.value = false
  }
}

async function handleClone(list: ProblemListSummary) {
  if (!auth.currentOrgId) {
    message.warning('请先在左侧选择目标组织')
    return
  }
  try {
    const cloned = await api.post<{ id: number }>(`/problem-lists/${list.id}/clone`, {
      target_org_id: auth.currentOrgId,
    })
    message.success('已克隆到当前组织')
    router.push(`/lists/${cloned.id}`)
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '克隆失败')
  }
}
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeader title="题单" subtitle="全局内置阶梯题单与当前组织私有题单">
      <template #actions>
        <NButton
          v-if="auth.user?.is_superadmin"
          size="small"
          :loading="syncingSteps"
          @click="handleSyncSteps"
        >
          同步内置 steps
        </NButton>
        <NButton v-if="canCreate" type="primary" size="small" @click="showCreate = true">
          新建题单
        </NButton>
      </template>
    </PageHeader>

    <div class="flex-1 space-y-6 overflow-y-auto px-6 py-5">
      <!-- Org Private Lists -->
      <section v-if="auth.currentOrgId">
        <div class="mb-2.5 flex items-center justify-between">
          <h2 class="text-xs font-medium uppercase tracking-wide text-[var(--muted-foreground)]">
            组织私有题单（{{ orgLists.length }}）
          </h2>
        </div>
        <div
          v-if="orgLists.length === 0"
          class="rounded-[var(--radius)] border border-dashed border-[var(--border)] px-4 py-6 text-center text-xs text-[var(--muted-foreground)]"
        >
          当前组织还没有私有题单，可从下方全局题单克隆或新建。
        </div>
        <div v-else class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <div
            v-for="item in orgLists"
            :key="item.id"
            class="flex flex-col justify-between rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-4 transition-colors hover:border-[var(--input)]"
          >
            <div>
              <RouterLink
                :to="`/lists/${item.id}`"
                class="text-sm font-medium text-[var(--foreground)] hover:underline"
              >
                {{ item.title }}
              </RouterLink>
              <p v-if="item.description" class="mt-1 line-clamp-2 text-xs text-[var(--muted-foreground)]">
                {{ item.description }}
              </p>
            </div>
            <div class="mt-3 flex items-center justify-between text-xs text-[var(--muted-foreground)]">
              <span class="tabular-nums">{{ item.item_count }} 题</span>
              <RouterLink :to="`/lists/${item.id}`" class="text-[var(--foreground)] hover:underline">
                查看
              </RouterLink>
            </div>
          </div>
        </div>
      </section>

      <!-- Global Built-in Lists -->
      <section>
        <h2 class="mb-2.5 text-xs font-medium uppercase tracking-wide text-[var(--muted-foreground)]">
          全局题单（{{ globalLists.length }}）
        </h2>
        <EmptyState
          v-if="!loading && globalLists.length === 0"
          title="暂无全局题单"
          description="超管可点击右上角「同步内置 steps」导入内置 8 份经典题单。"
        />
        <div v-else class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <div
            v-for="item in globalLists"
            :key="item.id"
            class="flex flex-col justify-between rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-4 transition-colors hover:border-[var(--input)]"
          >
            <div>
              <div class="flex items-start justify-between gap-2">
                <RouterLink
                  :to="`/lists/${item.id}`"
                  class="text-sm font-medium text-[var(--foreground)] hover:underline"
                >
                  {{ item.title }}
                </RouterLink>
                <NTag v-if="item.is_builtin" size="tiny">内置</NTag>
              </div>
              <p v-if="item.description" class="mt-1 line-clamp-2 text-xs text-[var(--muted-foreground)]">
                {{ item.description }}
              </p>
            </div>
            <div class="mt-3 flex items-center justify-between text-xs text-[var(--muted-foreground)]">
              <span class="tabular-nums">{{ item.item_count }} 题</span>
              <div class="flex items-center gap-2">
                <NButton
                  v-if="auth.currentOrgId && auth.isCurrentOrgAdmin"
                  size="tiny"
                  quaternary
                  @click="handleClone(item)"
                >
                  克隆到本组织
                </NButton>
                <RouterLink :to="`/lists/${item.id}`" class="text-[var(--foreground)] hover:underline">
                  查看
                </RouterLink>
              </div>
            </div>
          </div>
        </div>
      </section>
    </div>

    <NModal v-model:show="showCreate" preset="card" title="新建题单" class="max-w-md">
      <NForm @submit.prevent="handleCreate">
        <NFormItem label="题单名称">
          <NInput v-model:value="createForm.title" placeholder="例如 算法入门第 1 周" />
        </NFormItem>
        <NFormItem label="简介（选填）">
          <NInput v-model:value="createForm.description" type="textarea" :rows="2" />
        </NFormItem>
        <div class="flex justify-end gap-2">
          <NButton @click="showCreate = false">取消</NButton>
          <NButton type="primary" :loading="creating" attr-type="submit">创建</NButton>
        </div>
      </NForm>
    </NModal>
  </div>
</template>
