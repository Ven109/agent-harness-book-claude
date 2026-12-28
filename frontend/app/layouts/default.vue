<script setup lang="ts">
const { chapters, reference } = useBook()
const { state } = useProgress()

const links = computed(() => [
  { label: 'Chapters', to: '/#chapters' },
  { label: 'Labs', to: '/labs' },
  { label: 'State of the art', to: '/reference/state-of-the-art' },
  { label: 'What\'s new', to: '/reference/whats-new' }
])

const { data: files } = useLazyAsyncData('search', async () => {
  const [a, b] = await Promise.all([queryCollectionSearchSections('chapters'), queryCollectionSearchSections('reference')])
  return [...a, ...b]
}, { server: false })
const navigation = computed(() => [...chapters.value, ...reference.value].map(c => ({ title: c.title, path: c.path })))
</script>

<template>
  <div>
    <UHeader title="Agent Harness" to="/" class="print:hidden">
      <template #title><span class="flex items-center gap-2" style="font-family: var(--font-display)"><UIcon name="i-lucide-refresh-cw" class="size-5 text-primary" />Agent Harness</span></template>
      <UNavigationMenu :items="links" />
      <template #right>
        <span v-if="state.read.length" class="hidden sm:inline text-xs text-muted tnum">{{ state.read.length }} of {{ chapters.length }} read</span>
        <UContentSearchButton />
        <UColorModeButton />
        <UButton :to="repo" target="_blank" icon="i-lucide-code-xml" color="neutral" variant="ghost" aria-label="Source on GitHub" />
      </template>
      <template #body>
        <UNavigationMenu :items="links" orientation="vertical" class="mb-6" />
        <ChapterList />
      </template>
    </UHeader>
    <UMain><slot /></UMain>
    <footer class="border-t border-default mt-20 print:hidden">
      <UContainer class="py-8 flex flex-wrap gap-x-6 gap-y-2 text-sm text-muted">
        <NuxtLink v-for="r in reference" :key="r.path" :to="r.path" class="hover:text-default">{{ r.title }}</NuxtLink>
        <NuxtLink to="/v1" class="hover:text-default">First edition</NuxtLink>
        <NuxtLink to="/print" class="hover:text-default">Print or save as PDF</NuxtLink>
      </UContainer>
    </footer>
    <ClientOnly><LazyUContentSearch :files="files ?? []" :navigation="navigation" /></ClientOnly>
  </div>
</template>
