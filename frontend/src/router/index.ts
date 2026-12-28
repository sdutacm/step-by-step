import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { defaultOrgHomePath, PERSONAL_ORG_SLUG } from '@/utils/orgRoute'

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/login',
      name: 'login',
      component: () => import('@/features/auth/LoginPage.vue'),
      meta: { public: true },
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
            },
            {
              path: 'plans/:planId',
              name: 'plan-matrix',
              component: () => import('@/features/plans/PlanMatrixPage.vue'),
            },
            {
              path: 'lists',
              name: 'lists',
              component: () => import('@/features/problem-lists/ProblemListsPage.vue'),
            },
            {
              path: 'lists/:listId',
              name: 'list-detail',
              component: () => import('@/features/problem-lists/ProblemListDetailPage.vue'),
            },
            {
              path: 'submissions',
              name: 'submissions',
              component: () => import('@/features/submissions/SubmissionsPage.vue'),
            },
            {
              path: 'members',
              name: 'members',
              component: () => import('@/features/orgs/MembersPage.vue'),
            },
            {
              path: 'invites',
              name: 'invites',
              component: () => import('@/features/orgs/InvitesPage.vue'),
            },
            {
              path: ':pathMatch(.*)*',
              name: 'org-not-found',
              component: () => import('@/features/errors/NotFoundPage.vue'),
            },
          ],
        },
        {
          path: 'problems/:source/:remoteId',
          name: 'problem-detail',
          component: () => import('@/features/problems/ProblemDetailPage.vue'),
        },
        {
          path: 'orgs',
          name: 'orgs',
          component: () => import('@/features/orgs/OrgsPage.vue'),
        },
        {
          path: 'admin/jobs',
          name: 'scheduled-jobs',
          component: () => import('@/features/admin/ScheduledJobsPage.vue'),
        },
        {
          path: 'admin/logs',
          name: 'scrape-logs',
          component: () => import('@/features/admin/ScrapeLogsPage.vue'),
        },
        {
          path: 'users/:username',
          name: 'user-profile',
          component: () => import('@/features/users/UserProfilePage.vue'),
        },
        {
          path: 'join/:code?',
          name: 'join',
          component: () => import('@/features/auth/JoinOrgPage.vue'),
        },
        {
          path: 'bindings',
          name: 'bindings',
          component: () => import('@/features/settings/BindingsPage.vue'),
        },
        {
          path: 'stats',
          name: 'stats',
          component: () => import('@/features/public/StatsPage.vue'),
          meta: { public: true },
        },
        {
          path: 'about',
          name: 'about',
          component: () => import('@/features/public/AboutPage.vue'),
          meta: { public: true },
        },
        {
          path: ':pathMatch(.*)*',
          name: 'not-found',
          component: () => import('@/features/errors/NotFoundPage.vue'),
          meta: { public: true },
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
