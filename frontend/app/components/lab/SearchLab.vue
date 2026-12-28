<script setup lang="ts">
const docs = [
  { id: 'refunds.md', text: 'Refunds are paid within 14 days to the original payment method. Orders over 500 dollars need approval by a manager.' },
  { id: 'returns.md', text: 'Customers can return items for 30 days. The label is included in the parcel. Opened software cannot be returned.' },
  { id: 'shipping.md', text: 'Standard delivery takes 3 to 5 days. Express delivery arrives the next working day before noon.' },
  { id: 'accounts.md', text: 'To close an account, the customer confirms by email. Data is deleted after 90 days.' },
  { id: 'warranty.md', text: 'Defective devices are repaired or replaced for 24 months. Water damage is not covered.' },
  { id: 'errors.md', text: 'Error E-4031 means the payment provider rejected the card. Ask for another card. Do not retry more than twice.' }
]
const query = ref('refund approval')
const tries = ['refund approval', 'E-4031', 'get my money back', 'broken phone', 'how fast is express']
const scores = computed(() => bm25(docs.map(d => d.text), query.value))
const hits = computed(() => docs.map((d, i) => ({ ...d, score: scores.value[i]! })).sort((a, b) => b.score - a.score))
const found = computed(() => hits.value.filter(h => h.score > 0).length)
</script>

<template>
  <LabFrame title="Search by words, live" hint="This runs the same kind of ranking (BM25) as the harness, in your browser. Type a query or try one of these.">
    <UInput v-model="query" icon="i-lucide-search" size="lg" class="w-full" aria-label="Search query" />
    <div class="flex flex-wrap gap-1.5 my-3">
      <UButton v-for="t in tries" :key="t" size="xs" color="neutral" variant="soft" :label="t" @click="query = t" />
    </div>
    <TransitionGroup tag="ul" name="rank" class="space-y-1.5">
      <li v-for="h in hits" :key="h.id" class="rounded-md border border-default px-3 py-2 text-sm" :class="{ 'opacity-40': !h.score }">
        <div class="flex justify-between"><code class="text-xs">{{ h.id }}</code><strong class="tnum text-xs">{{ h.score.toFixed(2) }}</strong></div>
        <div class="text-toned"><template v-for="(w, i) in h.text.split(/(\W+)/)" :key="i"><mark v-if="words(w).some(x => words(query).includes(x))" class="bg-primary/25 text-highlighted rounded px-0.5">{{ w }}</mark><template v-else>{{ w }}</template></template></div>
      </li>
    </TransitionGroup>
    <template #takeaway>
      <span v-if="!found">No hits. If the answer is there in other words, word search cannot see it: "money back" does not match "refund". An agent can rephrase and search again, which is why simple search works better in a loop than on its own.</span>
      <span v-else>{{ found }} of {{ docs.length }} documents match. Exact codes such as E-4031 are the strength of word search. Meaning is its weakness: try "get my money back".</span>
    </template>
  </LabFrame>
</template>

<style scoped>.rank-move { transition: transform .35s; }</style>
