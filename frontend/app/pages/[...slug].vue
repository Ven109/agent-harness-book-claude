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
      <div class="print:hidden">
        <SidebarNav />
      </div>
    </template>

    <template #right>
      <div class="print:hidden">
        <UContentToc
          v-if="page.body?.toc?.links?.length"
          title="On this page"
          :links="page.body.toc.links"
          highlight
        />
      </div>
    </template>


    <UPageBody>
      <ContentRenderer :value="page" />

      <USeparator v-if="surround?.length" class="my-8 print:hidden" />

      <UContentSurround :surround="surround ?? undefined" class="print:hidden" />
    </UPageBody>
  </UPage>
</template>
