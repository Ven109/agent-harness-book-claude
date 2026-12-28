<script setup lang="ts">
const gates = ['Tool exists', 'Arguments valid', 'Not a loop', 'Allowed', 'Not done before', 'Runs']
const cases = [
  { label: 'A normal call', call: 'read_file(path="notes.md")', stop: -1, result: '# Notes ...' },
  { label: 'Misspelled tool', call: 'readfile(path="notes.md")', stop: 0, result: 'unknown tool: readfile. Did you mean read_file?' },
  { label: 'Wrong type', call: 'read_file(path=42)', stop: 1, result: 'read_file: invalid arguments. args.path: 42 is not of type \'string\'' },
  { label: 'Third identical call', call: 'search(query="config")', stop: 2, result: 'tool-call loop detected: search was called repeatedly with identical arguments.' },
  { label: 'Forbidden action', call: 'delete_repo(name="prod")', stop: 3, result: 'delete_repo: permission denied: human said deny' },
  { label: 'Repeat after a crash', call: 'send_invoice(id=812)', stop: 4, result: '[already done as call_17] sent', fine: true },
  { label: 'Tool throws', call: 'fetch(url="https://down.example")', stop: 5, result: 'fetch raised TimeoutError: no response after 30 s' }
]
const pick = ref(0)
const chosen = computed(() => cases[pick.value]!)
const state = (i: number) => {
  const { stop } = chosen.value
  if (stop === -1 || i < stop) return 'good'
  if (i > stop) return 'idle'
  return chosen.value.fine ? 'warn' : 'bad'
}
</script>

<template>
  <LabFrame title="Try to break the dispatcher" hint="Send it a bad call and see which check catches it.">
    <LabChoice v-model="pick" label="The model sends" :options="cases.map((c, value) => ({ value, label: c.label }))" />
    <code class="block mt-5 rounded-lg bg-elevated px-4 py-3 text-sm break-words">{{ chosen.call }}</code>
    <ol class="grid grid-cols-2 sm:grid-cols-6 gap-2 my-4">
      <li v-for="(g, i) in gates" :key="g" class="border-t-4 pt-2 transition-colors" :style="{ borderColor: state(i) === 'good' ? 'var(--good)' : state(i) === 'bad' ? 'var(--bad)' : state(i) === 'warn' ? 'var(--warn)' : 'var(--grid)' }">
        <StatusMark :state="state(i)" :label="g" />
      </li>
    </ol>
    <div class="text-xs text-muted mb-1">What the model reads next</div>
    <code class="block rounded-lg bg-elevated px-4 py-3 text-sm break-words">{{ chosen.result }}</code>
    <template #takeaway>Every path ends in a result the model can read. None of them ends in an exception that kills the run.</template>
  </LabFrame>
</template>
