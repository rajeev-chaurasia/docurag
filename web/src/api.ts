export type Page = { page: string; title: string };
export type Reply = {
  answered: boolean;
  answer?: string;
  sources?: { page: string; quote: string }[];
  searched: string[];
};
export type Start = {
  pages: Record<string, Page[]>;
  example: Reply & { agency: string; question: string };
};

/** What went wrong, in words for the person asking. Being over the limit is not a failure. */
export class Refused extends Error {
  constructor(
    message: string,
    readonly failure: boolean,
  ) {
    super(message);
  }
}

async function call(path: string, init?: RequestInit) {
  const response = await fetch(path, init).catch(() => {
    throw new Refused("The service cannot be reached.", true);
  });
  if (response.ok) return response.json();
  if (response.status === 429) {
    const wait = response.headers.get("retry-after") ?? "60";
    throw new Refused(`That was a lot of questions. You can ask again in ${wait} seconds.`, false);
  }
  if (response.status === 503) {
    throw new Refused("No answer right now. The service is busy or down.", true);
  }
  throw new Refused("Something went wrong. The question was not answered.", true);
}

export const start = (): Promise<Start> => call("/api/start");

export const pageText = (agency: string, page: string): Promise<{ text: string }> =>
  call(`/api/pages/${agency}/${encodeURIComponent(page)}`);

export const ask = (agency: string, question: string): Promise<Reply> =>
  call(`/api/ask/${agency}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ question }),
  });
