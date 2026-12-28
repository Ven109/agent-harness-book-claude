<script setup lang="ts">
const { data: chapters } = await useAsyncData('chapter-list', () =>
  queryCollection('chapters').select('path', 'title', 'description', 'number', 'part', 'lab', 'since', 'sinceNote').order('number', 'ASC').all())
const { data: reference } = await useAsyncData('reference-list', () =>
  queryCollection('reference').select('path', 'title', 'description').order('stem', 'ASC').all())
provide('chapters', chapters)
provide('reference', reference)

const progress = useProgress()
onMounted(progress.load)

useHead({ titleTemplate: t => t && t !== bookTitle ? `${t} · Agent Harness` : bookTitle })
</script>

<template>
  <UApp>
    <NuxtLoadingIndicator color="var(--ui-primary)" />
    <NuxtLayout><NuxtPage /></NuxtLayout>
  </UApp>
</template>
