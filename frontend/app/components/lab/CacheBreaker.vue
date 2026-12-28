<script setup lang="ts">
const blocks = [
  { name: 'Tool schemas', tokens: 8000, edit: 'Add or remove a tool' },
  { name: 'System prompt', tokens: 3000, edit: 'Put the current time in it' },
  { name: 'Turns 1 to 10', tokens: 24000, edit: 'Shorten an old tool result' },
  { name: 'Turns 11 to 20', tokens: 24000, edit: 'Edit a recent message' },
  { name: 'New message', tokens: 1000, edit: 'Just append (the normal case)' }
]
const changed = ref(4)
const model = ref('claude-sonnet-5-6')
const total = sum(blocks.map(b => b.tokens))
const read = computed(() => sum(blocks.slice(0, changed.value).map(b => b.tokens)))
const cost = (r: number) => costOf(model.value, { input: total, output: 0, read: r, write: total - r })
const best = computed(() => cost(total - 1000))
</script>

<template>
  <LabFrame title="Break the prompt cache" hint="The cache matches from the start of the prompt to the first changed byte. Click a block to change it.">
    <div class="flex flex-col gap-1">
      <button
        v-for="(b, i) in blocks" :key="b.name" type="button" :aria-pressed="changed === i" class="flex items-center justify-between gap-3 rounded-md px-4 text-left text-sm border-l-8 bg-elevated cursor-pointer hover:brightness-95 dark:hover:brightness-125 transition-all"
        :style="{ minHeight: `${36 + b.tokens / 800}px`, borderColor: i < changed ? 'var(--c3)' : 'var(--c2)' }" @click="changed = i"
      >
        <span><strong class="text-highlighted">{{ b.name }}</strong> <span class="text-muted">{{ tok(b.tokens) }}</span><br><span class="text-xs text-muted">{{ b.edit }}</span></span>
        <span class="text-xs text-toned shrink-0">{{ i < changed ? 'read from cache' : i === changed ? 'changed: billed again' : 'after the change: billed again' }}</span>
      </button>
    </div>
    <div class="grid sm:grid-cols-3 gap-4 mt-5">
      <LabChoice v-model="model" class="sm:col-span-3" label="Model" :options="modelOptions" />
      <StatTile label="Input cost of this turn" :value="usd(cost(read))" />
      <StatTile label="Read from cache" :value="pct(read / total)" />
      <StatTile label="Compared with appending" :value="`${(cost(read) / best).toFixed(1)}×`" />
    </div>
    <template #takeaway>{{ changed === 4 ? 'Appending is the cheap case. A harness that only ever appends stays here.' : 'One change near the start makes everything behind it count as new. That is why dynamic tool lists and clocks in the system prompt are expensive.' }}</template>
  </LabFrame>
</template>
