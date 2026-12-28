<script setup lang="ts">
const agents = ref(3)
const conflict = ref(false)
const lease = ref(false)
const jobs = [6, 9, 4, 7, 5, 8]
const lanes = computed(() => {
  const lane = Array.from({ length: agents.value }, () => ({ end: 0, bars: [] as { start: number, length: number, job: number, wait?: boolean }[] }))
  let free = 0
  jobs.forEach((length, job) => {
    const l = lane.reduce((a, b) => b.end < a.end ? b : a)
    if (conflict.value && lease.value && l.end < free) {
      l.bars.push({ start: l.end, length: free - l.end, job, wait: true })
      l.end = free
    }
    l.bars.push({ start: l.end, length, job })
    if (conflict.value) free = l.end + length
    l.end += length
  })
  return lane
})
const wall = computed(() => Math.max(...lanes.value.map(l => l.end)))
const work = sum(jobs)
// Each sub-agent pays for its own instructions and for reporting back.
const tokens = computed(() => agents.value === 1 ? 1 : 1 + 0.15 * jobs.length + 0.1 * agents.value)
const clash = computed(() => conflict.value && !lease.value && agents.value > 1)
</script>

<template>
  <LabFrame title="More agents, less time?" hint="Six jobs, up to six agents. Then let them all edit the same file.">
    <div class="grid sm:grid-cols-3 gap-5 mb-5">
      <LabSlider v-model="agents" label="Agents" :min="1" :max="6" />
      <USwitch v-model="conflict" label="All jobs edit the same file" />
      <USwitch v-model="lease" label="Require a lease to write" :disabled="!conflict" />
    </div>
    <div class="space-y-1.5">
      <div v-for="(l, i) in lanes" :key="i" class="grid grid-cols-[4.5rem_1fr] items-center gap-2">
        <span class="text-xs text-muted">Agent {{ i + 1 }}</span>
        <div class="relative h-8 rounded bg-[var(--grid)]/40">
          <div
            v-for="b in l.bars" :key="`${b.job}${b.wait}`" class="absolute inset-y-0.5 rounded text-xs flex items-center justify-center transition-all duration-300" :title="b.wait ? `waits ${b.length} min` : `job ${b.job + 1}: ${b.length} min`"
            :style="{ left: `calc(${b.start / work * 100}% + 1px)`, width: `calc(${b.length / work * 100}% - 2px)`, background: b.wait ? 'transparent' : 'var(--c1)', border: b.wait ? '1px dashed var(--ui-text-dimmed)' : 'none', color: b.wait ? 'var(--ui-text-muted)' : '#fff' }"
          >{{ b.wait ? 'waits' : b.job + 1 }}</div>
        </div>
      </div>
    </div>
    <div class="grid grid-cols-3 gap-4 mt-5">
      <StatTile label="Time" :value="`${wall} min`" :note="`${(work / wall).toFixed(1)}× faster`" />
      <StatTile label="Tokens" :value="`${tokens.toFixed(1)}×`" note="assumed overhead" />
      <StatTile label="Result" :value="clash ? 'Lost edits' : 'Correct'" />
    </div>
    <template #takeaway>
      <span v-if="clash">Agents overwrite each other's changes, and nobody notices. This is the worst outcome in the lab, and it is also the fastest.</span>
      <span v-else-if="conflict && lease && agents > 1">With a lease the result is right, but everyone queues for the file. You pay for several agents and get the speed of one. Split the work differently.</span>
      <span v-else-if="agents === 1">One agent, one context, no coordination. The right default.</span>
      <span v-else>Independent work gets faster until the longest job sets the pace. You pay for the speed in tokens. In one benchmark, teams of coding agents cost three to seven times as much as one agent.</span>
    </template>
  </LabFrame>
</template>
