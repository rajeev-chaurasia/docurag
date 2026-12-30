import type { CSSProperties } from "react";
import type { Page } from "./api";
import { type Asked, NAMES } from "./App";

/** More pages than this share a file, so a drawer keeps its size however full it is. */
const FILES = matchMedia("(max-width: 820px)").matches ? 60 : 140;

export function Cabinet(props: {
  pages: Record<string, Page[]>;
  agency: string;
  choose: (agency: string) => void;
  asked: Asked | null;
  open: (page: string) => void;
}) {
  const { pages, agency, choose, asked, open } = props;
  return (
    <fieldset className="cabinet">
      <legend>Whose pages to search</legend>
      {Object.keys(NAMES).map((key) => (
        <label className="drawer" key={key}>
          <input
            type="radio"
            name="agency"
            checked={key === agency}
            onChange={() => choose(key)}
          />
          <span className="name">
            {NAMES[key]}
            <span className="count">{pages[key] ? `${pages[key].length} pages` : ""}</span>
          </span>
          <Files pages={pages[key] ?? []} asked={asked?.agency === key ? asked : null} open={open} />
        </label>
      ))}
    </fieldset>
  );
}

function Files(props: { pages: Page[]; asked: Asked | null; open: (page: string) => void }) {
  const { pages, asked, open } = props;
  const count = Math.min(pages.length, FILES);
  const place = (index: number) => Math.floor((index * count) / pages.length);
  const reply = asked?.state === "replied" ? asked.reply : null;
  const raised = new Map<number, { page: Page; order: number; source: boolean }>();
  reply?.searched.forEach((name, order) => {
    const index = pages.findIndex((page) => page.page === name);
    if (index < 0) return;
    const source = !!reply.sources?.some((s) => s.page === name);
    if (source || !raised.has(place(index))) {
      raised.set(place(index), { page: pages[index], order, source });
    }
  });
  return (
    <span className={asked?.state === "waiting" ? "files looking" : "files"} aria-hidden>
      {Array.from({ length: count }, (_, i) => {
        const up = raised.get(i);
        return (
          <i
            key={i}
            style={{ "--at": i / count, "--order": up?.order ?? 0 } as CSSProperties}
            className={up ? (up.source ? "up source" : "up") : undefined}
            title={up?.page.title}
            onClick={up && (() => open(up.page.page))}
          />
        );
      })}
    </span>
  );
}
