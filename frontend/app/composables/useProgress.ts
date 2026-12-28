const KEY = 'harness-book-progress'

/** Chapters read and quizzes solved. Stored only in this browser. */
export function useProgress() {
  const state = useState<{ read: string[], solved: string[] }>('progress', () => ({ read: [], solved: [] }))

  function save() {
    try {
      localStorage.setItem(KEY, JSON.stringify(state.value))
    } catch { /* private mode: progress lasts until the tab closes */ }
  }
  function load() {
    try {
      const saved = JSON.parse(localStorage.getItem(KEY) ?? 'null')
      if (Array.isArray(saved?.read) && Array.isArray(saved?.solved)) state.value = saved
    } catch { /* unreadable: start fresh */ }
  }
  function mark(kind: 'read' | 'solved', path: string) {
    if (state.value[kind].includes(path)) return
    state.value[kind].push(path)
    save()
  }
  function reset() {
    state.value = { read: [], solved: [] }
    save()
  }
  return { state, load, mark, reset }
}
