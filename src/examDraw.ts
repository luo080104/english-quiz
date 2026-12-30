/** Draw distinct IDs in random order. Save the resulting order for resume and grading. */
export function drawExam(ids: readonly string[], count: number,
  fill: (words: Uint32Array) => void = words => crypto.getRandomValues(words)
): string[] {
  const pool = [...new Set(ids)];
  const take = Math.min(count, pool.length);
  const words = new Uint32Array(take);
  let cursor = words.length;
  // Partial Fisher–Yates. Reject the incomplete range so every remaining ID is equally likely.
  for (let i = 0; i < take; i++) {
    const remaining = pool.length - i;
    const limit = 2 ** 32 - (2 ** 32 % remaining);
    let word: number;
    do {
      if (cursor === words.length) {
        fill(words);
        cursor = 0;
      }
      word = words[cursor++];
    } while (word >= limit);
    const j = i + word % remaining;
    [pool[i], pool[j]] = [pool[j], pool[i]];
  }
  return pool.slice(0, take);
}
