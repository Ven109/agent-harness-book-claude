<script setup lang="ts">
const { data: home } = await useAsyncData('home', () =>
  queryCollection('content').path('/').first()
)

useSeoMeta({
  title: 'Building an AI Agent Harness from Scratch',
  description: 'A book for Python engineers who want to understand the loop around the model.'
})
</script>

<template>
  <UPage v-if="home">
    <template #left>
      <SidebarNav />
    </template>

    <UPageHeader :title="home.title" :description="home.description" />

    <UPageBody>
      <ContentRenderer :value="home" />
    </UPageBody>
  </UPage>
</template>
