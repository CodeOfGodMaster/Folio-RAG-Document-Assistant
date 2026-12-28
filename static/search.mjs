let worker,
  counter = 0;
const pending = new Map();
export function predict(task, arg) {
  return new Promise((resolve, reject) => {
    if (!worker) {
      worker = new Worker(new URL("../ai/worker.mjs", import.meta.url), {
        type: "module",
      });
      worker.onmessage = ({ data }) => {
        const p = pending.get(data.id);
        if (!p) return;
        pending.delete(data.id);
        clearTimeout(p.timer);
        if (data.error) p.reject();
        else p.resolve(data.value);
      };
      worker.onerror = () => {
        worker.terminate();
        worker = null;
        for (const p of pending.values()) {
          clearTimeout(p.timer);
          p.reject();
        }
        pending.clear();
      };
    }
    const id = ++counter;
    const timer = setTimeout(
      () => {
        pending.delete(id);
        reject();
      },
      task === "span" ? 85000 : 38000,
    );
    pending.set(id, { resolve, reject, timer });
    worker.postMessage({ id, task, arg });
  });
}
const dot = (a, b) => a.reduce((s, x, i) => s + x * b[i], 0);
export function indexLibrary(lib) {
  const stop = new Set(lib.stop);
  function encode(text) {
    const terms = new Map();
    for (const word of text.toLowerCase().match(/[\p{Letter}\p{Number}]+/gu) ||
      []) {
      if (stop.has(word)) continue;
      const t = Object.hasOwn(lib.aliases, word) ? lib.aliases[word] : word;
      terms.set(t, (terms.get(t) || 0) + 1);
    }
    const weights = new Map();
    for (const [t, n] of terms)
      if (Object.hasOwn(lib.idf, t))
        weights.set(t, (1 + Math.log(n)) * lib.idf[t]);
    const norm = Math.hypot(...weights.values()) || 1;
    for (const [t, x] of weights) weights.set(t, x / norm);
    return { terms, weights };
  }
  const index = lib.rows.map((row) => ({ ...row, ...encode(row.quote) }));
  return (q, scope, embedding) => {
    const { terms, weights } = encode(q);
    const hits = [];
    for (const row of index) {
      if (scope && scope !== row.id) continue;
      let score = 0,
        count = 0;
      for (const [t, x] of weights)
        if (row.weights.has(t)) {
          count++;
          score += row.weights.get(t) * x;
        }
      if (
        score < 0.14 ||
        count / terms.size < 0.42 ||
        (count === 1 && terms.size > 1)
      )
        score = 0;
      const sim = embedding ? dot(embedding, row.vector) : 0;
      if (!score && sim < 0.48) continue;
      const { id, name, page, quote } = row;
      hits.push({
        id,
        name,
        page,
        quote,
        rank: embedding ? 0.85 * sim + 0.15 * score : score,
      });
    }
    hits.sort((a, b) => b.rank - a.rank);
    return hits
      .filter((h) => !embedding || h.rank >= hits[0].rank * 0.68)
      .slice(0, 3);
  };
}
