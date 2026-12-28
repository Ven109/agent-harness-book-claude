<script setup lang="ts">
const props = defineProps<{ state: 'good' | 'bad' | 'warn' | 'idle', label: string }>()
const icon = computed(() => ({ good: 'i-lucide-check', bad: 'i-lucide-x', warn: 'i-lucide-circle-help', idle: 'i-lucide-circle' })[props.state])
const color = computed(() => ({ good: 'var(--good)', bad: 'var(--bad)', warn: 'var(--warn)', idle: 'var(--ui-text-dimmed)' })[props.state])
</script>

<template>
  <span class="inline-flex items-center gap-1.5 text-sm text-toned">
    <UIcon :name="icon" class="size-4 shrink-0" :style="{ color }" />{{ label }}
  </span>
</template>
