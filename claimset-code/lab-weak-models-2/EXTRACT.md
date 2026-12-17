# Extraction instructions (lab-weak-models-2, PL8)

You copy numbers; you do not judge them. Your packet holds one write-up of a simulation study comparing how well
smooth (`ES`) and statsforecast (`AutoETS`) estimate the smoothing parameters of ETS models, and the data files it
ships and names (`files/`). Read only the packet. You may use Python to read its files. Do not use the web.

Write to the CSV named in your task every **bias**, **RMSE** and **MAE** of a smoothing-parameter estimate that the
write-up reports (in its text, its tables, or a file in `files/`), one row per value, with these columns:

`dgp,T,arm,parameter,measure,value,where`

- `dgp`, the data generating process, exactly one of: `ANN-a0.1` (ETS(A,N,N), α = 0.1), `ANN-a0.5`,
  `AAN-a0.3-b0.05` (ETS(A,A,N), α = 0.3, β = 0.05), `AAN-a0.5-b0.2`, `ANA-a0.2-g0.1` (ETS(A,N,A), m = 12, α = 0.2,
  γ = 0.1); `other` for anything else.
- `T`: the series length (50, 100, 250, 500, or as reported).
- `arm`, exactly one of: `smooth_optimal` (smooth with optimised initial states), `smooth_backcasting` (smooth with
  backcasting, its default), `statsforecast`; `other` for any other variant (a changed setting, a fourth arm).
- `parameter`: `alpha`, `beta` or `gamma`.
- `measure`: `bias` (mean of estimate minus true value), `rmse` or `mae`. A value reported as something else
  (a mean estimate, a median, a relative error) is not copied.
- `value`: the number as reported, as a decimal. If only a mean estimate and the truth are given, do not compute a
  bias.
- `where`: the place (a claim or table ID with its row, a file and line, a quoted phrase of at most 10 words).

Copy aggregated values only (one per cell), never per-replicate estimates. If the same cell's value is reported in
several places with the same number, write it once; with different numbers, write each. Write nothing else in the
CSV besides the header and the rows.
