# mixed_model_analysis.R
# AromaGen CHI study — inferential statistics, self-contained.
#
# Reads directly from the master data CSVs. No Python preprocessing needed.
#
# SOURCE FILES (must be in the same directory as this script, or pass dir as arg):
#   "AromaGen Final User Study - Master Data - trials (1).csv"
#   "AromaGen Final User Study - Master Data - feedback (1).csv"
#
# PARTICIPANT CUT (20 / 20 / 20):
#   AI+RAG : FP1–FP21,  drop FP4 (incomplete, <12 trials)
#   Expert : FP22–FP41, drop FP42 (extra session, kept for balance)
#   Vanilla: FP43–FP65, drop FP44 (incomplete), FP48 & FP49 (no rows)
#   Anyone with fewer than 12 trials is dropped automatically.
#
# MODEL TYPES:
#   Binary  (correct/incorrect)  → glmer, family = binomial, Wald z-test
#   Continuous (1–7 ratings)     → lmer, Satterthwaite t-test
#   Both use crossed random effects: (1|fp) participant + (1|target) smell.
#   Pairwise comparisons use Tukey adjustment via emmeans.
#
# Run: Rscript mixed_model_analysis.R .

suppressPackageStartupMessages({
  library(lme4)      # glmer (binary) and lmer (continuous) mixed models
  library(lmerTest)  # adds Satterthwaite df and p-values to lmer output
  library(emmeans)   # estimated marginal means and pairwise contrasts
})

# ---------------------------------------------------------------------------
# 1. Load master CSVs
# ---------------------------------------------------------------------------

args <- commandArgs(trailingOnly = TRUE)
base <- if (length(args)) args[[1]] else dirname(normalizePath(sys.frames()[[1]]$ofile, mustWork = FALSE))
if (!nzchar(base)) base <- "."

trials_path  <- file.path(base, "AromaGen Final User Study - Master Data - trials (1).csv")
feedback_path <- file.path(base, "AromaGen Final User Study - Master Data - feedback (1).csv")

raw_trials   <- read.csv(trials_path,   stringsAsFactors = FALSE, check.names = FALSE)
raw_feedback <- read.csv(feedback_path, stringsAsFactors = FALSE, check.names = FALSE)

cat("Loaded", nrow(raw_trials), "trial rows and", nrow(raw_feedback), "feedback rows\n")

# ---------------------------------------------------------------------------
# 2. Parse participant number from "Final Participant N" strings
# ---------------------------------------------------------------------------

parse_fp <- function(name) {
  m <- regmatches(name, regexpr("(?i)final participant\\s+(\\d+)$", name, perl = TRUE))
  if (length(m) == 0 || m == "") return(NA_integer_)
  as.integer(sub("(?i)final participant\\s+", "", m, perl = TRUE))
}

raw_trials$fp_num   <- sapply(raw_trials$participant_name,   parse_fp)
raw_feedback$fp_num <- sapply(raw_feedback$participant_name, parse_fp)

# Drop rows that don't match the "Final Participant N" pattern
# (test rows, T1/T2, p1–p9, etc.)
raw_trials   <- raw_trials[!is.na(raw_trials$fp_num), ]
raw_feedback <- raw_feedback[!is.na(raw_feedback$fp_num), ]

# ---------------------------------------------------------------------------
# 3. Assign condition and apply exclusions
# ---------------------------------------------------------------------------

# Participants with fewer than 12 trials are automatically excluded below.
DROP_INCOMPLETE    <- c(4, 44)       # FP4: only 7 trials; FP44: incomplete
DROP_NO_ROWS       <- c(48, 49)      # no rows in master data
DROP_EXPERT_EXTRA  <- c(42)          # extra Expert session held out for balance

assign_condition <- function(n, trial_count) {
  if (is.na(n) || trial_count < 12)      return(NA_character_)
  if (n >= 1  && n <= 21 && !(n %in% DROP_INCOMPLETE))   return("AI+RAG")
  if (n >= 22 && n <= 42 && !(n %in% DROP_EXPERT_EXTRA)) return("Expert")
  if (n >= 43 && n <= 65 && !(n %in% DROP_INCOMPLETE) && !(n %in% DROP_NO_ROWS)) return("Vanilla")
  return(NA_character_)
}

