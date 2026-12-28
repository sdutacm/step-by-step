<script setup lang="ts">
import { computed, h, type Component } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NAvatar, NButton, NDropdown, NIcon, NSelect, NTooltip } from 'naive-ui'
import { useI18n } from 'vue-i18n'
import {
  BarChart3,
  Building2,
  ClipboardList,
  Clock,
  History,
  Info,
  KeyRound,
  Link2,
  ListChecks,
  LogIn,
  LogOut,
  Monitor,
  Moon,
  ScrollText,
  Sun,
  Ticket,
  Users,
} from 'lucide-vue-next'
import { useAuthStore } from '@/stores/auth'
import { LOCALE_LABELS, type Locale } from '@/i18n'
import { useThemeStore, type ThemePreference } from '@/stores/theme'
import { defaultOrgHomePath, orgPath, PERSONAL_ORG_SLUG } from '@/utils/orgRoute'
import BrandMark from '@/components/ui/BrandMark.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const theme = useThemeStore()
const { t, locale } = useI18n()

const localeOptions = (Object.keys(LOCALE_LABELS) as Locale[]).map((value) => ({
  label: LOCALE_LABELS[value],
  key: value,
}))

const themeIcons: Record<ThemePreference, Component> = {
  light: Sun,
  dark: Moon,
  system: Monitor,
}

const themeOptions = computed(() =>
  (['light', 'dark', 'system'] as ThemePreference[]).map((value) => ({
    label: t(`shell.theme.${value}`),
    key: value,
    icon: () => h(NIcon, null, { default: () => h(themeIcons[value]) }),
  })),
)

// Button icon reflects the *effective* appearance in "system" mode.
const themeButtonIcon = computed(() =>
  theme.preference === 'system'
    ? Monitor
    : theme.isDark
      ? Moon
      : Sun,
)

const orgOptions = computed(() => [
  ...auth.activeOrgs.map((o) => ({
    label: o.name,
    value: o.slug,
  })),
  {
    label: t('shell.personalSpace'),
    value: PERSONAL_ORG_SLUG,
  },
])

interface NavItem {
  label: string
  to: string
  icon: unknown
  visible: boolean
}

const navItems = computed<NavItem[]>(() => {
  if (!auth.user) {
    return [
      {
        label: t('shell.nav.stats'),
        to: '/stats',
        icon: BarChart3,
        visible: true,
      },
      {
        label: t('shell.nav.about'),
        to: '/about',
        icon: Info,
        visible: true,
      },
    ]
  }

  const slug = auth.currentOrgSlug
  return [
    {
      label: t('shell.nav.plans'),
      to: orgPath(slug, 'plans'),
      icon: ClipboardList,
      visible: true,
    },
    {
      label: t('shell.nav.lists'),
      to: orgPath(slug, 'lists'),
      icon: ListChecks,
      visible: true,
    },
    {
      label: t('shell.nav.submissions'),
      to: orgPath(slug, 'submissions'),
      icon: History,
      visible: true,
    },
    {
      label: t('shell.nav.members'),
      to: orgPath(slug, 'members'),
      icon: Users,
      visible: Boolean(auth.currentOrgId && auth.isCurrentOrgAdmin),
    },
    {
      label: t('shell.nav.invites'),
      to: orgPath(slug, 'invites'),
      icon: Ticket,
      visible: Boolean(auth.currentOrgId && auth.isCurrentOrgAdmin),
    },
    {
      label: t('shell.nav.orgs'),
      to: '/orgs',
      icon: Building2,
      visible: Boolean(auth.user?.is_superadmin),
    },
    {
      label: t('shell.nav.jobs'),
      to: '/admin/jobs',
      icon: Clock,
      visible: Boolean(auth.user?.is_superadmin),
    },
    {
      label: t('shell.nav.logs'),
      to: '/admin/logs',
      icon: ScrollText,
      visible: Boolean(auth.user?.is_superadmin),
    },
  ]
})

function isActive(path: string) {
  return route.path === path || route.path.startsWith(`${path}/`)
}

function handleOrgChange(newSlug: string) {
  if (!auth.setCurrentOrgBySlug(newSlug)) return

  // Only navigate when currently inside an /org/:orgSlug/... route;
  // global pages (problems, users, bindings, orgs, etc.) stay put.
  if (typeof route.params.orgSlug !== 'string') return

  const routeName = typeof route.name === 'string' ? route.name : ''
  const isInvalidCurrentOrg =
    route.params.orgSlug !== PERSONAL_ORG_SLUG && !auth.findOrgBySlug(route.params.orgSlug)

  if (isInvalidCurrentOrg) {
    router.push(defaultOrgHomePath(newSlug))
    return
  }

  if (routeName === 'plan-matrix') {
    router.push(orgPath(newSlug, 'plans'))
  } else if (routeName === 'list-detail') {
    router.push(orgPath(newSlug, 'lists'))
  } else if (routeName === 'members' || routeName === 'invites') {
    if (auth.currentOrgId && auth.isCurrentOrgAdmin) {
      router.push(orgPath(newSlug, routeName))
    } else {
      router.push(defaultOrgHomePath(newSlug))
    }
  } else if (routeName === 'plans' || routeName === 'lists' || routeName === 'submissions') {
    router.push(orgPath(newSlug, routeName))
  } else {
    router.push(defaultOrgHomePath(newSlug))
  }
}

