# Hints for future work (draft for the paper)

Draft of 2026-12-17. What the exploratory analyses suggest but cannot show. None is a finding: each comes from an analysis the plan did not decide on, most with uncorrected tests, several near the ceiling. Each is written as a question a later study could test. Lab identifiers point to the record on branch `claimset/claimset-vs-pdf`.

1. **The effect may depend on the paper.** The claimset effect differs between the five papers (likelihood-ratio χ² 11.8 on 4 df, p 0.019). It is largest for the forecast-monitoring paper (log odds ratio 2.91, 95% interval 0.54 to 5.29; RN60, NT47). *Future work:* more papers, from several fields and authors, to find which features of a paper or its claimset predict a gain.

2. **The claimset may help most on evidence questions.** Evidence questions are the only type well below the ceiling (0.77 with the PDF), and there the claimset scores 0.05 higher (t 1.10 on 19 df; RN62). *Future work:* harder questions about what supports a result and how strongly, where a claimset's links from claims to evidence should matter most.

3. **Apps with room may gain more.** The largest effect is Gemini Fast's (log odds ratio 1.29), the configuration with the lowest score with the PDF (0.893). ChatGPT Instant, just above the ceiling (0.903), comes next (0.98). Kimi Instant, also below the ceiling (0.897), gains less (0.57). Every 95% interval includes 0, and reasoning configurations gain no less than fast ones (reasoning minus fast 0.12, −0.49 to 0.74; RN60), so the hint is weak. *Future work:* smaller and local models, which have more room to improve and are cheaper to run at scale.

4. **The ceiling hides the question.** With the PDF, the apps already score 0.919 on answerable questions, never invent an answer to an absent question, and rarely overreach (NT43; limitations B1). *Future work:* harder questions, longer papers, or papers whose PDF is harder to read (scanned, tables as images, heavy mathematics).

5. **Web use may cause the claimset's overreach.** Every overreach point with the claimset falls in a chat where the app went to the web, in most cases to fetch the published paper. Without those chats, H12's t moves from 0 to −1.69 (RN50, NT42). *Future work:* the same comparison with web access off everywhere, and a study of what apps do when the file they are given lacks a detail.

6. **The apps' doubts may track their errors only with the PDF.** With the PDF, the answers an app named as least sure score 0.085 below its other answers (t −2.74). With the claimset they score 0.038 above them (t 3.89), a difference of 0.122 (Welch t 3.78; RN59, NT50). One reading: the claimset fixes the answers the app would have doubted, but the app keeps doubting them. *Future work:* how the format of a document affects a model's calibration about its own answers.

7. **Answers may be shorter with the claimset.** Claimset answers are 4.4 words shorter on average (t −2.36 on 99 df), and shorter in six of the eight configurations (RN62). *Future work:* tokens, time and cost per answer, measured through APIs that report them.

8. **Cross-paper reading may not gain, or may lose.** On the 13 questions that span the five papers, the estimate points against the claimset (log odds ratio −1.50, odds ratio 95% interval 0.02 to 2.29; RN61, NT48), though the raw difference is −0.007. *Future work:* enough cross-paper questions to test this, and how a model reads several claimsets at once.

9. **A judge that can tell the condition may grade it differently.** Fable could tell claimset answers from PDF answers, and its overreach flags differ slightly between the conditions when compared with Mistral, which could not (difference −0.020, t −2.14, uncorrected; RN51, NT44). Scores showed no gap. *Future work:* masking that removes the claimset's status markers and LaTeX from answers before grading, or judges given the answers in one normalised form.
