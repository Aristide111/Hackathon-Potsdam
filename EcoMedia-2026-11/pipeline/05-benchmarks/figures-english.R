# Benchmark figures (English labels): OCR latency by engine and by region class, layout region types,
# rendering and inference time. Reads the CSV files prepared by preparer_benchmarks.py.
args <- commandArgs(trailingOnly = TRUE)
root <- if (length(args)) args[1] else "."
ocr <- read.csv(file.path(root, "donnees", "ocr-par-zone.csv"))
zones <- read.csv(file.path(root, "donnees", "layout-zones.csv"))
figure <- function(name, draw) {
  png(file.path(root, "figures", paste0(name, ".png")), width=1900, height=1250, res=200)
  draw()
  dev.off()
  svg(file.path(root, "figures", paste0(name, ".svg")), width=9.5, height=6.25)
  draw()
  dev.off()
}
figure("ocr-latency-en", function() {
  par(mar=c(5,5,4,2))
  boxplot(secondes ~ moteur, data=ocr, log="y", col=c("#78B7AD","#DFA95D"), border="#26363B",
          main="OCR latency on 150 matched crops", ylab="Seconds per region (log scale)", xlab="")
  grid(nx=NA, ny=NULL, col="#CBD3D6")
  points(1:2, tapply(ocr$secondes, ocr$moteur, median), pch=18, cex=1.6)
})
figure("region-types-en", function() {
  par(mar=c(5,10,4,2))
  n <- sort(table(zones$classe))
  barplot(n, horiz=TRUE, las=1, col="#358372", border=NA, xlim=c(0,max(n)*1.12),
          main="Predicted region types on 120 pilot pages", xlab="Region count")
})
figure("latency-by-region-en", function() {
  par(mar=c(6,5,4,2))
  classes <- c("title", "plain text", "figure_caption")
  engines <- c("Apple Vision", "LightOnOCR")
  med <- sapply(classes, function(label) sapply(engines, function(engine)
    median(ocr$secondes[ocr$classe == label & ocr$moteur == engine])))
  barplot(med, beside=TRUE, col=c("#78B7AD","#DFA95D"), border=NA, ylim=c(0, 0.9),
          names.arg=c("Titles (40)", "Text blocks (90)", "Captions (20)"),
          main="Median latency by region type", ylab="Seconds per region")
  legend("topright", legend=engines, fill=c("#78B7AD","#DFA95D"), bty="n")
})
layout <- read.csv(file.path(root, "donnees", "layout-par-page.csv"))
figure("rendering-and-inference-en", function() {
  par(mar=c(5,5,4,2))
  boxplot(list(Rendering=layout$rendu_s, Inference=layout$inference_s), log="y",
          col=c("#7BA6C3","#B4C795"), ylab="Seconds per page (log scale)",
          main="Rendering and inference on 120 pilot pages")
})
