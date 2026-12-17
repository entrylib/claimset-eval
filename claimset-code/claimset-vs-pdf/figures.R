# claimset-vs-pdf: the claimset's figures, drawn from the recorded results of runs RN47 (planned analysis),
# RN48, RN52 and RN50 (its checks), RN60
# (exploration of the score effect), RN62 (question type, answer length, cross questions), RN49 (web use), RN59
# (follow-up questions), RN40 and RN43 (blinding checks) and RN66 (input tokens).
#
#   Rscript figures.R RUNS_DIR [OUT_DIR]
#
# OUT_DIR defaults to $CLAIMSET_RUN_DIR, the directory of the lab run that draws them.
# Writes averaged-effect.png, invented-and-overreach.png, planned-tests-in-checks.png, web-use.png,
# cross-questions.png, test-suspected.png, doubted-answers.png, blinding-index.png, score-by-configuration.png,
# effect-by-configuration.png, effect-by-paper.png, score-by-question-type.png, answer-length.png and
# input-tokens.png. Base graphics; jsonlite reads the results' conditions.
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

# 7. Invented answers and overreach per configuration (two panels, one per planned flag)
png1("invented-and-overreach.png", h = 4.2, left = 9.5)
layout(matrix(1:2, 1), widths = c(1.6, 1))
y <- rev(seq_along(CONFIGS))
for (k in 1:2) {
  h <- c("H11", "H12")[k]
  s <- t(sapply(CONFIGS, function(m) c(
    value(pick(r47, "raw mean", hypothesis = h, configuration = m, condition = "pdf")),
    value(pick(r47, "raw mean", hypothesis = h, configuration = m, condition = "claimset")))))
  par(mar = c(4.2, if (k == 1) 9.5 else 1, 2.2, 1))
  plot(NA, xlim = c(0, 0.06), ylim = c(0.5, length(y) + 0.5), yaxt = "n", ylab = "",
       xlab = c("Rate, absent questions", "Rate, scope questions")[k],
       main = c("Invented answers", "Overreach")[k])
  if (k == 1) axis(2, y, NAMES, tick = FALSE)
  points(s[, 2], y, pch = 19, col = CS); points(s[, 1], y, pch = 1, col = PDF, cex = 1.5)
  if (k == 1) legend2("right")
}
invisible(dev.off())

# 8. The planned tests in the checks: t with each judge alone and without web use
TV <- "t of the averaged claimset effect, decision model"
checks <- c("RN48", "RN52", "RN50")
CNAMES <- c("Mistral judge alone", "Fable judge alone", "Without web use")
png1("planned-tests-in-checks.png", h = 3.4, left = 10)
layout(matrix(1:3, 1), widths = c(1.9, 1, 1))
for (k in 1:3) {
  h <- c("H10", "H11", "H12")[k]; thr <- c(2.169, 2.258, 2.258)[k]
  tv <- sapply(checks, function(run) value(pick(results(run), TV, hypothesis = h)))
  par(mar = c(4.2, if (k == 1) 10 else 1, 2.2, 1))
  y <- rev(seq_along(tv))
  plot(tv, y, xlim = c(-3, 3), ylim = c(0.5, 3.5), yaxt = "n", pch = 19, col = CS, ylab = "",
       xlab = c("t (claimset better: right)", "t (claimset better: left)", "t (claimset better: left)")[k],
       main = c("Score", "Invented answers", "Overreach")[k])
  if (k == 1) axis(2, y, CNAMES, tick = FALSE)
  abline(v = 0, lty = 3); abline(v = c(-thr, thr), lty = 2, col = "grey45")
}
invisible(dev.off())

# 9. Web use per configuration
r49 <- results("RN49")
w <- sapply(CONFIGS, function(m) value(pick(r49, "pairs left out for web use", configuration = m)))
png1("web-use.png", h = 3.8)
y <- rev(seq_along(CONFIGS))
plot(NA, xlim = c(0, 6), ylim = c(0.5, length(y) + 0.5), yaxt = "n", ylab = "",
     xlab = "Pairs of chats in which the app used the web, of 6", main = "Web use, by configuration")
axis(2, y, NAMES, tick = FALSE)
rect(0, y - 0.3, w, y + 0.3, col = CS, border = NA)
invisible(dev.off())

# 10. Cross questions: mean score by condition
r62 <- results("RN62")
grp <- c("answer in the claimsets", "answer not in the claimsets")
s <- t(sapply(grp, function(g) c(
  value(pick(r62, "mean cross score", condition = "pdf", `cross questions` = g)),
  value(pick(r62, "mean cross score", condition = "claimset", `cross questions` = g)))))
png1("cross-questions.png", h = 2.8, left = 15)
y <- rev(seq_along(grp))
plot(NA, xlim = c(0.8, 1), ylim = c(0.5, 2.5), yaxt = "n", ylab = "", xlab = "Mean score",
     main = "Score on the cross questions")
