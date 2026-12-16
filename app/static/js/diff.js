// Word-by-word difference between two passages, used by Compare to highlight what changed.
// Pure code with no AI and no page access, so a test can run it on its own.
//
// How it works: the longest common subsequence (LCS) of the two word lists is the
// longest run of words both passages share in the same order (not necessarily side by
// side). Words in A but not in that run were removed; words in B but not in it were
// added. We first skip the words the passages share at the start and at the end, which
// is usually most of a clause, so the table stays small.

// Above this many table cells the passages are too different to highlight word by word;
// we mark A as all removed and B as all added instead.
const MAX_CELLS = 250000;

// Returns a list of { op: "same" | "removed" | "added", text } runs, in reading order:
// "removed" text comes only from A, "added" text only from B.
export function wordDiff(a, b) {
  const wordsA = a.split(/\s+/).filter(Boolean);
  const wordsB = b.split(/\s+/).filter(Boolean);

  let start = 0;
  while (start < wordsA.length && start < wordsB.length && wordsA[start] === wordsB[start]) start++;
  let endA = wordsA.length;
  let endB = wordsB.length;
  while (endA > start && endB > start && wordsA[endA - 1] === wordsB[endB - 1]) {
    endA--;
    endB--;
  }

  const ops = [];
  for (const word of wordsA.slice(0, start)) ops.push(["same", word]);
  ops.push(...middleDiff(wordsA.slice(start, endA), wordsB.slice(start, endB)));
  for (const word of wordsA.slice(endA)) ops.push(["same", word]);
  return joinRuns(ops);
}

// The LCS table, then a walk back through it to list each word as same, removed or added.
function middleDiff(a, b) {
  if (a.length * b.length > MAX_CELLS) {
    return [...a.map((w) => ["removed", w]), ...b.map((w) => ["added", w])];
  }
  // lcs[i][j] = length of the LCS of a[i..] and b[j..]
  const lcs = Array.from({ length: a.length + 1 }, () => new Array(b.length + 1).fill(0));
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      lcs[i][j] = a[i] === b[j] ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1]);
    }
  }
  const ops = [];
  let i = 0;
  let j = 0;
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) {
      ops.push(["same", a[i]]);
      i++;
      j++;
    } else if (lcs[i + 1][j] >= lcs[i][j + 1]) {
      ops.push(["removed", a[i++]]);
    } else {
      ops.push(["added", b[j++]]);
    }
  }
  while (i < a.length) ops.push(["removed", a[i++]]);
  while (j < b.length) ops.push(["added", b[j++]]);
  return ops;
}

// Merge neighbouring words with the same op into one run of text.
function joinRuns(ops) {
  const runs = [];
  for (const [op, word] of ops) {
    const last = runs[runs.length - 1];
    if (last && last.op === op) last.text += ` ${word}`;
    else runs.push({ op, text: word });
  }
  return runs;
}

// The runs one side shows: A shows same + removed, B shows same + added.
export function sideOf(runs, side) {
  const hidden = side === "a" ? "added" : "removed";
  return runs.filter((run) => run.op !== hidden);
}
