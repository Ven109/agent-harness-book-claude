<script setup lang="ts">
const { data: pages } = await useAsyncData('v1-list', () => queryCollection('v1').select('path', 'title').order('stem', 'ASC').all())
useSeoMeta({ title: 'First edition', robots: 'noindex' })
</script>

<template>
  <UContainer class="max-w-3xl py-10">
    <h1 class="text-4xl font-bold text-highlighted">First edition</h1>
    <p class="text-muted mt-4 mb-6">The book as it was published in April 2026, unchanged. It is longer and builds every file line by line. Some of its code has bugs that the second edition fixes, and its model names and prices are out of date.</p>
    <ul class="space-y-2"><li v-for="p in pages" :key="p.path"><NuxtLink :to="p.path" class="text-primary hover:underline">{{ p.title }}</NuxtLink></li></ul>
  </UContainer>
</template>
