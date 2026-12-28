import type { ChaptersCollectionItem, ReferenceCollectionItem } from '@nuxt/content'

export type ChapterCard = Pick<ChaptersCollectionItem, 'path' | 'title' | 'description' | 'number' | 'part' | 'lab' | 'since' | 'sinceNote'>
export type ReferenceCard = Pick<ReferenceCollectionItem, 'path' | 'title' | 'description'>

/** Chapter and reference lists, loaded once in app.vue. */
export function useBook() {
  return {
    chapters: inject<Ref<ChapterCard[]>>('chapters', ref([])),
    reference: inject<Ref<ReferenceCard[]>>('reference', ref([]))
  }
}
