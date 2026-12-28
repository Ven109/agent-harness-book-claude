import pricing from '#pricing'

interface Rates { input: number, output: number, cache_read: number, cache_write: number }
interface ModelPrice extends Rates {
  label: string
  provider: string
  legacy?: boolean
  long_context?: Rates & { above: number }
}

export const prices = pricing.models as Record<string, ModelPrice>
export const pricesAsOf = pricing.as_of
export const priceSources = pricing.sources

export interface CallUsage { input: number, output: number, read?: number, write?: number }

/** Same rules as `Price.cost` in the harness. `input` is the whole prompt. */
export function costOf(model: string, u: CallUsage) {
  const row = prices[model]!
  const p: Rates = row.long_context && u.input > row.long_context.above ? row.long_context : row
  const read = u.read ?? 0
  const write = u.write ?? 0
  return ((u.input - read - write) * p.input + read * p.cache_read
    + write * (p.cache_write || p.input) + u.output * p.output) / 1e6
}

export interface RunShape { turns: number, base: number, growth: number, output: number }

/** Cost of each turn when the whole history is resent every time. */
export function runCosts(model: string, r: RunShape, cache: boolean) {
  return Array.from({ length: r.turns }, (_, t) => {
    const input = r.base + r.growth * t
    const read = cache && t > 0 ? input - r.growth : 0
    return costOf(model, { input, output: r.output, read, write: cache ? input - read : 0 })
  })
}

export const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0)
export const running = (xs: number[]) => {
  let total = 0
  return xs.map(x => (total += x))
}

export const modelOptions = Object.entries(prices)
  .filter(([, p]) => !p.legacy)
  .map(([value, p]) => ({ value, label: p.label }))
