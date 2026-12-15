// Shows a model answer as readable text. Models write a little Markdown
// (**bold** and bullet or numbered lists), so only that is handled here, without
// a library. Citation markers such as [2, 13] are hidden: they number the
// retrieved chunks, not the entries in the Sources tab, which lists what was cited.
// Everything is rendered as React text, never as HTML.

import type { ReactNode } from "react";

// One marker or a run of them: "[2]", "[2, 13]", "[2], [10]", "[2] and [10]".
const CITATIONS = /[ \t]*\[\d+(?:\s*,\s*\d+)*\](?:(?:\s*,|\s+and)?\s*\[\d+(?:\s*,\s*\d+)*\])*/g;
const BULLET = /^\s*[*•-]\s+(.*)$/;
const NUMBERED = /^\s*(\d+)[.)]\s+(.*)$/;

type Block =
  | { type: "p"; lines: string[] }
  | { type: "ul"; items: string[] }
  | { type: "ol"; items: string[]; start: number };

function toBlocks(text: string): Block[] {
  const blocks: Block[] = [];
  let open: Block | null = null; // cleared by a blank line
  for (const line of text.replace(CITATIONS, "").split("\n")) {
    const bullet = BULLET.exec(line);
    const numbered = NUMBERED.exec(line);
    if (!line.trim()) {
      open = null;
    } else if (bullet) {
      if (open?.type !== "ul") blocks.push((open = { type: "ul", items: [] }));
      open.items.push(bullet[1]);
    } else if (numbered) {
      if (open?.type !== "ol") blocks.push((open = { type: "ol", items: [], start: Number(numbered[1]) }));
      open.items.push(numbered[2]);
    } else {
      if (open?.type !== "p") blocks.push((open = { type: "p", lines: [] }));
      open.lines.push(line.trim());
    }
  }
  return blocks;
}

// The odd-numbered parts of the split are the ones between ** and **.
const bold = (text: string): ReactNode[] =>
  text.split(/\*\*(.+?)\*\*/g).map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : part));

export function Answer({ text, className = "" }: { text: string; className?: string }) {
  return (
    <div className={`formatted ${className}`.trim()} dir="auto">
      {toBlocks(text).map((block, i) => {
        if (block.type === "p") return <p key={i}>{bold(block.lines.join("\n"))}</p>;
        const items = block.items.map((item, j) => <li key={j}>{bold(item)}</li>);
        return block.type === "ul" ? (
          <ul key={i}>{items}</ul>
        ) : (
          <ol key={i} start={block.start}>
            {items}
          </ol>
        );
      })}
    </div>
  );
}
