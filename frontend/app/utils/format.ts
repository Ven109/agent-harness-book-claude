export const usd = (n: number) => {
  if (!Number.isFinite(n)) return '∞'
  if (n === 0) return '$0'
  if (n >= 1000) return `$${Math.round(n).toLocaleString('en-US')}`
  if (n >= 1) return `$${n.toFixed(2)}`
  return `$${n.toFixed(n >= 0.1 ? 2 : n >= 0.01 ? 3 : 4)}`
}
export const tok = (n: number) => n >= 1e6 ? `${+(n / 1e6).toFixed(2)}M` : n >= 1000 ? `${+(n / 1000).toFixed(n < 10000 ? 1 : 0)}K` : `${Math.round(n)}`
export const pct = (n: number) => `${Math.round(n * 100)}%`

/** Repeatable random numbers, so a lab shows the same thing on every load. */
export function seeded(seed: number) {
  return () => {
    seed = (seed + 0x6D2B79F5) | 0
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}
