// https://nuxt.com/docs/api/configuration/nuxt-config
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const base = process.env.NUXT_APP_BASE_URL || '/'
const harness = fileURLToPath(new URL('../harness/', import.meta.url))

// First-edition URLs, mapped to the chapter that covers the topic now.
const moved: Record<string, string> = {
  'messages-turns-transcript': 'transcript-and-adapters',
  'tool-protocol': 'safe-tool-execution',
  'streaming-interruption-errors': 'streaming-and-errors',
  'context-window-as-resource': 'context-and-caching',
  'scratchpad': 'memory-and-retrieval',
  'retrieval': 'memory-and-retrieval',
  'tool-cliff': 'tool-search',
  'sandboxing-permissions': 'permissions-and-sandboxing',
  'plans-verified-completion': 'planner-generator-evaluator',
  'parallelism-shared-state': 'sub-agents',
  'observability': 'tracing-and-budgets',
  'cost-control': 'controlling-cost',
  'resumability': 'durable-sessions',
  'what-transfers': 'pruning-the-harness'
}

/**
 * Replace `@@code path#name` with that snippet of the harness source.
 * Snippets sit between `# snippet: name` and `# endsnippet`. The book cannot
 * show code that differs from the tested code, and a missing snippet fails
 * the build.
 */
function insertCode(body: string, file: string) {
  return body.replace(/^@@code (\S+?)#(\w+)$/gm, (_all, path: string, name: string) => {
    const source = `${harness}${path.startsWith('examples/') ? '' : 'src/harness/'}${path}`
    if (!existsSync(source)) throw new Error(`${file}: no such file ${path}`)
    const text = readFileSync(source, 'utf8')
    const match = text.match(new RegExp(`^[ \\t]*# snippet: ${name}\\n([\\s\\S]*?)^[ \\t]*# endsnippet`, 'm'))
    if (!match) throw new Error(`${file}: no snippet ${name} in ${path}`)
    const lines = match[1]!.replace(/\s+$/, '').split('\n')
    const indent = Math.min(...lines.filter(l => l.trim()).map(l => l.search(/\S/)))
    return `\`\`\`python [${path}]\n${lines.map(l => l.slice(indent)).join('\n')}\n\`\`\``
  })
}

export default defineNuxtConfig({
  compatibilityDate: '2026-12-01',
  devtools: { enabled: true },
  modules: ['@nuxt/ui', '@nuxt/content'],
  css: ['~/assets/css/main.css'],
  components: [
    { path: '~/components/content', global: true, pathPrefix: false },
    { path: '~/components/lab', global: true, pathPrefix: false },
    { path: '~/components', pathPrefix: false }
  ],
  alias: { '#pricing': `${harness}src/harness/cost/pricing.json` },
  app: {
    baseURL: base,
    buildAssetsDir: 'assets',
    head: { htmlAttrs: { lang: 'en' } }
  },
  // Fonts come from npm packages, so readers' browsers never contact a font CDN.
  ui: { fonts: false },
  icon: { clientBundle: { scan: true }, provider: 'none' },
  vite: { server: { fs: { allow: ['..'] } } },
  routeRules: Object.fromEntries(Object.entries(moved).map(([from, to]) =>
    [`/chapters/${from}`, { redirect: `${base}chapters/${to}` }])),
  nitro: {
    prerender: {
      crawlLinks: true,
      routes: ['/', ...Object.keys(moved).map(s => `/chapters/${s}`)],
      failOnError: true
    }
  },
  hooks: {
    'content:file:beforeParse'({ file }) {
      if (file.id.endsWith('.md')) file.body = insertCode(file.body, file.id)
    }
  },
  content: {
    build: {
      markdown: {
        highlight: {
          theme: { default: 'github-light', dark: 'github-dark' },
          langs: ['python', 'bash', 'json', 'yaml', 'toml', 'html', 'sql', 'diff']
        }
      }
    }
  }
})
