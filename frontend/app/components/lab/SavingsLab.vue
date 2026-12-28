<script setup lang="ts">
const on = reactive({ cache: false, turns: false, context: false, effort: false, batch: false, route: false })
const levers = [
  { key: 'cache', label: 'Turn on prompt caching', risk: 'No quality risk' },
  { key: 'turns', label: 'Need 9 turns fewer out of 30', risk: 'Better tools and instructions, usually helps quality' },
  { key: 'context', label: 'Halve what tools return', risk: 'Low risk, usually helps quality' },
  { key: 'batch', label: 'Run it as a batch', risk: 'No quality risk, but no live results' },
  { key: 'effort', label: 'Lower effort (assumed: 40% less output)', risk: 'Needs evals' },
  { key: 'route', label: 'Send half the tasks to Claude Haiku 5.5', risk: 'Needs evals and a fallback' }
] as const
type Key = typeof levers[number]['key']
function cost(set: Record<Key, boolean>) {
  const shape = { turns: set.turns ? 21 : 30, base: 15000, growth: set.context ? 2000 : 4000, output: set.effort ? 600 : 1000 }
  const one = (m: string) => sum(runCosts(m, shape, set.cache)) * (set.batch ? 0.5 : 1)
  return set.route ? (one('claude-opus-5-6') + one('claude-haiku-5-5')) / 2 : one('claude-opus-5-6')
}
const start = cost({ cache: false, turns: false, context: false, effort: false, batch: false, route: false })
const now = computed(() => cost(on))
const bars = computed(() => {
  const set = { cache: false, turns: false, context: false, effort: false, batch: false, route: false }
  const out = [{ label: 'Starting point', value: start, slot: 2 as const, note: '' }]
  for (const l of levers) {
    if (!on[l.key]) continue
    set[l.key] = true
    out.push({ label: l.label, value: cost(set), slot: 2, note: '' })
  }
  return out
})
</script>

<template>
  <LabFrame title="Pull the levers" hint="A 30-turn task on Claude Opus 5.6. Switch the savings on one at a time, in any order.">
    <div class="grid md:grid-cols-2 gap-7">
      <div class="space-y-4"><USwitch v-for="l in levers" :key="l.key" v-model="on[l.key]" :label="l.label" :description="l.risk" /></div>
      <div>
        <BarChart :bars="bars" :max="start" :format="usd" />
        <StatTile class="mt-5" label="Saved" :value="pct(1 - now / start)" :note="`${usd(start)} down to ${usd(now)} per task`" />
      </div>
    </div>
    <template #takeaway>
      <span v-if="!on.cache">Try caching first. Nothing else saves this much without touching quality.</span>
      <span v-else-if="on.route || on.effort">You are now trading quality for money. Only an eval suite can tell you whether it was a good trade. Extra retries are not included here.</span>
      <span v-else>Everything so far is safe to do today.</span>
    </template>
  </LabFrame>
</template>
