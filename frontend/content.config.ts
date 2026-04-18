import { defineCollection, defineContentConfig, z } from '@nuxt/content'

export default defineContentConfig({
  collections: {
    content: defineCollection({
      type: 'page',
      source: {
        include: '**/*.md',
        exclude: [
          '1.overview/**',
          '3.appendices/**',
          '4.research/**',
          '5.editorial/**'
        ]
      },
      schema: z.object({
        title: z.string().optional(),
        description: z.string().optional(),
        navigation: z.union([
          z.boolean(),
          z.object({
            title: z.string().optional(),
            icon: z.string().optional()
          })
        ]).optional()
      })
    })
  }
})
