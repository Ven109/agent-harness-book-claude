export const repo = 'https://github.com/Ven109/agent-harness-book-claude'
export const bookTitle = 'Building an AI Agent Harness from Scratch'

export const parts = [
  { id: 'The loop', about: 'From one model call to an agent that survives bad input.' },
  { id: 'Control', about: 'What it may do, whether it works, what it spends.' },
  { id: 'Context', about: 'Fitting long work into a limited window.' },
  { id: 'Tools at scale', about: 'From three tools to three hundred.' },
  { id: 'Long runs', about: 'Hours of work, several agents, crashes included.' },
  { id: 'Production and cost', about: 'What it costs, how to lower it, how to cap it.' },
  { id: 'Judgment', about: 'Which parts you can throw away again.' }
]

export const tracks = [
  { name: 'Everything', about: 'All 21 chapters in order.', chapters: Array.from({ length: 21 }, (_, i) => i + 1) },
  { name: 'First agent this weekend', about: 'The loop, safe tools, permissions and a budget.', chapters: [1, 2, 3, 4, 5, 6, 8] },
  { name: 'It costs too much', about: 'Find out where the money goes and stop it.', chapters: [8, 9, 12, 13, 18, 19, 20] },
  { name: 'Going to production', about: 'Permissions, evals, crashes and spending limits.', chapters: [5, 6, 7, 8, 17, 18, 20] },
  { name: 'I read the first edition', about: 'Only what is new or changed most.', chapters: [9, 10, 13, 14, 15, 17, 18, 19, 20, 21] }
]
