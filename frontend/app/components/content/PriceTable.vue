<script setup lang="ts">
const price = (n: number) => n ? `$${n < 1 ? +n.toFixed(3) : n}` : 'no fee'
</script>

<template>
  <div class="not-prose my-6">
    <div class="overflow-x-auto rounded-lg border border-default">
      <table class="w-full text-sm tnum">
        <thead class="bg-elevated text-left"><tr><th class="px-4 py-2">Model</th><th class="px-3">Input</th><th class="px-3">Cache read</th><th class="px-3">Cache write</th><th class="px-3">Output</th></tr></thead>
        <tbody>
          <template v-for="(p, id) in prices" :key="id">
            <tr class="border-t border-default">
              <td class="px-4 py-2"><span class="text-highlighted font-medium">{{ p.label }}</span><span v-if="p.provider === 'openai'" class="text-muted"> (not confirmed)</span><br><code class="text-xs text-muted">{{ id }}</code></td>
              <td class="px-3">{{ price(p.input) }}</td><td class="px-3">{{ price(p.cache_read) }}</td><td class="px-3">{{ price(p.cache_write) }}</td><td class="px-3">{{ price(p.output) }}</td>
            </tr>
            <tr v-if="p.long_context" class="text-muted">
              <td class="px-4 pb-2">prompts over {{ tok(p.long_context.above) }}</td>
              <td class="px-3">{{ price(p.long_context.input) }}</td><td class="px-3">{{ price(p.long_context.cache_read) }}</td><td class="px-3">{{ price(p.long_context.cache_write) }}</td><td class="px-3">{{ price(p.long_context.output) }}</td>
            </tr>
          </template>
        </tbody>
      </table>
    </div>
    <p class="text-xs text-muted mt-2">US dollars per million tokens, as of {{ pricesAsOf }}. Cache writes are for the 5-minute cache. Claude prices: <a :href="priceSources.anthropic.url" class="underline">Anthropic's price list</a>. OpenAI prices were collected from third parties. Check <a :href="priceSources.openai.url" class="underline">OpenAI's own page</a> before you budget with them.</p>
  </div>
</template>
