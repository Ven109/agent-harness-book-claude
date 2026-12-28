<script setup lang="ts">
const { chapters } = useBook()
const extra: Record<number, string> = { 4: 'RetryStorm', 10: 'ContextLab', 12: 'SearchLab', 15: 'McpLab' }
const title = (s: string) => s.replace(/([a-z])([A-Z])/g, '$1 $2')
const labs = computed(() => chapters.value.flatMap(c => [{ c, name: c.lab }, ...(extra[c.number] ? [{ c, name: extra[c.number]! }] : [])]))
const part = ref(parts[0]!.id)
useSeoMeta({ title: 'Labs', description: 'Every interactive simulator from the book in one place.' })
</script>

<template>
  <UContainer class="max-w-4xl py-10">
    <h1 class="text-4xl sm:text-5xl font-bold text-highlighted">Labs</h1>
    <p class="text-lg text-muted mt-4 mb-6 max-w-prose">All {{ labs.length }} simulators from the book. They run in your browser, with no account and no model calls.</p>
    <div class="flex flex-wrap gap-1.5 mb-4" role="group" aria-label="Part">
      <UButton v-for="p in parts" :key="p.id" size="sm" :label="p.id" :aria-pressed="part === p.id" :variant="part === p.id ? 'solid' : 'outline'" :color="part === p.id ? 'primary' : 'neutral'" @click="part = p.id" />
    </div>
    <div v-for="l in labs.filter(l => l.c.part === part)" :key="l.name" :aria-label="title(l.name)">
      <component :is="l.name" />
      <p class="text-sm -mt-7"><NuxtLink :to="l.c.path" class="text-primary hover:underline">From chapter {{ l.c.number }}: {{ l.c.title }}</NuxtLink></p>
    </div>
  </UContainer>
</template>
