args <- commandArgs(trailingOnly = TRUE); root <- args[1]
truth <- c(r = 0.45, kmax = 1.0, a = 1.2, d = 0.15)
set.seed(42); obs_days <- c(0, 7, 14, 21, 28, 35); rows <- list()
for (m in 1:8) {
  p <- truth * exp(rnorm(4, 0, 0.10))
  cfg <- tempfile(); out <- tempfile()
  writeLines(sprintf("%s = %g", c(names(p), "seed"), c(p, 100 + m)), cfg)
  system2("Rscript", c(file.path(root, "sim/tumor_immune.R"), cfg, out))
  s <- read.delim(out)
  vol <- s$tumor_cells[match(obs_days, s$day)] / 1e6 * exp(rnorm(length(obs_days), 0, 0.15))
  rows[[m]] <- data.frame(mouse = paste0("M", m), day = obs_days, tumor_volume_mm3 = signif(vol, 3))
}
d <- do.call(rbind, rows)
write.csv(d, file.path(root, "data/tumor_volumes.csv"), row.names = FALSE)
print(reshape(d, idvar = "day", timevar = "mouse", direction = "wide"))
