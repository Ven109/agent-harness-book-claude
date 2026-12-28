<script setup lang="ts">
const change = ref(-5)
const tasks = ref(50)
const experiments = 400
const oldRate = 0.75
/** Two-sided exact sign test, as in harness/evals/compare.py. */
function pValue(a: number, b: number) {
  const n = a + b
  let term = 0.5 ** n
  let tail = 0
  for (let i = 0; i <= Math.min(a, b); i++) {
    tail += term
    term = term * (n - i) / (i + 1)
  }
  return Math.min(1, 2 * tail)
}
function simulate(n: number) {
  const random = seeded(11)
  let shown = 0
  let looksWorse = 0
  for (let e = 0; e < experiments; e++) {
    let better = 0
    let worse = 0
    for (let t = 0; t < n; t++) {
      const before = random() < oldRate
      const after = random() < oldRate + change.value / 100
      if (after && !before) better++
      if (before && !after) worse++
    }
    if (worse > better) looksWorse++
    if (worse > better && pValue(better, worse) < 0.05) shown++
  }
  return { shown: shown / experiments, looksWorse: looksWorse / experiments }
}
const sizes = [50, 100, 150, 200, 250, 300, 350, 400]
const power = computed(() => sizes.map(n => simulate(n).shown * 100))
const now = computed(() => simulate(tasks.value))
</script>

<template>
  <LabFrame title="Would you have noticed?" hint="Your old version solves 75% of the tasks. Set what the new one really does, and see how often your test finds out.">
    <div class="grid sm:grid-cols-2 gap-5 mb-5">
      <LabSlider v-model="change" label="True change in the pass rate" :min="-30" :max="0" :display="change ? `${change} points` : 'none'" />
      <LabSlider v-model="tasks" label="Tasks in your suite" :min="20" :max="400" :step="10" />
    </div>
    <LineChart :series="[{ name: 'Drop is proven', values: power, slot: 1 }]" :x="sizes" x-label="Tasks" y-label="How often the test proves a drop" :format="n => `${Math.round(n)}%`" :lines="[{ y: 80, label: 'a good target' }]" />
    <div class="grid grid-cols-2 gap-4 mt-5">
      <StatTile label="New version looks worse" :value="pct(now.looksWorse)" note="of 400 simulated tests" />
      <StatTile label="The drop is proven" :value="pct(now.shown)" note="p below 0.05" />
    </div>
    <template #takeaway>
      <span v-if="change === 0">Nothing changed, and still the new version looks worse in {{ pct(now.looksWorse) }} of the tests. That is chance.</span>
      <span v-else-if="now.shown < 0.5">With {{ tasks }} tasks you would miss this drop most of the time. Use more tasks, or watch it during a gradual rollout.</span>
      <span v-else>{{ tasks }} tasks are enough to find a drop this large more often than not.</span>
    </template>
  </LabFrame>
</template>
