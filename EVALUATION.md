# Evaluation

This is a development record and a small fixed test set, not a benchmark. Automatic checks
can show that an answer is **wrong**; they cannot show that it is **right**.

## 1. Unit tests

`uv run pytest tests` covers the calculations (returns, volatility, VaR, beta, risk shares,
BM25 search, peer medians, sentiment aggregation), the safety rules (only files in the
`filings` folder can be opened, input limits) and every answer check.

## 2. Fixed question set

`evaluate.py` asks thirteen questions and records, for each answer:

- whether the expected tool was called
- figures found in the evidence, and all flags raised by the checks
- with `--repeat 2`, whether repeated runs gave the identical answer
- run time

Latest run: 28 December 2026. Manual review is recorded only for `goal` so far.

| Case | Right tool | Figures matched | Flags | Seconds | Manual review: correct? |
|---|---|---|---|---|---|
| portfolio | yes | 6/6 | 0 | 73 | not yet |
| stress | yes | 9/9 | 0 | 72 | not yet |
| peers | yes | 29/29 | 0 | 105 | not yet |
| news | yes | 3/3 | 0 | 116 | not yet |
| filings | yes | 5/5 | 1 | 90 | not yet |
| claim | yes | 4/4 | 0 | 60 | not yet |
| move | yes | 9/9 | 0 | 74 | not yet |
| signals | yes | 3/3 | 0 | 146 | not yet |
| spending | yes | 17/17 | 0 | 96 | not yet |
| goal | yes | 3/3 | 1 | 68 | **no**: target sent as 500000, not 5000000 (flagged) |
| tax | yes | 3/3 | 0 | 67 | not yet |
| data_quality | yes | 4/4 | 1 | 87 | not yet |
| investigate | yes | 2/2 | 2 | 75 | not yet |

The expected tool was called in 13 of 13 cases. That does not mean 13 correct answers: `goal` used
the right tool with the wrong input. A flag marks something to review; it does not prove an error.

## 3. Failures found during development, and how each was handled

Each of these happened in a real run and was found by reading the answer against the evidence.

| # | What went wrong | What was done |
|---|---|---|
| 1 | The model chose its own two peers for a comparison, changing the median | Peer groups are fixed in code; the model cannot pass peers |
| 2 | Verdict words ("undervalued", "attractive") despite instructions | Verdict-word flag in the report; ranks and gaps supplied by code |
| 3 | Rank claims were wrong ("TCS follows INFY at 18.22%") | The tool returns `rank_highest_first` and summary lines |
| 4 | 11 of 13 Yahoo headlines for Infosys did not name the company; ticker tags were empty | Company-name filter; skipped count reported |
| 5 | An "average sentiment" from 2 headlines | Minimum of 3 headlines; average hidden below that |
| 6 | Grounding score of 0%, a false alarm: figures sat inside excerpt text | The checker reads numbers inside text |
| 7 | Rupee amounts written with a dollar sign (the PDF rupee sign extracted as a backtick) | Currency-symbol check; warning in the tool text |
| 8 | Table years reversed, figures from two pages mixed, reply cut off, answers different on each run | Temperature 0, larger context, reply limit, excerpt cap; quotations verified |
| 9 | "Slightly better than peers" when the stock was 0.41 points worse | Comparison sentences and a pattern label written by code |
| 10 | A cause inferred from missing headlines, three times | Empty headline fields removed; cause-wording flag; code-written summary |
| 11 | A 30-day price change compared with a week of headlines | Price measured over the same span as the headlines |
| 12 | A $1.8bn payment by the company scored as positive news | Documented limit: headline sentiment is not company impact |
| 13 | A target of Rs 5000000 reached the tool as 500000; the answer said 100% and passed every check | New check: rupee amounts in the question that no tool received are flagged |
| 14 | The period '1 year' was passed where `1y` was needed, and the error blamed the ticker | Period text is normalised in code; other values get a clear error |
| 15 | 10 of 13 cases marked wrong tool: with one server started, tool names lost their server prefix | The agent adds the server name, so scoring is consistent |
| 16 | An empty ticker was sent to the volatility forecast five times, then the user was asked for one | An empty ticker means the portfolio |

## 4. What the checks cannot do

- Items 9 and 10 passed every figure check. Wording and direction need a human reader.
- Run-to-run stability depends on temperature 0 and a fixed model. A different model needs re-testing.
- The question set is small and uses a few Indian large-cap stocks, so it says little about other markets.

## 5. Possible next steps

Run the question set on a larger local model and compare the flag counts; add questions with
known answers so correctness, not only consistency, can be scored automatically; test the
answers from the dashboard pages in the same way.