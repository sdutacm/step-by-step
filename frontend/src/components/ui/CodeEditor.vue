<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { EditorState, Compartment } from '@codemirror/state'
import { EditorView, keymap } from '@codemirror/view'
import { basicSetup } from 'codemirror'
import { cpp } from '@codemirror/lang-cpp'
import { python } from '@codemirror/lang-python'
import { java } from '@codemirror/lang-java'
import { oneDark } from '@codemirror/theme-one-dark'

const props = defineProps<{
  modelValue: string
  language?: string
  dark?: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: string]
  submit: []
}>()

const container = ref<HTMLDivElement | null>(null)
let view: EditorView | null = null
const langCompartment = new Compartment()
const themeCompartment = new Compartment()

function resolveLanguage(lang?: string) {
  const lower = (lang || '').toLowerCase()
  if (lower.includes('py')) return python()
  if (lower.includes('java')) return java()
  return cpp()
}

onMounted(() => {
  if (!container.value) return
  const state = EditorState.create({
    doc: props.modelValue,
    extensions: [
      basicSetup,
      langCompartment.of(resolveLanguage(props.language)),
      themeCompartment.of(props.dark ? oneDark : []),
      keymap.of([
        {
          key: 'Mod-Enter',
          run: () => {
            emit('submit')
            return true
          },
        },
      ]),
      EditorView.updateListener.of((update) => {
        if (update.docChanged) {
          emit('update:modelValue', update.state.doc.toString())
        }
      }),
      EditorView.theme({
        '&': { height: '100%', fontSize: '13px' },
        '.cm-scroller': { overflow: 'auto', fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace' },
      }),
    ],
  })
  view = new EditorView({ state, parent: container.value })
})

watch(
  () => props.language,
  (lang) => {
    view?.dispatch({ effects: langCompartment.reconfigure(resolveLanguage(lang)) })
  },
)

watch(
  () => props.dark,
  (dark) => {
    view?.dispatch({ effects: themeCompartment.reconfigure(dark ? oneDark : []) })
  },
)

watch(
  () => props.modelValue,
  (val) => {
    if (view && val !== view.state.doc.toString()) {
      view.dispatch({
        changes: { from: 0, to: view.state.doc.length, insert: val },
      })
    }
  },
)

onBeforeUnmount(() => {
  view?.destroy()
})
</script>

<template>
  <div ref="container" class="h-full w-full overflow-hidden" />
</template>
