import type { CSSProperties } from "react";
import type { Page } from "./api";
import { type Asked, NAMES } from "./App";

/** Raised pages are wider than their files, and stay this many files apart. */
const APART = 4;
/** More pages than this share a file, so a drawer keeps its size however full it is. */
const FILES = matchMedia("(max-width: 820px)").matches ? 60 : 140;

export function Cabinet(props: {
  pages: Record<string, Page[]>;
  agency: string;
  choose: (agency: string) => void;
  asked: Asked | null;
  open: (page: string) => void;
  /** Only earlier answers are left, so there is nothing to choose. */
  off: boolean;
}) {
  const { pages, agency, choose, asked, open, off } = props;
  return (
    <fieldset className={off ? "cabinet off" : "cabinet"} disabled={off}>
      <legend>{off ? "Whose pages were searched" : "Whose pages to search"}</legend>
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
  const found = (reply?.searched ?? [])
    .map((name, order) => {
      const index = pages.findIndex((page) => page.page === name);
      const source = !!reply!.sources?.some((s) => s.page === name);
      return { page: pages[index], order, source, at: place(index) };
    })
    .filter(({ page }) => page)
    .sort((a, b) => b.at - a.at);
  // From the right, each one makes room for the next.
  const raised = new Map<number, (typeof found)[number]>();
  let right = count - 1 + APART;
  found.forEach((file, i) => {
    right = Math.max(Math.min(file.at, right - APART), (found.length - 1 - i) * APART);
    raised.set(right, file);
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
