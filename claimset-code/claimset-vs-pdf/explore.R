# claimset-vs-pdf: the analyses of the score that the plan lists as not decided (exploration), from analysis.py
# explore's explore.csv (one row per judge and answer to an answerable question).
#
#   Rscript explore.R explore.csv results.json
#
# Each starts from the decision model of H1 (decision_model.R: binomial, both judges' points pooled per answer,
# x * configuration + a + paper, random question intercept and slope and answer intercept, dropped in the same order
# when a fit fails), and reports its estimates with t on (questions - 1) degrees of freedom unless said otherwise:
#   - the ordinal model: a cumulative logit model of each judge's score (0, 1/2, 1) with the same terms (ordinal::clmm),
#     its averaged claimset effect;
#   - configurations as random effects with provider: x + a + paper, with random intercepts and claimset slopes for
#     provider, configuration and question, and the answer intercept; the claimset effect's t on 3 degrees of freedom
#     (as planned);
#   - each configuration's own claimset effect (b1 plus its interaction) with its interval, and its mean score with
#     the PDF, at the ceiling above 0.9;
#   - fast against reasoning: the mean effect of the reasoning configurations minus that of the fast ones of the same
#     providers, and of all of them;
#   - interactions of x with paper, question type (lookup, evidence, scope), the number of claims the reference answer
#     rests on, and the position in the chat: each added to the decision model with its main effect, a likelihood
#     ratio test of the interaction alone (the model with the main effect against the same with the interaction),
#     and the claimset effect at each level or per unit.
#
# Writes the results as a JSON array in the form of a run's results.json.

DECISION_MODEL_LIB <- TRUE
local({
  here <- dirname(sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE)))
  source(file.path(here, "decision_model.R"))
})
suppressMessages(library(ordinal))

args <- commandArgs(TRUE)
e <- read.csv(args[1], stringsAsFactors = FALSE)
h <- e$hypothesis[1]
q <- length(unique(e$question))
df <- q - 1

# Per answer, both judges' points pooled, as in the decision model
pts <- aggregate(cbind(y = 2 * score, n = 2) ~ answer + configuration + provider + tier + condition + x + paper +
                   question + qtype + claims + a, e, sum)
pts$paper <- factor(pts$paper)
pts$configuration <- factor(pts$configuration)
m <- nlevels(pts$configuration)

est_row <- function(name, est, se, dfree, ...) {
  ci <- est + c(-1, 1) * qt(0.975, dfree) * se
  list(c(row(name, est, h, ...), list(unit = "log odds ratio", uncertainty = list(list(kind = "se", value = se)),
                                     interval = list(level = 0.95, lower = ci[1], upper = ci[2],
                                                     kind = "confidence"))),
       row(paste("t of", name), est / se, h, df = as.character(dfree), ...))
}

fit_first <- function(make) {
  for (re in structures(TRUE)) {
    fit <- make(re)
    if (!failed(fit)) return(list(fit = fit, re = re))
  }
  list(fit = fit, re = NA)
}

glmer_with <- function(dd, fixed, re) {
  ctl <- glmerControl(optimizer = "bobyqa", optCtrl = list(maxfun = 2e5))
  tryCatch(glmer(as.formula(paste("cbind(y, n - y) ~", fixed, "+", re)), data = dd, family = binomial,
                 control = ctl), error = function(err) err)
}

diag_rows <- function(fit, re, what) {
  sg <- scaled_gradient(fit)
  list(row("model converged", as.integer(!is.na(sg) && sg < 0.001), h, model = what, kept = re),
       row("model singular", as.integer(isSingular(fit)), h, model = what))
}

results <- list()

# The decision model, refitted: each configuration's effect, fast against reasoning
base <- fit_first(function(re) fit_with(pts, re, contr.treatment))
fit <- base$fit
b <- fixef(fit); v <- as.matrix(vcov(fit))
levels_cf <- levels(pts$configuration)
effect_l <- function(cf) {
  l <- setNames(numeric(length(b)), names(b))
  l["x"] <- 1
  # fit_with sets contr.treatment(M), which names the terms by the level's number
  nm <- paste0("x:configuration", match(cf, levels_cf))
  if (nm %in% names(l)) l[nm] <- 1
  l
}
lin <- function(l) c(est = sum(l * b), se = sqrt(drop(t(l) %*% v %*% l)))
results <- c(results, diag_rows(fit, base$re, "decision model"))
for (cf in levels_cf) {
  r <- lin(effect_l(cf))
  pdf_mean <- with(pts[pts$configuration == cf & pts$x == 0, ], sum(y) / sum(n))
  results <- c(results, est_row("claimset effect of the configuration", r[["est"]], r[["se"]], df,
                                configuration = cf),
               list(row("mean score with the pdf", pdf_mean, h, configuration = cf,
                        ceiling = if (pdf_mean > 0.9) "at the ceiling" else "below the ceiling")))
}
tier <- tapply(pts$tier, pts$configuration, `[`, 1)
provider <- tapply(pts$provider, pts$configuration, `[`, 1)
both <- intersect(provider[tier == "fast"], provider[tier == "reasoning"])
contrast <- function(reasoning, fast) {
  Reduce(`+`, lapply(reasoning, effect_l)) / length(reasoning) - Reduce(`+`, lapply(fast, effect_l)) / length(fast)
}
r <- lin(contrast(names(tier)[tier == "reasoning" & provider %in% both], names(tier)[tier == "fast" & provider %in% both]))
results <- c(results, est_row("claimset effect, reasoning minus fast", r[["est"]], r[["se"]], df,
                              configurations = paste("providers with both:", paste(sort(both), collapse = ", "))))
