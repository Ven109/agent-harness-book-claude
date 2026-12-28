<script setup lang="ts">
const spans = [
  { name: 'agent.run', depth: 0, start: 0, end: 19.4, note: 'The whole request. The user waited 19.4 seconds.' },
  { name: 'agent.turn 1', depth: 1, start: 0, end: 3.1, note: 'First turn: decide to search.' },
  { name: 'gen_ai.completion', depth: 2, start: 0, end: 2.7, input: 6200, read: 0, output: 90, note: 'Nothing is cached yet, so the full prompt is billed.' },
  { name: 'tool.call search_docs', depth: 2, start: 2.7, end: 3.1, note: 'Fast and small. Not the problem.' },
  { name: 'agent.turn 2', depth: 1, start: 3.1, end: 15.2, note: 'Most of the time goes here.' },
  { name: 'gen_ai.completion', depth: 2, start: 3.1, end: 5.4, input: 7100, read: 6200, output: 120, note: 'Most of the prompt came from the cache.' },
  { name: 'tool.call read_file', depth: 2, start: 5.4, end: 5.5, bad: true, note: 'Failed: file not found. The model has to spend another turn.' },
  { name: 'tool.call run_tests', depth: 2, start: 5.5, end: 15.2, note: 'The slow part: 9.7 seconds for the whole test suite, although one test was needed.' },
  { name: 'agent.turn 3', depth: 1, start: 15.2, end: 19.4, note: 'The answer.' },
  { name: 'gen_ai.completion', depth: 2, start: 15.2, end: 19.4, input: 48900, read: 0, output: 350, note: 'The expensive part: the test output added 41,000 tokens, and the cache was missed because the tool list changed.' }
]
const pick = ref(0)
const total = 19.4
const model = 'claude-sonnet-5-6'
const price = (s: typeof spans[number]) => s.input ? costOf(model, { input: s.input, read: s.read, write: s.input - s.read!, output: s.output! }) : 0
const all = sum(spans.map(price))
const s = computed(() => spans[pick.value]!)
</script>

<template>
  <LabFrame title="Read a trace" hint="This run was slow and expensive. Click the spans to find out why. There are three separate problems.">
    <div class="overflow-x-auto">
      <ol class="min-w-[34rem] space-y-0.5">
        <li v-for="(x, i) in spans" :key="i">
          <button type="button" class="w-full grid grid-cols-[12rem_1fr] items-center gap-3 rounded px-2 py-1 text-left hover:bg-elevated cursor-pointer" :class="{ 'bg-elevated': pick === i }" :aria-pressed="pick === i" @click="pick = i">
            <span class="text-xs font-mono truncate" :style="{ paddingLeft: `${x.depth * 12}px` }"><UIcon v-if="x.bad" name="i-lucide-x" class="size-3" style="color: var(--bad)" /> {{ x.name }}</span>
            <span class="relative h-4 block">
              <span class="absolute inset-y-0.5 rounded-sm" :style="{ left: pct(0) && `${x.start / total * 100}%`, width: `max(3px, ${(x.end - x.start) / total * 100}%)`, background: x.depth < 2 ? 'var(--ui-text-dimmed)' : x.input ? 'var(--c1)' : 'var(--c2)' }" />
            </span>
          </button>
        </li>
      </ol>
    </div>
    <div class="flex gap-4 text-xs text-muted mt-3">
      <span class="flex items-center gap-1.5"><i class="size-3 rounded-sm" style="background: var(--c1)" />Model call</span>
      <span class="flex items-center gap-1.5"><i class="size-3 rounded-sm" style="background: var(--c2)" />Tool call</span>
    </div>
    <div class="grid grid-cols-2 sm:grid-cols-4 gap-4 mt-5">
      <StatTile label="Duration" :value="`${(s.end - s.start).toFixed(1)} s`" />
      <StatTile label="Prompt" :value="s.input ? tok(s.input) : '–'" note="tokens" />
      <StatTile label="From cache" :value="s.input ? pct(s.read! / s.input) : '–'" />
      <StatTile label="Cost" :value="pick === 0 ? usd(all) : s.input ? usd(price(s)) : '–'" :note="s.input ? `${pct(price(s) / all)} of the run` : ''" />
    </div>
    <template #takeaway>{{ s.note }}</template>
  </LabFrame>
</template>
