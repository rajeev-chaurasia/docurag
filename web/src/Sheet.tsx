import { type RefObject, useEffect, useRef, useState } from "react";
import { type Page, pageText } from "./api";
import type { Asked } from "./App";
import { type Block, layout } from "./page";

export function Sheet(props: {
  pages: Record<string, Page[]>;
  asked: Asked | null;
  opened: string | null;
  open: (page: string | null) => void;
}) {
  const { pages, asked, opened, open } = props;
  const reply = asked?.state === "replied" ? asked.reply : null;
  const chosen = useRef(false);
  const title = (name: string) =>
    pages[asked!.agency]?.find((page) => page.page === name)?.title ?? name;

  if (!asked || !reply) return <section className="sheet empty" aria-hidden />;
  const others = reply.searched.filter((name) => name !== opened);
  const list = (names: string[]) => (
    <ul>
      {names.map((name) => (
        <li key={name}>
          <button
            onClick={() => {
              chosen.current = true;
              open(name);
            }}
          >
            {title(name)}
          </button>
        </li>
      ))}
    </ul>
  );

  if (!opened) {
    return (
      <section className="sheet empty" aria-label="The closest pages">
        <h2>The closest pages</h2>
        {list(others)}
      </section>
    );
  }
  const quotes = reply.sources?.filter((s) => s.page === opened).map((s) => s.quote) ?? [];
  return (
    <section className="sheet" aria-label={title(opened)}>
      <Paper
        key={opened}
        agency={asked.agency}
        page={opened}
        title={title(opened)}
        quotes={quotes}
        chosen={chosen}
      />
      <details key={`${asked.question} ${opened}`}>
        <summary>{others.length} more pages it looked at</summary>
        {list(others)}
      </details>
    </section>
  );
}

function Paper(props: {
  agency: string;
  page: string;
  title: string;
  quotes: string[];
  chosen: RefObject<boolean>;
}) {
  const { agency, page, title, quotes, chosen } = props;
  const [blocks, setBlocks] = useState<Block[] | null>(null);
  const [failed, setFailed] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const paper = useRef<HTMLDivElement>(null);

  // The button that opened this page is gone, so the keyboard continues from the title.
  useEffect(() => {
    if (chosen.current) heading.current?.focus();
    chosen.current = false;
  }, []);

  useEffect(() => {
    let current = true;
    pageText(agency, page)
      .then((text) => current && setBlocks(layout(text, quotes)))
      .catch(() => current && setFailed(true));
    return () => {
      current = false;
    };
  }, [agency, page]);

  // Start at the heading above the quote, or at the quote if they are too far apart to see both.
  useEffect(() => {
    const box = paper.current;
    const mark = box?.querySelector("mark");
    if (!box || !mark) return;
    const down = (element: Element) =>
      element.getBoundingClientRect().top - box.getBoundingClientRect().top;
    let above = mark.parentElement;
    while (above && above.tagName !== "H3") above = above.previousElementSibling as HTMLElement;
    const near = above && down(mark) - down(above) < box.clientHeight * 0.5;
    box.scrollTop = down(near ? above! : mark) - 24;
  }, [blocks]);

  return (
    <>
      <h2 ref={heading} tabIndex={-1}>
        {title}
      </h2>
      <p className="about">
        {quotes.length > 0 && <>The main source is highlighted. The answer can draw on others. </>}
        Saved copy, 2021 or older. Check with the agency.
      </p>
      <div className="paper" ref={paper} tabIndex={0} role="region" aria-label="Page text">
        {failed && <p role="alert">This page could not be opened.</p>}
        {blocks?.map((block, i) => {
          const Tag = block.heading ? "h3" : "p";
          return (
            <Tag key={i}>
              {block.runs.map((run, j) => 
                run.quoted ? (
                  <mark key={j}>
                    <span className="unseen">Main source: </span>
                    {run.text}
                    <span className="unseen"> End of source. </span>
                  </mark>
                ) : (
                  run.text
                ),
              )}
            </Tag>
          );
        })}
      </div>
    </>
  );
}
