# Building Regulations evidence-quote audit

Prepared 16 December 2026 against the six PDFs in the local project corpus. Original files under the project eval folder were left unchanged. PDF page numbers are 1-based page indices.

## What was checked

- 25 answerable rows were audited against the source PDFs, including the nine previously reviewed rows and the remaining sixteen.
- 23 rows passed the exact-phrase text check on the cited page(s).
- 1 row is supported by a visually inspected diagram whose dimension labels are absent from extracted PDF text.
- 1 row has evidence in a diagram that was visually verified, while its PDF text layer corrupts words in the quoted phrase.
- 0 rows remain unresolved by either the exact-phrase check or visual review.
- The five refusal-test rows have no evidence quote because they do not assert an answer from the corpus.

The checker normalizes Unicode and whitespace, then requires every phrase separated by `||` in `evidence_quote` to appear on at least one listed PDF page. It reports a text-layer mismatch separately when visual inspection confirms a diagram phrase that extraction mangles. A quote match does not prove that a full question is unambiguous, that an answer is complete, or that a generated citation is grounded.

## Unresolved checker failures

No unresolved text-quote mismatches.

## Manually reviewed extraction cases

- Q6: PDF page 64, Diagram 5.1. The displayed diagram reads “fire resistance of E 30 S” and “fitted with a self-closing device”. The extracted text layer returns “fre resistance” and “ftted”, so the exact phrase check is marked VISUAL_TEXT_LAYER_MISMATCH rather than passed.
- Q20: PDF page 53, Diagram 18. The 1500mm × 2200mm dimensions were verified visually. The PDF text layer contains the diagram title but no dimension labels, so this is marked VISUAL_ONLY.

## Status and use

The original `eval/questions.csv` and saved result CSVs remain unchanged. The audited file is a proposed replacement benchmark. It has revised wording, expected answers and page references where the source audit found that necessary, plus evidence-quote fields and a recorded change log. Do not compare any future score against the old score without labelling the benchmark version. The old 52% and 64% remain results against the old key only.

This is an audit of the supplied corpus editions, not advice about which current Building Regulations apply to a live project. Before using this benchmark for a final score, resolve any checker failures and review the five refusal prompts separately.