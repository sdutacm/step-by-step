import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { api } from '@/api/client'
import type { CurrentUser, OrgSummary } from '@/api/types'
import { PERSONAL_ORG_SLUG } from '@/utils/orgRoute'

const ORG_KEY = 'sbs_current_org_id'

function readStoredOrgId(): number | null {
  const raw = localStorage.getItem(ORG_KEY)
  if (!raw || raw === PERSONAL_ORG_SLUG) return null
  const parsed = Number(raw)
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null
}

export const useAuthStore = defineStore('auth', () => {
  const user = ref<CurrentUser | null>(null)
  const initialized = ref(false)
  const currentOrgId = ref<number | null>(readStoredOrgId())

  const activeOrgs = computed<OrgSummary[]>(() =>
    (user.value?.organizations ?? []).filter((o) => o.status === 'active'),
  )

  const currentOrg = computed<OrgSummary | null>(() => {
    if (currentOrgId.value === null) return null
    return activeOrgs.value.find((o) => o.org_id === currentOrgId.value) ?? null
  })

  const currentOrgSlug = computed<string>(() => currentOrg.value?.slug ?? PERSONAL_ORG_SLUG)

  const isCurrentOrgAdmin = computed(() => {
    if (currentOrg.value === null) return false
    if (user.value?.is_superadmin) return true
    return currentOrg.value.role === 'org_admin'
  })

  function findOrgBySlug(slug: string): OrgSummary | null {
    return activeOrgs.value.find((o) => o.slug === slug) ?? null
  }

  function syncDefaultOrg() {
    if (activeOrgs.value.length === 0) {
      currentOrgId.value = null
      localStorage.setItem(ORG_KEY, PERSONAL_ORG_SLUG)
      return
    }
    if (localStorage.getItem(ORG_KEY) === PERSONAL_ORG_SLUG) {
      currentOrgId.value = null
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
      localStorage.setItem(ORG_KEY, PERSONAL_ORG_SLUG)
    } else {
      localStorage.setItem(ORG_KEY, String(orgId))
    }
  }

  function setCurrentOrgBySlug(slug: string): boolean {
    if (slug === PERSONAL_ORG_SLUG) {
      setCurrentOrg(null)
      return true
    }
    const org = findOrgBySlug(slug)
    if (!org) return false
    setCurrentOrg(org.org_id)
    return true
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
    currentOrgId.value = null
    localStorage.removeItem(ORG_KEY)
  }

  return {
    user,
    initialized,
    currentOrgId,
    activeOrgs,
    currentOrg,
    currentOrgSlug,
    isCurrentOrgAdmin,
    findOrgBySlug,
    setCurrentOrg,
    setCurrentOrgBySlug,
    fetchMe,
    login,
    logout,
  }
})
