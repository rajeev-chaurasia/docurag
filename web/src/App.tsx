import { type FormEvent, type KeyboardEvent, useEffect, useRef, useState } from "react";
import { type Page, type Refused, type Reply, ask, start } from "./api";
import { Cabinet } from "./Cabinet";
import { Sheet } from "./Sheet";

export const NAMES: Record<string, string> = {
  dmv: "New York DMV",
  ssa: "Social Security",
  va: "Veterans Affairs",
  studentaid: "Federal Student Aid",
};

const EXAMPLES = [
  { agency: "dmv", question: "Do I need insurance to register my vehicle?" },
  { agency: "ssa", question: "Is it possible to work while receiving benefits?" },
  { agency: "dmv", question: "How do I renew my passport?" },
];

export type Asked =
  | { state: "waiting"; agency: string; question: string }
  | { state: "replied"; agency: string; question: string; reply: Reply; earlier?: boolean }
  | { state: "refused"; agency: string; question: string; error: Refused };

export function App() {
  const [pages, setPages] = useState<Record<string, Page[]>>({});
  const [agency, setAgency] = useState("dmv");
  const [question, setQuestion] = useState("");
  const [asked, setAsked] = useState<Asked | null>(null);
  const [opened, setOpened] = useState<string | null>(null);
  const [broken, setBroken] = useState<Refused | null>(null);
  const turn = useRef(0);
  const touched = useRef(false);

  function show(agency: string, question: string, reply: Reply, earlier = false) {
    setAsked({ state: "replied", agency, question, reply, earlier });
    setOpened(reply.sources?.[0]?.page ?? null);
  }

  async function load() {
    setBroken(null);
    try {
      const { pages, example } = await start();
      setPages(pages);
      if (touched.current) return;
      const { agency, question, ...reply } = example;
      setAgency(agency);
      setQuestion(question);
      show(agency, question, reply, true);
    } catch (error) {
      setBroken(error as Refused);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function send(agency: string, question: string) {
    const mine = ++turn.current;
    touched.current = true;
    if (broken) load();
    setAgency(agency);
    setQuestion(question);
    setOpened(null);
    setAsked({ state: "waiting", agency, question });
    try {
      const reply = await ask(agency, question);
      if (mine === turn.current) show(agency, question, reply);
    } catch (error) {
      if (mine !== turn.current) return;
      setAsked({ state: "refused", agency, question, error: error as Refused });
    }
  }

  function choose(agency: string) {
    touched.current = true;
    setAgency(agency);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!question.trim()) return;
    // Puts the phone's keyboard away, which would cover the answer.
    if (matchMedia("(pointer: coarse)").matches) (document.activeElement as HTMLElement).blur();
    send(agency, question.trim());
  }

  function enter(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.nativeEvent.isComposing) submit(event);
  }

  return (
    <main>
      <div className="left">
        <div className="ask">
          <form onSubmit={submit}>
            <textarea
              value={question}
              onChange={(event) => {
                touched.current = true;
                setQuestion(event.target.value.replaceAll("\n", " "));
              }}
              onKeyDown={enter}
              rows={1}
              onFocus={(event) => event.target.select()}
              placeholder={`Ask ${NAMES[agency]} a question`}
              aria-label={`Your question for ${NAMES[agency]}`}
              maxLength={500}
              autoComplete="off"
              enterKeyHint="send"
            />
            <button>Ask</button>
          </form>
          <div className="examples">
            {EXAMPLES.map((example) => (
              <button
                key={example.question}
                onClick={() => send(example.agency, example.question)}
              >
                {example.question}
              </button>
            ))}
          </div>
        </div>
        <Answer
          asked={asked}
          broken={broken}
          again={() => (broken ? load() : asked && send(asked.agency, asked.question))}
        />
        <Cabinet pages={pages} agency={agency} choose={choose} asked={asked} open={setOpened} />
      </div>
      <Sheet pages={pages} asked={asked} opened={opened} open={setOpened} />
    </main>
  );
}

function Answer(props: { asked: Asked | null; broken: Refused | null; again: () => void }) {
  const { asked, broken, again } = props;
  const box = useRef<HTMLDivElement>(null);
  const error = broken ?? (asked?.state === "refused" ? asked.error : null);
  const waiting = !error && asked?.state === "waiting";
  let text = "";
  let note = "";
  if (error) {
    text = error.message;
  } else if (waiting) {
    text = "Looking through the pages";
    note = "This can take up to 30 seconds.";
  } else if (asked?.state === "replied") {
    text = asked.reply.answered
      ? asked.reply.answer!
      : `No answer found in the ${NAMES[asked.agency]} pages.`;
    if (asked.earlier) note = "Answered earlier. Ask your own question above.";
  }
  return (
    <div className="answer" ref={box} tabIndex={-1} aria-live="polite" aria-busy={waiting}>
      <p className={`${text.length > 210 ? "long" : ""} ${error?.failure ? "failure" : ""}`}>
        {text}
      </p>
      {note && <small>{note}</small>}
      {error?.failure && (
        <button
          className="again"
          onClick={() => {
            box.current?.focus();
            again();
          }}
        >
          Try again
        </button>
      )}
    </div>
  );
}
