<script setup lang="ts">
const questions = [
  { key: 'steps', q: 'Can you write down the steps in advance?', yes: 'Yes, always the same', no: 'No, they depend on what turns up' },
  { key: 'tools', q: 'Does it need to act or look things up?', yes: 'No, the input has everything', no: 'Yes' },
  { key: 'check', q: 'Can you check whether the result is right?', yes: 'Yes, with a test or a review', no: 'Not really' },
  { key: 'undo', q: 'Can a mistake be undone?', yes: 'Yes', no: 'No' }
] as const
const a = reactive<Record<string, boolean>>({ steps: false, tools: false, check: true, undo: true })
const verdict = computed(() => {
  if (a.tools && a.steps) return { title: 'One model call', text: 'The input holds everything and the steps are known. A loop adds cost and ways to fail, and nothing else.' }
  if (a.steps) return { title: 'A workflow', text: 'Your code decides the order and calls the model where judgment is needed. Easier to test and cheaper than an agent.' }
  if (!a.check) return { title: 'Not an agent yet', text: 'The steps are open, but nobody can tell a good result from a bad one. Build the check first. Without it you cannot improve the agent or trust it.' }
  if (!a.undo) return { title: 'An agent with an approval step', text: 'The task suits a loop, but a person should confirm every action that cannot be undone.' }
  return { title: 'An agent', text: 'Open-ended steps, a checkable result, mistakes you can undo. This is what the loop is for.' }
})
</script>

<template>
  <LabFrame title="Does your task need an agent?" hint="Think of something you want to automate and answer for it.">
    <div class="grid sm:grid-cols-2 gap-5">
      <LabChoice v-for="q in questions" :key="q.key" v-model="a[q.key]!" :label="q.q" :options="[{ value: true, label: q.yes }, { value: false, label: q.no }]" />
    </div>
    <template #takeaway><strong class="text-highlighted">{{ verdict.title }}.</strong> {{ verdict.text }}</template>
  </LabFrame>
</template>
