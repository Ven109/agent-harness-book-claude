<script setup lang="ts">
const route = useRoute()

const { data: page } = await useAsyncData(`page-${route.path}`, () =>
  queryCollection('content').path(route.path).first()
)

if (!page.value) {
  throw createError({ statusCode: 404, statusMessage: 'Page not found', fatal: true })
}

const { data: surround } = await useAsyncData(`surround-${route.path}`, () =>
  queryCollectionItemSurroundings('content', route.path, {
    fields: ['title', 'description']
  })
)

useSeoMeta({
  title: () => page.value?.title,
  description: () => page.value?.description
})
</script>

<template>
  <UPage v-if="page">
    <template #left>
      <SidebarNav />
    </template>

    <template #right>
      <UContentToc
        v-if="page.body?.toc?.links?.length"
        title="On this page"
        :links="page.body.toc.links"
        highlight
      />
    </template>


    <UPageBody>
      <ContentRenderer :value="page" />

      <USeparator v-if="surround?.length" class="my-8" />

      <UContentSurround :surround="surround ?? undefined" />
    </UPageBody>
  </UPage>
</template>
