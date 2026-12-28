<script setup lang="ts">
import sources from '#sources'

const props = defineProps<{ source: string, part: string }>()
const s = computed(() => (sources as Record<string, { by: string, title: string, date: string, url: string, quotes: Record<string, string> }>)[props.source]!)
const text = computed(() => {
  const quote = s.value.quotes[props.part]!.replaceAll('--', '–')
  // A quote that starts or ends inside a sentence says so.
  return `${/^[a-z]/.test(quote) ? '… ' : ''}${quote}${/[.?!]$/.test(quote) ? '' : ' …'}`
})
</script>

<template>
  <figure class="not-prose my-8 border-l-4 border-primary pl-5">
    <blockquote class="text-lg text-highlighted" style="font-family: var(--font-display)" :cite="s.url">“{{ text }}”</blockquote>
    <figcaption class="mt-2 text-sm text-muted">{{ s.by }}, <a :href="s.url" target="_blank" rel="noopener" class="underline hover:text-default">{{ s.title }}</a>, {{ s.date }}</figcaption>
  </figure>
</template>