r <- lin(contrast(names(tier)[tier == "reasoning"], names(tier)[tier == "fast"]))
results <- c(results, est_row("claimset effect, reasoning minus fast", r[["est"]], r[["se"]], df,
                              configurations = "all"))

# Interactions with paper and the item variables, each added to the decision model
fixed0 <- "x * configuration + a + paper"
for (term in c("paper", "qtype", "claims", "a")) {
  # the test compares the model with the term's main effect (the decision model's own, for paper and position)
  # against the same model with the interaction: it tests the interaction alone
  main <- if (term %in% c("paper", "a")) fixed0 else paste(fixed0, "+", term)
  f0 <- if (term %in% c("paper", "a")) fit else glmer_with(pts, main, base$re)
  f1 <- glmer_with(pts, paste0(main, " + x:", term), base$re)
  if (failed(f0) || failed(f1)) {
    results <- c(results, list(row("interaction model fitted", 0, h, term = term)))
    next
  }
  lr <- anova(f0, f1)
  results <- c(results, list(
    row("interaction model fitted", 1, h, term = term),
    row("likelihood ratio chi-square of the interaction", lr$Chisq[2], h, term = term,
        df = as.character(lr$Df[2])),
    row("p of the interaction (likelihood ratio test)", lr[["Pr(>Chisq)"]][2], h, term = term)))
  b1 <- fixef(f1); v1 <- as.matrix(vcov(f1))
  avg <- setNames(numeric(length(b1)), names(b1))
  avg["x"] <- 1
  avg[grep("^x:configuration", names(b1))] <- 1 / m
  if (term %in% c("claims", "a")) {
    nm <- paste0("x:", term)
    results <- c(results, est_row("change in the claimset effect per unit", b1[[nm]], sqrt(v1[nm, nm]), df,
                                  term = term))
  } else {
    lv <- if (term == "paper") levels(pts$paper) else sort(unique(pts$qtype))
    for (k in lv) {
      l <- avg
      nm <- paste0("x:", term, k)
      if (nm %in% names(l)) l[nm] <- 1
      results <- c(results, est_row("averaged claimset effect at the level", sum(l * b1),
                                    sqrt(drop(t(l) %*% v1 %*% l)), df, term = term, level = k))
    }
  }
}

# Configurations as random effects with provider
prov <- NULL
for (re in c("(1 + x | provider) + (1 + x | configuration) + (1 + x | question) + (1 | answer)",
             "(1 + x || provider) + (1 + x || configuration) + (1 + x || question) + (1 | answer)",
             "(1 | provider) + (1 | configuration) + (1 + x || question) + (1 | answer)")) {
  prov <- glmer_with(pts, "x + a + paper", re)
  if (!failed(prov)) break
}
if (failed(prov)) {
  results <- c(results, list(row("model fitted", 0, h, model = "random effects with provider")))
} else {
  results <- c(results, diag_rows(prov, re, "random effects with provider"),
               est_row("claimset effect, random effects with provider", fixef(prov)[["x"]],
                       sqrt(vcov(prov)["x", "x"]), 3))
}

# The ordinal model of each judge's score (not estimable when a score level is nearly empty: reported as not fitted)
e$s <- ordered(e$score, levels = c(0, 0.5, 1))
for (cond in c("pdf", "claimset")) for (lv in levels(e$s)) {
  results <- c(results, list(row("judges' scores at the level", sum(e$s == lv & e$condition == cond), h,
                                 condition = cond, level = lv)))
}
e$paper <- factor(e$paper)
e$configuration <- factor(e$configuration)
ord <- NULL
for (re in c("(1 + x | question) + (1 | answer)", "(1 | question) + (1 | answer)", "(1 | question)")) {
  ord <- tryCatch(clmm(as.formula(paste("s ~ x * configuration + a + paper +", re)), data = e,
                       control = clmm.control(eval.max = 5000, iter.max = 5000)),
                  error = function(err) err)
  ok <- !inherits(ord, "error") &&
    isTRUE(tryCatch(all(is.finite(sqrt(diag(vcov(ord))))), error = function(err) FALSE))
  if (ok) break
}
if (!ok) {
  results <- c(results, list(row("model fitted", 0, h, model = "ordinal")))
} else {
  bo <- coef(ord); vo <- as.matrix(vcov(ord))[names(bo), names(bo)]
  l <- setNames(numeric(length(bo)), names(bo))
  l["x"] <- 1
  l[grep("^x:configuration", names(bo))] <- 1 / m
  results <- c(results, list(row("model fitted", 1, h, model = "ordinal", kept = re,
                                 optimiser = paste(ord$optRes$convergence, ord$optRes$message))),
               est_row("averaged claimset effect, ordinal model", sum(l * bo), sqrt(drop(t(l) %*% vo %*% l)), df))
}

writeLines(toJSON(results, auto_unbox = TRUE, digits = NA, pretty = TRUE), args[2])
