<script setup lang="ts">
const path = `/reference/${useRoute().params.slug}`
const { data: page } = await useAsyncData(path, () => queryCollection('reference').path(path).first())
if (!page.value) throw createError({ statusCode: 404, statusMessage: 'Page not found', fatal: true })
useSeoMeta({ title: () => page.value?.title, description: () => page.value?.description })
</script>

<template>
  <UContainer v-if="page" class="max-w-4xl py-10">
    <h1 class="text-4xl sm:text-5xl font-bold tracking-tight text-highlighted">{{ page.title }}</h1>
    <p class="text-lg text-muted mt-4 mb-8 max-w-prose">{{ page.description }}</p>
    <ContentRenderer :value="page" />
  </UContainer>
</template>
