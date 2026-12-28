<script setup lang="ts">
const route = useRoute()
const path = `/chapters/${route.params.slug}`
const { data: page } = await useAsyncData(path, () => queryCollection('chapters').path(path).first())
if (!page.value) throw createError({ statusCode: 404, statusMessage: 'Page not found', fatal: true })

const { chapters } = useBook()
const { state, mark } = useProgress()
const index = computed(() => chapters.value.findIndex(c => c.path === path))
const surround = computed(() => [chapters.value[index.value - 1], chapters.value[index.value + 1]])

const scrolled = ref(0)
const article = ref<HTMLElement>()
function onScroll() {
  const box = article.value?.getBoundingClientRect()
  if (!box) return
  scrolled.value = Math.min(1, Math.max(0, (innerHeight - box.top) / box.height))
  if (scrolled.value > 0.97) mark('read', path)
}
onMounted(() => addEventListener('scroll', onScroll, { passive: true }))
onBeforeUnmount(() => removeEventListener('scroll', onScroll))

useSeoMeta({ title: () => page.value?.title, description: () => page.value?.description, ogTitle: () => page.value?.title, ogDescription: () => page.value?.description })
</script>

<template>
  <UContainer v-if="page">
    <div class="fixed top-0 inset-x-0 h-1 z-[60] origin-left bg-primary print:hidden" :style="{ transform: `scaleX(${scrolled})` }" aria-hidden="true" />
    <UPage>
      <template #left><UPageAside class="print:hidden"><ChapterList /></UPageAside></template>
      <template #right><UContentToc v-if="page.body?.toc?.links?.length" class="print:hidden" title="On this page" :links="page.body.toc.links" highlight /></template>
      <div ref="article" class="py-10">
        <header class="mb-8 pb-8 border-b border-default">
          <p class="text-sm text-muted mb-3">{{ page.part }}, chapter {{ page.number }}</p>
          <h1 class="text-4xl sm:text-5xl font-bold tracking-tight text-highlighted">{{ page.title }}</h1>
          <p class="text-lg text-muted mt-4 max-w-prose">{{ page.description }}</p>
          <p class="mt-5 text-sm text-toned flex items-start gap-2"><UBadge size="sm" :variant="page.since === 'new' ? 'solid' : 'soft'" :label="page.since === 'new' ? 'New in v2' : 'Rewritten'" />{{ page.sinceNote }}</p>
        </header>
        <ContentRenderer :value="page" />
        <ChapterQuiz v-if="page.quiz?.length" :path="path" :questions="page.quiz" />
        <p v-if="state.read.includes(path)" class="text-sm text-muted flex items-center gap-2 print:hidden"><UIcon name="i-lucide-check" class="text-primary" />Marked as read</p>
        <USeparator class="my-8 print:hidden" />
        <UContentSurround :surround="(surround as any)" class="print:hidden" />
      </div>
    </UPage>
  </UContainer>
</template>
