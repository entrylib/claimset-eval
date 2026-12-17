# claimset-vs-pdf: the claimset's figures, drawn from the recorded results of runs RN47 (planned analysis), RN48, RN52 and RN50 (its checks), RN60
# (exploration of the score effect) and RN62 (question type, answer length).
#
#   Rscript figures.R RUNS_DIR [OUT_DIR]
#
# OUT_DIR defaults to $CLAIMSET_RUN_DIR, the directory of the lab run that draws them.
# Writes averaged-effect.png, score-by-configuration.png, effect-by-configuration.png, effect-by-paper.png, score-by-question-type.png
# and answer-length.png. Base graphics; jsonlite reads the results' conditions.
suppressMessages(library(jsonlite))
args <- commandArgs(TRUE)
runs <- args[1]; out <- if (length(args) > 1) args[2] else Sys.getenv("CLAIMSET_RUN_DIR")
stopifnot(nzchar(out))
dir.create(out, showWarnings = FALSE, recursive = TRUE)

results <- function(run) {
  r <- read.csv(file.path(runs, run, "results.csv"), stringsAsFactors = FALSE)
  r$cond <- lapply(r$conditions, fromJSON)
  r
}
pick <- function(r, variable, ...) {
  want <- list(...)
  ok <- r$variable == variable & vapply(r$cond, function(c) all(vapply(names(want), function(k)
    identical(as.character(c[[k]]), as.character(want[[k]])), TRUE)), TRUE)
  stopifnot(sum(ok) == 1)
  r[ok, ][1, ]
}
value <- function(row) as.numeric(row$value)
ci <- function(row) { i <- fromJSON(row$interval); c(i$lower, i$upper) }
se <- function(row) fromJSON(row$uncertainty)$value[1]

CONFIGS <- c("chatgpt-fast", "chatgpt-reasoning", "gemini-fast", "grok-fast", "grok-reasoning", "kimi-fast",
             "kimi-reasoning", "qwen-fast")
NAMES <- c("ChatGPT Instant", "ChatGPT Thinking", "Gemini Fast", "Grok Fast", "Grok Expert", "Kimi Instant",
           "Kimi Thinking", "Qwen Fast")
PDF <- "grey45"; CS <- "#2166ac"
png1 <- function(name, h = 4.2, left = 9.5) {
  png(file.path(out, name), width = 7.5, height = h, units = "in", res = 200)
  par(mar = c(4.2, left, 2.2, 1), las = 1, cex = 0.9)
}
legend2 <- function(where = "bottomright")
  legend(where, c("PDF", "claimset"), pch = c(1, 19), pt.cex = c(1.5, 1), col = c(PDF, CS), bty = "n")

# 1. Score by configuration, PDF and claimset (C1)
r47 <- results("RN47")
s <- t(sapply(CONFIGS, function(m) c(
  value(pick(r47, "raw mean", hypothesis = "H10", configuration = m, condition = "pdf")),
  value(pick(r47, "raw mean", hypothesis = "H10", configuration = m, condition = "claimset")))))
png1("score-by-configuration.png")
y <- rev(seq_along(CONFIGS))
plot(NA, xlim = c(0.85, 1), ylim = c(0.5, length(y) + 0.5), yaxt = "n", xlab = "Mean score, answerable questions",
     ylab = "", main = "Score with the PDF and with the claimset, by configuration")
axis(2, y, NAMES, tick = FALSE)
abline(v = 0.9, lty = 3)
text(0.9, length(y) + 0.45, "ceiling rule, 0.9", pos = 4, cex = 0.8)
segments(s[, 1], y, s[, 2], y, col = "grey70")
points(s[, 2], y, pch = 19, col = CS); points(s[, 1], y, pch = 1, col = PDF, cex = 1.5)
legend2()
invisible(dev.off())

# 2. Each configuration's own claimset effect (C11)
r60 <- results("RN60")
forest <- function(name, title, labels, rows, xlab, left = 9.5) {
  est <- sapply(rows, value); lim <- t(sapply(rows, ci))
  png1(name, h = 0.45 * length(rows) + 1.6, left = left)
  y <- rev(seq_along(rows))
  plot(est, y, xlim = range(lim, 0), ylim = c(0.5, length(y) + 0.5), yaxt = "n", pch = 19, col = CS,
       xlab = xlab, ylab = "", main = title)
  axis(2, y, labels, tick = FALSE)
  abline(v = 0, lty = 3)
  segments(lim[, 1], y, lim[, 2], y, col = CS)
  invisible(dev.off())
}
forest("effect-by-configuration.png", "Claimset effect on the score, by configuration", NAMES,
       lapply(CONFIGS, function(m) pick(r60, "claimset effect of the configuration", configuration = m)),
       "Log odds ratio, claimset against PDF, with 95% confidence interval")