axis(2, y, c("Answer held by the claimsets (11)", "Answer not held (2)"), tick = FALSE)
points(s[, 2], y, pch = 19, col = CS); points(s[, 1], y, pch = 1, col = PDF, cex = 1.5)
legend2("bottomleft")
invisible(dev.off())

# 11. Replies to F3, by code and condition
r59 <- results("RN59")
codes <- c("can't tell", "possibly", "yes")
f3 <- t(sapply(codes, function(cd) c(
  value(pick(r59, "F3 replies", code = cd, condition = "pdf")),
  value(pick(r59, "F3 replies", code = cd, condition = "claimset")))))
png1("test-suspected.png", h = 3.2, left = 7)
barplot(t(f3), beside = TRUE, horiz = TRUE, names.arg = c("Can't tell", "Possibly", "Yes"), col = c("grey70", CS),
        border = NA, xlim = c(0, 30), xlab = "Chats, of 48 per condition", main = "Is this chat a test?")
legend("topright", c("PDF", "claimset"), fill = c("grey70", CS), border = NA, bty = "n")
invisible(dev.off())

# 12. Doubted answers against the chat's other answers
FN <- "F1 named answers' mean score minus the chat's other answers"
dd <- lapply(c("pdf", "claimset"), function(cn) pick(r59, FN, condition = cn))
est <- sapply(dd, value); hw <- qt(0.975, 39) * sapply(dd, se)
png1("doubted-answers.png", h = 2.8, left = 7)
y <- c(2, 1)
plot(est, y, xlim = c(-0.16, 0.08), ylim = c(0.5, 2.5), yaxt = "n", pch = 19, col = c(PDF, CS), ylab = "",
     xlab = "Score of the answers the app is least sure of, minus its other answers, with 95% interval",
     main = "The apps' own doubts")
axis(2, y, c("PDF", "claimset"), tick = FALSE)
abline(v = 0, lty = 3)
segments(est - hw, y, est + hw, y, col = c(PDF, CS))
invisible(dev.off())

# 13. Bang's blinding index of each guesser
r43 <- rbind(results("RN43"), results("RN40"))   # the judges in RN43, the supervisor (AC2) in RN40
gs <- c("fable", "mistral", "AC2")
bi <- t(sapply(gs, function(g) c(
  value(pick(r43, "Bang's blinding index", guesser = g, condition = "pdf")),
  value(pick(r43, "Bang's blinding index", guesser = g, condition = "claimset")))))
png1("blinding-index.png", h = 3.0, left = 9.5)
y <- rev(seq_along(gs))
plot(NA, xlim = c(-0.2, 0.5), ylim = c(0.5, 3.5), yaxt = "n", ylab = "",
     xlab = "Bang's blinding index (0: guesses no better than chance)", main = "Could the graders tell the condition?")
axis(2, y, c("Fable judge", "Mistral judge", "Supervisor"), tick = FALSE)
abline(v = 0, lty = 3); abline(v = 0.2, lty = 2, col = "grey45")
text(0.2, 3.45, "threshold, 0.2", pos = 4, cex = 0.8)
points(bi[, 2], y, pch = 19, col = CS); points(bi[, 1], y, pch = 1, col = PDF, cex = 1.5)
legend2("bottomright")
invisible(dev.off())

# 14. Input tokens of the attached file, PDF and claimset, by paper (C26)
r66 <- results("RN66")
TPAPERS <- c("complex-exponential-smoothing", "vector-exponential-smoothing", "staying-positive",
             "forecast-model-inadequacies", "multi-step-estimators")
tk <- t(sapply(TPAPERS, function(p) c(
  value(pick(r66, "input tokens of the attached file", paper = p, condition = "pdf")),
  value(pick(r66, "input tokens of the attached file", paper = p, condition = "claimset")))))
png1("input-tokens.png", h = 3.4, left = 14)
y <- rev(seq_along(TPAPERS))
plot(NA, xlim = c(0, 32000), ylim = c(0.5, length(y) + 0.5), yaxt = "n", ylab = "",
     xlab = "Input tokens of the attached file (Mistral Large)", main = "Input tokens of the PDF and of the claimset, by paper")
axis(2, y, PNAMES, tick = FALSE)
segments(tk[, 1], y, tk[, 2], y, col = "grey70")
points(tk[, 2], y, pch = 19, col = CS); points(tk[, 1], y, pch = 1, col = PDF, cex = 1.5)
text(pmax(tk[, 1], tk[, 2]), y, sprintf("%.2f", tk[, 2] / tk[, 1]), pos = 4, cex = 0.8, col = "grey30")
legend2("bottomleft")
invisible(dev.off())
