export const repo = 'https://github.com/Ven109/agent-harness-book-claude'
export const bookTitle = 'Building an AI Agent Harness from Scratch'

export const parts = [
  { id: 'The smallest harness', about: 'From one model call to an agent that fixes a real bug.' },
  { id: 'Measure', about: 'See what it does, how often it works, and what that costs.' },
  { id: 'Contain', about: 'Limit what it can reach before you limit what it may do.' },
  { id: 'Context', about: 'Long work in a limited window, and notes for next time.' },
  { id: 'Abilities', about: 'Better tools, written know-how, and hundreds of tools.' },
  { id: 'Long runs', about: 'Hours of work, helpers, and crashes.' },
  { id: 'Production', about: 'Lower the bill, cap it, ship changes, throw parts away.' }
]

export const tracks = [
  { name: 'Everything', about: 'All 22 chapters in order.', chapters: Array.from({ length: 22 }, (_, i) => i + 1) },
  { name: 'First agent this weekend', about: 'The loop, safe tools, a sandbox and a spending limit.', chapters: [1, 2, 3, 4, 8, 9, 20] },
  { name: 'It costs too much', about: 'Find out where the money goes and stop it.', chapters: [5, 7, 10, 13, 15, 19, 20] },
  { name: 'Going to production', about: 'Evals, containment, crashes, limits and safe releases.', chapters: [5, 6, 7, 8, 9, 18, 20, 21] },
  { name: 'I read the first edition', about: 'What is new or changed most.', chapters: [6, 7, 8, 10, 11, 12, 14, 16, 17, 19, 20, 21, 22] }
]
