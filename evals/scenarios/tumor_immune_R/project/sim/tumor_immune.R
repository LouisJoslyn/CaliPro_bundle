# Stochastic tumor-immune simulator (tau-leaping).
# Usage: Rscript sim/tumor_immune.R <config_file> <output_tsv>
# Config file: one "key = value" per line. Keys: r, kmax, a, d, seed (optional: days, N0, E0)
# T-cell expansion wanes over time (exhaustion), rate a * exp(-0.12 t).
# Output: tab-separated file with columns day, tumor_cells, effector_cells (daily).
args <- commandArgs(trailingOnly = TRUE)
cfg_lines <- readLines(args[1])
cfg <- list()
for (ln in cfg_lines) {
  ln <- trimws(sub("#.*$", "", ln)); if (ln == "") next
  kv <- strsplit(ln, "=", fixed = TRUE)[[1]]
  cfg[[trimws(kv[1])]] <- as.numeric(trimws(kv[2]))
}
get <- function(k, default) if (is.null(cfg[[k]])) default else cfg[[k]]
r <- get("r", NA); kmax <- get("kmax", NA); a <- get("a", NA); d <- get("d", NA)
if (any(is.na(c(r, kmax, a, d)))) stop("config must define r, kmax, a, d")
set.seed(get("seed", 1))
days <- get("days", 35); N <- get("N0", 1e6); E <- get("E0", 1e3)
K <- 2e9; Eh <- 2e5; Nh <- 1e6; s <- 50; dt <- 0.1
if (r > 1.6) stop("numerical overflow in tumor update (growth rate too large for dt)")
out <- data.frame(day = 0:days, tumor_cells = NA_real_, effector_cells = NA_real_)
out[1, 2:3] <- c(N, E)
for (day in 1:days) {
  for (k in 1:round(1 / dt)) {
    births <- rpois(1, max(r * N * (1 - N / K), 0) * dt)
    kill_p <- 1 - exp(-kmax * E / (E + Eh) * dt)
    kills <- rbinom(1, N, kill_p)
    tday <- day - 1 + k * dt
    expand <- rpois(1, a * exp(-0.12 * tday) * N / (N + Nh) * E * dt + s * dt)
    die <- rbinom(1, E, 1 - exp(-d * dt))
    N <- max(N + births - kills, 0); E <- max(E + expand - die, 0)
  }
  out[day + 1, 2:3] <- c(N, E)
}
write.table(out, args[2], sep = "\t", row.names = FALSE, quote = FALSE)
