<script setup lang="ts">
const good = ref(40)
const catches = ref(80)
const rejects = ref(5)
const evalCost = ref(30)
/** Exact probabilities. Each round is an independent attempt. */
const rounds = computed(() => {
  const p = good.value / 100
  const c = catches.value / 100
  const f = rejects.value / 100
  let open = 1
  let right = 0
  let cost = 0
  return Array.from({ length: 6 }, () => {
    cost += open * (1 + evalCost.value / 100)
    right += open * p * (1 - f)
    open *= p * f + (1 - p) * c
    // Out of rounds: the last attempt ships even though it was rejected.
    const lastGood = open * (p * f / Math.max(1e-9, p * f + (1 - p) * c))
    return { ships: right + lastGood, cost }
  })
})
const plain = computed(() => good.value / 100)
const at = computed(() => rounds.value[2]!)
</script>

<template>
  <LabFrame title="Is a second pair of eyes worth it?" hint="A generator produces work, an evaluator accepts or rejects it. Change how good each one is.">
    <div class="grid sm:grid-cols-2 gap-5 mb-5">
      <LabSlider v-model="good" label="Generator gets it right" :min="5" :max="95" :step="5" :display="`${good}%`" />
      <LabSlider v-model="catches" label="Evaluator catches bad work" :min="0" :max="100" :step="5" :display="`${catches}%`" />
      <LabSlider v-model="rejects" label="Evaluator rejects good work" :min="0" :max="50" :step="5" :display="`${rejects}%`" />
      <LabSlider v-model="evalCost" label="Cost of one check, relative to one attempt" :min="5" :max="150" :step="5" :display="`${evalCost}%`" />
    </div>
    <LineChart :series="[{ name: 'Result is right', values: rounds.map(r => r.ships * 100), slot: 3 }]" :x="[1, 2, 3, 4, 5, 6]" x-label="Rounds allowed" y-label="Chance of a correct result" :format="n => `${Math.round(n)}%`" :lines="[{ y: plain * 100, label: 'generator alone' }]" />
    <div class="grid grid-cols-3 gap-4 mt-5">
      <StatTile label="Generator alone" :value="pct(plain)" note="cost 1.0×" />
      <StatTile label="With three rounds" :value="pct(at.ships)" :note="`cost ${at.cost.toFixed(1)}×`" />
      <StatTile label="Cost per correct result" :value="`${(at.cost / at.ships).toFixed(1)}×`" :note="`alone: ${(1 / plain).toFixed(1)}×`" />
    </div>
    <template #takeaway>
      <span v-if="catches <= 20">An evaluator that waves everything through only costs money.</span>
      <span v-else-if="good >= 80">The generator is already good. The check adds little, so consider removing it. Chapter 21 is about that decision.</span>
      <span v-else>Most of the gain comes in the first two or three rounds.</span>
      The model is simplified: real attempts improve with feedback, and they also repeat the same mistakes.
    </template>
  </LabFrame>
</template>