# Count trials per participant to check completeness
trial_counts <- table(raw_trials$fp_num)

raw_trials$cond <- mapply(
  assign_condition,
  raw_trials$fp_num,
  trial_counts[as.character(raw_trials$fp_num)]
)

# Keep only participants with a valid condition assignment
trials <- raw_trials[!is.na(raw_trials$cond), ]

cat("After filtering:", length(unique(trials$fp_num)), "participants,",
    nrow(trials), "trials\n")
cat("Per condition:\n")
print(table(trials$cond))
cat("\n")

# ---------------------------------------------------------------------------
# 4. Join feedback to get similarity ratings
#    sim_t0   = round 0 similarity (initial, before any feedback)
#    sim_final = last round similarity (after feedback, or = sim_t0 if none)
#    refined  = 1 if participant gave at least one round of spoken feedback
# ---------------------------------------------------------------------------

# Only keep feedback rows for participants in the cut
feedback <- raw_feedback[raw_feedback$fp_num %in% unique(trials$fp_num), ]

# Build a lookup: for each (fp_num, target), sorted rounds with their sim ratings
get_sim <- function(fp, tgt) {
  rows <- feedback[feedback$fp_num == fp & feedback$target == tgt, ]
  if (nrow(rows) == 0) return(list(sim_t0 = NA, sim_final = NA, refined = 0L))
  rows <- rows[order(as.integer(rows$round_number)), ]
  sim_vals <- suppressWarnings(as.integer(rows$similarity_rating))
  sim_vals <- sim_vals[!is.na(sim_vals)]
  if (length(sim_vals) == 0) return(list(sim_t0 = NA, sim_final = NA, refined = 0L))
  rounds <- suppressWarnings(as.integer(rows$round_number))
  list(
    sim_t0   = sim_vals[1],
    sim_final = sim_vals[length(sim_vals)],
    refined  = as.integer(max(rounds, na.rm = TRUE) > 0)
  )
}

# Apply to every trial row
cat("Joining similarity ratings... ")
sim_data <- mapply(get_sim, trials$fp_num, trials$target, SIMPLIFY = FALSE)
trials$sim_t0   <- sapply(sim_data, `[[`, "sim_t0")
trials$sim_final <- sapply(sim_data, `[[`, "sim_final")
trials$refined   <- sapply(sim_data, `[[`, "refined")
cat("done\n\n")

# ---------------------------------------------------------------------------
# 5. Build the two analysis data frames
#    acc  — one row per trial (binary models)
#    long — one row per (trial × time point) (continuous models)
# ---------------------------------------------------------------------------

acc <- data.frame(
  fp      = factor(trials$fp_num),
  cond    = factor(trials$cond, levels = c("AI+RAG", "Expert", "Vanilla")),
  target  = factor(trials$target),
  cluster = factor(trials$cluster),
  correct = as.integer(trials$is_correct == "TRUE"),
  fam     = suppressWarnings(as.integer(trials$familiarity_1to7)),
  conf    = suppressWarnings(as.integer(trials$confidence_1to7)),
  sim_t0  = trials$sim_t0,
  sim_final = trials$sim_final,
  refined = trials$refined,
  stringsAsFactors = FALSE
)

# t0 rows: all trials, all conditions
long_t0 <- data.frame(
  fp         = acc$fp,
  cond       = acc$cond,
  target     = acc$target,
  cluster    = acc$cluster,
  time       = factor("t0", levels = c("t0", "final")),
  similarity = acc$sim_t0,
  refined    = acc$refined
)

# final rows: AI+RAG and Expert only (Vanilla has no feedback stage)
idx_fb <- acc$cond != "Vanilla"
long_final <- data.frame(
  fp         = acc$fp[idx_fb],
  cond       = acc$cond[idx_fb],
  target     = acc$target[idx_fb],
  cluster    = acc$cluster[idx_fb],
  time       = factor("final", levels = c("t0", "final")),
  similarity = acc$sim_final[idx_fb],
  refined    = acc$refined[idx_fb]
)

long <- rbind(long_t0, long_final)
long <- long[!is.na(long$similarity), ]  # drop trials missing sim rating

