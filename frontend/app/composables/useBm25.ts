export const words = (s: string) => s.toLowerCase().match(/[a-z0-9]+/g) ?? []

/** Okapi BM25. Returns one score per document. */
export function bm25(docs: string[], query: string, k1 = 1.5, b = 0.75) {
  const tokens = docs.map(words)
  const average = tokens.reduce((n, d) => n + d.length, 0) / docs.length
  const terms = [...new Set(words(query))]
  return tokens.map((doc) => {
    let score = 0
    for (const term of terms) {
      const tf = doc.filter(w => w === term).length
      if (!tf) continue
      const df = tokens.filter(d => d.includes(term)).length
      const idf = Math.log(1 + (docs.length - df + 0.5) / (df + 0.5))
      score += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * doc.length / average))
    }
    return score
  })
}
