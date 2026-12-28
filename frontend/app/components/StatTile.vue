<script setup lang="ts">
defineProps<{ label: string, value: string, note?: string }>()
</script>

<template>
  <div>
    <div class="text-xs text-muted">{{ label }}</div>
    <div class="text-2xl font-semibold text-highlighted" style="font-family: var(--font-display)">{{ value }}</div>
    <div v-if="note" class="text-xs text-muted">{{ note }}</div>
  </div>
</template>
