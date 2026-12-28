<script setup lang="ts">
const { chapters } = useBook()
const { state } = useProgress()
const route = useRoute()
const here = (path: string) => route.path.replace(/\/$/, '') === path
</script>

<template>
  <nav aria-label="Chapters" class="text-sm space-y-5">
    <div v-for="p in parts" :key="p.id">
      <div class="font-semibold text-highlighted mb-1.5">{{ p.id }}</div>
      <ul class="border-l border-default">
        <li v-for="c in chapters.filter(c => c.part === p.id)" :key="c.path">
          <NuxtLink :to="c.path" :aria-current="here(c.path) ? 'page' : undefined" class="flex items-start gap-2 py-1 pl-3 -ml-px border-l" :class="here(c.path) ? 'border-primary text-primary font-medium' : 'border-transparent text-muted hover:text-default hover:border-accented'">
            <span class="tnum w-5 shrink-0">{{ c.number }}</span><span class="flex-1">{{ c.title }}</span>
            <UIcon v-if="state.read.includes(c.path)" name="i-lucide-check" class="size-4 mt-0.5 shrink-0 text-primary" aria-label="read" />
          </NuxtLink>
        </li>
      </ul>
    </div>
  </nav>
</template>
