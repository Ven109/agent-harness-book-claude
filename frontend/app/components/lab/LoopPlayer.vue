<script setup lang="ts">
import LabFrame from '../LabFrame.vue'

defineProps<{ bare?: boolean }>()
type Node = 'model' | 'decide' | 'guard' | 'tool' | 'done' | 'stop'
interface Step { node: Node, say: string, add?: { who: string, text: string, tokens: number, bad?: boolean } }

const ask = (who: string, text: string, tokens: number, bad = false) => ({ who, text, tokens, bad })
const scenarios: Record<string, { label: string, task: string, steps: Step[] }> = {
  works: {
    label: 'It works', task: 'Why did last night\'s build fail?', steps: [
      { node: 'model', say: 'The harness sends the transcript to the model.' },
      { node: 'decide', say: 'The reply is a tool call, so the loop continues.', add: ask('model', 'read_log(job="build")', 40) },
      { node: 'guard', say: 'Known tool, valid arguments, read-only: allowed.' },
      { node: 'tool', say: 'The harness runs the tool and appends the result.', add: ask('tool', 'ERROR: disk full on runner-3', 900) },
      { node: 'model', say: 'The model sees everything so far, including the log.' },
      { node: 'decide', say: 'This reply has no tool call, so it is the answer.', add: ask('model', 'The build failed because runner-3 ran out of disk.', 60) },
      { node: 'done', say: 'Done after two model calls.' }
    ]
  },
  typo: {
    label: 'Wrong tool name', task: 'Why did last night\'s build fail?', steps: [
      { node: 'model', say: 'The harness sends the transcript to the model.' },
      { node: 'decide', say: 'A tool call, but the name is wrong.', add: ask('model', 'readlogs(job="build")', 40) },
      { node: 'guard', say: 'Unknown tool. The error goes back as a result. Nothing crashes.', add: ask('harness', 'unknown tool readlogs. Did you mean read_log?', 30, true) },
      { node: 'model', say: 'The model reads the error.' },
      { node: 'decide', say: 'It corrects itself.', add: ask('model', 'read_log(job="build")', 40) },
      { node: 'guard', say: 'Known tool, valid arguments, read-only: allowed.' },
      { node: 'tool', say: 'This time the tool runs.', add: ask('tool', 'ERROR: disk full on runner-3', 900) },
      { node: 'model', say: 'The model sees the log.' },
      { node: 'decide', say: 'This reply has no tool call, so it is the answer.', add: ask('model', 'The build failed because runner-3 ran out of disk.', 60) },
      { node: 'done', say: 'Done after three model calls. The typo cost one extra call, not the whole session.' }
    ]
  },
  danger: {
    label: 'Risky action', task: 'Free up space on runner-3', steps: [
      { node: 'model', say: 'The harness sends the transcript to the model.' },
      { node: 'decide', say: 'The model wants to delete files.', add: ask('model', 'bash("rm -rf /var/lib/postgres")', 40) },
      { node: 'guard', say: 'This tool changes things, so a person is asked. They say no.', add: ask('harness', 'permission denied: human said deny', 20, true) },
      { node: 'model', say: 'The model has to find another way.' },
      { node: 'decide', say: 'It asks for something smaller.', add: ask('model', 'bash("docker image prune -f")', 40) },
      { node: 'guard', say: 'The person approves this one.' },
      { node: 'tool', say: 'The command runs.', add: ask('tool', 'reclaimed 41 GB', 30) },
      { node: 'model', say: 'The model sees that it worked.' },
      { node: 'decide', say: 'This reply has no tool call, so it is the answer.', add: ask('model', 'I freed 41 GB by removing unused images.', 50) },
      { node: 'done', say: 'The check stopped the damage. The model did not have to be right.' }
    ]
  },
  runaway: {
    label: 'Endless loop', task: 'Find the config file', steps: [
      { node: 'model', say: 'The harness sends the transcript to the model.' },
      { node: 'decide', say: 'It wants to search.', add: ask('model', 'search("config")', 30) },
      { node: 'guard', say: 'A search is harmless: allowed.' },
      { node: 'tool', say: 'The search finds nothing.', add: ask('tool', 'no results', 10) },
      { node: 'model', say: 'The model sees the empty result.' },
      { node: 'decide', say: 'It asks for the same search again.', add: ask('model', 'search("config")', 30) },
      { node: 'guard', say: 'Twice can be a coincidence: allowed.' },
      { node: 'tool', say: 'The same search, the same nothing.', add: ask('tool', 'no results', 10) },
      { node: 'model', say: 'The model is asked a third time.' },
      { node: 'decide', say: 'The same search once more.', add: ask('model', 'search("config")', 30) },
      { node: 'guard', say: 'The third identical call is refused, with advice.', add: ask('harness', 'loop detected: try different arguments', 30, true) },
      { node: 'model', say: 'The model reads the advice.' },
      { node: 'decide', say: 'It changes one word and keeps going.', add: ask('model', 'search("configs")', 30) },
      { node: 'guard', say: 'A new call, so the loop check lets it pass.' },
      { node: 'tool', say: 'Still nothing.', add: ask('tool', 'no results', 10) },
      { node: 'stop', say: 'The budget does not cover a fifth model call, so it is never sent. The transcript is kept.' }
    ]
  }
}
const pick = ref('works')
const at = ref(0)
const playing = ref(false)
const scenario = computed(() => scenarios[pick.value]!)
const step = computed(() => scenario.value.steps[at.value]!)
const log = computed(() => [ask('you', scenario.value.task, 20), ...scenario.value.steps.slice(0, at.value + 1).flatMap(s => s.add ? [s.add] : [])])
const calls = computed(() => scenario.value.steps.slice(0, at.value + 1).filter(s => s.node === 'model').length)
const nodes: { id: Node, label: string, x: number, y: number }[] = [
  { id: 'model', label: 'Ask the model', x: 90, y: 36 },
  { id: 'decide', label: 'Tool call?', x: 270, y: 36 },
  { id: 'guard', label: 'Check it', x: 270, y: 124 },
  { id: 'tool', label: 'Run the tool', x: 90, y: 124 }
]
// Every step has to follow one of these arrows.
const edges: Record<string, string> = {
  'model>decide': 'M152 36H206',
  'decide>guard': 'M270 58V100',
  'guard>tool': 'M208 124H154',
  'tool>model': 'M90 102V60',
  'guard>model': 'M210 104L152 61',
  'decide>done': 'M332 36C352 60 352 160 300 184',
  'tool>stop': 'M90 146C90 172 120 185 168 185'
}
const dashed = ['guard>model', 'decide>done', 'tool>stop']
const shown = computed(() => Object.keys(edges).filter(e => e !== 'tool>stop' || pick.value === 'runaway'))
const edge = computed(() => at.value ? `${scenario.value.steps[at.value - 1]!.node}>${step.value.node}` : '')
const ended = computed(() => step.value.node === 'done' || step.value.node === 'stop')

