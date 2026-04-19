<script setup lang="ts">
/**
 * Whole-book print view.
 *
 * Renders every chapter in order as one long document, then auto-triggers
 * the browser's print dialog. The print CSS in main.css (light-mode force,
 * hidden chrome) applies here exactly like on any other page, so the user
 * gets a clean single-PDF export without having to visit each chapter.
 *
 * Navigation entry: the "Print book" button in the header (layouts/default.vue).
 * If the auto-trigger doesn't fire (JS disabled, headless PDF generator),
 * the manual "Open print dialog" button on the in-page header is the fallback.
 */

const route = useRoute()

// All chapter pages, sorted by raw filename stem (which preserves the
// numeric `01.`, `02.`, ..., `22.` prefix Nuxt Content strips from the
// public URL). Sorting by `path` instead would give alphabetical order
// by the slug-after-strip — "messages-" before "minimum-" before
// "scratchpad" — which is not the chapter order we want.
//
// The content collection (content.config.ts) already excludes
// overview/appendices/research/editorial, so this naturally returns only
// the book's main content plus the index — we filter the index out below.
const { data: pages } = await useAsyncData('print-book-pages', () =>
  queryCollection('content').order('stem', 'ASC').all()
)

const chapters = computed(() =>
  (pages.value ?? []).filter((p) => p.path?.startsWith('/chapters/'))
)

const shouldAutoPrint = computed(() => route.query.autoprint !== '0')

onMounted(() => {
  if (!shouldAutoPrint.value) return
  // Short delay so the browser finishes laying out the full document
  // (~40K words of markdown + syntax-highlighted code) before print opens.
  // Without the delay, Chrome sometimes paginates mid-render.
  setTimeout(() => {
    if (typeof window !== 'undefined') window.print()
  }, 800)
})

const triggerPrint = () => {
  if (typeof window !== 'undefined') window.print()
}

useSeoMeta({
  title: 'Print — Building an AI Agent Harness',
  description: 'Full-book print view.'
})
</script>

<template>
  <div>
    <!-- On-screen header (hidden on print via main.css print:hidden rule).
         Keeps the manual-trigger button visible so the user can re-open
         the print dialog if the auto-trigger gets dismissed. -->
    <div class="max-w-3xl mx-auto px-6 py-8 print:hidden">
      <h1 class="text-2xl font-bold mb-2">Print entire book</h1>
      <p class="text-muted mb-4">
        All {{ chapters.length }} chapters rendered together for a single-PDF
        export. The print dialog should open automatically; if it doesn't,
        or you dismissed it and want it back:
      </p>
      <UButton
        size="lg"
        icon="i-lucide-printer"
        @click="triggerPrint"
      >
        Open print dialog
      </UButton>
      <p class="text-xs text-muted mt-4">
        Tip: in the print dialog, choose "Save as PDF" for a single portable file.
        The print will use light mode regardless of your site theme.
      </p>
    </div>

    <!-- Print cover page. Visible on screen as a preview; becomes page 1 of
         the PDF on print. -->
    <section class="print-cover max-w-3xl mx-auto px-6 py-16 text-center">
      <h1 class="text-4xl font-bold mb-4">Building an AI Agent Harness</h1>
      <p class="text-xl text-muted mb-2">From Scratch — in 22 chapters</p>
      <p class="text-sm text-muted mt-16">{{ chapters.length }} chapters · {{ new Date().toLocaleDateString() }}</p>
    </section>

    <!-- All chapters rendered in sequence. Each is wrapped in a
         `.print-chapter` article so the print CSS below can force a page
         break between chapters. -->
    <div class="max-w-3xl mx-auto px-6">
      <article
        v-for="chapter in chapters"
        :key="chapter.path"
        class="print-chapter"
      >
        <ContentRenderer :value="chapter" />
      </article>
    </div>
  </div>
</template>

<style scoped>
/* Force a page break between chapters on print. The first chapter inherits
   the break from the cover section, which is itself page-break-after. */
@media print {
  .print-cover {
    page-break-after: always;
    break-after: page;
  }
  .print-chapter {
    page-break-before: always;
    break-before: page;
  }
}
</style>
