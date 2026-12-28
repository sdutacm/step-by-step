<script setup lang="ts">
defineProps<{
  title: string
  description?: string
}>()
</script>

<template>
  <div class="flex flex-col items-center justify-center px-6 py-16 text-center">
    <p class="text-sm font-medium text-[var(--foreground)]">{{ title }}</p>
    <p v-if="description" class="mt-1 max-w-md text-xs text-[var(--muted-foreground)]">
      {{ description }}
    </p>
    <div v-if="$slots.action" class="mt-4">
      <slot name="action" />
    </div>
  </div>
</template>