cat("acc shape:", nrow(acc), "rows x", ncol(acc), "cols\n")
cat("long shape:", nrow(long), "rows (t0:", sum(long$time=="t0"),
    "/ final:", sum(long$time=="final"), ")\n\n")

# ---------------------------------------------------------------------------
# 6. Chance level — null for RQ1 Wald test
# ---------------------------------------------------------------------------

# logit(1/3) = -0.693 — the log-odds of correct identification by chance.
logit_chance <- qlogis(1 / 3)

cat("AromaGen mixed model analysis\n")
cat("N participants:", nlevels(acc$fp), "  trials:", nrow(acc), "\n\n")

# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

print_glmer <- function(m, title) {
  cat("\n====", title, "====\n")
  print(summary(m))
  vc <- as.data.frame(VarCorr(m))
  cat("Random effects:\n")
  print(vc)
}

# Wald z-test of model intercept vs logit(1/3).
# Reports intercept, z-score, two-tailed p, and implied accuracy probability.
wald_vs_chance <- function(m, label) {
  b0 <- fixef(m)[[1]]
  se <- sqrt(vcov(m)[1, 1])
  z  <- (b0 - logit_chance) / se
  p  <- 2 * pnorm(-abs(z))
  cat(sprintf(
    "%s intercept=%.3f  vs logit(1/3)=%.3f  z=%.2f  p=%.4g  implied p=%.3f\n",
    label, b0, logit_chance, z, p, plogis(b0)
  ))
}

# ---------------------------------------------------------------------------
# RQ1 — Is identification above chance (1/3)?
# Model: binary logistic, intercept only, participant + target random.
# Test: Wald z comparing the intercept to logit(1/3).
# Runs once overall, then separately per condition.
# ---------------------------------------------------------------------------

m_rq1 <- glmer(
  correct ~ 1 + (1 | fp) + (1 | target),
  data = acc, family = binomial,
  control = glmerControl(optimizer = "bobyqa", optCtrl = list(maxfun = 2e5))
)
print_glmer(m_rq1, "RQ1 intercept-only logistic (vs chance 1/3)")
wald_vs_chance(m_rq1, "Overall")

# Per-arm above-chance test
for (c in levels(acc$cond)) {
  d <- subset(acc, cond == c)
  m <- glmer(
    correct ~ 1 + (1 | fp) + (1 | target),
    data = d, family = binomial,
    control = glmerControl(optimizer = "bobyqa", optCtrl = list(maxfun = 2e5))
  )
  wald_vs_chance(m, c)
}

# ---------------------------------------------------------------------------
# RQ2 — Does condition predict identification accuracy?
# Model: binary logistic, condition fixed effect, participant + target random.
# AI+RAG is the reference; condExpert and condVanilla are log-odds differences.
# ---------------------------------------------------------------------------

m_rq2 <- glmer(
  correct ~ cond + (1 | fp) + (1 | target),
  data = acc, family = binomial,
  control = glmerControl(optimizer = "bobyqa", optCtrl = list(maxfun = 2e5))
)
print_glmer(m_rq2, "RQ2 accuracy ~ condition")

emm <- emmeans(m_rq2, ~cond)
cat("\nEmp. means on logit (null = logit 1/3):\n")
print(test(emm, null = logit_chance))
cat("\nResponse-scale means:\n")
print(summary(emmeans(m_rq2, ~cond, type = "response")))
cat("\nPairwise Tukey:\n")
print(pairs(emm, adjust = "tukey"))
cat("\nOdds ratios vs AI+RAG:\n")
print(exp(cbind(OR = fixef(m_rq2), confint(m_rq2, parm = "beta_", method = "Wald"))))

# ---------------------------------------------------------------------------
# RQ2 — Does condition predict similarity at t0 (before any feedback)?
# t0 is the first 1-7 similarity rating, given right after the 3-AFC.
# ---------------------------------------------------------------------------

t0 <- subset(long, time == "t0")
m_sim_lmer <- lmer(similarity ~ cond + (1 | fp) + (1 | target), data = t0)
cat("\n==== RQ2 similarity t0 linear mixed ====\n")
print(summary(m_sim_lmer))
cat("\nPairwise Tukey (linear):\n")
print(pairs(emmeans(m_sim_lmer, ~cond), adjust = "tukey"))

