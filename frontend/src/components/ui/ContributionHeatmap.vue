<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { NTooltip } from 'naive-ui'
import type { HeatmapDayItem } from '@/api/types'

const { t } = useI18n()
const props = defineProps<{
  startDate: string
  endDate: string
  days: HeatmapDayItem[]
}>()

interface Cell {
  date: string
  count: number
  acCount: number
  level: 0 | 1 | 2 | 3 | 4
  inRange: boolean
}

function parseIsoDate(iso: string): Date {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(y, (m || 1) - 1, d || 1)
}

function formatIsoDate(dt: Date): string {
  const y = dt.getFullYear()
  const m = String(dt.getMonth() + 1).padStart(2, '0')
  const d = String(dt.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

function getLevel(count: number): 0 | 1 | 2 | 3 | 4 {
  if (count <= 0) return 0
  if (count <= 2) return 1
  if (count <= 5) return 2
  if (count <= 9) return 3
  return 4
}

const dayMap = computed(() => {
  const map = new Map<string, HeatmapDayItem>()
  for (const item of props.days) {
    map.set(item.date, item)
  }
  return map
})

const grid = computed(() => {
  if (!props.startDate || !props.endDate) {
    return { weeks: [] as Cell[][], monthLabels: [] as string[] }
  }
  const start = parseIsoDate(props.startDate)
  const end = parseIsoDate(props.endDate)

  // Pad back to Sunday so column 0 starts on Sunday (GitHub style)
  const cursor = new Date(start)
  cursor.setDate(cursor.getDate() - cursor.getDay())

  const weeks: Cell[][] = []
  const monthLabels: string[] = []
  let lastMonth = -1

  while (cursor <= end) {
    const week: Cell[] = []
    let monthLabel = ''
    for (let dow = 0; dow < 7; dow++) {
      const iso = formatIsoDate(cursor)
      const inRange = cursor >= start && cursor <= end
      const entry = dayMap.value.get(iso)
      const count = inRange ? (entry?.count ?? 0) : 0
      const acCount = inRange ? (entry?.ac_count ?? 0) : 0
      if (inRange && dow === 0 && cursor.getMonth() !== lastMonth) {
        lastMonth = cursor.getMonth()
        monthLabel = t(`users.heatmap.month.${lastMonth + 1}`)
      }
      week.push({
        date: iso,
        count,
        acCount,
        level: getLevel(count),
        inRange,
      })
      cursor.setDate(cursor.getDate() + 1)
    }
    weeks.push(week)
    monthLabels.push(monthLabel)
  }

  return { weeks, monthLabels }
})

const gridStyle = computed(() => ({
  gridTemplateColumns: `repeat(${Math.max(1, grid.value.weeks.length)}, minmax(11px, 1fr))`,
}))

const levelClass = (level: 0 | 1 | 2 | 3 | 4) => {
  if (level === 0) return 'bg-[var(--muted)]'
  if (level === 1) return 'bg-[#9be9a8] dark:bg-[#0e4429]'
  if (level === 2) return 'bg-[#40c463] dark:bg-[#006d32]'
  if (level === 3) return 'bg-[#30a14e] dark:bg-[#26a641]'
  return 'bg-[#216e39] dark:bg-[#39d353]'
}
</script>

<template>
  <div class="w-full overflow-x-auto">
    <div class="w-full min-w-[700px]">
      <!-- Month Labels aligned to exact week columns -->
      <div class="mb-1.5 flex items-center gap-2">
        <div class="w-4 shrink-0" />
        <div class="grid flex-1 gap-[3px] text-[10px] text-[var(--muted-foreground)]" :style="gridStyle">
          <span
            v-for="(label, idx) in grid.monthLabels"
            :key="idx"
            class="overflow-visible whitespace-nowrap"
          >
            {{ label }}
          </span>
        </div>
      </div>

      <!-- Weekday labels + responsive 53-week grid -->
      <div class="flex items-stretch gap-2">
        <div
          class="grid w-4 shrink-0 grid-rows-7 gap-[3px] text-right text-[10px] text-[var(--muted-foreground)]"
        >
          <span class="flex items-center justify-end"></span>
          <span class="flex items-center justify-end">{{ t('users.heatmap.weekday.1') }}</span>
          <span class="flex items-center justify-end"></span>
          <span class="flex items-center justify-end">{{ t('users.heatmap.weekday.3') }}</span>
          <span class="flex items-center justify-end"></span>
          <span class="flex items-center justify-end">{{ t('users.heatmap.weekday.5') }}</span>
          <span class="flex items-center justify-end"></span>
        </div>

        <div class="grid flex-1 gap-[3px]" :style="gridStyle">
          <div
            v-for="(week, wIdx) in grid.weeks"
            :key="wIdx"
            class="grid grid-rows-7 gap-[3px]"
          >
            <template v-for="cell in week" :key="cell.date">
              <div v-if="!cell.inRange" class="aspect-square w-full rounded-[2px] opacity-0" />
              <NTooltip v-else trigger="hover" :delay="80">
                <template #trigger>
                  <div
                    class="aspect-square w-full rounded-[2px] transition-opacity hover:opacity-80"
                    :class="levelClass(cell.level)"
                  />
                </template>
                <span class="text-xs tabular-nums">
                  {{
                    t('users.heatmap.cell', {
                      date: cell.date,
                      count: cell.count,
                      ac: cell.acCount > 0 ? t('users.heatmap.cellAc', { n: cell.acCount }) : '',
                    })
                  }}
                </span>
              </NTooltip>
            </template>
          </div>
        </div>
      </div>

      <!-- Legend flush right -->
      <div class="mt-2.5 flex items-center justify-end gap-1 text-[10px] text-[var(--muted-foreground)]">
        <span class="mr-1">{{ t('users.heatmap.legendLess') }}</span>
        <span class="h-[11px] w-[11px] rounded-[2px]" :class="levelClass(0)" />
        <span class="h-[11px] w-[11px] rounded-[2px]" :class="levelClass(1)" />
        <span class="h-[11px] w-[11px] rounded-[2px]" :class="levelClass(2)" />
        <span class="h-[11px] w-[11px] rounded-[2px]" :class="levelClass(3)" />
        <span class="h-[11px] w-[11px] rounded-[2px]" :class="levelClass(4)" />
        <span class="ml-1">{{ t('users.heatmap.legendMore') }}</span>
      </div>
    </div>
  </div>
</template>
