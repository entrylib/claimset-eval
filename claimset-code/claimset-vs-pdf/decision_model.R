# claimset-vs-pdf: the decision model (TM24) for each hypothesis, from analysis.py's data.csv.
#
#   Rscript decision_model.R data.csv fits.json
#
# Per hypothesis: glmer(cbind(y, n - y) ~ x * configuration + a + paper + (1 + x | question) + (1 | answer),
# binomial), the answer intercept only when two judges' points are pooled (n of 4 or 2); the paper term only when
# the data hold more than one paper (the cross questions, which span all five, have none). If a fit fails (an
# error, an optimiser failure, or a Hessian that is not positive definite), the correlation of the question effects
# is dropped, then the question slope, then the answer intercept; a singular fit is kept. Delta = b1 + (1/M) sum of
# the M - 1 interactions, its SE from the covariance matrix, t = Delta / SE on (questions - 1) degrees of freedom,
# checked against a refit with sum-coded configurations, whose x coefficient is Delta. A fit has converged when its
# optimiser ended normally and its scaled gradient is below 0.001; a fit that has not is restarted once from its
# estimates (kept if its deviance is no higher). lme4's own messages are reported with it.
#
# Fallback, when the model fails at every structure (rare flags that some questions or cells never show, so that
# maximum likelihood has no finite estimate): a paired t-test decides. For each configuration and question, the
# claimset answer's rate (its points over n) minus the PDF answer's; their mean over configurations for each question;
# t = mean / (sd / sqrt(questions)) on (questions - 1) degrees of freedom, reported under the decision model's t so
# that the plan's rule reads it. Only if it rejects H0 at the plan's level (|t| above the one-sided critical value at
# 0.05/3), Firth's penalised logistic regression (brglm2) with the model's fixed effects, standard errors clustered by
# question (clubSandwich, CR2), gives the effect as an odds ratio: reported, not deciding.
#
# Writes the results as a JSON array in the form of a run's results.json.

suppressMessages({library(lme4); library(jsonlite)})

structures <- function(two) {
  s <- c("(1 + x | question)", "(1 + x || question)", "(1 | question)")
  if (two) c(paste(s, "+ (1 | answer)"), "(1 | question)") else s
}

failed <- function(fit) {
  if (inherits(fit, "error")) return(TRUE)
  if (fit@optinfo$conv$opt != 0) return(TRUE)
  h <- fit@optinfo$derivs$Hessian
  if (is.null(h)) h <- solve(as.matrix(vcov(fit)))
  ev <- tryCatch(eigen(h, symmetric = TRUE, only.values = TRUE)$values, error = function(e) -1)
  any(!is.finite(ev)) || min(ev) <= 0
}

# The scaled gradient (the Hessian's inverse times the gradient), the check lme4's documentation recommends
# (?convergence) over its default absolute one, which flags large models that have converged
scaled_gradient <- function(fit) {
  dv <- fit@optinfo$derivs
  if (is.null(dv)) return(NA)
  tryCatch(max(abs(solve(dv$Hessian, dv$gradient))), error = function(e) NA)
}

# The paper term, left out when the data hold one paper (the cross questions, which span all five)
papers <- function(dd) if (length(unique(dd$paper)) > 1) "paper +" else ""

fit_with <- function(dd, re, contrast) {
  dd$configuration <- factor(dd$configuration)
  contrasts(dd$configuration) <- contrast(nlevels(dd$configuration))
  f <- as.formula(paste("cbind(y, n - y) ~ x * configuration + a +", papers(dd), re))
  ctl <- glmerControl(optimizer = "bobyqa", optCtrl = list(maxfun = 2e5))
  fit <- tryCatch(glmer(f, data = dd, family = binomial, control = ctl), error = function(e) e)
  if (failed(fit) || isTRUE(scaled_gradient(fit) < 0.001)) return(fit)
  again <- tryCatch(update(fit, start = getME(fit, c("theta", "fixef"))), error = function(e) e)
  if (!failed(again) && deviance(again) <= deviance(fit) + 1e-6) again else fit
}

delta <- function(fit, m) {
  b <- fixef(fit); v <- as.matrix(vcov(fit))
  l <- setNames(numeric(length(b)), names(b))
  l["x"] <- 1
  l[grep("^x:configuration", names(b))] <- 1 / m
  c(est = sum(l * b), se = sqrt(drop(t(l) %*% v %*% l)))
}

