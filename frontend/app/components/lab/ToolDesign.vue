<script setup lang="ts">
const on = reactive({ filter: false, fields: false, limit: false })
const rows = computed(() => on.filter ? 12 : 400)
const shown = computed(() => on.limit ? Math.min(10, rows.value) : rows.value)
const each = computed(() => on.fields ? 18 : 160)
const tokens = computed(() => shown.value * each.value + (on.limit ? 25 : 0))
const sample = computed(() => {
  const row = on.fields
    ? (i: number) => `${1040 + i}  overdue   412.50  Acme GmbH`
    : (i: number) => `{"id": ${1040 + i}, "uuid": "9f1c-...", "status": "overdue", "status_code": 3, "amount": {"value": 41250, "currency": "EUR", "scale": 2}, "customer": {"id": 88, "name": "Acme GmbH", "address": {...}}, "created_by": ...}`
  return Array.from({ length: Math.min(4, shown.value) }, (_, i) => row(i)).join('\n')
    + `\n... ${shown.value - 4} more rows`
    + (on.limit && rows.value > shown.value ? `\n[${shown.value} of ${rows.value} shown. Use page=2, or narrow with status= or customer=]` : '')
})
</script>

<template>
  <LabFrame title="Fix this tool" hint="The agent wants to know which invoices are overdue. The tool returns everything it has. Improve it.">
    <div class="grid sm:grid-cols-3 gap-4 mb-5">
      <USwitch v-model="on.filter" label="Filter in the tool" description="Accept status= as an argument" />
      <USwitch v-model="on.fields" label="Return useful fields only" description="A short table instead of raw JSON" />
      <USwitch v-model="on.limit" label="Limit and say so" description="First 10 rows, plus how to get more" />
    </div>
    <pre class="text-xs rounded-lg bg-elevated p-4 overflow-x-auto min-h-36"><code>{{ sample }}</code></pre>
    <div class="mt-5"><BarChart :bars="[{ label: 'Tokens per call', value: tokens, slot: tokens > 10000 ? 2 : 3 }]" :max="64000" :format="tok" /></div>
    <template #takeaway>
      This result stays in the context. Over 20 more turns with Claude Opus 5.6 it costs {{ usd(20 * costOf('claude-opus-5-6', { input: tokens, output: 0 })) }} without a cache and {{ usd(20 * costOf('claude-opus-5-6', { input: tokens, output: 0, read: tokens })) }} with one.
      <span v-if="on.limit && !on.filter"> The limit alone hides rows: 10 of 400 is short, but it does not answer the question.</span>
    </template>
  </LabFrame>
</template>
