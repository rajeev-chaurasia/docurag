# DocuRAG

Answers questions from government help pages, and shows the sentence each answer relies on.
When the pages do not answer a question, it says so instead of guessing.

![A question is asked, the closest pages rise out of the drawer, and the source sentence is highlighted](docs/asking.gif)

It searches 488 saved pages from the New York DMV, Social Security, Veterans Affairs and
Federal Student Aid. 41 of them are kept out of the index, so that the tests have questions
with no answer.

| No answer in the pages | On a phone |
|---|---|
| ![A question the pages do not answer, with the closest pages listed](docs/no-answer.png) | <img src="docs/phone.png" width="260" alt="The same answer on a phone"> |

## How it works

```mermaid
flowchart LR
    pages[(S3 pages)] -->|change| queue[[SQS queue]]
    queue --> ingest[Ingest Lambda]
    ingest --> index[(OpenSearch)]
    queue -.->|after 3 failures| dead[[Dead letters]]

    user([User]) -->|signed question| api[API Gateway]
    api -->|allowed agency only| answer[Answer Lambda]
    answer -->|count per user| limits[(DynamoDB)]
    answer -->|8 closest passages| index
    answer -->|write, then check| model[Bedrock]
    model ~~~ space[" "]

    classDef edge fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    classDef code fill:#ffedd5,stroke:#ea580c,color:#7c2d12
    classDef queue fill:#ede9fe,stroke:#7c3aed,color:#4c1d95
    classDef store fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef dead fill:#fee2e2,stroke:#dc2626,color:#7f1d1d
    class user,api edge
    class ingest,answer,model code
    class queue queue
    class pages,index,limits store
    class dead dead
    style space fill:none,stroke:none
```

## Results

Measured on a laptop (Apple M4, 16 GB) with a local AWS emulator, a real OpenSearch and a
small local model (Qwen3 4B) standing in for the one on Bedrock.

### Fewer unsupported answers

The questions were written by people for the
[MultiDoc2Dial](https://doc2dial.github.io/multidoc2dial/) dataset. For half of them, every
page that answers the question was taken out of the index. An answer is unsupported when none
of the passages behind it came from a page that answers the question.

![Unsupported answers and questions answered for each prompt version](docs/results.svg)

The final version was then run on 16 questions that played no part in choosing it:

| 16 new questions | Unsupported answers | Answered, of 8 it could |
|---|---|---|
| Plain prompt | 7 | 8 |
| Quote after, with both checks | **2** | 6 |

The two checks:

1. **The quote is real.** It has to appear in the passage it names, and so does every number
   in the answer. This is plain code, with no model involved.
2. **The passage fits the question.** A second model call sees only the question and the
   quoted passage. It catches real quotes about a similar form or program.

Some of what still counts as unsupported is a true quote from another page that mentions the
topic in passing. Asking for quotes first gave few unsupported answers only because this
model then declined almost everything.

### Finding the right page

300 other questions from the same dataset, by passage size and kind of search:

| Search | Characters per passage | Right page first | In the top 5 | In the top 8 |
|---|---|---|---|---|
| Meaning | 500 | 219 | 268 | 276 |
| **Meaning** | **1,000** | **225** | **269** | **280** |
| Meaning | 2,000 | 226 | 264 | 275 |
| Words | 1,000 | 166 | 228 | 245 |
| Both combined | 1,000 | 217 | 269 | 276 |

The service uses the bold row. Combining both searches did not beat meaning alone.

### Several people at once

Each person asks a new question as soon as the last one is answered, for a minute:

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
| **Limits** | 10 questions a minute for each user, and a ceiling for everyone together. |
| **Changed pages** | Updates and deletions reach the index through a queue. A page that fails three times is set aside. |
| **Outages** | If the model or the search is down, the caller gets a `503` that says to try again. |
| **Alarms** | Failed answers, slow answers, a growing queue and pages set aside. |
| **Tracing** | X-Ray shows the time spent on each step of an answer. |
| **Privacy** | Logs hold the outcome and the time taken, never the question or the user. |

## Run it

Needs Docker, Terraform, the AWS CLI, [uv](https://docs.astral.sh/uv/), Node 20 and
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

`make aws-plan PROFILE=name` shows what would be created with that CLI profile, and
`aws-up` and `aws-down` create and delete it. There the vectors come from Titan and the
answers from Qwen3 32B, both on Bedrock, and OpenSearch costs money for every hour it
exists. It has been planned against a real account but not yet run there.

## Limits

- The numbers come from one small local model. A larger one on Bedrock will differ.
- An answer is checked against one main sentence, so a longer answer can say more than the
  highlighted part shows.
- 40 and 16 questions show a clear drop, not a precise rate.
- The pages date from 2021 or earlier, so the answers are not current advice.

Pages and questions: MultiDoc2Dial, Apache 2.0.
