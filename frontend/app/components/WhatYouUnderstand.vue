<script setup lang="ts">
withDefaults(defineProps<{ title?: string }>(), {
  title: 'What you now understand'
})
</script>

<template>
  <aside
    class="not-prose my-10 rounded-xl border border-primary/40 p-5 sm:p-6"
    style="background: color-mix(in oklab, var(--ui-primary) 6%, transparent);"
  >
    <header class="flex items-center gap-2 mb-4">
      <UIcon name="i-lucide-check-circle-2" class="size-5 text-primary" />
      <span class="text-xs font-semibold uppercase tracking-wider text-primary">
        {{ title }}
      </span>
    </header>

    <div class="prose prose-sm dark:prose-invert max-w-none">
      <slot />
    </div>
  </aside>
</template>
