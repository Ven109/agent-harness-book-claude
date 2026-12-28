<script setup lang="ts">
const model = ref('claude-sonnet-5-6')
const s = reactive({ turns: 25, base: 12, growth: 3, output: 600, success: 80, tasks: 5000 })
const cache = ref(true)
const shape = computed(() => ({ turns: s.turns, base: s.base * 1000, growth: s.growth * 1000, output: s.output }))
const per = (m: string, c: boolean) => sum(runCosts(m, shape.value, c))
const task = computed(() => per(model.value, cache.value))
const curves = computed(() => [
  { name: 'Without cache', values: running(runCosts(model.value, shape.value, false)), slot: 2 as const },
  { name: 'With cache', values: running(runCosts(model.value, shape.value, true)), slot: 1 as const }
])
const bars = computed(() => modelOptions.map(m => ({ label: m.label, value: per(m.value, cache.value), dim: m.value !== model.value, note: prices[m.value]!.provider === 'openai' ? 'price not confirmed' : '' })))
const unofficial = computed(() => prices[model.value]!.provider === 'openai')
</script>

<template>
  <LabFrame title="What does your agent cost?" hint="Set the shape of a typical task. Everything updates as you drag.">
    <LabChoice v-model="model" label="Model" :options="modelOptions" class="mb-5" />
    <div class="grid sm:grid-cols-2 lg:grid-cols-3 gap-5 mb-6">
      <LabSlider v-model="s.turns" label="Turns per task" :min="1" :max="100" />
      <LabSlider v-model="s.base" label="System prompt and tools" :min="1" :max="60" :display="`${s.base}K tokens`" />
      <LabSlider v-model="s.growth" label="Added per turn" :min="1" :max="20" :display="`${s.growth}K tokens`" />
      <LabSlider v-model="s.output" label="Output per turn, thinking included" :min="100" :max="5000" :step="100" :display="`${tok(s.output)} tokens`" />
      <LabSlider v-model="s.success" label="Tasks that succeed" :min="10" :max="100" :step="5" :display="`${s.success}%`" />
      <LabSlider v-model="s.tasks" label="Tasks per month" :min="100" :max="100000" :step="100" :display="s.tasks.toLocaleString('en-US')" />
    </div>
    <USwitch v-model="cache" label="Prompt caching" class="mb-5" />
    <div class="grid grid-cols-3 gap-4 mb-6">
      <StatTile label="Per task" :value="usd(task)" />
      <StatTile label="Per successful task" :value="usd(task / (s.success / 100))" />
      <StatTile label="Per month" :value="usd(task * s.tasks)" />
    </div>
    <div class="grid lg:grid-cols-2 gap-8">
      <div><h4 class="font-medium text-sm mb-2">Cost adds up over the turns</h4><LineChart :series="curves" :x="Array.from({ length: s.turns }, (_, i) => i + 1)" x-label="Turn" y-label="Total cost so far" :format="usd" /></div>
      <div><h4 class="font-medium text-sm mb-3">The same task on other models</h4><BarChart :bars="bars" :format="usd" /></div>
    </div>
    <template #takeaway>
      The final prompt has {{ tok(shape.base + shape.growth * (s.turns - 1)) }} tokens, but the task pays for {{ tok(sum(Array.from({ length: s.turns }, (_, t) => shape.base + shape.growth * t))) }} input tokens in total, because the history is sent again on every turn.
      Prices as of {{ pricesAsOf }}. <span v-if="unofficial">OpenAI prices come from third parties and are not confirmed.</span> The comparison assumes equal token counts and success rates, which real models do not have.
    </template>
  </LabFrame>
</template>