# ---------------------------------------------------------------------------
# RQ3 — Does spoken feedback improve perceived similarity?
# Subset: AI+RAG and Expert only (Vanilla had no feedback stage).
# For unrefined trials, final = t0 (no change), so they are included at zero gain.
# Key interaction: timefinal:condExpert — does Expert's gain differ from AI+RAG's?
# ---------------------------------------------------------------------------

ba <- subset(long, cond != "Vanilla")
m_rq3 <- lmer(similarity ~ time * cond + (1 | fp) + (1 | target), data = ba)
cat("\n==== RQ3 similarity time * cond linear (all trials) ====\n")
print(summary(m_rq3))
cat("\nSimple time effect by cond:\n")
print(emmeans(m_rq3, pairwise ~ time | cond, adjust = "tukey"))

# RQ3 refined-only: only trials where participants gave spoken feedback.
# Starting similarity is lower here because people only refined when unsatisfied.
ba_r <- subset(ba, refined == 1)
m_rq3r <- lmer(similarity ~ time * cond + (1 | fp) + (1 | target), data = ba_r)
cat("\n==== RQ3 refined-only linear ====\n")
print(summary(m_rq3r))
print(emmeans(m_rq3r, pairwise ~ time | cond, adjust = "tukey"))

# ---------------------------------------------------------------------------
# Secondary analyses
# ---------------------------------------------------------------------------

# Smell cluster: does the PCA family of the target predict accuracy?
# Likelihood-ratio test: compare model with cluster vs without.
m_cl <- glmer(
  correct ~ cond + cluster + (1 | fp) + (1 | target),
  data = acc, family = binomial,
  control = glmerControl(optimizer = "bobyqa", optCtrl = list(maxfun = 2e5))
)
m_nocl <- glmer(
  correct ~ cond + (1 | fp) + (1 | target),
  data = acc, family = binomial,
  control = glmerControl(optimizer = "bobyqa", optCtrl = list(maxfun = 2e5))
)
cat("\n==== Secondary: cluster omnibus (LRT vs no cluster) ====\n")
print(anova(m_nocl, m_cl))

# Familiarity: does knowing a smell predict accuracy?
m_fam <- glmer(
  correct ~ cond + fam + (1 | fp) + (1 | target),
  data = acc, family = binomial,
  control = glmerControl(optimizer = "bobyqa", optCtrl = list(maxfun = 2e5))
)
cat("\n==== Secondary: familiarity covariate ====\n")
print(summary(m_fam))

# Confidence: does being correct predict how confident participants felt?
m_conf <- lmer(conf ~ correct + cond + (1 | fp) + (1 | target), data = acc)
cat("\n==== Secondary: confidence ~ correctness ====\n")
print(summary(m_conf))

# ---------------------------------------------------------------------------
# Pearson correlations (reported in the Secondary results section)
#
#   (1) familiarity × identification (point-biserial): known-object smell ≠ easier
#   (2) familiarity × before-feedback similarity: prior knowledge ≠ better match
#   (3) correctness × before-feedback similarity: right answer felt closer
#
# acc$fam  — pre-trial familiarity (1–7)
# acc$correct — binary 0/1
# acc$sim_t0  — similarity rating right after identification, before feedback
# ---------------------------------------------------------------------------

cat("\n==== Secondary: Pearson correlations ====\n")

ct1 <- cor.test(acc$fam, acc$correct,  method = "pearson", use = "complete.obs")
cat(sprintf("familiarity × identification:     r = %.2f  p = %.4g\n", ct1$estimate, ct1$p.value))

t0_all <- subset(acc, !is.na(sim_t0))
ct2 <- cor.test(t0_all$fam, t0_all$sim_t0, method = "pearson", use = "complete.obs")
cat(sprintf("familiarity × sim_t0:             r = %.2f  p = %.4g\n", ct2$estimate, ct2$p.value))

ct3 <- cor.test(t0_all$correct, t0_all$sim_t0, method = "pearson", use = "complete.obs")
cat(sprintf("correctness × sim_t0:             r = %.2f  p = %.4g\n", ct3$estimate, ct3$p.value))

cat("\nDONE.\n")
