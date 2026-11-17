# verify_pvalues.R
# Three independent checks that the mixed model p-values are real.
# Run: Rscript verify_pvalues.R .

suppressPackageStartupMessages({
  library(lme4)
  library(emmeans)
})

args <- commandArgs(trailingOnly = TRUE)
base <- if (length(args)) args[[1]] else "."

# ---------------------------------------------------------------------------
# Load and prepare data (same logic as mixed_model_analysis.R)
# ---------------------------------------------------------------------------

parse_fp <- function(name) {
  pat <- "(?i)final participant[[:space:]]+(\\d+)$"
  m <- regmatches(name, regexpr(pat, name, perl = TRUE))
  if (length(m) == 0 || m == "") return(NA_integer_)
  as.integer(sub("(?i)final participant[[:space:]]+", "", m, perl = TRUE))
}

raw_t <- read.csv(
  file.path(base, "AromaGen Final User Study - Master Data - trials (1).csv"),
  stringsAsFactors = FALSE, check.names = FALSE
)
raw_f <- read.csv(
  file.path(base, "AromaGen Final User Study - Master Data - feedback (1).csv"),
  stringsAsFactors = FALSE, check.names = FALSE
)

raw_t$fp_num <- sapply(raw_t$participant_name, parse_fp)
raw_f$fp_num <- sapply(raw_f$participant_name, parse_fp)
raw_t <- raw_t[!is.na(raw_t$fp_num), ]
raw_f <- raw_f[!is.na(raw_f$fp_num), ]

counts <- table(raw_t$fp_num)
assign_cond <- function(n, tc) {
  if (is.na(n) || tc < 12) return(NA)
  if (n >= 1  && n <= 21 && !(n %in% c(4)))        return("AI+RAG")
  if (n >= 22 && n <= 42 && !(n %in% c(42)))       return("Expert")
  if (n >= 43 && n <= 65 && !(n %in% c(44,48,49))) return("Vanilla")
  NA
}
raw_t$cond <- mapply(assign_cond, raw_t$fp_num,
                     counts[as.character(raw_t$fp_num)])
trials   <- raw_t[!is.na(raw_t$cond), ]
feedback <- raw_f[raw_f$fp_num %in% unique(trials$fp_num), ]

get_sim <- function(fp, tgt) {
  rows <- feedback[feedback$fp_num == fp & feedback$target == tgt, ]
  if (nrow(rows) == 0) return(list(sim_t0 = NA, sim_final = NA, refined = 0L))
  rows <- rows[order(suppressWarnings(as.integer(rows$round_number))), ]
  sims <- suppressWarnings(as.integer(rows$similarity_rating))
  sims <- sims[!is.na(sims)]
  if (length(sims) == 0) return(list(sim_t0 = NA, sim_final = NA, refined = 0L))
  rnds <- suppressWarnings(as.integer(rows$round_number))
  list(sim_t0 = sims[1], sim_final = sims[length(sims)],
       refined = as.integer(max(rnds, na.rm = TRUE) > 0))
}

sim_data       <- mapply(get_sim, trials$fp_num, trials$target, SIMPLIFY = FALSE)
trials$sim_t0  <- sapply(sim_data, "[[", "sim_t0")
trials$sim_final <- sapply(sim_data, "[[", "sim_final")
trials$refined   <- sapply(sim_data, "[[", "refined")

acc <- data.frame(
  fp      = factor(trials$fp_num),
  cond    = factor(trials$cond, levels = c("AI+RAG", "Expert", "Vanilla")),
  target  = factor(trials$target),
  cluster = factor(trials$cluster),
  correct = as.integer(trials$is_correct == "TRUE"),
  fam     = suppressWarnings(as.integer(trials$familiarity_1to7)),
  conf    = suppressWarnings(as.integer(trials$confidence_1to7)),
  sim_t0    = trials$sim_t0,
  sim_final = trials$sim_final,
  refined   = trials$refined
)

# ---------------------------------------------------------------------------
# CHECK 1: Raw accuracy vs model-implied probability
# Are the model's back-transformed probabilities close to the raw counts?
# ---------------------------------------------------------------------------

cat("============================================================\n")
cat("CHECK 1: Raw accuracy vs model-implied probability\n")
cat("============================================================\n")

raw_acc <- tapply(acc$correct, acc$cond, mean)
cat("Raw accuracy per condition:\n")
print(round(raw_acc, 3))