row <- function(variable, value, h, ...) {
  c(list(variable = variable, value = value, conditions = c(list(hypothesis = h), list(...))))
}

# The paired t-test: per question, the mean over configurations of (claimset rate - PDF rate)
paired <- function(dd) {
  rate <- dd$y / dd$n
  pair <- paste(dd$configuration, dd$question, sep = "|")
  pc <- tapply(rate[dd$x == 1], pair[dd$x == 1], mean)
  pp <- tapply(rate[dd$x == 0], pair[dd$x == 0], mean)
  both <- intersect(names(pc), names(pp))
  dq <- tapply(pc[both] - pp[both], sub("^[^|]*\\|", "", both), mean)
  est <- mean(dq); se <- sd(dq) / sqrt(length(dq))
  tval <- if (se > 0) est / se else 0
  list(est = est, se = se, t = tval, df = length(dq) - 1, pairs = length(both))
}

# Firth's logistic regression with the decision model's fixed effects, standard errors clustered by question
firth <- function(dd, m) {
  dd$configuration <- factor(dd$configuration)
  fit <- glm(as.formula(paste("cbind(y, n - y) ~ x * configuration + a", if (nzchar(papers(dd))) "+ paper")),
             family = binomial, data = dd,
             method = brglm2::brglmFit)
  v <- as.matrix(clubSandwich::vcovCR(fit, cluster = dd$question, type = "CR2"))
  b <- coef(fit)
  l <- setNames(numeric(length(b)), names(b))
  l["x"] <- 1
  l[grep("^x:configuration", names(b))] <- 1 / m
  list(est = sum(l * b), se = sqrt(drop(t(l) %*% v %*% l)), converged = fit$converged)
}

fallback_results <- function(dd, h, m, df, last) {
  pt <- paired(dd)
  crit <- qt(1 - 0.05 / 3, pt$df)
  out <- list(
    row("t of the averaged claimset effect, decision model", pt$t, h, method = "paired t-test (fallback)"),
    c(row("averaged claimset effect, paired t-test", pt$est, h), list(unit = "difference in rate",
      uncertainty = list(list(kind = "se", value = pt$se)),
      interval = list(level = 0.95, lower = pt$est - qt(0.975, pt$df) * pt$se,
                      upper = pt$est + qt(0.975, pt$df) * pt$se, kind = "confidence"))),
    row("degrees of freedom of the test", pt$df, h),
    row("pairs in the paired t-test", pt$pairs, h),
    row("decision model fallback", 1, h, reason = "the model failed at every structure"),
    row("decision model converged", 0, h),
    row("decision model singular", if (inherits(last, "error")) 0 else as.integer(isSingular(last)), h),
    row("answers in the decision model", nrow(dd), h),
    row("judges pooled", dd$judges[1], h))
  if (abs(pt$t) > crit) {
    fr <- tryCatch(firth(dd, m), error = function(e) NULL)
    if (is.null(fr)) {
      out <- c(out, list(row("Firth logistic regression fitted", 0, h)))
    } else {
      ci <- fr$est + c(-1, 1) * qt(0.975, df) * fr$se
      out <- c(out, list(
        row("Firth logistic regression fitted", as.integer(fr$converged), h),
        c(row("averaged claimset effect, Firth logistic regression", fr$est, h), list(unit = "log odds ratio",
          uncertainty = list(list(kind = "se", value = fr$se)))),
        c(row("odds ratio of the averaged claimset effect, Firth logistic regression", exp(fr$est), h),
          list(interval = list(level = 0.95, lower = exp(ci[1]), upper = exp(ci[2]), kind = "confidence"))),
        row("t of the averaged claimset effect, Firth logistic regression (reported, not deciding)",
            fr$est / fr$se, h)))
    }
  }
  out
}

