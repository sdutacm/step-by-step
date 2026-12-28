<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { NButton, NForm, NFormItem, NInput, NModal, NTag, useMessage } from 'naive-ui'
import PageHeader from '@/components/ui/PageHeader.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import LoadingState from '@/components/ui/LoadingState.vue'
import { api, ApiError, apiErrorText } from '@/api/client'
import type { ProblemListSummary } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { orgPath } from '@/utils/orgRoute'

const router = useRouter()
const { t } = useI18n()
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
    message.error(err instanceof ApiError ? apiErrorText(err) : t('lists.message.loadFailed'))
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
      t('lists.message.syncDone', {
        lists: res.lists_synced,
        items: res.items_synced,
        created: res.problems_created,
      }),
    )
    await loadLists()
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('lists.message.syncFailed'))
  } finally {
    syncingSteps.value = false
  }
}

async function handleCreate() {
  if (!createForm.value.title.trim()) {
    message.warning(t('lists.message.titleRequired'))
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
    router.push(orgPath(auth.currentOrgSlug, `lists/${created.id}`))
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('lists.message.createFailed'))
  } finally {
    creating.value = false
  }
}

async function handleClone(list: ProblemListSummary) {
  if (!auth.currentOrgId) {
    message.warning(t('lists.message.orgRequired'))
    return
  }
  try {
    const cloned = await api.post<{ id: number }>(`/problem-lists/${list.id}/clone`, {
      target_org_id: auth.currentOrgId,
    })
    message.success(t('lists.message.cloneDone'))
    router.push(orgPath(auth.currentOrgSlug, `lists/${cloned.id}`))
  } catch (err) {
    message.error(err instanceof ApiError ? apiErrorText(err) : t('lists.message.cloneFailed'))
  }
}
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeader :title="t('lists.title')" :subtitle="t('lists.subtitle')">
      <template #actions>
        <NButton
          v-if="auth.user?.is_superadmin"
          size="small"
          :loading="syncingSteps"
          @click="handleSyncSteps"
        >
          {{ t('lists.action.syncSteps') }}
        </NButton>
        <NButton v-if="canCreate" type="primary" size="small" @click="showCreate = true">
          {{ t('lists.action.create') }}
        </NButton>
      </template>
    </PageHeader>

    <div class="flex-1 space-y-6 overflow-y-auto px-6 py-5">
      <LoadingState v-if="loading && lists.length === 0" />

      <template v-else>
      <!-- Org Private Lists -->
      <section v-if="auth.currentOrgId">
        <div class="mb-2.5 flex items-center justify-between">
          <h2 class="text-xs font-medium uppercase tracking-wide text-[var(--muted-foreground)]">
            {{ t('lists.orgSection', { count: orgLists.length }) }}
          </h2>
        </div>
        <div
          v-if="orgLists.length === 0"
          class="rounded-[var(--radius)] border border-dashed border-[var(--border)] px-4 py-6 text-center text-xs text-[var(--muted-foreground)]"
        >
          {{ t('lists.orgEmpty') }}
        </div>
        <div v-else class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <div
            v-for="item in orgLists"
            :key="item.id"
            class="flex flex-col justify-between rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-4 transition-colors hover:border-[var(--input)]"
          >
            <div>
              <RouterLink
                :to="orgPath(auth.currentOrgSlug, `lists/${item.id}`)"
                class="text-sm font-medium text-[var(--foreground)] hover:underline"
              >
                {{ item.title }}
              </RouterLink>
              <p v-if="item.description" class="mt-1 line-clamp-2 text-xs text-[var(--muted-foreground)]">
                {{ item.description }}
              </p>
            </div>
            <div class="mt-3 flex items-center justify-between text-xs text-[var(--muted-foreground)]">
              <span class="tabular-nums">{{ t('lists.item.itemCount', { n: item.item_count }) }}</span>
              <RouterLink :to="orgPath(auth.currentOrgSlug, `lists/${item.id}`)" class="text-[var(--foreground)] hover:underline">
                {{ t('lists.action.view') }}
              </RouterLink>
            </div>
          </div>
        </div>
      </section>

      <!-- Global Built-in Lists -->
      <section>
        <h2 class="mb-2.5 text-xs font-medium uppercase tracking-wide text-[var(--muted-foreground)]">
          {{ t('lists.globalSection', { count: globalLists.length }) }}
        </h2>
        <EmptyState
          v-if="!loading && globalLists.length === 0"
          :title="t('lists.globalEmpty.title')"
          :description="t('lists.globalEmpty.description')"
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
                  :to="orgPath(auth.currentOrgSlug, `lists/${item.id}`)"
                  class="text-sm font-medium text-[var(--foreground)] hover:underline"
                >
                  {{ item.title }}
                </RouterLink>
                <NTag v-if="item.is_builtin" size="tiny">{{ t('lists.item.builtin') }}</NTag>
              </div>
              <p v-if="item.description" class="mt-1 line-clamp-2 text-xs text-[var(--muted-foreground)]">
                {{ item.description }}
              </p>
            </div>
            <div class="mt-3 flex items-center justify-between text-xs text-[var(--muted-foreground)]">
              <span class="tabular-nums">{{ t('lists.item.itemCount', { n: item.item_count }) }}</span>
              <div class="flex items-center gap-2">
                <NButton
                  v-if="auth.currentOrgId && auth.isCurrentOrgAdmin"
                  size="tiny"
                  quaternary
                  @click="handleClone(item)"
                >
                  {{ t('lists.action.clone') }}
                </NButton>
                <RouterLink :to="orgPath(auth.currentOrgSlug, `lists/${item.id}`)" class="text-[var(--foreground)] hover:underline">
                  {{ t('lists.action.view') }}
                </RouterLink>
              </div>
            </div>
          </div>
        </div>
      </section>
      </template>
    </div>

    <NModal v-model:show="showCreate" preset="card" :title="t('lists.create.title')" class="max-w-md">
      <NForm @submit.prevent="handleCreate">
        <NFormItem :label="t('lists.create.nameLabel')">
          <NInput
            v-model:value="createForm.title"
            :placeholder="t('lists.create.namePlaceholder')"
          />
        </NFormItem>
        <NFormItem :label="t('lists.create.descLabel')">
          <NInput v-model:value="createForm.description" type="textarea" :rows="2" />
        </NFormItem>
        <div class="flex justify-end gap-2">
          <NButton @click="showCreate = false">{{ t('common.action.cancel') }}</NButton>
          <NButton type="primary" :loading="creating" attr-type="submit">
            {{ t('common.action.create') }}
          </NButton>
        </div>
      </NForm>
    </NModal>
  </div>
</template>
