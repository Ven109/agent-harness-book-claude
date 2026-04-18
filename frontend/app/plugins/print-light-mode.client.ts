/**
 * Force light mode when printing.
 *
 * Nuxt UI v4 dark mode is a `.dark` class on `<html>` applied by
 * @nuxtjs/color-mode. Tailwind v4's `dark:*` utilities and Nuxt UI's
 * design tokens all cascade from that class, so the simplest way to
 * get a clean printout regardless of the site's current theme is to
 * remove the class for the duration of the print dialog and restore
 * it afterwards.
 *
 * We listen on both `beforeprint`/`afterprint` (the dedicated events)
 * and the `print` media-query — the latter catches Chrome's
 * "Save as PDF" path, which doesn't always dispatch the named events.
 */
export default defineNuxtPlugin(() => {
  if (typeof window === 'undefined' || typeof document === 'undefined') return

  const html = document.documentElement
  let stashedDark = false

  const enterPrint = () => {
    stashedDark = html.classList.contains('dark')
    if (stashedDark) {
      html.classList.remove('dark')
      html.classList.add('light')
    }
  }

  const exitPrint = () => {
    if (stashedDark) {
      html.classList.remove('light')
      html.classList.add('dark')
      stashedDark = false
    }
  }

  // 1. Named print events (Firefox, Safari, Chrome's system-print dialog)
  window.addEventListener('beforeprint', enterPrint)
  window.addEventListener('afterprint', exitPrint)

  // 2. Media-query listener — covers Chrome's "Save as PDF" path which
  //    sometimes skips beforeprint/afterprint on headless runs.
  const mql = window.matchMedia('print')
  const onChange = (e: MediaQueryListEvent) => {
    if (e.matches) enterPrint()
    else exitPrint()
  }
  if (mql.addEventListener) mql.addEventListener('change', onChange)
  // Legacy Safari fallback
  else if ((mql as MediaQueryList & { addListener?: unknown }).addListener) {
    ;(mql as unknown as { addListener: (l: (e: MediaQueryListEvent) => void) => void }).addListener(onChange)
  }
})
