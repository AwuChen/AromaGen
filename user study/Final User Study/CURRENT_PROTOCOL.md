# Final User Study — current protocol

Source: Awu/William methods paste, 2026-09-02. This is the paper's study-design source of truth.

Do not put admin tokens in this file.

## Claim this protocol supports

Association, not 1-to-1 indistinguishability, on a 50-descriptor / 12-cluster set. Compare AI+RAG, expert compose, and vanilla LLM (no RAG, no feedback). Feedback is one encouraged NL round in AI+RAG and Expert only. A separate n=5 free-form study is exploratory, not the accuracy eval.

## Expert elicitation

Three experts independently compose all 50 targets on the live 12-channel palette (taste researcher/barista; executive pastry chef; perfumer/shop manager). Not Study 2 fragrance interviews.

Vial + cartridge onboarding. Verbal weights summing to 100% control cartridge duration. Generate–compare–refine until further change is judged unlikely to help. Encouraged to converge within three rounds. 10-minute outdoor break every 50 minutes. 150 stored vectors (3×50).

Deployed Expert arm still plays `EXPERT_RATIOS` (highest-rated Round-1: 29/50 EE2, 16/50 EE1, 5/50 EE3) until you name which vector is “the selected composition.”

Live umami elicitation vials: equal volumes seaweed/fenugreek/garlic (Awu 2026-09-03). Cartridge catalog 40/40/20 is a different fact; do not “correct” the vial text.

## Comparative user study (3-AFC)

64 took part; 60 successful 12-trial sessions (not 20/20/20), $25, ~1 hour, two U.S. universities, IRB. Sequential recruitment, confirmed on `data_analysis_users/AromaGen Final User Study - Master Data - trials.csv` (rows named `Final Participant N`):

- **AI+RAG:** FP1–21 (17–21 Aug 2026). 20 complete. FP4 ended at 7 trials.
- **Expert:** FP22–42 (25–29 Aug, last session ends 12:02). 21 complete. When a ratio was logged it matches `EXPERT_RATIOS`; FP22–24, 35–36, 40–41 have empty ratio cells (logging gap, not a condition flip).
- **Vanilla AI:** FP43–64 (29 Aug 12:24–3 Sep). 19 complete. FP44 = 1 trial. FP48 and FP49 have no rows.

Do not reassign FP42 to Vanilla to force balance. Those 12 ratios match the expert table.

- **AI+RAG:** RAG LLM; retrieval bank updates during the study; one encouraged NL feedback round.
- **Expert:** frozen elicitation vector, then the same LLM feedback path.
- **Vanilla AI:** same LLM/prompt/temperature, no retrieval, **no** feedback stage.

12 trials, one target per cluster. Blindfolded. Physical sources in odorless paper cups. Smell the real target, try to name it, then hear the actual label; familiarity 1–7. 3-AFC: three unlabeled options (on-device target + two distractors: generated unrelated-cluster, physical unrelated-cluster), random order, 10 s ISI, confidence 1–7. Then similarity of physical vs generated (random order). Then feedback+resimilarity in AI+RAG and Expert only. Interview after 12.

Chance = 1/3. Planned mixed-effects as in `documentation/overleaf/main.tex`. Identification + refinement table is the 20/20/19 cut (708 trials; FP42 held out). Script: `data_analysis_users/prelim_2019_cut.py`. Feedback sheet: `data_analysis_users/AromaGen Final User Study - Master Data - feedback.csv`. One more Vanilla session planned.

## Exploratory free-form (n=5)

Prior AromaGen users; creative/smell-related backgrounds. Onboarding: last meal; memorable experience. Then 10 free requests, match-to-expectation 1–7, unbounded refinement (time reminder after 3). Fifth participant still to be recruited. Not a statistical accuracy test.

## Preliminary results (2026-09-03, 20/20/19 cut)

Source: `data_analysis_users/AromaGen Final User Study - Master Data - trials.csv`. Script: `prelim_2019_cut.py`.

- AI+RAG FP1–21 except FP4: **70.8%** (170/240)
- Expert FP22–41 (FP42 held out): **69.6%** (167/240)
- Vanilla complete 12-trial in FP43–64: **64.9%** (148/228)
- Overall **68.5%** (485/708). Wilson intervals overlap. No mixed-effects.

FP42 is 6/12. Putting it back gives Expert 68.7% (173/252), the 2026-09-02 number. Confidence ~4.3/7, familiarity ~4.6–4.9/7. $r$(confidence, correct)=0.22; $r$(familiarity, correct)=0.00.

Refinement (every kept trial has a feedback row):

- AI+RAG: 68% past round 0 (163/240). All-trial sim 4.09→4.65. Refined-only 3.50→4.32. Unrefined stay 5.35.
- Expert: 48% (115/240). 3.79→4.05. Refined-only 3.48→4.02. Unrefined stay 4.08.
- Vanilla: 0/228. Stays 3.79.

One more Vanilla session planned. Do not invent p-values. Mixed-effects not run.

## Citations

- Aleixandre, Prasetyawan, Nakamoto 2025 IEEE Access, DOI 10.1109/ACCESS.2025.3555273 (`aleixandreGenerativeDiffusion2025`).
- O’Hagan 2019 SHELF/RIO is **not** used in the 2026-09-02 elicitation procedure (independent 150 vectors). Do not cite it for this study unless Round 2 runs.
