<script setup lang="ts">
import sources from '#sources'

const rows = Object.values(sources as Record<string, { by: string, title: string, date: string, url: string }>)
const papers = rows.filter(r => r.url.includes('arxiv.org')).sort((a, b) => b.url.localeCompare(a.url))
const articles = rows.filter(r => !r.url.includes('arxiv.org')).sort((a, b) => Date.parse(`1 ${b.date}`) - Date.parse(`1 ${a.date}`))
</script>

<template>
  <div>
    <section v-for="[name, list] in ([['Papers', papers], ['Engineering articles', articles]] as const)" :key="name">
      <h2 class="text-2xl font-bold text-highlighted mt-10 mb-4">{{ name }}</h2>
      <ul class="space-y-2.5">
        <li v-for="r in list" :key="r.url"><a :href="r.url" target="_blank" rel="noopener" class="text-primary hover:underline">{{ r.title }}</a> <span class="text-sm text-muted">{{ r.by }}, {{ r.date }}</span></li>
      </ul>
    </section>
  </div>
</template>
