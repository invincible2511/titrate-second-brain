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

Results take turns: the note nearest in meaning, then the one that fits your words best, and so on. A note that has every word of your question comes first, so an exact name or an error code is found as before. Notes that are too far off are left out.

| Questions | By words | With search by meaning |
|---|---|---|
| 100 everyday questions: the right note is in the top 3 | 95% | 98% |
| 60 questions that share no word with their note | 0% | 50% |

[How accuracy is measured](../concepts/accuracy.md#search-by-meaning) says where the figures come from.

It works for `memory_search`, which your AI tools use, and in the [notes window](notes-window.md). The pointers in Claude Code and `second-brain read` stay with words.

## What it costs

- **Download:** about 105 MB once, from PyPI and Hugging Face. Every file is checked against a fixed fingerprint.
- **Disk:** about 160 MB.
- **Memory:** about 150 MB in each AI tool that searches, given back after ten minutes without a search.
- **Time:** the first search takes a few seconds, later ones well under a second. Reading the notes takes a minute or two for each 500 of them, once.

## Your notes stay here

The model, [bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) (MIT licence), runs on your computer. No note and no question is sent anywhere. The program that runs it is onnxruntime 1.28.0, chosen on purpose: later versions for Linux and macOS send usage data to Microsoft.

## Limits

- It is made for English. Notes in other languages are still found by their words.
- It needs Python 3.11 to 3.14. On a Mac it needs macOS 14 or newer and an Apple chip. There is no download for Linux systems such as Alpine.
- Now and then it lists a note that has little to do with the question, where a search for words would find nothing.
- After an update of the second brain or of Python it may ask for its files again: `second-brain doctor` says so, and `second-brain meaning on` gets them.

## Turn it off

```bash
second-brain meaning off
```

This deletes the download and everything made with it. Your notes are not touched.
