<script setup lang="ts">
defineProps<{ label: string, min: number, max: number, step?: number, display?: string }>()
const model = defineModel<number>({ required: true })
</script>

<template>
  <label class="block text-sm">
    <span class="flex justify-between gap-2 mb-2">
      <span class="text-toned">{{ label }}</span>
      <strong class="tnum text-highlighted">{{ display ?? model }}</strong>
    </span>
    <USlider v-model="model" :min="min" :max="max" :step="step ?? 1" :aria-label="label" size="sm" />
  </label>
</template>
