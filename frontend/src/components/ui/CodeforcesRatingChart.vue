<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { CFProfileStats, CFRatingPoint } from '@/api/types'

const { t, d } = useI18n()
const props = defineProps<{
  stats: CFProfileStats
}>()

const WIDTH = 880
const HEIGHT = 230
const PAD = { top: 14, right: 16, bottom: 26, left: 44 }
const PLOT_W = WIDTH - PAD.left - PAD.right
const PLOT_H = HEIGHT - PAD.top - PAD.bottom

interface RankBand {
  min: number
  max: number
  color: string
  label: string
}

const RANK_BANDS: RankBand[] = [
  { min: 0, max: 1200, color: '#808080', label: 'Newbie' },
  { min: 1200, max: 1400, color: '#008000', label: 'Pupil' },
  { min: 1400, max: 1600, color: '#03a89e', label: 'Specialist' },
  { min: 1600, max: 1900, color: '#0000ff', label: 'Expert' },
  { min: 1900, max: 2100, color: '#aa00aa', label: 'Candidate Master' },
  { min: 2100, max: 2400, color: '#ff8c00', label: 'Master' },
  { min: 2400, max: 4000, color: '#ff0000', label: 'Grandmaster' },
]

function cfRatingColor(rating: number | null): string {
  if (rating === null) return 'var(--muted-foreground)'
  const band = RANK_BANDS.find((b) => rating < b.max) ?? RANK_BANDS[RANK_BANDS.length - 1]
  return band.color
}

const hovered = ref<{
  point: CFRatingPoint
  x: number
  y: number
} | null>(null)

const tooltipStyle = computed(() => {
  if (!hovered.value) return {}
  const xPct = (hovered.value.x / WIDTH) * 100
  const yPct = (hovered.value.y / HEIGHT) * 100
  const flipX = hovered.value.x > WIDTH * 0.62
  const flipY = hovered.value.y < 76
  return {
    left: `${xPct}%`,
    top: `${yPct}%`,
    transform: `translate(${flipX ? 'calc(-100% - 10px)' : '10px'}, ${flipY ? '10px' : 'calc(-100% - 10px)'})`,
  }
})

const chart = computed(() => {
  const hist = props.stats.history
  if (hist.length === 0) {
    return null
  }

  const ratings = hist.map((p) => p.new_rating)
  const minR = Math.min(...ratings)
  const maxR = Math.max(...ratings)
  const yMin = Math.max(0, Math.floor((minR - 120) / 100) * 100)
  const yMax = Math.ceil((maxR + 140) / 100) * 100
  const ySpan = Math.max(200, yMax - yMin)

  const times = hist.map((p) => new Date(p.updated_at).getTime())
  const tMin = times[0]
  const tMax = times[times.length - 1]
  const tSpan = Math.max(1, tMax - tMin)

  const toX = (ts: number, idx: number) => {
    if (hist.length === 1) return PAD.left + PLOT_W / 2
    return PAD.left + ((ts - tMin) / tSpan) * PLOT_W + (tSpan === 1 ? idx : 0)
  }
  const toY = (r: number) => PAD.top + PLOT_H - ((r - yMin) / ySpan) * PLOT_H

  const points = hist.map((p, i) => ({
    point: p,
    x: toX(times[i], i),
    y: toY(p.new_rating),
  }))

  const polyline = points.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ')

  // Visible rank bands clipped to [yMin, yMax]
  const bands = RANK_BANDS.filter((b) => b.max > yMin && b.min < yMax).map((b) => {
    const topVal = Math.min(b.max, yMax)
    const botVal = Math.max(b.min, yMin)
    return {
      y: toY(topVal),
      h: Math.max(0, toY(botVal) - toY(topVal)),
      color: b.color,
    }
  })

  // Horizontal threshold ticks
  const yTicks = [1200, 1400, 1600, 1900, 2100, 2400, 2600, 3000].filter(
    (v) => v >= yMin && v <= yMax,
  )
  if (yTicks.length < 3) {
    const step = Math.round(ySpan / 4 / 100) * 100 || 100
    for (let v = yMin; v <= yMax; v += step) {
      if (!yTicks.includes(v)) yTicks.push(v)
    }
    yTicks.sort((a, b) => a - b)
  }

  // Year labels on x-axis
  const xTicks: { x: number; label: string }[] = []
  const seenYears = new Set<number>()
  for (const pt of points) {
    const yr = new Date(pt.point.updated_at).getFullYear()
    if (!seenYears.has(yr)) {
      seenYears.add(yr)
      xTicks.push({ x: pt.x, label: String(yr) })
    }
  }

  return { points, polyline, bands, yTicks, xTicks, toY }
})
</script>