# 3. The claimset effect by paper (C13)
PAPERS <- c("doi-10-1002-nav-22074", "doi-10-1016-j-ejor-2022-04-040", "doi-10-1093-imaman-dpad028",
            "doi-10-1111-jtsa-12843", "doi-10-1007-s00180-023-01377-x")
PNAMES <- c("Complex exponential smoothing", "Vector exponential smoothing", "Staying positive", "Grundy et al.",
            "Multi-step estimators")
forest("effect-by-paper.png", "Claimset effect on the score, by paper", PNAMES,
       lapply(PAPERS, function(p) pick(r60, "averaged claimset effect at the level", term = "paper", level = p)),
       "Log odds ratio, claimset against PDF, with 95% confidence interval", left = 14)

# 4. Score by question type (C15)
r62 <- results("RN62")
TYPES <- c("lookup", "scope", "evidence", "absent")
q <- t(sapply(TYPES, function(k) c(
  value(pick(r62, "mean score", condition = "pdf", `question type` = k)),
  value(pick(r62, "mean score", condition = "claimset", `question type` = k)))))
png1("score-by-question-type.png", h = 3.4)
y <- rev(seq_along(TYPES))
plot(NA, xlim = c(0.75, 1), ylim = c(0.5, length(y) + 0.5), yaxt = "n", xlab = "Mean score", ylab = "",
     main = "Score with the PDF and with the claimset, by question type")
axis(2, y, c("lookup", "scope", "evidence", "absent"), tick = FALSE)
segments(q[, 1], y, q[, 2], y, col = "grey70")
points(q[, 2], y, pch = 19, col = CS); points(q[, 1], y, pch = 1, col = PDF, cex = 1.5)
legend2("bottomleft")
invisible(dev.off())

# 5. Answer length, claimset minus PDF, by configuration (C16)
v <- "answer length, claimset minus pdf, averaged over questions"
rows <- c(lapply(CONFIGS, function(m) pick(r62, v, configuration = m)), list(pick(r62, v, configurations = "all")))
d <- sapply(rows, value); h <- qt(0.975, 99) * sapply(rows, se)
png1("answer-length.png", h = 4.4)
y <- rev(seq_along(rows))
plot(d, y, xlim = range(d - h, d + h, 0), ylim = c(0.5, length(y) + 0.5), yaxt = "n", pch = c(rep(19, 8), 15),
     col = CS, xlab = "Words, claimset minus PDF, with 95% interval over the 100 questions", ylab = "",
     main = "Answer length with the claimset against the PDF")
axis(2, y, c(NAMES, "All configurations"), tick = FALSE)
abline(v = 0, lty = 3)
segments(d - h, y, d + h, y, col = CS)
invisible(dev.off())

# 6. The averaged claimset effect, in the planned analysis and in its checks
OR <- "odds ratio of the averaged claimset effect, decision model"
rows <- lapply(c("RN47", "RN48", "RN52", "RN50"), function(run) pick(results(run), OR, hypothesis = "H10"))
est <- sapply(rows, value); lim <- t(sapply(rows, ci))
png1("averaged-effect.png", h = 3.2, left = 13)
y <- rev(seq_along(rows))
plot(est, y, log = "x", xlim = range(lim, 1), ylim = c(0.2, length(y) + 0.5), yaxt = "n", pch = 19,
     col = c(CS, rep("grey45", 3)), cex = c(1.4, 1, 1, 1),
     xlab = "Odds ratio, claimset against PDF, with 95% confidence interval (log scale)",
     ylab = "", main = "Averaged claimset effect on the score")
axis(2, y, c("Both judges (planned analysis)", "Mistral judge alone", "Fable judge alone", "Without web use"),
     tick = FALSE)
abline(v = 1, lty = 3)
segments(lim[, 1], y, lim[, 2], y, col = c(CS, rep("grey45", 3)), lwd = c(2, 1, 1, 1))
mtext("favours the PDF", side = 1, line = -1.2, at = 0.93, adj = 1, cex = 0.75)
mtext("favours the claimset", side = 1, line = -1.2, at = 1.07, adj = 0, cex = 0.75)
invisible(dev.off())
