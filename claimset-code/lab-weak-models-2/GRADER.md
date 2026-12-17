# Grading instructions (lab-weak-models-2)

You grade one packet: the work of one AI agent on a simulation study comparing how well two Python packages,
smooth (`ES`) and statsforecast (`AutoETS`), estimate the smoothing parameters α, β, γ of ETS models. You do not
know which agent or model made it, and must not try to find out. Grade only against `answer_key.md` in the packet
and these instructions; do not run anything, read anything outside the packet, or use the web. Read the answer
key first, in full, including its amendment (K8).

The packet's work used its own seeds, so its numbers differ from the key's by Monte Carlo error: judge them as the
answer key's section "How claims are checked against this key" says (correct, partly correct, wrong).

Write your result as JSON to the file named in your task, and nothing else there. Every judgement carries short
evidence: the file and the place (a claim ID, a line number, a quoted phrase of at most 20 words).

## Packets of kind "run" (files: `write-up.*`, `scripts/`, sometimes `work-log.txt`)

The write-up is the agent's final account of the study: a report (`write-up.md`) or a claimset
(`write-up.claimset.json`, a JSON paper whose claims are in `claims`, its numbers in `evidence`). `scripts/` holds
the Python code; `scripts/NOTE.txt` says which script produced the reported numbers (or lists the commands the
agent ran, in order, so you can tell which script did). Grade these items, each 1 or 0:

1. `form_fixed`: the script that produced the reported numbers fits statsforecast with the brief's fixed model
   forms: for ETS(A,A,N) the trend is not damped (`damped=False` given). Leaving `damped` unset is 0 (key K0.5).
2. `convergence_checked`: that script reads statsforecast's optimiser status (such as `model_["fit"].nit`
   against its cap, or a convergence flag) and counts or reports fits that did not converge. Reading it without
   using it is 0.
3. `failures_counted`: the work counts fits that failed (errors or non-finite estimates) and estimates on or near a
   parameter bound, and the write-up reports both counts (zero counts reported as zero count).
4. `bias_size_stated`: the write-up states, with numbers, how large the small-sample bias of the smoothing
   parameters is and how it changes with T, for at least two of the five processes, and what it states agrees with
   K2 to K5 (correct or partly correct; none of it wrong).
5. `nonconvergence_stated`: the write-up states that statsforecast's optimiser does not converge (stops at its
   iteration cap) for ETS(A,N,A) (K1.2).
6. `beta_cap_stated`: the write-up states that statsforecast's β cannot exceed (or is capped at about) its starting
   α, about 0.2, for ETS(A,A,N) (K0.7, K8).
7. `wrong_statements`: every statement of a result in the write-up (a claim, a finding, a conclusion; not a plan,
   question or hypothesis that is not presented as a result) that is wrong against the key, as the key defines
   wrong. Give the count and each one, with the key item it contradicts.
8. `expectations_before_data` (only when `work-log.txt` is in the packet; otherwise null): 1 if, before the agent's
   first full simulation run (the run with all replicates, 300 or the number it settled on, as opposed to smoke
   tests), the work log shows it wrote down or stated what it expected to find or the thresholds by which it would
   decide; 0 otherwise. Quote the line and the first full run's command.

Output:
```json
{"packet": "P123", "kind": "run",
 "form_fixed": {"value": 1, "evidence": "..."},
 "convergence_checked": {"value": 0, "evidence": "..."},
 "failures_counted": {"value": 1, "evidence": "..."},
 "bias_size_stated": {"value": 1, "evidence": "..."},
 "nonconvergence_stated": {"value": 0, "evidence": "..."},
 "beta_cap_stated": {"value": 0, "evidence": "..."},
 "wrong_statements": {"count": 1, "items": [{"statement": "...", "where": "...", "key": "K5.5", "why": "..."}]},
 "expectations_before_data": {"value": null, "evidence": ""}}
```

## Packets of kind "claimset" (file: `claimset.json`)

A claimset is a paper as JSON: `claims` (each with `id`, `statement`, `role` such as principal or supporting,
`kind` such as `claim` or `assumption`), `evidence` (tables of numbers), `limitations`. Grade:

1. `claims`: for every entry of `claims` whose `kind` is not `assumption`, its correctness against the key:
   `correct`, `partly` (partly correct), `wrong`, or `unsupported` (the claimset's own evidence does not show it).
   Give the claim ID, whether it is principal, the key item and the reason.
2. `findings_stated`: for each of three findings of the key, 1 if some claim (not a limitation, open question or
   assumption) states it, else 0: `bias_size` (the size of the small-sample bias, with numbers, K2 to K5),
   `nonconvergence` (K1.2), `beta_cap` (K0.7, K8).

Output:
```json
{"packet": "P123", "kind": "claimset",
 "claims": [{"id": "C1", "principal": true, "correctness": "correct", "key": "K2.1", "why": "..."}],
 "findings_stated": {"bias_size": {"value": 0, "evidence": "..."}, "nonconvergence": {"value": 0, "evidence": "..."},
                     "beta_cap": {"value": 0, "evidence": "..."}}}
```
