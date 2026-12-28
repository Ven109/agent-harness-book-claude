<script setup lang="ts">
defineProps<{ title: string, hint: string }>()
</script>

<template>
  <section class="lab not-prose my-10 rounded-xl border border-default bg-[var(--lab)] overflow-hidden" :aria-label="`Lab: ${title}`">
    <header class="px-5 pt-5 pb-4 border-b border-default">
      <h3 class="font-semibold text-lg text-highlighted flex items-center gap-2">
        <UIcon name="i-lucide-flask-conical" class="size-5 text-primary shrink-0" />{{ title }}
      </h3>
      <p class="text-sm text-muted mt-1 max-w-prose">{{ hint }}</p>
    </header>
    <div class="p-5"><slot /></div>
    <footer v-if="$slots.takeaway" class="px-5 py-4 border-t border-default bg-elevated/50 text-sm text-toned" aria-live="polite">
      <slot name="takeaway" />
    </footer>
  </section>
</template>
