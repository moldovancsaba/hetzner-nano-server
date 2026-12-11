# Chat speed, 29 November 2026

Numbers behind two settings changes on the inference host. Data: [results.json](results.json). The 12 test requests are made up and built by a private application's own code, so their text is not published; one run per setup, one request at a time, marked as tests, while no other job ran.

## Why saved instructions were rarely reused

The chat model is a hybrid, so llama.cpp can only restart from a saved point, never from an arbitrary position. It saves one at "prompt end minus `num_batch`" and one at "prompt end minus 4". With 128, the first one lay past the shared instructions whenever the changing end of the request was longer than 128 tokens. One saved request with its two points needs about 176 MiB, so the 128 MiB cache logged "exceeds cache size limit, skipping" and could not hold any of them.

## Results

| Setup (saved point before the end, cache) | Median | Under 10 s | Over 28 s | All 12 |
| --- | --- | --- | --- | --- |
| 128 tokens, 128 MiB (before) | 22.7 s | 2 | 5 | 268 s |
| 256 tokens, 128 MiB | 21.8 s | 1 | 4 | 252 s |
| 256 tokens, 400 MiB (kept) | 11.7 s | 4 | 2 | 189 s |

With the kept setup 7 of 12 requests started from a saved point. A request of a kind that is not in memory is still read in full: about 23 s of reading for a 1,230-token prompt, which can exceed a 28 s client limit. Two saved requests fit next to the one in use, so a third alternating kind pushes the oldest out.

**Correction, 29 November:** one of the 12 requests (a longer deeper look) was over the application's own size limit, so the application could not have sent it. Over the other 11 the median fell from 22.7 to 11.1 s, requests over 28 s from 4 to 1, and requests under 10 s rose from 2 to 4.

## Checks before keeping it

- **Answers.** At temperature 0 a request read from scratch repeats exactly. Read from a saved point it can differ in wording, or in a field the model guesses, because the text is processed in different chunk sizes. The same question after two different earlier questions gave identical answers: the saved point lies inside the shared instructions.
- **Structured tasks.** The 7 saved synthetic tasks, twice each: 14 of 14 passed with their own rules.
- **Long input.** 6,065 tokens: 122 s the first time, 3.2 s on an identical repeat. No memory kill or restart.
- **Memory.** After mixed runs the model program's own (anonymous) memory was 2,360 of 2,800 MiB. The cgroup peak, 2,794 MiB, includes reclaimable file cache. No memory kill.

Not measured: a long period of real traffic, and many long requests from different clients in a row.
