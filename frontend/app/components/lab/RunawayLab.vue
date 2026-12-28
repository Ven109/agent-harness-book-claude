<script setup lang="ts">
const cap = ref(2)
const agents = ref(1)
const style = ref('before')
const model = 'claude-opus-5-6'
const perTurn = runCosts(model, { turns: 120, base: 20000, growth: 5000, output: 1000 }, true)
const free = computed(() => running(perTurn.map(c => c * agents.value)))
const capped = computed(() => {
  let total = 0
  let stopped = false
  return perTurn.map((c) => {
    if (stopped) return null
    const next = total + c * agents.value
    if (style.value === 'before') {
      // Reservations are made one agent at a time against the shared cap.
      const fits = Math.min(agents.value, Math.floor((cap.value - total) / c))
      if (fits <= 0) {
        stopped = true
        return null
      }
      total += fits * c
    } else {
      if (total >= cap.value) {
        stopped = true
        return null
      }
      total = next
    }
    return total
  })
})
const spent = computed(() => Math.max(...capped.value.map(v => v ?? 0)))
const over = computed(() => spent.value - cap.value)
</script>

<template>
  <LabFrame title="A runaway, with and without a brake" hint="An agent repeats a useless step for hours. Set a cap and choose when it is checked.">
    <div class="grid sm:grid-cols-3 gap-5 mb-5">
      <LabSlider v-model="cap" label="Budget cap" :min="0.5" :max="10" :step="0.5" :display="usd(cap)" />
      <LabSlider v-model="agents" label="Agents running in parallel" :min="1" :max="20" />
      <LabChoice v-model="style" label="The cap is checked" :options="[{ value: 'after', label: 'After each call' }, { value: 'before', label: 'Before each call' }]" />
    </div>
    <LineChart :series="[{ name: 'No cap', values: free, slot: 2 }, { name: 'With cap', values: capped, slot: 1 }]" :x="perTurn.map((_, i) => i + 1)" x-label="Turn" y-label="Total spent" :format="usd" :lines="[{ y: cap, label: 'cap' }]" />
    <div class="grid grid-cols-3 gap-4 mt-5">
      <StatTile label="Without a cap" :value="usd(free.at(-1)!)" note="after 120 turns" />
      <StatTile label="With the cap" :value="usd(spent)" />
      <StatTile label="Over budget" :value="over > 0.0001 ? usd(over) : 'No'" />
    </div>
    <template #takeaway>
      <span v-if="style === 'after' && over > 0.0001">Checking afterwards means the call that breaks the budget has already been paid for. With {{ agents }} {{ agents === 1 ? 'agent' : 'agents' }}, that is {{ usd(over) }} too much.</span>
      <span v-else-if="style === 'before'">Each call reserves its worst case first. If that does not fit, it is not sent. The cap holds with any number of agents.</span>
      <span v-else>It happened to fit this time. Add agents and it will not.</span>
      Simulated with Claude Opus 5.6 and caching.
    </template>
  </LabFrame>
</template>
