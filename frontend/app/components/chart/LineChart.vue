<script setup lang="ts">
export interface Series { name: string, values: (number | null)[], slot?: 1 | 2 | 3 | 4 }

const props = withDefaults(defineProps<{
  series: Series[]
  x: (string | number)[]
  xLabel: string
  yLabel: string
  format?: (n: number) => string
  lines?: { y: number, label: string }[]
  height?: number
}>(), { format: (n: number) => String(Math.round(n)), lines: () => [], height: 250 })

const box = ref<HTMLElement>()
const width = ref(640)
const active = ref<number | null>(null)
onMounted(() => {
  const observer = new ResizeObserver(([e]) => { width.value = Math.max(260, e!.contentRect.width) })
  observer.observe(box.value!)
  onBeforeUnmount(() => observer.disconnect())
})

const pad = { l: 52, r: 12, t: 14, b: 26 }
const top = computed(() => {
  const all = [...props.series.flatMap(s => s.values), ...props.lines.map(l => l.y)]
    .filter((v): v is number => v !== null && Number.isFinite(v))
  const max = Math.max(...all, 1e-9) * 1.06
  const step = 10 ** Math.floor(Math.log10(max / 3))
  const nice = [1, 2, 5, 10].map(m => m * step).find(s => max / s <= 5)!
  return { max, ticks: Array.from({ length: Math.floor(max / nice) + 1 }, (_, i) => i * nice) }
})
const px = (i: number) => pad.l + i / Math.max(1, props.x.length - 1) * (width.value - pad.l - pad.r)
const py = (v: number) => props.height - pad.b - v / top.value.max * (props.height - pad.t - pad.b)
const color = (s: Series, i: number) => `var(--c${s.slot ?? i + 1})`
const path = (s: Series) => {
  let pen = 'M'
  return s.values.map((v, i) => {
    if (v === null) { pen = 'M'; return '' }
    const at = `${pen}${px(i).toFixed(1)} ${py(v).toFixed(1)}`
    pen = 'L'
    return at
  }).join('')
}
const xTicks = computed(() => {
  const last = props.x.length - 1
  const n = Math.min(last, width.value < 420 ? 3 : 6)
  return n < 1 ? [0] : [...new Set(Array.from({ length: n + 1 }, (_, i) => Math.round(i * last / n)))]
})

function point(e: PointerEvent) {
  const left = (e.currentTarget as SVGElement).getBoundingClientRect().left
  const i = Math.round((e.clientX - left - pad.l) / (width.value - pad.l - pad.r) * (props.x.length - 1))
  active.value = Math.min(props.x.length - 1, Math.max(0, i))
}
function key(e: KeyboardEvent) {
  const move = { ArrowRight: 1, ArrowLeft: -1 }[e.key]
  if (!move) return
  e.preventDefault()
  active.value = Math.min(props.x.length - 1, Math.max(0, (active.value ?? 0) + move))
}
</script>

<template>
  <div>
    <ul v-if="series.length > 1" class="flex flex-wrap gap-x-4 gap-y-1 mb-2 text-sm text-toned">
      <li v-for="(s, i) in series" :key="s.name" class="flex items-center gap-1.5">
        <span class="w-4 h-0.5 rounded" :style="{ background: color(s, i) }" />{{ s.name }}
      </li>
    </ul>
    <div ref="box" class="relative">
      <svg
        :viewBox="`0 0 ${width} ${height}`" :height="height" class="block w-full touch-pan-y outline-offset-2"
        role="img" tabindex="0" :aria-label="`${yLabel} by ${xLabel}. Use the arrow keys to read values.`"
        @pointermove="point" @pointerdown="point" @pointerleave="active = null" @blur="active = null" @keydown="key"
      >
        <g v-for="t in top.ticks" :key="t">
          <line :x1="pad.l" :x2="width - pad.r" :y1="py(t)" :y2="py(t)" stroke="var(--grid)" />
          <text :x="pad.l - 6" :y="py(t) + 4" text-anchor="end" class="axis">{{ format(t) }}</text>
        </g>
        <text v-for="i in xTicks" :key="i" :x="px(i)" :y="height - 8" :text-anchor="i === x.length - 1 && i ? 'end' : i ? 'middle' : 'start'" class="axis">{{ x[i] }}</text>
        <g v-for="l in lines" :key="l.label">
          <line :x1="pad.l" :x2="width - pad.r" :y1="py(l.y)" :y2="py(l.y)" stroke="var(--ui-text-muted)" stroke-dasharray="4 4" />
          <text :x="width - pad.r" :y="py(l.y) - 5" text-anchor="end" class="axis">{{ l.label }}</text>
        </g>
        <path v-for="(s, i) in series" :key="s.name" :d="path(s)" fill="none" :stroke="color(s, i)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" />
        <g v-if="active !== null">
          <line :x1="px(active)" :x2="px(active)" :y1="pad.t" :y2="height - pad.b" stroke="var(--ui-text-dimmed)" />
          <template v-for="(s, i) in series" :key="s.name">
            <circle v-if="s.values[active] != null" :cx="px(active)" :cy="py(s.values[active]!)" r="4.5" :fill="color(s, i)" stroke="var(--lab)" stroke-width="2" />
          </template>
        </g>
      </svg>
      <div
        v-if="active !== null" class="absolute top-2 z-10 pointer-events-none rounded-md border border-default bg-default px-3 py-2 text-xs shadow-md"
        :style="px(active) > width / 2 ? { right: `${width - px(active) + 10}px` } : { left: `${px(active) + 10}px` }"
      >
        <div class="text-muted mb-1">{{ xLabel }} {{ x[active] }}</div>
        <div v-for="(s, i) in series" :key="s.name" class="flex items-center gap-2 whitespace-nowrap">
          <span class="w-3 h-0.5 rounded" :style="{ background: color(s, i) }" />
          <strong class="tnum text-highlighted">{{ s.values[active] == null ? 'stopped' : format(s.values[active]!) }}</strong>
          <span class="text-muted">{{ s.name }}</span>
        </div>
      </div>
    </div>
    <p class="text-xs text-muted mt-1">{{ yLabel }}, by {{ xLabel.toLowerCase() }}</p>
    <details class="mt-2 text-xs">
      <summary class="cursor-pointer text-muted">Show the numbers</summary>
      <div class="max-h-56 overflow-auto mt-2">
        <table class="w-full tnum text-left">
          <thead><tr><th class="pr-3 py-1">{{ xLabel }}</th><th v-for="s in series" :key="s.name" class="pr-3">{{ s.name }}</th></tr></thead>
          <tbody>
            <tr v-for="(label, i) in x" :key="i" class="border-t border-default">
              <td class="pr-3 py-1">{{ label }}</td>
              <td v-for="s in series" :key="s.name" class="pr-3">{{ s.values[i] == null ? '–' : format(s.values[i]!) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </details>
  </div>
</template>

<style scoped>
.axis { font-size: 11px; fill: var(--ui-text-muted); font-variant-numeric: tabular-nums; }
</style>
