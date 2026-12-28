import { defineCollection, defineContentConfig, z } from '@nuxt/content'

const quiz = z.array(z.object({
  q: z.string(),
  options: z.array(z.string()),
  answer: z.number(),
  why: z.string()
})).optional()

export default defineContentConfig({
  collections: {
    chapters: defineCollection({
      type: 'page',
      source: '2.chapters/*.md',
      schema: z.object({
        number: z.number(),
        part: z.string(),
        lab: z.string(),
        // How this chapter relates to the first edition.
        since: z.enum(['new', 'rewritten']),
        sinceNote: z.string(),
        quiz
      })
    }),
    reference: defineCollection({ type: 'page', source: '3.reference/*.md' }),
    // The first edition, kept readable at /v1.
    v1: defineCollection({ type: 'page', source: 'v1/*.md' })
  }
})