let timer: ReturnType<typeof setInterval> | undefined
function stop() {
  playing.value = false
  clearInterval(timer)
}
function next() {
  if (at.value < scenario.value.steps.length - 1) at.value++
  if (at.value === scenario.value.steps.length - 1) stop()
}
function play() {
  if (playing.value) return stop()
  if (at.value === scenario.value.steps.length - 1) at.value = 0
  playing.value = true
  timer = setInterval(next, 1500)
}
watch(pick, () => {
  stop()
  at.value = 0
})
onBeforeUnmount(stop)
</script>

<template>
  <component :is="bare ? 'div' : LabFrame" title="Step through the loop" hint="Pick a scenario and step through it. Watch what gets added to the transcript.">
    <div class="flex flex-wrap gap-1.5 mb-4" role="group" aria-label="Scenario">
      <UButton
        v-for="(s, id) in scenarios" :key="id" size="sm" :label="s.label" :aria-pressed="pick === id"
        :variant="pick === id ? 'solid' : 'outline'" :color="pick === id ? 'primary' : 'neutral'" @click="pick = String(id)"
      />
    </div>
    <div class="grid md:grid-cols-2 gap-5">
      <div>
        <svg viewBox="0 0 360 206" class="w-full" role="img" :aria-label="`Agent loop. Current step: ${step.say}`">
          <defs>
            <marker v-for="m in ['tip', 'tip-on']" :id="m" :key="m" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="10" markerHeight="10" markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0L8 4L0 8Z" :fill="m === 'tip' ? 'var(--ui-text-dimmed)' : 'var(--ui-primary)'" /></marker>
          </defs>
          <path
            v-for="e in shown" :key="e" :d="edges[e]" class="edge" :class="{ on: edge === e }" :data-edge="e"
            :stroke-dasharray="dashed.includes(e) ? '4 4' : undefined" :marker-end="edge === e ? 'url(#tip-on)' : 'url(#tip)'"
          />
          <text x="188" y="78" class="note">refused</text>
          <g v-for="n in nodes" :key="n.id" class="node" :class="{ on: step.node === n.id }">
            <rect :x="n.x - 62" :y="n.y - 22" width="124" height="44" rx="8" />
            <text :x="n.x" :y="n.y + 5" text-anchor="middle">{{ n.label }}</text>
          </g>
          <g class="node" :class="{ on: ended }">
            <rect x="172" y="168" width="124" height="34" rx="17" />
            <text x="234" y="190" text-anchor="middle">{{ step.node === 'stop' ? 'Limit reached' : 'Answer' }}</text>
          </g>
        </svg>
        <p class="text-sm text-toned min-h-15 mt-2" aria-live="polite">{{ step.say }}</p>
        <div class="flex items-center gap-2 mt-3">
          <UButton :icon="playing ? 'i-lucide-pause' : 'i-lucide-play'" :label="playing ? 'Pause' : 'Play'" size="sm" @click="play" />
          <UButton icon="i-lucide-step-back" size="sm" color="neutral" variant="outline" aria-label="Previous step" :disabled="at === 0" @click="stop(); at--" />
          <UButton icon="i-lucide-step-forward" size="sm" color="neutral" variant="outline" aria-label="Next step" :disabled="at === scenario.steps.length - 1" @click="stop(); next()" />
          <span class="text-xs text-muted tnum ml-auto">Step {{ at + 1 }} of {{ scenario.steps.length }}, {{ calls }} model {{ calls === 1 ? 'call' : 'calls' }}</span>
        </div>
      </div>
      <div>
        <div class="text-xs text-muted mb-2">Transcript: everything the model knows</div>
        <ol class="space-y-1.5 min-h-64">
          <li v-for="(m, i) in log" :key="i" class="entry rounded-md border border-default px-3 py-2 text-sm" :style="m.bad ? { borderColor: 'var(--bad)' } : {}">
            <div class="flex justify-between text-xs text-muted"><span>{{ m.who }}</span><span class="tnum">{{ m.tokens }} tokens</span></div>
            <code class="text-toned break-words text-[13px]">{{ m.text }}</code>
          </li>
        </ol>
      </div>
    </div>
  </component>
</template>

<style scoped>
.edge { fill: none; stroke: var(--ui-text-dimmed); stroke-width: 1.5; }
.edge.on { stroke: var(--ui-primary); stroke-width: 2.5; }
.note { font-size: 11px; fill: var(--ui-text-muted); }
.node rect { fill: var(--ui-bg-elevated); stroke: var(--ui-border-accented); transition: all .25s; }
.node text { font-size: 13px; fill: var(--ui-text-toned); transition: fill .25s; }
.node.on rect { fill: var(--ui-primary); stroke: var(--ui-primary); }
.node.on text { fill: var(--ui-text-inverted); font-weight: 600; }
.entry { animation: enter .3s ease-out; }
@keyframes enter { from { opacity: 0; transform: translateY(6px); } }
</style>
