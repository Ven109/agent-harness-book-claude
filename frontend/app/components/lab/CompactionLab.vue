<script setup lang="ts">
const windowSize = ref(120)
const perTurn = ref(5)
const model = 'claude-sonnet-5-6'
const turns = 60
const shown = ref('summary')
const info: Record<string, { label: string, slot: 1 | 2 | 3 | 4, keep: string }> = {
  none: { label: 'Do nothing', slot: 1, keep: 'Keeps everything until the window is full. Then the run ends.' },
  rolling: { label: 'Remove old results on every turn', slot: 2, keep: 'Removes old tool results as soon as they are three turns old. The context stays small, but every turn edits the history, so most of it is billed at the full price again.' },
  mask: { label: 'Remove old results when full', slot: 1, keep: 'Drops the contents of old tool results in one go. The calls stay, so the agent can repeat one if it needs the data. Reasoning and decisions still pile up.' },
  summary: { label: 'Summarize', slot: 3, keep: 'Replaces old turns with a summary. Keeps going forever, but a summary loses things, most often rules about how to work. Our compactor therefore keeps everything the user wrote, word for word.' },
  reset: { label: 'Reset with a handoff', slot: 4, keep: 'Starts a fresh agent from a written note. The smallest context, but whatever the note leaves out is gone. Needs work that lives in files.' }
}
/** Tokens in thousands. 80% of growth is tool results, 20% is reasoning and text. */
function simulate(kind: string) {
  const out: (number | null)[] = []
  let fixed = 10
  let results = 0
  let cost = 0
  let rewrites = 0
  let previous = 0
  let rewritten = false
  for (let t = 0; t < turns; t++) {
    fixed += perTurn.value * 0.2
    results += perTurn.value * 0.8
    const rolling = kind === 'rolling' && t >= 3
    if (rolling) results = perTurn.value * 0.8 * 3
    if (!rolling && fixed + results > windowSize.value * 0.8 && kind !== 'none') {
      const keep = perTurn.value * 0.8 * 3
      if (results > keep * 1.5 || kind !== 'mask') {
        if (kind === 'summary') cost += costOf(model, { input: (fixed + results) * 1000, output: 1500 })
        if (kind === 'reset') cost += costOf(model, { input: (fixed + results) * 1000, output: 2500 })
        if (kind !== 'mask') fixed = kind === 'summary' ? 10 + 1.5 + perTurn.value * 0.6 : 10 + 2.5
        results = kind === 'reset' ? 0 : keep
        rewrites++
        rewritten = true
      }
    }
    if (rolling) rewrites++
    const size = fixed + results
    if (size > windowSize.value) {
      while (out.length < turns) out.push(null)
      break
    }
    out.push(size)
    const read = rewritten ? 10 : rolling ? size - results - perTurn.value * 0.2 : Math.min(previous, size)
    cost += costOf(model, { input: size * 1000, output: 400, read: read * 1000, write: (size - read) * 1000 })
    previous = size
    rewritten = false
  }
  return { out, cost, rewrites, end: out.indexOf(null) === -1 ? turns : out.indexOf(null) }
}
const runs = computed(() => Object.fromEntries(Object.keys(info).map(k => [k, simulate(k)])))
const r = computed(() => runs.value[shown.value]!)
</script>

<template>
  <LabFrame title="Five ways to handle a long task" hint="A 60-turn task that would not fit. Pick a strategy and change the sizes.">
    <div class="grid sm:grid-cols-2 gap-5 mb-5">
      <LabSlider v-model="windowSize" label="Context window" :min="60" :max="400" :step="20" :display="`${windowSize}K`" />
      <LabSlider v-model="perTurn" label="Tokens added per turn" :min="1" :max="15" :display="`${perTurn}K`" />
      <LabChoice v-model="shown" class="sm:col-span-2" label="Strategy" :options="Object.entries(info).map(([value, i]) => ({ value, label: i.label }))" />
    </div>
    <LineChart :series="[{ name: info[shown]!.label, values: r.out, slot: info[shown]!.slot }]" :x="r.out.map((_, i) => i + 1)" x-label="Turn" y-label="Context in thousand tokens" :format="n => `${Math.round(n)}K`" :lines="[{ y: windowSize, label: 'window' }, { y: windowSize * 0.8, label: 'compaction starts' }]" />
    <div class="grid grid-cols-3 gap-4 mt-5">
      <StatTile label="Turns completed" :value="`${r.end} of ${turns}`" />
      <StatTile label="Times history was rewritten" :value="String(r.rewrites)" />
      <StatTile label="Cost" :value="usd(r.cost)" note="Claude Sonnet 5.6, cached" />
    </div>
    <template #takeaway>{{ info[shown]!.keep }} Simulated.</template>
  </LabFrame>
</template>
