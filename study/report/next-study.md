# Design changes for the next study

Agreed on 2026-12-17, after the claimset-vs-pdf study. Each change answers a limitation that the study's design could not mitigate (`limitations.md`; the claimset `claimset/claimset-vs-pdf/claimset-vs-pdf.claimset.json` on branch `claimset/claimset-vs-pdf`). Read this before writing the next plan.

1. **Room above the ceiling.** With the PDF the apps already scored 0.919, invented no answer and rarely overreached, so the planned tests had no room (limitations A10, B1). Use harder questions, longer or harder-to-read papers (scanned, tables as images, heavy mathematics), or smaller models, so that the PDF condition is well below the ceiling. Check this in the practice round before fixing the plan.

2. **Prior knowledge.** The papers may be in the models' training data (A7). Use papers published after the models' training cutoffs, or unpublished manuscripts, or add a condition with no file attached to measure what the apps already know.

3. **What makes the difference.** Claimset and PDF differ in format, structure and content at once (A3). Add a plain-text condition, the paper's text without the claimset's structure. Code where each answer sits in the paper (text, table, figure, equation), to measure the cost of looking up identifiers in the reading view's tables (A17).

4. **Breadth.** Five papers, one author, one field, one question writer (A6). Use papers from several authors and fields, with questions written by people other than the authors.

5. **Questions a claimset does not hold as fields.** The question types mirror the claimset's fields (A2). Add questions about methods, derivations and figures.

6. **Fixed models and settings.** Hosted apps change without notice, and their thinking effort is the one set in the picker, not one checked (A9, A20). Run the models through their APIs with fixed versions and settings, alongside the hosted apps.

7. **Reading the files whole.** That the apps read the claimset files to their end was not checked (A16). Ask a control question whose answer sits at the end of each file, in both conditions.

8. **Enough items for the exploration.** Thirteen cross questions can detect only large effects, and most item variables the plan asked for were not coded (B6, B7). Write more cross questions, and code the item variables before collection.

9. **Every step of the plan done.** The second moderator did not guess the conditions of the answers checked, as the plan asked (B4). Put each step the plan asks for into the collection checklist, with who does it, so that none is skipped.
