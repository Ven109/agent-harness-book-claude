<script setup lang="ts">
const parts = [
  { name: 'System prompt', slot: 1 }, { name: 'Tool schemas', slot: 2 }, { name: 'Conversation', slot: 3 }, { name: 'Tool results', slot: 4 }
]
const sizes = reactive([1500, 4000, 500, 0])
const size = ref(64000)
const room = 8000
const used = computed(() => sum(sizes))
const usable = computed(() => size.value - room)
const share = computed(() => used.value / usable.value)
const actions = [
  { label: 'Chat for a turn', i: 2, n: 600 }, { label: 'Search docs', i: 3, n: 1800 }, { label: 'Read a big file', i: 3, n: 12000 },
  { label: 'Dump a database table', i: 3, n: 30000 }, { label: 'Connect an MCP server', i: 1, n: 9000 }
]
const state = computed(() => share.value > 1 ? 'full' : share.value >= 0.8 ? 'red' : share.value >= 0.6 ? 'yellow' : 'green')
function reset() { sizes.splice(0, 4, 1500, 4000, 500, 0) }
</script>

<template>
  <LabFrame title="Fill the context window" hint="Every action adds tokens, and all of them are sent again on every later turn.">
    <div class="flex flex-wrap gap-1.5 mb-5">
      <UButton v-for="a in actions" :key="a.label" size="sm" color="neutral" variant="outline" :disabled="share > 1" :label="`${a.label} (+${tok(a.n)})`" @click="sizes[a.i]! += a.n" />
      <UButton size="sm" color="neutral" variant="ghost" icon="i-lucide-rotate-ccw" label="Reset" @click="reset" />
    </div>
    <div class="relative pt-5">
      <div class="flex gap-0.5 h-10 rounded overflow-hidden bg-[var(--grid)]/60">
        <div v-for="(p, i) in parts" :key="p.name" class="h-full transition-[width] duration-300" :title="`${p.name}: ${tok(sizes[i]!)}`" :style="{ width: `${sizes[i]! / Math.max(usable, used) * 100}%`, background: `var(--c${p.slot})` }" />
      </div>
      <div v-for="t in [60, 80]" :key="t" class="absolute top-0 bottom-0 border-l border-dashed border-[var(--ui-text-muted)] pl-1 text-[11px] leading-none text-muted" :style="{ left: `${t * Math.min(1, usable / used)}%` }">{{ t }}%</div>
    </div>
    <ul class="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-4 text-sm">
      <li v-for="(p, i) in parts" :key="p.name"><span class="flex items-center gap-1.5 text-toned"><i class="size-3 rounded-sm" :style="{ background: `var(--c${p.slot})` }" />{{ p.name }}</span><strong class="tnum">{{ tok(sizes[i]!) }}</strong></li>
    </ul>
    <div class="grid sm:grid-cols-2 gap-5 mt-5">
      <LabSlider v-model="size" label="Window you allow yourself" :min="32000" :max="1000000" :step="8000" :display="tok(size)" />
      <StatusMark class="self-end" :state="state === 'green' ? 'good' : state === 'yellow' ? 'warn' : 'bad'" :label="`${pct(share)} used, ${tok(used)} tokens`" />
    </div>
    <template #takeaway>
      <span v-if="state === 'full'">The next request fails: it no longer fits, and {{ tok(room) }} tokens have to stay free for the reply.</span>
      <span v-else-if="state === 'red'">Above 80 percent the harness has to act. Chapter 10 covers how.</span>
      <span v-else>Sent on every turn at Claude Opus 5.6 prices, this context costs {{ usd(costOf('claude-opus-5-6', { input: used, output: 0 })) }} per turn uncached and {{ usd(costOf('claude-opus-5-6', { input: used, output: 0, read: used })) }} from the cache.</span>
    </template>
  </LabFrame>
</template>
