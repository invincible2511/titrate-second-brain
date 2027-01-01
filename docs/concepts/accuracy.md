---
title: "How accurate is AI memory recall?"
description: "How we test whether the right note comes up: 120 notes, 150 requests, every figure, how to repeat the test yourself, and what the numbers leave out."
---

# How accuracy is measured

The Claude Code hook points to at most three stored notes that clearly match a prompt, and AI tools can search the notes with `memory_search`. Both are measured on their own set.

## The set

`tests/data/memory_eval/` holds 120 invented notes and 150 prompts. It was written blind, from a short brief alone: its author never read the recall code, its tests or any real notes. It is only ever used to measure; no threshold, weight or word list has been tuned on it.

- The notes cover eight topics (deployment, database decisions, flaky test root causes, API conventions, on-call incidents, tooling preferences, security fixes, team agreements), 15 each, including near duplicates on different subjects and five pairs where a newer note replaces an older one.
- 100 prompts should point to one note (92) or two (8). They are paraphrased, never a note's title, and some are casual or misspelt.
- 50 prompts should point to nothing: everyday coding requests, general questions, and near misses that share words with notes (pool, cron, webhook, rollback, holiday) but are about something else.

The eval copies the notes into a throwaway store as global notes and runs every prompt through the hook as Claude Code calls it, each in a fresh session, so the once-per-session rule never hides a pointer. It calls `memory_search` as an AI tool does.

## Results

| Measure | Result |
|---|---|
| Precision: pointers shown that were expected | 75.7% (56 of 74) |
| Recall: expected notes that got a pointer | 51.9% (56 of 108) |
| Prompts that should match and got a right pointer | 54% (54 of 100) |
| Prompts that should match nothing and got a pointer anyway | 4% (2 of 50) |
| `memory_search`: an expected note in the top 3 | 95% (95 of 100) |
| `memory_search`: mean reciprocal rank | 0.901 |

No replaced note was ever pointed to; prompts that name the old approach got the newer note or nothing.

## What the numbers mean in practice

- When a pointer appears, it is right about three times in four. Of the 18 wrong pointers, 8 sat beside the right one, so only 8 of the 150 prompts showed pointers that were all wrong.
- About half of the prompts that need a note get a pointer to it. The rest get none, which costs nothing: the model can still search, and `memory_search` puts the right note in its top three 95% of the time, usually first.
- Requests that need no note rarely get a pointer: 2 of the 50 did (a React memory leak, which drew an incident note about a memory leak, and the meaning of HTTP 418, which drew the status code cheatsheet).
- Recall reads only a note's title, description and tags, and needs two prompt words there (three for a long prompt), one of them rare among the notes. Prompts that say the same thing in other words get no pointer, and words are matched as written, without stemming: "are we still doing bigserial ids" does not find "New tables use UUIDv7 primary keys", and "a float column for the price" does not find a note about prices and floating point. A note's description and tags are the place to add the words people use.
- Wrong pointers cluster in the API conventions topic, where many notes share words such as api, json, error and version.

## Search by meaning

With [search by meaning](../guides/search-by-meaning.md) on, `memory_search` puts an expected note in the top 3 for 98 of the 100 prompts instead of 95, with a mean reciprocal rank of 0.949 instead of 0.901. Pointers in Claude Code do not use it, so their figures stay the same.

Those prompts share words with their notes, as most questions do. So there is a second file, `far.yml`, with 60 questions that share none, written by language models told to avoid every word of the note. The word search finds 0% of these notes in its top 3, and search by meaning 50%. How the two kinds of search take turns was chosen on these 60, so their figure is a little flattering; the 100 blind prompts were not used for any choice.

We set the bar before the trial: at least 2 points more on the blind prompts and 15 on the others, with no worse ranking. Smaller models of 30 and 125 MB missed it. Notes below a fixed nearness are left out; that line was drawn with the 60 questions and 30 more that no note answers, again not with the blind prompts.

## Rerun the numbers

```bash
python tools/eval_memory.py           # the report, with wrong pointers and search misses
python tools/eval_memory.py --json    # every figure and every miss
python tools/eval_memory.py --meaning some-folder --queries far.yml   # search by meaning; its download goes to that folder
python -m pytest -q tests/test_memory_eval.py   # the regression guard
```

The test fails if any figure falls below the values above (rounded down) or the no-match rate rises above them. It takes a few seconds. The hook gives recall half a second; the eval lifts that to 5 seconds so a slow or busy machine cannot drop pointers and change the figures. On the machine that measured them every hook call finished within 150 ms (median about 25 ms, slowest about 100 ms), and the figures are the same with the real budget.

## Limits

- The notes are synthetic, written by one author, and the store is small. A real store has more notes and more varied wording, which changes which words count as rare.
- English only.
- Every note is global: project scoping, team notes and fading of unused notes are not exercised.
- Scoring is exact: a pointer counts only if it names an expected note, even when a related note would have helped (for example the on-call handoff checklist for "when does on call switch over to the next person", where the rotation schedule was expected).
