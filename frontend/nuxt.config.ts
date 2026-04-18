// https://nuxt.com/docs/api/configuration/nuxt-config
export default defineNuxtConfig({
  compatibilityDate: '2026-04-17',
  devtools: { enabled: true },
  modules: [
    '@nuxt/ui',
    '@nuxt/content'
  ],
  css: ['~/assets/css/main.css'],
  content: {
    build: {
      markdown: {
        highlight: {
          theme: {
            default: 'github-light',
            dark: 'github-dark'
          },
          langs: [
            'python',
            'typescript',
            'javascript',
            'bash',
            'sh',
            'shell',
            'json',
            'yaml',
            'toml',
            'vue',
            'html',
            'css',
            'sql',
            'markdown',
            'diff',
            'ini'
          ]
        }
      }
    }
  }
})
