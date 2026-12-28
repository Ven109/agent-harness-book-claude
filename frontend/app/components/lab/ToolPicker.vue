<script setup lang="ts">
const catalog = [
  ['github_create_issue', 'Create an issue in a GitHub repository'], ['github_list_pulls', 'List open pull requests with status'], ['github_merge', 'Merge a pull request'],
  ['slack_send', 'Send a message to a Slack channel'], ['slack_search', 'Search messages in Slack'], ['calendar_find_slot', 'Find a free time slot for several people'],
  ['calendar_create_event', 'Create a calendar event and invite people'], ['db_query', 'Run a read-only SQL query'], ['db_schema', 'Show tables and columns of the database'],
  ['send_email', 'Send an email with attachments'], ['stripe_refund', 'Refund a payment to a customer'], ['stripe_invoices', 'List invoices by status and customer']
] as const
const query = ref('refund the customer and tell the team in slack')
const count = ref(80)
const turns = ref(20)
const model = 'claude-sonnet-5-6'
const scores = computed(() => bm25(catalog.map(([n, d]) => `${n.replaceAll('_', ' ')} ${d}`), query.value))
const picked = computed(() => new Set(catalog.map((_, i) => i).filter(i => scores.value[i]! > 0).sort((a, b) => scores.value[b]! - scores.value[a]!).slice(0, 4)))
const schema = 250
/** Tool schemas sit at the very start of the prompt, before 30K tokens of system prompt and history. */
const cost = (tools: number, cached: boolean, extraTurns = 0) => {
  const input = tools * schema + 30000
  return (turns.value + extraTurns) * costOf(model, { input, output: 0, read: cached ? input - 1000 : 0, write: cached ? 1000 : input })
}
const bars = computed(() => [
  { label: 'All tools, every turn', value: cost(count.value, true), slot: 1 as const, note: `${tok(count.value * schema)} tokens of schemas, cached` },
  { label: 'A new selection each turn', value: cost(7, false), slot: 2 as const, note: 'small, but the cache breaks every time' },
  { label: 'Search tool plus call tool', value: cost(2, true, 2), slot: 3 as const, note: 'the list never changes, two extra turns to search' }
])
</script>

<template>
  <LabFrame title="Which tools does the model see?" hint="Describe a task. Matching tools light up. Then compare what each strategy costs.">
    <UInput v-model="query" icon="i-lucide-search" size="lg" class="w-full" aria-label="Task" />
    <ul class="grid grid-cols-2 sm:grid-cols-3 gap-1.5 my-4">
      <li v-for="([name, about], i) in catalog" :key="name" class="rounded-md border px-3 py-2 transition-all" :class="picked.has(i) ? 'border-primary bg-primary/10' : 'border-default opacity-50'">
        <code class="text-xs break-all text-highlighted">{{ name }}</code><div class="text-xs text-muted">{{ about }}</div>
      </li>
    </ul>
    <div class="grid sm:grid-cols-2 gap-5 mb-5">
      <LabSlider v-model="count" label="Tools in the catalog" :min="5" :max="400" :step="5" />
      <LabSlider v-model="turns" label="Turns per task" :min="2" :max="60" />
    </div>
    <BarChart :bars="bars" :format="usd" />
    <template #takeaway>Cheapest here: <strong class="text-highlighted">{{ [...bars].sort((a, b) => a.value - b.value)[0]!.label.toLowerCase() }}</strong>. This is input cost with Claude Sonnet 5.6. Cost is only half of it: with many similar tools, models also pick the wrong one more often.</template>
  </LabFrame>
</template>