m_rq2 <- glmer(
  correct ~ cond + (1 | fp) + (1 | target),
  data = acc, family = binomial,
  control = glmerControl(optimizer = "bobyqa", optCtrl = list(maxfun = 2e5))
)
emm_probs <- summary(emmeans(m_rq2, ~cond, type = "response"))$prob
names(emm_probs) <- levels(acc$cond)
cat("Model-implied probabilities (RE-adjusted):\n")
print(round(emm_probs, 3))
cat("Difference (model adjusts for RE so small gap expected):\n")
print(round(raw_acc - emm_probs, 3))

# ---------------------------------------------------------------------------
# CHECK 2: Simple binomial test for RQ1 (no mixed model at all)
# Completely independent test: is overall accuracy > 1/3?
# ---------------------------------------------------------------------------

cat("\n============================================================\n")
cat("CHECK 2: Simple binomial test for RQ1 (no mixed model)\n")
cat("  Independent of glmer — if both give tiny p, model is real.\n")
cat("============================================================\n")

n_correct <- sum(acc$correct)
n_trials  <- nrow(acc)
bt <- binom.test(n_correct, n_trials, p = 1/3, alternative = "greater")
cat(sprintf("Correct: %d / %d = %.1f%%\n", n_correct, n_trials,
            100 * mean(acc$correct)))
cat(sprintf("Binomial test vs chance 1/3:  p = %.3e\n", bt$p.value))
cat("glmer RQ1 gave p = 6.2e-32 — both should be tiny.\n")

# Per condition
for (cnd in c("AI+RAG", "Expert", "Vanilla")) {
  d <- acc[acc$cond == cnd, ]
  b <- binom.test(sum(d$correct), nrow(d), p = 1/3, alternative = "greater")
  cat(sprintf("  %s: %d/%d = %.1f%%  binom p = %.3e\n",
              cnd, sum(d$correct), nrow(d),
              100 * mean(d$correct), b$p.value))
}

# ---------------------------------------------------------------------------
# CHECK 3: Permutation test on condition labels for RQ2
# Shuffle condition assignment 500x. The shuffled |coefficient| distribution
# tells us whether the real coefficient is distinguishable from noise.
# If perm_p > 0.05 the condition gap is within noise — consistent with
# non-significant pairwise results.
# ---------------------------------------------------------------------------

cat("\n============================================================\n")
cat("CHECK 3: Permutation test on condition labels (RQ2)\n")
cat("  Shuffle conditions 500x. Real coef should sit in the\n")
cat("  middle of the null distribution (consistent with p > .05).\n")
cat("============================================================\n")

set.seed(42)
real_coef <- abs(fixef(m_rq2)["condVanilla"])
cat(sprintf("Real |condVanilla| coefficient: %.4f\n\n", real_coef))

perm_coefs <- numeric(500)
for (i in seq_len(500)) {
  acc_perm <- acc
  # Shuffle condition labels while keeping participant blocks intact
  # (shuffle at participant level to preserve clustering)
  fp_cond <- unique(acc[, c("fp", "cond")])
  shuffled <- fp_cond
  shuffled$cond <- factor(sample(as.character(fp_cond$cond)),
                          levels = c("AI+RAG", "Expert", "Vanilla"))
  acc_perm$cond <- shuffled$cond[match(acc_perm$fp, shuffled$fp)]
  m_p <- suppressMessages(tryCatch(
    glmer(correct ~ cond + (1 | fp) + (1 | target),
          data = acc_perm, family = binomial,
          control = glmerControl(optimizer = "bobyqa",
                                 optCtrl = list(maxfun = 2e5))),
    error = function(e) NULL
  ))
  if (!is.null(m_p)) perm_coefs[i] <- abs(fixef(m_p)["condVanilla"])
}

perm_coefs <- perm_coefs[perm_coefs > 0]
perm_p     <- mean(perm_coefs >= real_coef)

cat(sprintf("Permuted |coef| mean : %.4f\n", mean(perm_coefs)))
cat(sprintf("Real     |coef|      : %.4f\n", real_coef))
cat(sprintf("Permutation p        : %.3f\n", perm_p))
cat("\nInterpretation:\n")
cat("  perm_p ~ 0.05-0.20 -> real coef is in the tail but not extreme\n")
cat("  perm_p > 0.20      -> real coef is well within noise (consistent\n")
cat("                        with non-significant Tukey pairwise result)\n")
cat("  perm_p < 0.05      -> real coef would be surprising under the null\n")

cat("\nAll checks done.\n")
