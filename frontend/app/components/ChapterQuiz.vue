<script setup lang="ts">
const props = defineProps<{ path: string, questions: { q: string, options: string[], answer: number, why: string }[] }>()
const { state, mark } = useProgress()
const picks = ref<(number | null)[]>(props.questions.map(() => null))
const right = computed(() => props.questions.filter((q, i) => picks.value[i] === q.answer).length)
const done = computed(() => picks.value.every(p => p !== null))
watch(right, n => n === props.questions.length && mark('solved', props.path))
const mood = (i: number, o: number) => picks.value[i] === null ? 'open' : o === props.questions[i]!.answer ? 'right' : o === picks.value[i] ? 'wrong' : 'other'
</script>

<template>
  <section class="lab my-12 print:hidden" aria-label="Quiz">
    <h2 class="text-2xl font-semibold text-highlighted mb-1">Check yourself</h2>
    <p class="text-muted text-sm mb-6">{{ state.solved.includes(path) ? 'You have solved this one before.' : 'Your answers stay in this browser.' }}</p>
    <ol class="space-y-8">
      <li v-for="(q, i) in questions" :key="i">
        <p class="font-medium text-highlighted mb-3">{{ q.q }}</p>
        <div class="grid gap-2">
          <button
            v-for="(o, j) in q.options" :key="j" type="button" :disabled="picks[i] !== null"
            class="flex items-center gap-3 rounded-lg border px-4 py-3 text-left text-sm transition-colors enabled:hover:border-primary enabled:cursor-pointer"
            :class="{ 'border-default': mood(i, j) === 'open', 'border-default opacity-50': mood(i, j) === 'other' }"
            :style="mood(i, j) === 'right' ? { borderColor: 'var(--good)' } : mood(i, j) === 'wrong' ? { borderColor: 'var(--bad)' } : {}"
            @click="picks[i] = j"
          >
            <UIcon :name="mood(i, j) === 'right' ? 'i-lucide-check' : mood(i, j) === 'wrong' ? 'i-lucide-x' : 'i-lucide-circle'" class="size-4 shrink-0" :style="mood(i, j) === 'right' ? { color: 'var(--good)' } : mood(i, j) === 'wrong' ? { color: 'var(--bad)' } : { color: 'var(--ui-text-dimmed)' }" />{{ o }}
          </button>
        </div>
        <p v-if="picks[i] !== null" class="text-sm text-toned mt-3" aria-live="polite"><strong class="text-highlighted">{{ picks[i] === q.answer ? 'Right.' : 'Not quite.' }}</strong> {{ q.why }}</p>
      </li>
    </ol>
    <div v-if="done" class="mt-6 flex items-center gap-4 text-sm"><span>{{ right }} of {{ questions.length }} right.</span><UButton size="sm" variant="outline" color="neutral" label="Try again" @click="picks = questions.map(() => null)" /></div>
  </section>
</template>
