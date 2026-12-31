# DocuRAG

Answers questions from government help pages, and shows the sentence each answer relies on.
When the pages do not answer a question, it says so instead of guessing.

![A question is asked, the closest pages rise out of the drawer, and the source sentence is highlighted](docs/asking.gif)

**[Open the page](https://docurag-nine.vercel.app).** It shows five answers recorded on
30 December 2026, while the service ran on AWS. The pictures here show the page with the
service deployed, when it takes any question.

It searches 488 saved pages from the New York DMV, Social Security, Veterans Affairs and
Federal Student Aid. 41 of them are kept out of the index, so that the tests have questions
with no answer.

| No answer in the pages | On a phone |
|---|---|
| ![A question the pages do not answer, with the closest pages listed](docs/no-answer.png) | <img src="docs/phone.png" width="260" alt="The same answer on a phone"> |

## How it works

```mermaid
flowchart TD
    pages[(S3 pages)] -->|change| queue[[SQS queue]]
    queue --> ingest[Ingest Lambda]
    ingest --> index[(OpenSearch)]
    queue -.->|after 3 failures| dead[[Dead letters]]

    user([User]) --> page[Web page on Vercel]
    page -->|signed question| api[API Gateway]
    api -->|allowed agency only| answer[Answer Lambda]
    answer -->|count questions| limits[(DynamoDB)]
    answer -->|8 closest passages| index
    answer -->|write, then check| model[Bedrock]
    answer ~~~ space[" "]

    classDef edge fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    classDef code fill:#ffedd5,stroke:#ea580c,color:#7c2d12
    classDef queue fill:#ede9fe,stroke:#7c3aed,color:#4c1d95
    classDef store fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef dead fill:#fee2e2,stroke:#dc2626,color:#7f1d1d
    class user,page,api edge
    class ingest,answer,model code
    class queue queue
    class pages,index,limits store
    class dead dead
    style space fill:none,stroke:none
```

## Results

Measured on AWS, with Qwen3 32B on Bedrock writing the answers, unless a table says otherwise.

### Fewer unsupported answers

The questions were written by people for the
[MultiDoc2Dial](https://doc2dial.github.io/multidoc2dial/) dataset. For half of them, every
page that answers the question was taken out of the index. An answer is unsupported when none
of the passages behind it came from a page that answers the question.

![Unsupported answers and questions answered for each prompt version](docs/results.svg)

The final version was then run on 16 questions that played no part in choosing it, and both
sets were also run with a small model on a laptop (Qwen3 4B):

| Unsupported answers | Plain prompt | Quote after, with both checks |
|---|---|---|
| **On AWS, 40 questions** | 15 | **3** |
| On AWS, 16 new questions | 6 | 4 |
| On a laptop, 40 questions | 12 | 5 |
| On a laptop, 16 new questions | 7 | 2 |

On AWS the final version still answered 19 of the 20 questions it could in the first set,
and 7 of 8 in the second.

The two checks:

1. **The quote is real.** It has to appear in the passage it names, and so does every number
   in the answer. This is plain code, with no model involved.
2. **The passage fits the question.** A second model call sees only the question and the
   quoted passage. It catches real quotes about a similar form or program.

What still counts as unsupported is mostly a true quote from another page that mentions the
topic in passing.

### Finding the right page

300 other questions from the same dataset, by passage size and kind of search. This one was
measured on a laptop, where the vectors come from `nomic-embed-text`:

| Search | Characters per passage | Right page first | In the top 5 | In the top 8 |
|---|---|---|---|---|
| Meaning | 500 | 219 | 268 | 276 |
| **Meaning** | **1,000** | **225** | **269** | **280** |
| Meaning | 2,000 | 226 | 264 | 275 |
| Words | 1,000 | 166 | 228 | 245 |
| Both combined | 1,000 | 217 | 269 | 276 |

The service uses the bold row. Combining both searches did not beat meaning alone.

### Many questions at once

On AWS, 8 questions arrive every second for five minutes, whether or not earlier ones have
been answered:

| Questions | Got a reply | Typical reply | 95% within | Slowest reply |
|---|---|---|---|---|
| 2,400 | **2,400** | 1.2 s | 6.7 s | 19.8 s |

Most of the slow replies came from one half minute in the middle. Before this run the search
ran on a smaller server, `t3.small.search`. It froze for 40 seconds under the same load, and
194 of 2,400 questions were told to try again.

On a laptop, each person asks a new question as soon as the last one is answered, for a
minute:

| People asking | Got a reply | Told to try again | Typical reply | Slowest reply |
|---|---|---|---|---|
| 1 | 6 of 6 | 0 | 12.0 s | 24.5 s |
| 2 | 9 of 9 | 0 | 12.2 s | 24.8 s |
| 4 | 5 of 13 | 8 | 21.6 s | 25.3 s |

The laptop model answers one question at a time, so four people is more than it can keep up
with. Those who cannot be served get a clear reply before the API times out. Other programs
were using the same laptop during this run, so the times are on the slow side.

## What it handles

| | |
|---|---|
| **Access** | Each agency has a reader role. IAM checks the signed request before any code runs, and search is limited to that agency's pages. |
| **Limits** | 10 questions a minute for each user, and 1,000 a day for everyone together. |
| **No stored keys** | The web page's server signs in to AWS with a short-lived token from Vercel. |
| **Changed pages** | Updates and deletions reach the index through a queue. A page that fails three times is set aside. |
| **Outages** | If the model or the search is down, the caller gets a `503` that says to try again. |
| **Alarms** | Failed answers, slow answers, a growing queue and pages set aside. |
| **Tracing** | X-Ray shows the time spent on each step of an answer. |
| **Privacy** | Logs hold the outcome and the time taken, never the question or the user. |

## Run it

Needs Docker, Terraform, the AWS CLI, [uv](https://docs.astral.sh/uv/), Node 22 and
[Ollama](https://ollama.com). No AWS account is used.

```bash
ollama pull qwen3:4b-instruct && ollama pull nomic-embed-text
OLLAMA_CONTEXT_LENGTH=8192 LLAMA_ARG_CACHE_RAM=0 ollama serve   # leave running

make up        # start the emulator and deploy
make pages     # download, split and index the pages, about nine minutes
make ui        # open http://localhost:8100
make test      # about six minutes, most of it waiting for alarms to clear
```

| | |
|---|---|
| `make compare` | Run the 40 questions against all five prompt versions |
| `make gate` | Fail if the service now does worse than the saved results |
| `make strategies` | Compare the search setups on 300 questions |
| `make load` | Send questions from 1, 2 and 4 users at once |
| `make down` | Stop everything |

The replies behind every number are in [evidence/](evidence).

### On AWS

`PROFILE` is an AWS CLI profile. There the vectors come from Titan and the answers from
Qwen3 32B, both on Bedrock.

```bash
make aws-plan PROFILE=name                 # show what would be created
make aws-up PROFILE=name                   # create it, after a yes
PROFILE=name make pages                    # index the pages, about five minutes
PROFILE=name uv run load/run.py            # 8 questions a second for five minutes
make aws-down PROFILE=name                 # delete it, after a yes
```

OpenSearch costs about 7 cents for every hour it exists. `VERCEL_TEAM=slug` on `aws-plan`
and `aws-up` lets that team's `docurag` project on Vercel ask questions, and `PER_DAY`
sets the daily limit. The account needs Vercel's
[identity provider](https://vercel.com/docs/oidc/aws) first.

## Limits

- The numbers belong to the two models above. Another model will differ.
- An answer is checked against one main sentence, so a longer answer can say more than the
  highlighted part shows.
- 40 and 16 questions show a clear drop, not a precise rate.
- The pages date from 2021 or earlier, so the answers are not current advice.

Pages and questions: MultiDoc2Dial, Apache 2.0.
