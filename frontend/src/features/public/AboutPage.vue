<script setup lang="ts">
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { NButton, NIcon, NTag } from 'naive-ui'
import { BarChart3, Code2, Layers, ListChecks, TrendingUp } from 'lucide-vue-next'
import BrandMark from '@/components/ui/BrandMark.vue'
import PageHeader from '@/components/ui/PageHeader.vue'
import { useAuthStore } from '@/stores/auth'
import { defaultOrgHomePath } from '@/utils/orgRoute'

const router = useRouter()
const auth = useAuthStore()
const { t } = useI18n()

function goPrimary() {
  if (auth.user) {
    router.push(defaultOrgHomePath(auth.currentOrgSlug))
  } else {
    router.push('/login')
  }
}
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeader :title="t('about.title')" :subtitle="t('about.subtitle')" />

    <div class="flex-1 overflow-y-auto px-6 py-5">
      <div class="mx-auto max-w-5xl space-y-6">
        <!-- Hero -->
        <section
          class="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-5"
        >
          <div class="flex flex-wrap items-center justify-between gap-4">
            <div>
              <div class="flex items-center gap-2.5">
                <BrandMark :size="26" class="text-[var(--foreground)]" />
                <span class="text-base font-semibold tracking-tight text-[var(--foreground)]">
                  Step-by-Step
                </span>
                <NTag size="small" :bordered="false">v0.1.0</NTag>
              </div>
              <p class="mt-2 text-xs text-[var(--muted-foreground)]">
                {{ t('about.hero.tagline') }}
              </p>
            </div>
            <div class="flex items-center gap-2">
              <NButton size="small" @click="router.push('/stats')">
                <template #icon>
                  <NIcon :size="14"><BarChart3 /></NIcon>
                </template>
                {{ t('about.hero.viewStats') }}
              </NButton>
              <NButton type="primary" size="small" @click="goPrimary">
                {{ auth.user ? t('about.hero.enterSpace') : t('about.hero.signIn') }}
              </NButton>
            </div>
          </div>
        </section>

        <!-- Features -->
        <section>
          <h2 class="mb-3 text-xs font-medium uppercase tracking-wide text-[var(--muted-foreground)]">
            {{ t('about.features.title') }}
          </h2>
          <div class="grid gap-3 sm:grid-cols-2">
            <div class="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-4">
              <div class="flex items-center gap-2 text-sm font-medium text-[var(--foreground)]">
                <NIcon :size="16"><Layers /></NIcon>
                <span>{{ t('about.features.orgMatrix.title') }}</span>
              </div>
              <p class="mt-1.5 text-xs leading-relaxed text-[var(--muted-foreground)]">
                {{ t('about.features.orgMatrix.desc') }}
              </p>
            </div>

            <div class="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-4">
              <div class="flex items-center gap-2 text-sm font-medium text-[var(--foreground)]">
                <NIcon :size="16"><Code2 /></NIcon>
                <span>{{ t('about.features.remoteJudge.title') }}</span>
              </div>
              <p class="mt-1.5 text-xs leading-relaxed text-[var(--muted-foreground)]">
                {{ t('about.features.remoteJudge.desc') }}
              </p>
            </div>

            <div class="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-4">
              <div class="flex items-center gap-2 text-sm font-medium text-[var(--foreground)]">
                <NIcon :size="16"><ListChecks /></NIcon>
                <span>{{ t('about.features.curatedLists.title') }}</span>
              </div>
              <p class="mt-1.5 text-xs leading-relaxed text-[var(--muted-foreground)]">
                {{ t('about.features.curatedLists.desc') }}
              </p>
            </div>

            <div class="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-4">
              <div class="flex items-center gap-2 text-sm font-medium text-[var(--foreground)]">
                <NIcon :size="16"><TrendingUp /></NIcon>
                <span>{{ t('about.features.profile.title') }}</span>
              </div>
              <p class="mt-1.5 text-xs leading-relaxed text-[var(--muted-foreground)]">
                {{ t('about.features.profile.desc') }}
              </p>
            </div>
          </div>
        </section>

        <!-- Supported Platforms -->
        <section
          class="rounded-[var(--radius)] border border-[var(--border)] bg-[var(--card)] p-5"
        >
          <h2 class="text-sm font-semibold text-[var(--foreground)]">
            {{ t('about.platforms.title') }}
          </h2>
          <div class="mt-3 overflow-x-auto">
            <table class="w-full text-left text-xs">
              <thead>
                <tr class="border-b border-[var(--border)] text-[var(--muted-foreground)]">
                  <th class="py-2 pr-4 font-medium">{{ t('about.platforms.colPlatform') }}</th>
                  <th class="py-2 pr-4 font-medium">{{ t('about.platforms.colCapabilities') }}</th>
                  <th class="py-2 font-medium">{{ t('about.platforms.colAuth') }}</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-[var(--border)]">
                <tr>
                  <td class="py-2.5 pr-4 font-medium text-[var(--foreground)]">SDUTOJ</td>
                  <td class="py-2.5 pr-4 text-[var(--muted-foreground)]">
                    {{ t('about.platforms.sdut.capabilities') }}
                  </td>
                  <td class="py-2.5 text-[var(--muted-foreground)]">
                    {{ t('about.platforms.sdut.auth') }}
                  </td>
                </tr>
                <tr>
                  <td class="py-2.5 pr-4 font-medium text-[var(--foreground)]">Codeforces</td>
                  <td class="py-2.5 pr-4 text-[var(--muted-foreground)]">
                    {{ t('about.platforms.codeforces.capabilities') }}
                  </td>
                  <td class="py-2.5 text-[var(--muted-foreground)]">
                    {{ t('about.platforms.codeforces.auth') }}
                  </td>
                </tr>
                <tr>
                  <td class="py-2.5 pr-4 font-medium text-[var(--foreground)]">OpenJudge</td>
                  <td class="py-2.5 pr-4 text-[var(--muted-foreground)]">
                    {{ t('about.platforms.openjudge.capabilities') }}
                  </td>
                  <td class="py-2.5 text-[var(--muted-foreground)]">
                    {{ t('about.platforms.openjudge.auth') }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </div>
  </div>
</template>
