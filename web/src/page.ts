export type Run = { text: string; quoted: boolean };
export type Block = { heading: boolean; runs: Run[] };

/** The saved pages have link numbers that point nowhere, stray spaces and lost apostrophes. */
const readable = (text: string) =>
  text
    .replace(/ *\[\d+ ?\]/g, "")
    .replace(/ +([.,;:?!])/g, "$1")
    .replace(/\$ (?=\d)/g, "$")
    .replace(/(\w)n t\b/g, "$1n't")
    .replace(/(\w) (s|re|ve|ll)\b/g, "$1'$2");

/** Where a quote sits in the text, comparing only letters and digits, as the service does. */
function find(text: string, quote: string): [number, number] | null {
  let letters = "";
  const places: number[] = [];
  for (let i = 0; i < text.length; i++) {
    const letter = text[i].toLowerCase();
    if (/[a-z0-9]/.test(letter)) {
      letters += letter;
      places.push(i);
    }
  }
  const wanted = quote.toLowerCase().replace(/[^a-z0-9]/g, "");
  const at = letters.indexOf(wanted);
  if (!wanted || at < 0) return null;
  let end = places[at + wanted.length - 1] + 1;
  while (/[.?!)"]/.test(text[end] ?? "")) end++;
  return [places[at], end];
}

/** A saved page as headings and paragraphs, with every quoted part marked. */
export function layout(text: string, quotes: string[]): Block[] {
  const body = readable(text.slice(text.indexOf("\n") + 1));
  const marks = quotes.map((quote) => find(body, readable(quote))).filter((m) => m !== null);
  const blocks: Block[] = [];
  let start = 0;
  let above = "";
  for (const line of body.split("\n")) {
    const next = body.indexOf("\n", start + line.length);
    if (line.trim()) {
      const below = next < 0 ? "" : body.slice(next + 1).split("\n")[0];
      // Each section starts after an empty line with its heading, if it has one.
      const heading = !above.trim() && !!below.trim() && line.trim().length < 110;
      blocks.push({ heading, runs: runs(line, start, marks) });
    }
    above = line;
    start += line.length + 1;
  }
  return blocks;
}

function runs(line: string, start: number, marks: [number, number][]): Run[] {
  const cuts = new Set([0, line.length]);
  for (const [from, to] of marks) {
    for (const edge of [from - start, to - start]) {
      if (edge > 0 && edge < line.length) cuts.add(edge);
    }
  }
  const edges = [...cuts].sort((a, b) => a - b);
  return edges.slice(1).map((to, i) => ({
    text: line.slice(edges[i], to),
    quoted: marks.some(([a, b]) => edges[i] + start >= a && to + start <= b),
  }));
}
