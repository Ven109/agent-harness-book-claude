<script setup lang="ts">
const mode = ref('session')
const down = ref<number | null>(null)
const owner = ref<number | null>(null)
const log = ref<{ text: string, ok: boolean }[]>([])
const last = ref<number | null>(null)
let turn = 0
function call() {
  const up = [0, 1, 2].filter(i => i !== down.value)
  if (mode.value === 'session') {
    if (owner.value === null) {
      owner.value = up[0]!
      log.value.unshift({ text: `initialize → server ${owner.value + 1} remembers the session`, ok: true })
    }
    last.value = owner.value
    log.value.unshift(owner.value === down.value
      ? { text: `tools/call → server ${owner.value + 1} is gone, and the session with it`, ok: false }
      : { text: `tools/call → server ${owner.value + 1}`, ok: true })
  } else {
    last.value = up[turn++ % up.length]!
    log.value.unshift({ text: `tools/call with version and capabilities → server ${last.value + 1}`, ok: true })
  }
  log.value = log.value.slice(0, 6)
}
function reset() {
  down.value = owner.value = last.value = null
  log.value = []
}
watch(mode, reset)
</script>

<template>
  <LabFrame title="Kill an MCP server" hint="Send a few calls, then stop the server that is answering. Compare the old and the new protocol.">
    <div class="flex flex-wrap items-end gap-4 mb-5">
      <LabChoice v-model="mode" label="Protocol" :options="[{ value: 'session', label: 'Before 2026-07-28: sessions' }, { value: 'stateless', label: '2026-07-28: stateless' }]" />
      <UButton icon="i-lucide-send" label="Send a call" @click="call" />
      <UButton icon="i-lucide-rotate-ccw" label="Reset" color="neutral" variant="ghost" @click="reset" />
    </div>
    <div class="grid grid-cols-3 gap-3">
      <div v-for="i in [0, 1, 2]" :key="i" class="rounded-lg border-2 p-3 text-center transition-all" :class="[last === i ? 'border-primary' : 'border-default', { 'opacity-40': down === i }]">
        <UIcon :name="down === i ? 'i-lucide-server-off' : 'i-lucide-server'" class="size-8 text-toned" />
        <div class="text-sm font-medium">Server {{ i + 1 }}</div>
        <div class="text-xs text-muted h-8">{{ mode === 'session' && owner === i ? 'holds the session' : '' }}</div>
        <UButton size="xs" color="neutral" variant="outline" :label="down === i ? 'Start' : 'Stop'" @click="down = down === i ? null : i" />
      </div>
    </div>
    <ul class="mt-4 space-y-1 min-h-40"><li v-for="(l, i) in log" :key="log.length - i"><StatusMark :state="l.ok ? 'good' : 'bad'" :label="l.text" /></li></ul>
    <template #takeaway>{{ mode === 'session' ? 'The session lives in one server. A restart or a load balancer that picks another server breaks it.' : 'Each request carries what the server needs to know, so any server can answer.' }}</template>
  </LabFrame>
</template>
