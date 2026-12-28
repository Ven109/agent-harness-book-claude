<script setup lang="ts" generic="T extends string | number | boolean">
defineProps<{ label: string, options: { value: T, label: string }[] }>()
const model = defineModel<T>({ required: true })
</script>

<template>
  <div role="group" :aria-label="label">
    <div class="text-sm text-toned mb-2">{{ label }}</div>
    <div class="flex flex-wrap gap-1.5">
      <UButton
        v-for="o in options" :key="String(o.value)" size="sm" :label="o.label" :aria-pressed="model === o.value"
        :color="model === o.value ? 'primary' : 'neutral'" :variant="model === o.value ? 'solid' : 'outline'"
        @click="model = o.value"
      />
    </div>
  </div>
</template>
