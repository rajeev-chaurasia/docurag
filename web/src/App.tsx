import { type FormEvent, type KeyboardEvent, useEffect, useRef, useState } from "react";
import { type Page, type Recorded, type Refused, type Reply, allPages, ask } from "./api";
import { Cabinet } from "./Cabinet";
import recorded from "./recorded.json";
import { Sheet } from "./Sheet";

export const NAMES: Record<string, string> = {
  dmv: "New York DMV",
  ssa: "Social Security",
  va: "Veterans Affairs",
  studentaid: "Federal Student Aid",
};

/** Answers the service gave earlier. They are all there is when it is switched off. */
const ANSWERS: Recorded[] = recorded.answers;
const OFF = import.meta.env.VITE_SERVICE === "off";
const EXAMPLES = OFF ? ANSWERS : ANSWERS.slice(0, 3);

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

  function recall({ agency, question, ...reply }: Recorded) {
    setAgency(agency);
    setQuestion(question);
    show(agency, question, reply, true);
  }

  async function load() {
    setBroken(null);
    try {
      setPages(await allPages());
      if (!touched.current) recall(ANSWERS[0]);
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

  // The one on screen is already in the question box.
  const examples = OFF
    ? EXAMPLES
    : EXAMPLES.filter((example) => example.question !== asked?.question).slice(0, 2);

  return (
    <main>
      <div className="left">
        <header>
          <h1>Answers from US government help pages</h1>
          <p>Saved copies. Not an official site.</p>
        </header>
        <div className="ask">
          {!OFF && (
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
          )}
          <div className={OFF ? "examples only" : "examples"}>
            {examples.map((example) => (
              <button
                key={example.question}
                onClick={() => (OFF ? recall(example) : send(example.agency, example.question))}
                aria-pressed={OFF ? example.question === question : undefined}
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
        <Cabinet {...{ pages, agency, choose, asked }} open={setOpened} off={OFF} />
      </div>
      <Sheet pages={pages} asked={asked} opened={opened} open={setOpened} />
    </main>
  );
}

function Answer(props: { asked: Asked | null; broken: Refused | null; again: () => void }) {
  const { asked, broken, again } = props;
  const box = useRef<HTMLDivElement>(null);
  const error = asked?.state === "refused" ? asked.error : asked ? null : broken;
  const waiting = !error && asked?.state === "waiting";
  let text = "";
  let note = "";
  if (error) {
    text = error.message;
  } else if (waiting) {
    text = "Looking through the pages";
    note = "This usually takes a few seconds.";
  } else if (asked?.state === "replied") {
    text = asked.reply.answered
      ? asked.reply.answer!
      : `No answer found in the ${NAMES[asked.agency]} pages.`;
    if (OFF) note = `Answered on ${recorded.on}. The service is switched off now.`;
    else if (asked.earlier) note = "Answered earlier. Ask your own question above.";
    else if (!asked.reply.answered) note = "It answers only from these pages, so it did not try.";
  }
  return (
    <div className="answer" ref={box} tabIndex={-1} aria-live="polite" data-waiting={waiting}>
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
