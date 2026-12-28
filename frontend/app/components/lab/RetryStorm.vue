<script setup lang="ts">
const clients = ref(200)
const capacity = ref(40)
const jitter = ref(false)

/** Everyone fails at second 0. Each second the server accepts `capacity` requests. */
function simulate(withJitter: boolean) {
  const random = seeded(7)
  const seconds = 40
  const load = Array<number>(seconds).fill(0)
  let waiting = Array.from({ length: clients.value }, () => ({ at: 0, tries: 0 }))
  let last = 0
  for (let s = 0; s < seconds; s++) {
    const due = waiting.filter(c => c.at === s)
    load[s] = due.length
    due.forEach((c, i) => {
      if (i < capacity.value) {
        c.at = -1
        last = s
      } else {
        const cap = Math.min(16, 2 ** c.tries++)
        c.at = s + 1 + (withJitter ? Math.floor(random() * cap * 2) : cap)
      }
    })
    waiting = waiting.filter(c => c.at >= 0)
  }
  return { load, last, left: waiting.length, peak: Math.max(...load.slice(1)), total: sum(load) }
}
const run = computed(() => simulate(jitter.value))
</script>

<template>
  <LabFrame title="A retry storm" hint="The service goes down for a moment and every client retries. Turn jitter on and watch the spikes flatten.">
    <div class="grid sm:grid-cols-3 gap-5 mb-5">
      <LabSlider v-model="clients" label="Clients" :min="50" :max="400" :step="10" />
      <LabSlider v-model="capacity" label="Requests the service handles per second" :min="10" :max="100" :step="5" />
      <LabChoice v-model="jitter" label="Backoff" :options="[{ value: false, label: 'Exponential' }, { value: true, label: 'Exponential + jitter' }]" />
    </div>
    <LineChart :series="[{ name: 'Requests', values: run.load, slot: jitter ? 3 : 2 }]" :x="run.load.map((_, i) => i)" x-label="Second" y-label="Requests arriving" :lines="[{ y: capacity, label: 'capacity' }]" />
    <template #takeaway>
      <span v-if="run.left">{{ run.left }} clients are still waiting after 40 seconds.</span>
      <span v-else>Everyone got through after {{ run.last }} seconds.</span>
      That took {{ run.total }} requests, with a peak of {{ run.peak }} per second among the retries. Simulated.
    </template>
  </LabFrame>
</template>
