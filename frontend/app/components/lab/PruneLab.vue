<script setup lang="ts">
const parts = [
  { key: 'planner', label: 'Planner', gain: [18, 9, 2], cost: 22 },
  { key: 'evaluator', label: 'Evaluator', gain: [15, 12, 7], cost: 45 },
  { key: 'reset', label: 'Context resets', gain: [12, 5, 0], cost: 18 },
  { key: 'examples', label: 'Long prompt with examples', gain: [10, 2, -3], cost: 12 },
  { key: 'permission', label: 'Permission gate', gain: [0, 0, 0], cost: 0, keep: true }
]
const on = reactive<Record<string, boolean>>({ planner: true, evaluator: true, reset: true, examples: true, permission: true })
const gen = ref(0)
const base = [35, 58, 80]
const score = (g: number, set: Record<string, boolean>) => Math.min(97, base[g]! + sum(parts.filter(p => set[p.key]).map(p => p.gain[g]!)))
const cost = computed(() => 1 + sum(parts.filter(p => on[p.key]).map(p => p.cost)) / 100)
const bars = computed(() => parts.filter(p => on[p.key]).map(p => ({ label: `Without: ${p.label.toLowerCase()}`, value: score(gen.value, { ...on, [p.key]: false }), slot: 1 as const, note: p.cost ? `saves ${(p.cost / 100).toFixed(2)}× per run` : '' })))
const useless = computed(() => parts.filter(p => on[p.key] && !p.keep && score(gen.value, { ...on, [p.key]: false }) >= score(gen.value, on)))
</script>

<template>
  <LabFrame title="Take the harness apart" hint="Upgrade the model, then remove each part and see whether the pass rate drops. The numbers are invented to show the method.">
    <LabChoice v-model="gen" label="Model" :options="[{ value: 0, label: 'Older model' }, { value: 1, label: 'Next generation' }, { value: 2, label: 'Current model' }]" class="mb-5" />
    <div class="grid md:grid-cols-2 gap-7">
      <div class="space-y-3">
        <USwitch v-for="p in parts" :key="p.key" v-model="on[p.key]!" :label="p.label" />
        <div class="grid grid-cols-2 gap-4 pt-3"><StatTile label="Pass rate" :value="`${score(gen, on)}%`" /><StatTile label="Cost per run" :value="`${cost.toFixed(2)}×`" /></div>
      </div>
      <BarChart :bars="[{ label: 'Everything switched on above', value: score(gen, on), slot: 3 }, ...bars]" :max="100" :format="n => `${Math.round(n)}%`" />
    </div>
    <template #takeaway>
      <span v-if="!on.permission"><strong class="text-highlighted">The pass rate did not move, and the agent can now delete your database.</strong> Evals measure ability. Safety parts stay, whatever the score says.</span>
      <span v-else-if="useless.length">No longer pulling their weight: {{ useless.map(p => p.label.toLowerCase()).join(', ') }}. Switch them off.</span>
      <span v-else>Every remaining part still earns its cost with this model. Check again after the next upgrade.</span>
    </template>
  </LabFrame>
</template>
