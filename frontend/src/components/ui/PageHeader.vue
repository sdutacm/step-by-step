<script setup lang="ts">
defineProps<{
  title: string
  subtitle?: string
}>()
</script>

<template>
  <header
    class="flex items-center justify-between gap-4 border-b border-[var(--border)] bg-[var(--background)] px-6 py-3.5"
  >
    <div class="min-w-0">
      <h1 class="truncate text-base font-semibold text-[var(--foreground)]">
        {{ title }}
      </h1>
      <p v-if="subtitle" class="mt-0.5 truncate text-xs text-[var(--muted-foreground)]">
        {{ subtitle }}
      </p>
    </div>
    <div class="flex shrink-0 items-center gap-2">
      <slot name="actions" />
    </div>
  </header>
</template>
