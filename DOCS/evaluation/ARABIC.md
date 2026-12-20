# Arabic support

Decision D19 in the [decision log](../architecture/DECISIONS.md). An applicant switches the chat to Arabic with the **English | العربية** button. The answer, its warnings and the staff replies then arrive in Arabic.

## How it works

```
Arabic question → validate_input → translate_input → classify → (the same graph as English) → finalize → Arabic answer
```

1. **Translate in.** `translate_input` translates the question into English. The translation is accepted only if it has the same numbers as the original and is written in English. One retry; then the question is refused politely and nothing is guessed. The translated question goes through the injection filter again.
2. **Same graph.** Retrieval, the evaluator and the code checks (fee tables, score categories, deadlines) run on the English text, exactly as for an English question. The knowledge base is not translated or re-indexed.
3. **Translate out.** `finalize` translates the answer and the warnings into Modern Standard Arabic. The result is accepted only if it has the same numbers, names the same campuses, and is Arabic. Otherwise the English answer is shown with a warning in both languages.
4. **Staff.** Staff see the English question and draft, and the applicant's Arabic words under the question. What staff write is translated for the applicant (an Arabic reply is sent as written).
5. **Fixed replies** (out of scope, invalid input, a staff rejection) exist in Arabic as constants.

## Tests

`tests/test_arabic.py` (18 tests, scripted stand-in model): number comparison, language detection, retry then refusal, a changed number or campus is rejected, the full Arabic path and its step order, English questions untouched, hidden instructions refused, staff round trips (approve, edit, reject, clarify), and the API's `language` field.

## Check on the real model

`python -m scripts.check_arabic` runs the 16 questions in `data/evaluation/arabic.json` (Arabic versions of questions from `data/sample_queries.json`) through the real graph with `qwen3:8b`. A case passes when the route is right, the run pauses for staff exactly when it should, every expected number or fact appears in the answer, and an answered question is in Arabic.

| Run | Passed | What the failures were |
|---|---|---|
| 1 (first version) | 15 of 16 | The model dropped the sentence "I got 75%" when translating in. The number check caught it and the question was refused, as designed |
| 2 (after adding the campus check) | 13 of 16 | Three answers fell back to English because the model kept turning "Alamein" into "10th of October" and because the Arabic test was too strict for short answers full of Latin names (ABET) |
| 3 (after fixing the prompts and the test) | **16 of 16** | |

**Read this with care.** The prompts were changed after runs 1 and 2 using these same 16 questions, so run 3 is not a held-out result. The pass rule checks routes, numbers and the language, **not the quality of the Arabic**: no native speaker has read the answers. Some wording is awkward (for example "الرسوم (التطبيق)" for "application fee"). In run 3 the 16 questions took 6.9 s on average (median 7.8 s, longest 15.4 s); the 9 answered knowledge-base questions took 10.7 s on average. The English questions were not timed in the same run, so the extra time of translating is not measured separately. The saved run is in `results/arabic/`.

An unchecked problem we saw: with the English wording "Engineering College" instead of "Engineering", retrieval picked the Alamein dual-degree row and gave 5810 USD instead of 6260 USD. This is a property of the English pipeline (wording changes retrieval), which the translation prompt now avoids by writing "Engineering".

## Limits

- Only the answers, the warnings, staff messages and the texts around the composer are Arabic. Source titles, the tab names and the technical labels stay in English.
- The code checks protect numbers and campus names, not wording or meaning. A translation can be fluent and still slightly wrong in tone or in a detail that is not a number.
- The knowledge base stays English, translated from the two Arabic documents; the Arabic wording of an answer is therefore a second translation.
- Two or three extra model calls per Arabic question.
