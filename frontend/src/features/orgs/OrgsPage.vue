<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  NButton,
  NForm,
  NFormItem,
  NInput,
  NModal,
  NSwitch,
  NTag,
  useDialog,
  useMessage,
} from 'naive-ui'
import PageHeader from '@/components/ui/PageHeader.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import { api, ApiError } from '@/api/client'
import type { OrgItem } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const auth = useAuthStore()
const message = useMessage()
const dialog = useDialog()

const orgs = ref<OrgItem[]>([])
const loading = ref(false)
const showCreate = ref(false)
const creating = ref(false)
const form = ref({ slug: '', name: '', description: '' })

async function loadOrgs() {
  loading.value = true
  try {
    orgs.value = await api.get<OrgItem[]>('/orgs')
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '加载组织失败')
  } finally {
    loading.value = false
  }
}

async function handleCreate() {
  if (!form.value.slug.trim() || !form.value.name.trim()) {
    message.warning('请填写组织标识与名称')
    return
  }
  creating.value = true
  try {
    await api.post('/orgs', {
      slug: form.value.slug.trim().toLowerCase(),
      name: form.value.name.trim(),
      description: form.value.description.trim(),
    })
    showCreate.value = false
    form.value = { slug: '', name: '', description: '' }
    await loadOrgs()
    await auth.fetchMe()
    message.success('组织已创建')
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '创建失败')
  } finally {
    creating.value = false
  }
}

async function toggleActive(org: OrgItem, val: boolean) {
  try {
    await api.patch(`/orgs/${org.id}`, { is_active: val })
    org.is_active = val
    message.success(val ? '组织已启用' : '组织已停用')
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '操作失败')
  }
}

function confirmDelete(org: OrgItem) {
  dialog.error({
    title: `删除「${org.name}」？`,
    content: '将永久删除该组织及其成员关系、邀请码与计划配置，无法恢复。',
    positiveText: '删除组织',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await api.delete(`/orgs/${org.id}`)
        await loadOrgs()
        await auth.fetchMe()
        message.success('组织已删除')
      } catch (err) {
        message.error(err instanceof ApiError ? err.message : '删除失败')
      }
    },
  })
}

function openOrgMembers(org: OrgItem) {
  auth.setCurrentOrg(org.id)
  router.push('/members')
}

onMounted(loadOrgs)
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeader title="组织" subtitle="超级管理员全局组织管理">
      <template #actions>
        <NButton type="primary" size="small" @click="showCreate = true">新建组织</NButton>
      </template>
    </PageHeader>

    <div class="flex-1 overflow-y-auto px-6 py-4">
      <EmptyState
        v-if="!loading && orgs.length === 0"
        title="暂无组织"
        description="创建第一个组织以管理班级或集训队成员与训练计划。"
      >
        <template #action>
          <NButton type="primary" size="small" @click="showCreate = true">新建组织</NButton>
        </template>
      </EmptyState>

      <div
        v-else
        class="overflow-hidden rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)]"
      >
        <table class="w-full border-collapse text-left text-[13px]">
          <thead>
            <tr class="border-b border-[var(--border)] bg-[var(--sidebar)] text-xs text-[var(--muted-foreground)]">
              <th class="px-4 py-2.5 font-medium">组织名称</th>
              <th class="px-4 py-2.5 font-medium">标识</th>
              <th class="px-4 py-2.5 text-right font-medium">成员</th>
              <th class="px-4 py-2.5 text-right font-medium">计划</th>
              <th class="px-4 py-2.5 font-medium">状态</th>
              <th class="px-4 py-2.5 text-right font-medium"></th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="org in orgs"
              :key="org.id"
              class="border-b border-[var(--border)] last:border-b-0 hover:bg-[var(--accent)]/50"
            >
              <td class="px-4 py-2.5">
                <div class="font-medium text-[var(--foreground)]">{{ org.name }}</div>
                <div v-if="org.description" class="text-xs text-[var(--muted-foreground)]">
                  {{ org.description }}
                </div>
              </td>
              <td class="px-4 py-2.5 font-mono text-xs text-[var(--muted-foreground)]">
                {{ org.slug }}
              </td>
              <td class="px-4 py-2.5 text-right tabular-nums">{{ org.member_count }}</td>
              <td class="px-4 py-2.5 text-right tabular-nums">{{ org.plan_count }}</td>
              <td class="px-4 py-2.5">
                <NSwitch
                  :value="org.is_active"
                  size="small"
                  @update:value="(v) => toggleActive(org, v)"
                />
                <NTag v-if="!org.is_active" size="tiny" class="ml-2">已停用</NTag>
              </td>
              <td class="px-4 py-2.5 text-right">
                <div class="flex justify-end gap-1">
                  <NButton size="tiny" quaternary @click="openOrgMembers(org)">
                    管理成员
                  </NButton>
                  <NButton size="tiny" quaternary type="error" @click="confirmDelete(org)">
                    删除
                  </NButton>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <NModal v-model:show="showCreate" preset="card" title="新建组织" class="max-w-md">
      <NForm @submit.prevent="handleCreate">
        <NFormItem label="组织标识（URL Slug）">
          <NInput v-model:value="form.slug" placeholder="例如 sdut-2026（仅小写字母、数字、-）" />
        </NFormItem>
        <NFormItem label="组织名称">
          <NInput v-model:value="form.name" placeholder="例如 2026 级算法集训队" />
        </NFormItem>
        <NFormItem label="简介（选填）">
          <NInput v-model:value="form.description" type="textarea" :rows="2" />
        </NFormItem>
        <div class="flex justify-end gap-2">
          <NButton @click="showCreate = false">取消</NButton>
          <NButton type="primary" :loading="creating" attr-type="submit">创建组织</NButton>
        </div>
      </NForm>
    </NModal>
  </div>
</template>
