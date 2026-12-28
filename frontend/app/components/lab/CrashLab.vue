<script setup lang="ts">
const steps = ['Model asks to charge the card', 'Harness notes the call', 'Payment service charges the card', 'Harness notes the result', 'Checkpoint is saved']
const crash = ref(3)
const design = ref('log')
const charged = computed(() => crash.value >= 3)
const outcome = computed(() => {
  if (crash.value === 5 && design.value !== 'none') return { good: true, charges: 1, text: 'The checkpoint contains the result. The agent continues with the next step.' }
  if (design.value === 'none' || (design.value === 'checkpoint')) {
    const lost = design.value === 'none' ? 'The whole session is gone, so the user starts over.' : 'The last checkpoint is from before this call.'
    return charged.value
      ? { good: false, charges: 2, text: `${lost} The agent asks for the charge again, and the customer pays twice.` }
      : { good: design.value === 'checkpoint', charges: 1, text: `${lost} Nothing had been charged yet, so repeating it is safe.` }
  }
  if (crash.value === 4) return { good: true, charges: 1, text: 'The log holds the finished call and its result. The agent gets that result back and nothing runs twice.' }
  if (crash.value >= 2) return { good: true, charges: charged.value ? 1 : 0, text: `The log says the call started but not how it ended. The agent is told to check first. ${charged.value ? 'It finds the charge and moves on.' : 'It finds no charge and tries again.'}` }
  return { good: true, charges: 1, text: 'Nothing was logged and nothing ran. Repeating the call is safe.' }
})
</script>

<template>
  <LabFrame title="Pull the plug" hint="The agent is charging a credit card. Choose when the process dies, then change the design.">
    <LabChoice v-model="design" label="Design" :options="[{ value: 'none', label: 'State in memory' }, { value: 'checkpoint', label: 'Checkpoints' }, { value: 'log', label: 'Checkpoints and a call log' }]" />
    <ol class="my-5 space-y-1">
      <li v-for="(s, i) in steps" :key="s">
        <div class="flex items-center gap-3 rounded-md px-3 py-2 text-sm" :class="i < crash ? 'bg-elevated text-highlighted' : 'text-dimmed'">
          <span class="tnum w-4">{{ i + 1 }}</span><span class="flex-1">{{ s }}</span>
          <UButton size="xs" :variant="crash === i + 1 ? 'solid' : 'outline'" :color="crash === i + 1 ? 'error' : 'neutral'" icon="i-lucide-zap" :label="crash === i + 1 ? 'Crashed here' : 'Crash after this'" @click="crash = i + 1" />
        </div>
      </li>
    </ol>
    <template #takeaway>
      <StatusMark :state="outcome.good ? 'good' : 'bad'" :label="outcome.charges === 2 ? 'Charged twice' : outcome.good ? 'Recovered' : 'Work lost'" />
      <p class="mt-1">{{ outcome.text }}</p>
    </template>
  </LabFrame>
</template>
