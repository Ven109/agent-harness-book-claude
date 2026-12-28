<script setup lang="ts">
const path = `/v1/${useRoute().params.slug}`
const { data: page } = await useAsyncData(path, () => queryCollection('v1').path(path).first())
if (!page.value) throw createError({ statusCode: 404, statusMessage: 'Page not found', fatal: true })
useSeoMeta({ title: () => page.value?.title, robots: 'noindex' })
</script>

<template>
  <UContainer v-if="page" class="max-w-4xl py-10">
    <UAlert class="mb-8" color="warning" variant="subtle" icon="i-lucide-archive" title="You are reading the first edition (April 2026)" description="Kept for reference. Known bugs in this code are fixed in the second edition." :actions="[{ label: 'Go to the second edition', to: '/', color: 'neutral', variant: 'outline' }, { label: 'All first-edition chapters', to: '/v1', color: 'neutral', variant: 'ghost' }]" />
    <ContentRenderer :value="page" />
  </UContainer>
</template>