raw_results <- function(dd, h) {
  raw <- aggregate(cbind(y, n) ~ configuration + condition, dd, sum)
  raw$mean <- raw$y / raw$n
  out <- list()
  diffs <- c()
  for (cf in sort(unique(raw$configuration))) {
    mp <- raw$mean[raw$configuration == cf & raw$condition == "pdf"]
    mc <- raw$mean[raw$configuration == cf & raw$condition == "claimset"]
    diffs <- c(diffs, mc - mp)
    out <- c(out, list(
      row("raw mean", mp, h, configuration = cf, condition = "pdf"),
      row("raw mean", mc, h, configuration = cf, condition = "claimset"),
      row("raw difference, claimset minus pdf", mc - mp, h, configuration = cf)))
  }
  pdf_mean <- sum(dd$y[dd$x == 0]) / sum(dd$n[dd$x == 0])
  c(out, list(
    row("raw difference, claimset minus pdf, averaged over configurations", mean(diffs), h),
    row("raw mean with the pdf", pdf_mean, h)))
}

# The functions above are also used by explore.R, which sources this file with DECISION_MODEL_LIB set
if (!exists("DECISION_MODEL_LIB")) {
args <- commandArgs(TRUE)
d <- read.csv(args[1], stringsAsFactors = FALSE)
results <- list()
for (h in unique(d$hypothesis)) {
  dd <- d[d$hypothesis == h, ]
  dd$paper <- factor(dd$paper)
  two <- dd$judges[1] == 2
  m <- length(unique(dd$configuration))
  q <- length(unique(dd$question))
  df <- q - 1
  fit <- NULL
  for (re in structures(two)) {
    fit <- fit_with(dd, re, contr.treatment)
    if (!failed(fit)) break
  }
  if (failed(fit)) {
    results <- c(results, fallback_results(dd, h, m, df, fit), raw_results(dd, h))
    next
  }
  msgs <- fit@optinfo$conv$lme4$messages
  sg <- scaled_gradient(fit)
  est <- delta(fit, m)
  tval <- unname(est["est"] / est["se"])
  ci <- unname(est["est"] + c(-1, 1) * qt(0.975, df) * est["se"])
  sumfit <- fit_with(dd, re, contr.sum)
  sum_est <- if (failed(sumfit)) NA else unname(fixef(sumfit)["x"])
  agree <- !is.na(sum_est) && abs(sum_est - est["est"]) <= 0.05 * est["se"]
  nd1 <- dd; nd1$x <- 1; nd0 <- dd; nd0$x <- 0
  nd1$configuration <- factor(nd1$configuration); nd0$configuration <- factor(nd0$configuration)
  p1 <- mean(predict(fit, nd1, re.form = NA, type = "response"))
  p0 <- mean(predict(fit, nd0, re.form = NA, type = "response"))
  results <- c(results, list(
    row("t of the averaged claimset effect, decision model", tval, h),
    c(row("averaged claimset effect, decision model", unname(est["est"]), h), list(unit = "log odds ratio",
      uncertainty = list(list(kind = "se", value = unname(est["se"]))))),
    row("degrees of freedom of the test", df, h),
    c(row("odds ratio of the averaged claimset effect, decision model", exp(unname(est["est"])), h),
      list(interval = list(level = 0.95, lower = exp(ci[1]), upper = exp(ci[2]), kind = "confidence"))),
    row("averaged claimset effect, sum-coded refit", if (is.na(sum_est)) 0 else sum_est, h,
        refit = if (is.na(sum_est)) "failed" else "converged"),
    row("sum-coded refit agrees with the decision model", as.integer(agree), h),
    row("decision model random effects dropped", match(re, structures(two)) - 1, h, kept = re),
    row("decision model converged", as.integer(!is.na(sg) && sg < 0.001), h,
        lme4 = if (length(msgs)) paste(msgs, collapse = "; ") else "none"),
    row("decision model scaled gradient", if (is.na(sg)) -1 else sg, h),
    row("decision model singular", as.integer(isSingular(fit)), h),
    row("mean predicted, decision model", p0, h, condition = "pdf"),
    row("mean predicted, decision model", p1, h, condition = "claimset"),
    row("difference in mean predicted, claimset minus pdf, decision model", p1 - p0, h),
    row("answers in the decision model", nrow(dd), h),
    row("judges pooled", dd$judges[1], h)))
  results <- c(results, raw_results(dd, h))
}
writeLines(toJSON(results, auto_unbox = TRUE, digits = NA, pretty = TRUE), args[2])
}
