<script setup lang="ts">
const change = ref(8)
const review = ref(false)
const sessions = 30
const facts = 6
/** Each session needs six facts. Finding one out costs 2 turns, a right note 0.2, a wrong note 4. */
function simulate(memory: boolean) {
  const random = seeded(7)
  const notes: ('none' | 'right' | 'wrong')[] = Array(facts).fill('none')
  return Array.from({ length: sessions }, (_, s) => {
    let turns = 6
    for (let f = 0; f < facts; f++) {
      const changed = random() < change.value / 100
      const noticed = random() < 0.3
      if (changed && notes[f] === 'right') notes[f] = 'wrong'
      if (memory && review.value && s % 5 === 0 && notes[f] === 'wrong') notes[f] = 'none'
      if (!memory || notes[f] === 'none') { turns += 2; if (memory) notes[f] = 'right' }
      else if (notes[f] === 'right') turns += 0.2
      else { turns += 4; if (noticed) notes[f] = 'right' }
    }
    return turns
  })
}
const without = computed(() => simulate(false))
const withNotes = computed(() => simulate(true))
const saved = computed(() => 1 - sum(withNotes.value) / sum(without.value))
</script>

<template>
  <LabFrame title="Do the notes still help?" hint="Thirty sessions on one project. The agent notes what it finds out, but the project keeps changing.">
    <div class="grid sm:grid-cols-2 gap-5 mb-5">
      <LabSlider v-model="change" label="Chance that a fact changes, per session" :min="0" :max="40" :display="`${change}%`" />
      <USwitch v-model="review" label="Review the notes" description="Every fifth session, delete what is no longer true" />
    </div>
    <LineChart :series="[{ name: 'Without memory', values: without, slot: 2 }, { name: 'With memory', values: withNotes, slot: 1 }]" :x="without.map((_, i) => i + 1)" x-label="Session" y-label="Turns needed" />
    <div class="grid grid-cols-2 gap-4 mt-5">
      <StatTile label="Turns over all sessions" :value="saved >= 0 ? `${pct(saved)} fewer` : `${pct(-saved)} more`" note="compared with no memory" />
      <StatTile label="Last ten sessions" :value="(sum(withNotes.slice(-10)) / 10).toFixed(1)" note="turns on average, with memory" />
    </div>
    <template #takeaway>
      <span v-if="saved < 0">Memory makes this agent worse. It trusts notes that are out of date.</span>
      <span v-else-if="change > 15 && !review">Things change often here. Switch the review on.</span>
      <span v-else>A right note saves turns in every later session. A wrong one costs more than no note.</span>
      Simulated with assumed numbers.
    </template>
  </LabFrame>
</template>
