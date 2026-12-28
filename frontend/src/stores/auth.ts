import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { api } from '@/api/client'
import type { CurrentUser, OrgSummary } from '@/api/types'

const ORG_KEY = 'sbs_current_org_id'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<CurrentUser | null>(null)
  const initialized = ref(false)
  const currentOrgId = ref<number | null>(
    Number(localStorage.getItem(ORG_KEY)) || null,
  )

  const activeOrgs = computed<OrgSummary[]>(() =>
    (user.value?.organizations ?? []).filter((o) => o.status === 'active'),
  )

  const currentOrg = computed<OrgSummary | null>(() => {
    if (currentOrgId.value === null) return null
    return activeOrgs.value.find((o) => o.org_id === currentOrgId.value) ?? null
  })

  const isCurrentOrgAdmin = computed(() => {
    if (user.value?.is_superadmin) return true
    return currentOrg.value?.role === 'org_admin'
  })

  function syncDefaultOrg() {
    if (activeOrgs.value.length === 0) {
      currentOrgId.value = null
      localStorage.removeItem(ORG_KEY)
      return
    }
    const stillValid = activeOrgs.value.some((o) => o.org_id === currentOrgId.value)
    if (!stillValid) {
      setCurrentOrg(activeOrgs.value[0].org_id)
    }
  }

  function setCurrentOrg(orgId: number | null) {
    currentOrgId.value = orgId
    if (orgId === null) {
      localStorage.removeItem(ORG_KEY)
    } else {
      localStorage.setItem(ORG_KEY, String(orgId))
    }
  }

  async function fetchMe() {
    try {
      user.value = await api.get<CurrentUser>('/auth/me')
      syncDefaultOrg()
    } catch {
      user.value = null
    } finally {
      initialized.value = true
    }
  }

  async function login(username: string, password: string) {
    user.value = await api.post<CurrentUser>('/auth/login', { username, password })
    initialized.value = true
    syncDefaultOrg()
    return user.value
  }

  async function logout() {
    await api.post('/auth/logout')
    user.value = null
    setCurrentOrg(null)
  }

  return {
    user,
    initialized,
    currentOrgId,
    activeOrgs,
    currentOrg,
    isCurrentOrgAdmin,
    setCurrentOrg,
    fetchMe,
    login,
    logout,
  }
})
