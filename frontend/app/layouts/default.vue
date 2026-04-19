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
      <UButton
        to="/print"
        icon="i-lucide-printer"
        color="neutral"
        variant="ghost"
        label="Print book"
        class="hidden sm:inline-flex"
        aria-label="Print entire book"
      />
      <UButton
        to="/print"
        icon="i-lucide-printer"
        color="neutral"
        variant="ghost"
        class="sm:hidden"
        aria-label="Print entire book"
      />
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
