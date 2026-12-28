// https://nuxt.com/docs/api/configuration/nuxt-config
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const base = process.env.NUXT_APP_BASE_URL || '/'
const harness = fileURLToPath(new URL('../harness/', import.meta.url))

// First-edition URLs, mapped to the chapter that covers the topic now.
const moved: Record<string, string> = {
  'what-an-agent-actually-is': 'agent-or-workflow',
  'minimum-viable-loop': 'the-loop',
  'messages-turns-transcript': 'messages-and-providers',
  'tool-protocol': 'running-tools',
  'streaming-interruption-errors': 'running-tools',
  'safe-tool-execution': 'running-tools',
  'context-window-as-resource': 'context-and-cache',
  'scratchpad': 'memory',
  'retrieval': 'memory',
  'tool-cliff': 'many-tools',
  'mcp': 'many-tools',
  'sandboxing-permissions': 'sandbox',
  'plans-verified-completion': 'long-tasks',
  'parallelism-shared-state': 'sub-agents',
  'observability': 'traces',
  'cost-control': 'capping-cost',
  'resumability': 'crashes',
  'what-transfers': 'pruning'
}

const sources = JSON.parse(readFileSync(new URL('./sources.json', import.meta.url), 'utf8'))

function read(path: string, file: string) {
  if (!existsSync(`${harness}${path}`)) throw new Error(`${file}: no such file ${path}`)
  return readFileSync(`${harness}${path}`, 'utf8').trimEnd()
}

function snippet(text: string, name: string, where: string) {
  const match = text.match(new RegExp(`^[ \\t]*# snippet: ${name}\\n([\\s\\S]*?)^[ \\t]*# endsnippet`, 'm'))
  if (!match) throw new Error(`${where}: no snippet ${name}`)
  const lines = match[1]!.trimEnd().split('\n')
  const indent = Math.min(...lines.filter(l => l.trim()).map(l => l.search(/\S/)))
  return lines.map(l => l.slice(indent)).join('\n')
}

/**
 * Fill in code, output and quotes, so the book cannot show anything that
 * differs from what the tests run. A missing piece fails the build.
 *
 *   @@code book/ch02_loop.py#loop   one snippet, between `# snippet: loop` and `# endsnippet`
 *   @@code book/ch02_loop.py        the whole file, folded
 *   @@output ch02_loop              what the script prints
 *   @@quote react#interleave        a quote from sources.json
 */
function fillIn(body: string, file: string) {
  return body
    .replace(/^@@code (\S+?)(?:#(\w+))?$/gm, (_all, path: string, name?: string) => {
      const text = read(path.startsWith('book/') ? path : `src/harness/${path}`, file)
      if (name) return `\`\`\`python [${path}]\n${snippet(text, name, `${file}: ${path}`)}\n\`\`\``
      const lang = path.endsWith('.md') ? 'yaml' : 'python'
      const whole = text.replace(/^[ \t]*# (snippet: \w+|endsnippet)\n/gm, '')
      const block = `\`\`\`${lang} [${path}]\n${whole}\n\`\`\``
      return whole.split('\n').length > 30 ? `::code-collapse\n${block}\n::` : block
    })
    .replace(/^@@output (\S+)$/gm, (_all, name: string) =>
      `\`\`\`text [Output]\n${read(`book/output/${name}.txt`, file)}\n\`\`\``)
    .replace(/^@@quote (\w+)#(\w+)$/gm, (_all, id: string, key: string) => {
      if (!sources[id]?.quotes[key]) throw new Error(`${file}: no quote ${id}#${key}`)
      return `::source-quote{source="${id}" part="${key}"}\n::`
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
  alias: {
    '#pricing': `${harness}src/harness/cost/pricing.json`,
    '#sources': fileURLToPath(new URL('./sources.json', import.meta.url))
  },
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
      if (file.id.endsWith('.md')) file.body = fillIn(file.body, file.id)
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
