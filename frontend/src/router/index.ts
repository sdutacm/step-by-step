import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { defaultOrgHomePath, PERSONAL_ORG_SLUG } from '@/utils/orgRoute'

declare module 'vue-router' {
  interface RouteMeta {
    titleKey?: string
  }
}

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/login',
      name: 'login',
      component: () => import('@/features/auth/LoginPage.vue'),
      meta: { public: true, titleKey: 'shell.login' },
    },
    {
      path: '/',
      component: () => import('@/layouts/AppShell.vue'),
      children: [
        {
          path: '',
          name: 'home',
          component: () => import('@/features/public/StatsPage.vue'),
          meta: { public: true },
        },
        {
          path: 'org/:orgSlug',
          component: () => import('@/layouts/OrgScopeLayout.vue'),
          children: [
            {
              path: '',
              redirect: (to) => {
                const slug =
                  typeof to.params.orgSlug === 'string' ? to.params.orgSlug : PERSONAL_ORG_SLUG
                return defaultOrgHomePath(slug)
              },
            },
        {
          path: 'plans',
          name: 'plans',
          component: () => import('@/features/plans/PlansPage.vue'),
          meta: { titleKey: 'shell.nav.plans' },
        },
        {
          path: 'plans/:planId',
          name: 'plan-matrix',
          component: () => import('@/features/plans/PlanMatrixPage.vue'),
          meta: { titleKey: 'matrix.title' },
        },
        {
          path: 'lists',
          name: 'lists',
          component: () => import('@/features/problem-lists/ProblemListsPage.vue'),
          meta: { titleKey: 'shell.nav.lists' },
        },
        {
          path: 'lists/:listId',
          name: 'list-detail',
          component: () => import('@/features/problem-lists/ProblemListDetailPage.vue'),
          meta: { titleKey: 'lists.detail.title' },
        },
        {
          path: 'submissions',
          name: 'submissions',
          component: () => import('@/features/submissions/SubmissionsPage.vue'),
          meta: { titleKey: 'shell.nav.submissions' },
        },
        {
          path: 'members',
          name: 'members',
          component: () => import('@/features/orgs/MembersPage.vue'),
          meta: { titleKey: 'shell.nav.members' },
        },
        {
          path: 'invites',
          name: 'invites',
          component: () => import('@/features/orgs/InvitesPage.vue'),
          meta: { titleKey: 'shell.nav.invites' },
        },
        {
          path: ':pathMatch(.*)*',
          name: 'org-not-found',
          component: () => import('@/features/errors/NotFoundPage.vue'),
          meta: { titleKey: 'shell.orgNotFound.title' },
        },
      ],
    },
        {
          path: 'problems/:source/:remoteId',
          name: 'problem-detail',
          component: () => import('@/features/problems/ProblemDetailPage.vue'),
          meta: { titleKey: 'submissions.table.problem' },
        },
        {
          path: 'orgs',
          name: 'orgs',
          component: () => import('@/features/orgs/OrgsPage.vue'),
          meta: { titleKey: 'shell.nav.orgs' },
        },
        {
          path: 'admin/jobs',
          name: 'scheduled-jobs',
          component: () => import('@/features/admin/ScheduledJobsPage.vue'),
          meta: { titleKey: 'shell.nav.jobs' },
        },
        {
          path: 'admin/logs',
          name: 'scrape-logs',
          component: () => import('@/features/admin/ScrapeLogsPage.vue'),
          meta: { titleKey: 'shell.nav.logs' },
        },
        {
          path: 'users/:username',
          name: 'user-profile',
          component: () => import('@/features/users/UserProfilePage.vue'),
          meta: { titleKey: 'users.title' },
        },
        {
          path: 'join/:code?',
          name: 'join',
          component: () => import('@/features/auth/JoinOrgPage.vue'),
          meta: { titleKey: 'shell.join' },
        },
        {
          path: 'bindings',
          name: 'bindings',
          component: () => import('@/features/settings/BindingsPage.vue'),
          meta: { titleKey: 'shell.bindings' },
        },
        {
          path: 'stats',
          name: 'stats',
          component: () => import('@/features/public/StatsPage.vue'),
          meta: { public: true, titleKey: 'shell.nav.stats' },
        },
        {
          path: 'about',
          name: 'about',
          component: () => import('@/features/public/AboutPage.vue'),
          meta: { public: true, titleKey: 'shell.nav.about' },
        },
        {
          path: ':pathMatch(.*)*',
          name: 'not-found',
          component: () => import('@/features/errors/NotFoundPage.vue'),
          meta: { public: true, titleKey: 'shell.notFound.title' },
        },
      ],
    },
  ],
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  if (!auth.initialized) {
    await auth.fetchMe()
  }

  if (to.name === 'home') {
    return auth.user ? defaultOrgHomePath(auth.currentOrgSlug) : '/stats'
  }

  if (to.meta.public) {
    if (auth.user && to.name === 'login') {
      return defaultOrgHomePath(auth.currentOrgSlug)
    }
    return true
  }

  if (!auth.user) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }

  if (typeof to.params.orgSlug === 'string' && to.params.orgSlug) {
    // Sync store to URL org slug when valid; invalid slugs keep existing stored org
    // and let OrgScopeLayout render the inaccessible empty state.
    auth.setCurrentOrgBySlug(to.params.orgSlug)
  }

  return true
})
