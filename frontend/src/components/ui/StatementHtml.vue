<script setup lang="ts">
import { nextTick, onMounted, ref, watch } from 'vue'
import renderMathInElement from 'katex/contrib/auto-render'
import 'katex/dist/katex.min.css'

const props = defineProps<{
  html: string
}>()

const container = ref<HTMLDivElement | null>(null)

function renderMath() {
  if (!container.value) return
  container.value.innerHTML = props.html || ''
  renderMathInElement(container.value, {
    delimiters: [
      { left: '$$$$$$', right: '$$$$$$', display: true },
      { left: '$$$', right: '$$$', display: false },
      { left: '$$', right: '$$', display: true },
      { left: '$', right: '$', display: false },
      { left: '\\[', right: '\\]', display: true },
      { left: '\\(', right: '\\)', display: false },
    ],
    ignoredTags: ['script', 'noscript', 'style', 'textarea', 'pre', 'code'],
    throwOnError: false,
    strict: false,
  })
}

onMounted(renderMath)
watch(
  () => props.html,
  async () => {
    await nextTick()
    renderMath()
  },
)
</script>

<template>
  <div ref="container" class="statement-prose" />
</template>