<template>
  <div class="w-full">
    <!-- Top rating summary -->
    <div class="mb-3 flex flex-wrap items-baseline justify-between gap-2">
      <div class="flex flex-wrap items-baseline gap-3">
        <h3 class="text-sm font-medium text-[var(--foreground)]">{{ t('users.rating.title') }}</h3>
        <a
          :href="`https://codeforces.com/profile/${encodeURIComponent(stats.handle)}`"
          target="_blank"
          rel="noopener noreferrer"
          class="cursor-pointer font-mono text-xs text-[var(--muted-foreground)] hover:text-[var(--foreground)] hover:underline"
        >
          {{ stats.handle }}
        </a>
      </div>

      <div class="flex flex-wrap items-baseline gap-4 text-xs tabular-nums">
        <div v-if="stats.rating !== null">
          <span class="text-[var(--muted-foreground)]">{{ t('users.rating.current') }}</span>
          <strong class="text-sm font-semibold" :style="{ color: cfRatingColor(stats.rating) }">
            {{ stats.rating }}
          </strong>
          <span
            v-if="stats.rank"
            class="ml-1 capitalize"
            :style="{ color: cfRatingColor(stats.rating) }"
          >
            {{ stats.rank }}
          </span>
        </div>
        <div v-if="stats.max_rating !== null">
          <span class="text-[var(--muted-foreground)]">{{ t('users.rating.max') }}</span>
          <strong class="font-semibold" :style="{ color: cfRatingColor(stats.max_rating) }">
            {{ stats.max_rating }}
          </strong>
          <span
            v-if="stats.max_rank"
            class="ml-1 capitalize"
            :style="{ color: cfRatingColor(stats.max_rating) }"
          >
            {{ stats.max_rank }}
          </span>
        </div>
        <div class="text-[var(--muted-foreground)]">
          {{ t('users.rating.contestCount', { n: stats.history.length }) }}
        </div>
      </div>
    </div>

    <!-- Rating line chart -->
    <div v-if="chart" class="relative w-full">
      <svg
        :viewBox="`0 0 ${WIDTH} ${HEIGHT}`"
        class="h-auto w-full select-none overflow-visible"
        @mouseleave="hovered = null"
      >
        <!-- Subtle rank color bands -->
        <rect
          v-for="(b, idx) in chart.bands"
          :key="`band-${idx}`"
          :x="PAD.left"
          :y="b.y"
          :width="PLOT_W"
          :height="b.h"
          :fill="b.color"
          fill-opacity="0.09"
        />

        <!-- Horizontal grid lines + y labels -->
        <g v-for="tick in chart.yTicks" :key="`y-${tick}`">
          <line
            :x1="PAD.left"
            :x2="WIDTH - PAD.right"
            :y1="chart.toY(tick)"
            :y2="chart.toY(tick)"
            stroke="var(--border)"
            stroke-width="1"
            stroke-dasharray="3 3"
          />
          <text
            :x="PAD.left - 8"
            :y="chart.toY(tick) + 3.5"
            text-anchor="end"
            fill="var(--muted-foreground)"
            font-size="10"
            class="tabular-nums"
          >
            {{ tick }}
          </text>
        </g>

        <!-- Plot border -->
        <rect
          :x="PAD.left"
          :y="PAD.top"
          :width="PLOT_W"
          :height="PLOT_H"
          fill="none"
          stroke="var(--border)"
          stroke-width="1"
        />

        <!-- X-axis year labels -->
        <text
          v-for="xt in chart.xTicks"
          :key="`x-${xt.label}`"
          :x="xt.x"
          :y="HEIGHT - 6"
          text-anchor="middle"
          fill="var(--muted-foreground)"
          font-size="10"
          class="tabular-nums"
        >
          {{ xt.label }}
        </text>

        <!-- Rating polyline -->
        <polyline
          :points="chart.polyline"
          fill="none"
          stroke="var(--foreground)"
          stroke-width="1.75"
          stroke-linejoin="round"
          stroke-linecap="round"
        />

        <!-- Interactive points -->
        <g v-for="pt in chart.points" :key="pt.point.contest_id">
          <circle
            :cx="pt.x"
            :cy="pt.y"
            :r="hovered?.point.contest_id === pt.point.contest_id ? 4.5 : 2.8"
            :fill="cfRatingColor(pt.point.new_rating)"
            stroke="var(--card)"
            stroke-width="1.2"
            class="transition-all"
          />
          <circle
            :cx="pt.x"
            :cy="pt.y"
            r="9"
            fill="transparent"
            @mouseenter="hovered = pt"
          />
        </g>
      </svg>

      <!-- Floating tooltip anchored to hovered point -->
      <div
        v-if="hovered"
        class="pointer-events-none absolute z-20 w-60 rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--popover)] px-3 py-2 text-xs tabular-nums shadow-md"
        :style="tooltipStyle"
      >
        <div class="line-clamp-2 font-medium text-[var(--foreground)]">
          {{ hovered.point.contest_name }}
        </div>
        <div class="mt-1 flex items-center justify-between text-[11px] text-[var(--muted-foreground)]">
          <span>{{ d(new Date(hovered.point.updated_at), 'date') }}</span>
          <span>{{ t('users.rating.rank', { rank: hovered.point.rank }) }}</span>
        </div>
        <div class="mt-1 flex items-baseline gap-1.5">
          <strong class="text-sm font-semibold" :style="{ color: cfRatingColor(hovered.point.new_rating) }">
            {{ hovered.point.new_rating }}
          </strong>
          <span
            class="text-[11px] font-medium"
            :class="
              hovered.point.new_rating - hovered.point.old_rating >= 0
                ? 'text-[var(--success)]'
                : 'text-[var(--destructive)]'
            "
          >
            ({{ hovered.point.new_rating - hovered.point.old_rating >= 0 ? '+' : '' }}{{ hovered.point.new_rating - hovered.point.old_rating }})
          </span>
        </div>
      </div>
    </div>

    <div
      v-else
      class="py-6 text-center text-xs text-[var(--muted-foreground)]"
    >
      {{ t('users.rating.empty') }}
    </div>
  </div>
</template>
