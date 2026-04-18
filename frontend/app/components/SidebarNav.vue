<script setup lang="ts">
import type { ContentNavigationItem } from '@nuxt/content'

const navigation = inject<Ref<ContentNavigationItem[]>>('navigation')
</script>

<template>
  <UPageAside>
    <UContentNavigation
      :navigation="navigation"
      highlight
      highlight-color="primary"
    />
  </UPageAside>
</template>
