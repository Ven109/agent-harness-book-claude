<script setup lang="ts">
const cases = ref(20)
const before = ref(70)
const after = ref(80)
/** 95% Wilson interval for a pass rate. */
function interval(p: number, n: number) {
  const z = 1.96
  const mid = (p + z * z / (2 * n)) / (1 + z * z / n)
  const half = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
  return [Math.max(0, mid - half), Math.min(1, mid + half)] as const
}
const rows = computed(() => [['Before', before.value, 1], ['After', after.value, 2]].map(([name, p, slot]) => {
  const rate = Math.round(Number(p) / 100 * cases.value) / cases.value
  return { name, rate, slot, range: interval(rate, cases.value) }
}))
const z = computed(() => {
  const [a, b] = rows.value.map(r => r.rate) as [number, number]
  const p = (a + b) / 2
  return p === 0 || p === 1 ? 0 : Math.abs(b - a) / Math.sqrt(2 * p * (1 - p) / cases.value)
})
const needed = computed(() => {
  const d = Math.abs(after.value - before.value) / 100
  const p = (after.value + before.value) / 200
  return d === 0 ? Infinity : Math.ceil(2 * p * (1 - p) * (1.96 + 0.84) ** 2 / d ** 2)
})
</script>

<template>
  <LabFrame title="Is the improvement real?" hint="You changed a prompt and the pass rate moved. Set the number of eval cases and see whether that means anything.">
    <div class="grid sm:grid-cols-3 gap-5 mb-6">
      <LabSlider v-model="cases" label="Eval cases" :min="10" :max="500" :step="10" />
      <LabSlider v-model="before" label="Pass rate before" :min="5" :max="95" :step="5" :display="`${before}%`" />
      <LabSlider v-model="after" label="Pass rate after" :min="5" :max="95" :step="5" :display="`${after}%`" />
    </div>
    <div class="space-y-4">
      <div v-for="r in rows" :key="String(r.name)" tabindex="0" :title="`${pct(r.range[0])} to ${pct(r.range[1])}`">
        <div class="flex justify-between text-sm mb-1"><span class="text-toned">{{ r.name }}</span><span class="tnum text-muted"><strong class="text-highlighted">{{ pct(r.rate) }}</strong>, plausibly {{ pct(r.range[0]) }} to {{ pct(r.range[1]) }}</span></div>
        <div class="relative h-6 rounded bg-[var(--grid)]/60">
          <div class="absolute inset-y-2 rounded-full opacity-50 transition-all" :style="{ left: pct(r.range[0]), width: `${(r.range[1] - r.range[0]) * 100}%`, background: `var(--c${r.slot})` }" />
          <div class="absolute top-1 size-4 -ml-2 rounded-full border-2 border-[var(--lab)] transition-all" :style="{ left: `${r.rate * 100}%`, background: `var(--c${r.slot})` }" />
        </div>
      </div>
      <div class="flex justify-between text-xs text-muted"><span>0%</span><span>50%</span><span>100%</span></div>
    </div>
    <template #takeaway>
      <strong class="text-highlighted">{{ z >= 1.96 ? 'Probably real.' : 'Could easily be chance.' }}</strong>
      <span v-if="needed < Infinity"> To detect a change of this size reliably, you need about {{ needed.toLocaleString('en-US') }} cases per version.</span>
      <span v-else> There is no difference to detect.</span>
    </template>
  </LabFrame>
</template>
