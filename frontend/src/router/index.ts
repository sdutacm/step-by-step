import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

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
      redirect: '/plans',
      children: [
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
          path: 'problems/:source/:remoteId',
          name: 'problem-by-key',
          component: () => import('@/features/problems/ProblemDetailPage.vue'),
        },
        {
          path: 'problems/:problemId(\\d+)',
          name: 'problem-detail',
          component: () => import('@/features/problems/ProblemDetailPage.vue'),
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
          path: 'orgs',
          name: 'orgs',
          component: () => import('@/features/orgs/OrgsPage.vue'),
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
      ],
    },
  ],
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  if (!auth.initialized) {
    await auth.fetchMe()
  }

  if (to.meta.public) {
    if (auth.user && to.name === 'login') {
      return '/plans'
    }
    return true
  }

  if (!auth.user) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  return true
})