async function handleLogout() {
  await auth.logout()
  router.push('/login')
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
          <div class="flex items-center gap-0.5">
            <NDropdown
              trigger="click"
              :options="localeOptions"
              :value="locale"
              @select="(key: Locale) => (locale = key)"
            >
              <NButton quaternary size="tiny" :aria-label="LOCALE_LABELS[locale as Locale]">
                <template #icon>
                  <NIcon :size="15">
                    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                      <path d="M0 0h24v24H0z" fill="none" />
                      <path
                        d="M12.87 15.07l-2.54-2.51.03-.03c1.74-1.94 2.98-4.17 3.71-6.53H17V4h-7V2H8v2H1v1.99h11.17C11.5 7.92 10.44 9.75 9 11.35 8.07 10.32 7.3 9.19 6.69 8h-2c.73 1.63 1.73 3.17 2.98 4.56l-5.09 5.02L4 19l5-5 3.11 3.11.76-2.04zM18.5 10h-2L12 22h2l1.12-3h4.75L21 22h2l-4.5-12zm-2.62 7l1.62-4.33L19.12 17h-3.24z"
                      />
                    </svg>
                  </NIcon>
                </template>
              </NButton>
            </NDropdown>
          <NDropdown
            trigger="click"
            :options="themeOptions"
            :value="theme.preference"
            @select="(key: ThemePreference) => theme.setPreference(key)"
          >
            <NButton
              quaternary
              size="tiny"
              :aria-label="t('shell.theme.label')"
              :title="t('shell.theme.label')"
            >
              <template #icon>
                <NIcon :size="15">
                  <component :is="themeButtonIcon" />
                </NIcon>
              </template>
            </NButton>
          </NDropdown>
          </div>
        </div>

        <NSelect
          v-if="auth.user"
          :value="auth.currentOrgSlug"
          :options="orgOptions"
          :consistent-menu-width="false"
          size="small"
          :placeholder="t('shell.selectOrg')"
          @update:value="handleOrgChange"
        />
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

      <!-- Footer: Public links, Bindings, Join & Account -->
      <div class="space-y-0.5 border-t border-[var(--border)] px-2 py-2.5">
        <template v-if="auth.user">
          <RouterLink
            to="/stats"
            class="flex items-center gap-2.5 rounded-[var(--radius-sm)] px-2.5 py-1.5 text-[13px] font-medium transition-colors"
            :class="
              isActive('/stats')
                ? 'bg-[var(--muted)] text-[var(--foreground)]'
                : 'text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)]'
            "
          >
            <NIcon :size="16"><BarChart3 /></NIcon>
            <span>{{ t('shell.nav.stats') }}</span>
          </RouterLink>

          <RouterLink
            to="/about"
            class="flex items-center gap-2.5 rounded-[var(--radius-sm)] px-2.5 py-1.5 text-[13px] font-medium transition-colors"
            :class="
              isActive('/about')
                ? 'bg-[var(--muted)] text-[var(--foreground)]'
                : 'text-[var(--muted-foreground)] hover:bg-[var(--accent)] hover:text-[var(--foreground)]'
            "
          >
            <NIcon :size="16"><Info /></NIcon>
            <span>{{ t('shell.nav.about') }}</span>
          </RouterLink>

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
            <span>{{ t('shell.join') }}</span>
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
            <span>{{ t('shell.bindings') }}</span>
          </RouterLink>

          <div class="mt-2 flex items-center justify-between gap-2 px-2 pt-2">
            <RouterLink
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
              {{ t('shell.logout') }}
            </NTooltip>
          </div>
        </template>

        <template v-else>
          <RouterLink
            to="/login"
            class="flex items-center gap-2.5 rounded-[var(--radius-sm)] px-2.5 py-1.5 text-[13px] font-medium text-[var(--foreground)] transition-colors hover:bg-[var(--accent)]"
          >
            <NIcon :size="16"><LogIn /></NIcon>
            <span>{{ t('shell.login') }}</span>
          </RouterLink>
        </template>
      </div>
    </aside>

    <!-- Main Workspace -->
    <main class="flex min-w-0 flex-1 flex-col overflow-hidden bg-[var(--background)]">
      <RouterView />
    </main>
  </div>
</template>
