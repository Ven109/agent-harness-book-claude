<script setup lang="ts">
export interface Bar { label: string, value: number, note?: string, slot?: 1 | 2 | 3 | 4, dim?: boolean }
const props = withDefaults(defineProps<{ bars: Bar[], format?: (n: number) => string, max?: number }>(), {
  format: (n: number) => String(Math.round(n)), max: undefined
})
const top = computed(() => props.max ?? Math.max(...props.bars.map(b => Number.isFinite(b.value) ? b.value : 0), 1e-9))
</script>

<template>
  <ul class="space-y-2.5">
    <li v-for="b in bars" :key="b.label" :class="{ 'opacity-45': b.dim }" class="group transition-opacity">
      <div class="flex justify-between gap-3 text-sm mb-1">
        <span class="text-toned min-w-0">{{ b.label }} <span v-if="b.note" class="text-muted text-xs">{{ b.note }}</span></span>
        <strong class="tnum text-highlighted shrink-0">{{ format(b.value) }}</strong>
      </div>
      <div class="h-3 rounded-r bg-[var(--grid)]/60">
        <div
          class="h-full rounded-r transition-[width] duration-300 group-hover:brightness-110"
          :style="{ width: `${Math.min(1, Math.max(0, b.value / top)) * 100}%`, background: `var(--c${b.slot ?? 1})` }"
        />
      </div>
    </li>
  </ul>
</template>
