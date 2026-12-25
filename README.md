# Data Jobs Radar

**English** · [Português](README.pt-BR.md)

**Which skills do data jobs in Brazil and Latin America ask for, and does anything really change at entry level?**

A weekly pipeline reads the public job boards of 31 companies, stores the postings in SQLite and publishes the answer as a static page. No manual step between the API and the chart. Tick the skills you have, and the page shows which open postings you already cover and which skill to learn next.

[**Open the live dashboard**](https://balchuna.github.io/radar-vagas-dados/) (in Portuguese) · [All the SQL](sql/analises.sql) · [Decision log](docs/DECISOES.md) (in Portuguese)

[![Each column is an open data posting and each block a skill it mentions; the ones you know are lit](docs/img/topo.png)](https://balchuna.github.io/radar-vagas-dados/)

## What it found

Collection of 21 December 2026: 1,139 open postings, 80 of them in data.

| Skill | Share of data postings |
|---|---:|
| Python | 75.0% |
| SQL | 73.8% |
| AWS | 38.8% |
| Statistics | 35.0% |
| Power BI | 20.0% |

- Only 2 of the 80 data postings say "intern" or "junior" in the title. Another 23 give no level at all.
- **No skill reliably separates entry-level postings from senior ones.** An earlier version of this page listed several. They were noise, and the next section explains why.

## The mistake worth reading

The first version compared about 25 skills between two groups and reported every difference larger than its 95% margin of error. Testing 25 things at 95% produces a false positive or two every week, and the list of "findings" kept changing: Kafka one week, Excel the next.

There was a second problem. When a skill had 0 mentions in the small group, the margin formula assumed zero variance and shrank, so the weakest evidence looked the strongest.

A later code review caught both. The page now uses Fisher's exact test with a Benjamini-Hochberg correction, and every published week was reprocessed. Nothing passed, in any week. The page now says so, and also warns when one company supplies 30% or more of the entry-level group. The code is in [`relatorio.py`](src/radar/relatorio.py) and the reasoning in [decision 22](docs/DECISOES.md).

## How it works

```mermaid
flowchart LR
    A[Greenhouse · Lever · Ashby<br/>public APIs] -->|1 request/s, retries,<br/>stops on 403 or 429| B[Normalise<br/>level · area · 65 skills]
    B -->|idempotent UPSERT| C[(SQLite)]
    C --> D[sql/analises.sql]
    D --> E[Static page + JSON]
    F[GitHub Actions<br/>every Monday] -.-> A
```

- **Idempotent.** Two real collections in a row leave the database byte-for-byte equivalent. `scripts/conferir_idempotencia.py` proves it.
- **Polite.** Terms of use and `robots.txt` were read for each source ([notes](docs/FONTES.md)). Job descriptions are parsed in memory and never stored, only a hash.
- **Failure is recorded, not hidden.** If a company's board stops answering, its postings are kept and the page shows the coverage of that week.
- **108 tests** run on Linux and Windows without touching the network.

## Run it

```bash
pip install -r requirements.txt
python scripts/coletar.py      # collect into radar.db
python scripts/relatorio.py    # write docs/index.html and docs/dados/agregados.json
python -m pytest -q
```

## Limits

- 31 companies on three platforms, mostly fintech and tech. This is not the Brazilian market. Gupy, where many junior jobs are, forbids aggregation in its terms, so it is out.
- Level and area come from the job title. No level in the title does not mean the job accepts juniors.
- A mention is not a requirement. The dictionary cannot tell "must have" from "nice to have".

## Built with

Python, requests, SQLite, SQL (CTEs and window functions), Chart.js, pytest, GitHub Actions. Built with AI assistance.

[MIT](LICENSE) for the code. The postings belong to the companies that published them.
