<script setup lang="ts">
const { chapters } = useBook()
const { state, reset } = useProgress()
const track = ref(0)
const inTrack = (n: number) => tracks[track.value]!.chapters.includes(n)
const next = computed(() => chapters.value.find(c => inTrack(c.number) && !state.value.read.includes(c.path)) ?? chapters.value[0])
const done = computed(() => chapters.value.filter(c => inTrack(c.number) && state.value.read.includes(c.path)).length)
useSeoMeta({ title: bookTitle, description: 'A hands-on book about the software around the model: loop, tools, context, permissions and cost. 22 chapters with runnable Python and interactive labs.', ogTitle: bookTitle })
</script>

<template>
  <div>
    <section class="border-b border-default bg-elevated/40">
      <UContainer class="py-12 lg:py-16 grid lg:grid-cols-[5fr_7fr] gap-10 items-center">
        <div>
          <h1 class="text-4xl sm:text-5xl xl:text-6xl font-bold tracking-tight text-highlighted">Build the loop around the model</h1>
          <p class="text-lg text-toned mt-5 max-w-prose">An agent is a model in a loop. Everything that makes it useful, safe and affordable is the harness you put around it. This book builds one in Python, from an empty file to production, and every script in it runs without an API key.</p>
          <div class="flex flex-wrap gap-3 mt-7">
            <UButton size="xl" :to="next?.path" trailing-icon="i-lucide-arrow-right" :label="state.read.length ? `Continue with chapter ${next?.number}` : 'Start with chapter 1'" />
            <UButton size="xl" to="/labs" color="neutral" variant="outline" label="Play with the labs" />
          </div>
          <p class="text-sm text-muted mt-6">Second edition, {{ pricesAsOf.slice(0, 4) }}. Free and open source.</p>
        </div>
        <div class="rounded-xl border border-default bg-[var(--lab)] p-5 min-w-0"><LoopPlayer bare /></div>
      </UContainer>
    </section>

    <UContainer id="chapters" class="py-14 scroll-mt-16">
      <h2 class="text-3xl font-bold text-highlighted">Where do you want to go?</h2>
      <div class="flex flex-wrap gap-2 mt-5" role="group" aria-label="Reading path">
        <UButton v-for="(t, i) in tracks" :key="t.name" :label="t.name" :aria-pressed="track === i" :variant="track === i ? 'solid' : 'outline'" :color="track === i ? 'primary' : 'neutral'" @click="track = i" />
      </div>
      <p class="text-muted mt-3">{{ tracks[track]!.about }} <span class="tnum">{{ done }} of {{ tracks[track]!.chapters.length }} read.</span> <button v-if="state.read.length" type="button" class="underline cursor-pointer" @click="reset">Reset progress</button></p>

      <div class="mt-10 space-y-10">
        <section v-for="p in parts" :key="p.id" class="grid lg:grid-cols-[14rem_1fr] gap-x-8 gap-y-3 transition-opacity" :class="{ 'opacity-40': !chapters.some(c => c.part === p.id && inTrack(c.number)) }">
          <div><h3 class="text-xl font-semibold text-highlighted">{{ p.id }}</h3><p class="text-sm text-muted mt-1">{{ p.about }}</p></div>
          <ul class="grid sm:grid-cols-2 xl:grid-cols-3 gap-3">
            <li v-for="c in chapters.filter(c => c.part === p.id)" :key="c.path" class="transition-opacity" :class="{ 'opacity-40': !inTrack(c.number) }">
              <NuxtLink :to="c.path" class="group flex flex-col h-full rounded-lg border border-default bg-[var(--lab)] p-4 hover:border-primary transition-colors">
                <span class="flex items-center justify-between text-sm text-muted"><span class="tnum">{{ c.number }}</span><UIcon v-if="state.solved.includes(c.path)" name="i-lucide-star" class="text-primary size-4" aria-label="quiz solved" /><UIcon v-else-if="state.read.includes(c.path)" name="i-lucide-check" class="text-primary size-4" aria-label="read" /><span v-else-if="c.since === 'new'" class="text-xs text-primary">new</span></span>
                <span class="font-semibold text-highlighted mt-1 group-hover:text-primary">{{ c.title }}</span>
                <span class="text-sm text-muted mt-1">{{ c.description }}</span>
              </NuxtLink>
            </li>
          </ul>
        </section>
      </div>
    </UContainer>

    <UContainer class="pb-6">
      <h2 class="text-3xl font-bold text-highlighted">What would yours cost?</h2>
      <p class="text-muted mt-2 max-w-prose">Cost surprises many teams in production. Chapters 7, 19 and 20 explain every number in here.</p>
      <CostCalculator />
    </UContainer>
  </div>
</template>
