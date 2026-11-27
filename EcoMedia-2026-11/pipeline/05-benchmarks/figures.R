# Benchmark figures (French labels): OCR latency by engine and by region class, layout region types,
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
figure("latences-ocr", function() {
  par(mar=c(5,5,4,2))
  boxplot(secondes ~ moteur, data=ocr, log="y", col=c("#78B7AD","#DFA95D"), border="#26363B",
          main="Latence OCR sur les 150 mêmes zones", ylab="Secondes par zone (échelle logarithmique)", xlab="")
  grid(nx=NA, ny=NULL, col="#CBD3D6")
  points(1:2, tapply(ocr$secondes, ocr$moteur, median), pch=18, cex=1.6)
})
figure("types-de-zones", function() {
  par(mar=c(5,10,4,2))
  n <- sort(table(zones$classe))
  barplot(n, horiz=TRUE, las=1, col="#358372", border=NA, xlim=c(0,max(n)*1.12),
          main="Types de zones prédits sur les 120 pages du pilote", xlab="Nombre de zones")
})
figure("latences-par-type", function() {
  par(mar=c(6,5,4,2))
  classes <- c("title", "plain text", "figure_caption")
  engines <- c("Apple Vision", "LightOnOCR")
  med <- sapply(classes, function(label) sapply(engines, function(engine)
    median(ocr$secondes[ocr$classe == label & ocr$moteur == engine])))
  barplot(med, beside=TRUE, col=c("#78B7AD","#DFA95D"), border=NA, ylim=c(0, 0.9),
          names.arg=c("Titres (40)", "Blocs (90)", "Légendes (20)"),
          main="Latence médiane par type de découpe", ylab="Secondes par zone")
  legend("topright", legend=engines, fill=c("#78B7AD","#DFA95D"), bty="n")
})
layout <- read.csv(file.path(root, "donnees", "layout-par-page.csv"))
figure("rendu-et-inference", function() {
  par(mar=c(5,5,4,2))
  boxplot(list(Rendu=layout$rendu_s, Inférence=layout$inference_s), log="y",
          col=c("#7BA6C3","#B4C795"), ylab="Secondes par page (échelle logarithmique)",
          main="Coûts mesurés dans les 120 pages de layout")
})
