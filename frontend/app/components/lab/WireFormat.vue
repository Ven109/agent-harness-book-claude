<script setup lang="ts">
const format = ref('ours')
const step = ref(0)
const names = ['You ask', 'Model calls a tool', 'Harness returns the result']
const shapes: Record<string, unknown[]> = {
  ours: [
    { role: 'user', blocks: [{ kind: 'text', text: 'What is 17 * 23?' }] },
    { role: 'assistant', blocks: [{ kind: 'reasoning', text: '', metadata: { '...': 'opaque' } }, { kind: 'tool_call', id: 't1', name: 'calc', args: { expression: '17 * 23' } }] },
    { role: 'user', blocks: [{ kind: 'tool_result', call_id: 't1', content: '391' }] }
  ],
  anthropic: [
    { role: 'user', content: [{ type: 'text', text: 'What is 17 * 23?' }] },
    { role: 'assistant', content: [{ type: 'thinking', thinking: '', signature: 'EqQB...' }, { type: 'tool_use', id: 't1', name: 'calc', input: { expression: '17 * 23' } }] },
    { role: 'user', content: [{ type: 'tool_result', tool_use_id: 't1', content: '391' }] }
  ],
  openai: [
    { role: 'user', content: 'What is 17 * 23?' },
    [{ type: 'reasoning', encrypted_content: 'gAAA...' }, { type: 'function_call', call_id: 't1', name: 'calc', arguments: '{"expression": "17 * 23"}' }],
    { type: 'function_call_output', call_id: 't1', output: '391' }
  ]
}
const notes = [
  'Almost identical everywhere. This is why adapters look unnecessary at first.',
  'Anthropic sends arguments as an object, OpenAI as a JSON string you have to parse. Both attach reasoning you cannot read but must send back unchanged.',
  'Anthropic puts the result in a user message. OpenAI makes it a separate item with no role.'
]
</script>

<template>
  <LabFrame title="One conversation, three formats" hint="Switch the format and compare. The loop only ever sees the first one.">
    <div class="flex flex-wrap gap-5 mb-4">
      <LabChoice v-model="format" label="Format" :options="[{ value: 'ours', label: 'Our transcript' }, { value: 'anthropic', label: 'Anthropic Messages' }, { value: 'openai', label: 'OpenAI Responses' }]" />
      <LabChoice v-model="step" label="Message" :options="names.map((label, value) => ({ value, label }))" />
    </div>
    <pre class="text-xs sm:text-sm rounded-lg bg-elevated p-4 overflow-x-auto min-h-72"><code>{{ JSON.stringify(shapes[format]![step], null, 2) }}</code></pre>
    <template #takeaway>{{ notes[step] }}</template>
  </LabFrame>
</template>
