<script setup lang="ts">
import type { ContentNavigationItem } from '@nuxt/content'

const { data: navigation } = await useAsyncData('navigation', async () => {
  const nav = await queryCollectionNavigation('content')
  // Show Home + Chapters in the sidebar, in that order. Other sections
  // (overview, appendices, research, editorial) remain reachable by
  // direct URL.
  const order = ['/', '/chapters']
  return nav
    .filter((section) => order.includes(section.path))
    .sort((a, b) => order.indexOf(a.path) - order.indexOf(b.path))
})

provide('navigation', navigation as Ref<ContentNavigationItem[]>)
</script>

<template>
  <UApp>
    <NuxtLayout>
      <NuxtPage />
    </NuxtLayout>
  </UApp>
</template>
