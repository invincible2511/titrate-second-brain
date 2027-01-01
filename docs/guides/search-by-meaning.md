---
title: "Search your notes by meaning, on your own computer"
description: "Let a small language model on your computer find notes that share no words with your question: turn it on, what it costs, and how much it helps."
---

# Search by meaning

Search looks for words. Ask for "the automobile" and a note that says "car" stays hidden. Search by meaning finds it too. It is off by default, because it needs a download.

```bash
second-brain meaning on
```

It asks before it downloads, then reads your notes once. Restart your AI tools afterwards. Notes you add later are read the next time something is searched.

## What you get

Results take turns: the note nearest in meaning, then the one that fits your words best, and so on. An exact name or an error code is still found as before.

| Questions | By words | With search by meaning |
|---|---|---|
| 100 everyday questions: the right note is in the top 3 | 95% | 98% |
| 60 questions that share no word with their note | 0% | 50% |

[How accuracy is measured](../concepts/accuracy.md#search-by-meaning) says where the figures come from.

It works for `memory_search`, which your AI tools use, and in the [notes window](notes-window.md). The pointers in Claude Code and `second-brain read` stay with words.

## What it costs

- **Download:** about 115 MB once, from PyPI and Hugging Face. Each file of the model is checked against a fixed fingerprint.
- **Disk:** about 175 MB.
- **Memory:** about 150 MB in each AI tool that searches, given back after ten minutes without a search.
- **Time:** the first search takes a few seconds, later ones well under a second. Reading the notes takes a minute or two for each 500 of them, once.

## Your notes stay here

The model, [bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) (MIT licence), runs on your computer. No note and no question is sent anywhere.

## Limits

- It is made for English. Notes in other languages are still found by their words.
- There is no download for Macs with an Intel processor, or for Linux systems such as Alpine.
- After an update to a newer Python it asks for its files again: `second-brain doctor` says so, and `second-brain meaning on` gets them.

## Turn it off

```bash
second-brain meaning off
```

This deletes the download and everything made with it. Your notes are not touched.
