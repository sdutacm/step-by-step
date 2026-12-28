<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NAvatar, NButton, NIcon, NSelect, NTooltip } from 'naive-ui'
import {
  Building2,
  ClipboardList,
  History,
  KeyRound,
  Link2,
  ListChecks,
  LogOut,
  Moon,
  ScrollText,
  Sun,
  Ticket,
  Users,
} from 'lucide-vue-next'
import { useAuthStore } from '@/stores/auth'
import { useThemeStore } from '@/stores/theme'
import BrandMark from '@/components/ui/BrandMark.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const theme = useThemeStore()
const joinModalCode = ref('')

const orgOptions = computed(() =>
  auth.activeOrgs.map((o) => ({
    label: o.name,
    value: o.org_id,
  })),
)

interface NavItem {
  label: string
  to: string
  icon: unknown
  visible: boolean
}

const navItems = computed<NavItem[]>(() => [
  {
    label: '计划',
    to: '/plans',
    icon: ClipboardList,
    visible: true,
  },
  {
    label: '题单',
    to: '/lists',
    icon: ListChecks,
    visible: true,
  },
  {
    label: '提交记录',
    to: '/submissions',
    icon: History,
    visible: true,
  },
  {
    label: '成员',
    to: '/members',
    icon: Users,
    visible: Boolean(auth.currentOrgId && auth.isCurrentOrgAdmin),
  },
  {
    label: '邀请码',
    to: '/invites',
    icon: Ticket,
    visible: Boolean(auth.currentOrgId && auth.isCurrentOrgAdmin),
  },
  {
    label: '组织',
    to: '/orgs',
    icon: Building2,
    visible: Boolean(auth.user?.is_superadmin),
  },
  {
    label: '抓取日志',
    to: '/admin/logs',
    icon: ScrollText,
    visible: Boolean(auth.user?.is_superadmin),
  },
])

function isActive(path: string) {
  return route.path === path || route.path.startsWith(`${path}/`)
}

function handleOrgChange(orgId: number | null) {
  auth.setCurrentOrg(orgId)
  if (route.path.startsWith('/plans/')) {
    router.push('/plans')
  }
}

async function handleLogout() {
  await auth.logout()
  router.push('/login')
}

function goJoinInvite() {
  const code = joinModalCode.value.trim()
  if (code) {
    router.push(`/join/${encodeURIComponent(code)}`)
    joinModalCode.value = ''
  } else {
    router.push('/join')
  }
}
</script>

<template>
  <div class="flex h-screen w-screen overflow-hidden bg-[var(--background)]">
    <!-- Persistent Sidebar -->
    <aside
      class="flex w-56 shrink-0 flex-col border-r border-[var(--border)] bg-[var(--sidebar)] text-[var(--sidebar-foreground)]"
    >
      <!-- Brand + Org Switcher -->
      <div class="border-b border-[var(--border)] px-3 py-3">
        <div class="flex items-center justify-between px-1 pb-2.5">
          <div class="flex items-center gap-2">
            <BrandMark :size="22" class="shrink-0 text-[var(--foreground)]" />
            <span class="text-sm font-semibold tracking-tight text-[var(--foreground)]">
              Step-by-Step
            </span>
          </div>
          <NTooltip trigger="hover">
            <template #trigger>
              <NButton quaternary size="tiny" @click="theme.toggle">
                <template #icon>
                  <NIcon :size="15">
                    <Sun v-if="theme.isDark" />
                    <Moon v-else />
                  </NIcon>
                </template>
              </NButton>
            </template>
            {{ theme.isDark ? '切换浅色' : '切换深色' }}
          </NTooltip>
        </div>

        <NSelect
          v-if="orgOptions.length > 0"
          :value="auth.currentOrgId"
          :options="orgOptions"
          :consistent-menu-width="false"
          size="small"
          placeholder="选择组织"
          @update:value="handleOrgChange"
        />
        <button
          v-else
          type="button"
          class="flex w-full items-center gap-1.5 rounded-[var(--radius-sm)] border border-dashed border-[var(--border)] px-2.5 py-1.5 text-xs text-[var(--muted-foreground)] transition-colors hover:bg-[var(--accent)] hover:text-[var(--foreground)]"
          @click="goJoinInvite"
        >
          <NIcon :size="14"><KeyRound /></NIcon>
          <span>凭邀请码加入组织</span>
        </button>
      </div>

      <!-- Primary Navigation -->
      <nav class="flex-1 space-y-0.5 overflow-y-auto px-2 py-2.5">
        <RouterLink
          v-for="item in navItems.filter((n) => n.visible)"
          :key="item.to"
          :to="item.to"
          class="flex items-center gap-2.5 rounded-[var(--radius-sm)] px-2.5 py-1.5 text-[13px] font-medium transition-colors"
          :class="
            isActive(item.to)
              ? 'bg-[var(--muted)] text-[var(--foreground)]'
              : 'text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)]'
          "
        >
          <NIcon :size="16"><component :is="item.icon" /></NIcon>
          <span>{{ item.label }}</span>
        </RouterLink>
      </nav>

      <!-- Footer: Bindings, Join & Account -->
      <div class="space-y-0.5 border-t border-[var(--border)] px-2 py-2.5">
        <RouterLink
          to="/join"
          class="flex items-center gap-2.5 rounded-[var(--radius-sm)] px-2.5 py-1.5 text-[13px] font-medium transition-colors"
          :class="
            isActive('/join')
              ? 'bg-[var(--muted)] text-[var(--foreground)]'
              : 'text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)]'
          "
        >
          <NIcon :size="16"><KeyRound /></NIcon>
          <span>加入组织</span>
        </RouterLink>

        <RouterLink
          to="/bindings"
          class="flex items-center gap-2.5 rounded-[var(--radius-sm)] px-2.5 py-1.5 text-[13px] font-medium transition-colors"
          :class="
            isActive('/bindings')
              ? 'bg-[var(--muted)] text-[var(--foreground)]'
              : 'text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)]'
          "
        >
          <NIcon :size="16"><Link2 /></NIcon>
          <span>账号绑定</span>
        </RouterLink>

        <div class="mt-2 flex items-center justify-between gap-2 px-2 pt-2">
          <RouterLink
            v-if="auth.user"
            :to="`/users/${encodeURIComponent(auth.user.sdut_username)}`"
            class="flex min-w-0 flex-1 items-center gap-2 rounded-[var(--radius-sm)] px-1 py-1 transition-colors hover:bg-[var(--accent)]"
          >
            <NAvatar
              round
              :size="26"
              :src="auth.user.avatar_url || undefined"
              class="shrink-0"
            >
              {{ (auth.user.nickname || auth.user.sdut_username).slice(0, 1).toUpperCase() }}
            </NAvatar>
            <div class="min-w-0">
              <p class="truncate text-xs font-medium text-[var(--foreground)]">
                {{ auth.user.nickname || auth.user.sdut_username }}
              </p>
              <p class="truncate text-[11px] text-[var(--muted-foreground)]">
                {{ auth.user.sdut_username }}
              </p>
            </div>
          </RouterLink>
          <NTooltip trigger="hover">
            <template #trigger>
              <NButton quaternary size="tiny" @click="handleLogout">
                <template #icon>
                  <NIcon :size="14"><LogOut /></NIcon>
                </template>
              </NButton>
            </template>
            退出登录
          </NTooltip>
        </div>
      </div>
    </aside>

    <!-- Main Workspace -->
    <main class="flex min-w-0 flex-1 flex-col overflow-hidden bg-[var(--background)]">
      <RouterView />
    </main>
  </div>
</template>
