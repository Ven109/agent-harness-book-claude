<script setup lang="ts">
const skills = ref(20)
const size = ref(1500)
const turns = ref(20)
const used = ref(1)
const model = 'claude-sonnet-5-6'
const base = 8000
const growth = 2000
const run = (start: number, extra: number) => sum(Array.from({ length: turns.value + (extra ? used.value : 0) }, (_, t) => {
  // Loaded skills arrive as results on the first turns and stay in the history.
  const at = (n: number) => start + Math.min(n, extra ? used.value : 0) * extra + n * growth
  const input = at(t)
  const read = t ? at(t - 1) : 0
  return costOf(model, { input, output: 400, read, write: input - read })
}))
const always = computed(() => run(base + skills.value * size.value, 0))
const loaded = computed(() => run(base + skills.value * 40, size.value))
const none = computed(() => run(base, 0))
</script>

<template>
  <LabFrame title="Load it when you need it" hint="The same know-how, in the system prompt or as skills. Change how much there is and how much one task needs.">
    <div class="grid sm:grid-cols-2 gap-5 mb-6">
      <LabSlider v-model="skills" label="Skills available" :min="1" :max="100" />
      <LabSlider v-model="size" label="Length of one skill" :min="200" :max="6000" :step="100" :display="`${tok(size)} tokens`" />
      <LabSlider v-model="used" label="Skills this task needs" :min="1" :max="6" />
      <LabSlider v-model="turns" label="Turns" :min="3" :max="60" />
    </div>
    <BarChart
      :bars="[
        { label: 'No know-how at all', value: none, slot: 1, dim: true },
        { label: 'Everything in the system prompt', value: always, slot: 2, note: `${tok(skills * size)} tokens in every prompt` },
        { label: 'Skills, loaded on demand', value: loaded, slot: 3, note: `${tok(skills * 40)} in every prompt, then ${tok(Math.min(used, skills) * size)}` }
      ]" :format="usd"
    />
    <template #takeaway>
      <span v-if="loaded < always">On demand is {{ (always / loaded).toFixed(1) }} times cheaper here.</span>
      <span v-else>With so little know-how, put it in the system prompt. A skill only adds a turn.</span>
      Input and output with Claude Sonnet 5.6, cached.
    </template>
  </LabFrame>
</template>
