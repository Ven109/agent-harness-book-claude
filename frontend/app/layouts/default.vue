<script setup lang="ts">
import type { ContentNavigationItem } from '@nuxt/content'

const navigation = inject<Ref<ContentNavigationItem[]>>('navigation')
</script>

<template>
  <UHeader
    title="Building an AI Agent Harness"
    to="/"
    class="print:hidden"
  >
    <template #right>
      <UColorModeButton />
    </template>

    <template #body>
      <UContentNavigation
        :navigation="navigation"
        highlight
        highlight-color="primary"
      />
    </template>
  </UHeader>

  <UContainer>
    <slot />
  </UContainer>
</template>
