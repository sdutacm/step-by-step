<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { NButton } from 'naive-ui'
import EmptyState from '@/components/ui/EmptyState.vue'
import { useAuthStore } from '@/stores/auth'
import { defaultOrgHomePath, PERSONAL_ORG_SLUG } from '@/utils/orgRoute'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const { t } = useI18n()

const routeOrgSlug = computed(() =>
  typeof route.params.orgSlug === 'string' ? route.params.orgSlug : '',
)

const isValidOrg = computed(() => {
  if (!routeOrgSlug.value) return false
  if (routeOrgSlug.value === PERSONAL_ORG_SLUG) return true
  return auth.findOrgBySlug(routeOrgSlug.value) !== null
})

function goBackToMySpace() {
  router.push(defaultOrgHomePath(auth.currentOrgSlug))
}
</script>

<template>
  <RouterView v-if="isValidOrg" />
  <div v-else class="flex h-full items-center justify-center p-6">
    <EmptyState
      :title="t('shell.orgNotFound.title')"
      :description="t('shell.orgNotFound.description', { slug: routeOrgSlug })"
    >
      <template #action>
        <NButton type="primary" size="small" @click="goBackToMySpace">
          {{ t('shell.orgNotFound.backAction') }}
        </NButton>
      </template>
    </EmptyState>
  </div>
</template>
