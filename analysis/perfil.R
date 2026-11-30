args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 1L) stop("Uso: Rscript analysis/perfil.R diretorio-do-relatorio")
root <- normalizePath(args[[1]], mustWork = TRUE)
data <- read.csv(file.path(root, "dados.csv"), encoding = "UTF-8", fileEncoding = "UTF-8-BOM",
                 na.strings = c(""), stringsAsFactors = FALSE, check.names = FALSE)
if (nrow(data) == 0L || anyDuplicated(data$Linha) || any(is.na(data$Tipo))) stop("Extrato vazio ou não reconciliado.")
tipos <- c("Escuta", "Visualização", "Vídeo público", "Faixa de catálogo")
foco <- intersect(tipos, unique(data$Tipo))
if (length(foco) != 1L) stop("O extrato precisa conter um tipo de análise principal.")
filtrado <- data[data$Tipo == foco & data$Estado == "Válido", , drop = FALSE]
id <- filtrado$ConteudoID[!is.na(filtrado$ConteudoID)]
dates <- as.Date(filtrado$Data, format = "%Y-%m-%d")
views <- if (foco == "Vídeo público") sum(filtrado$Visualizacoes, na.rm = TRUE) else NA
linked <- if (foco == "Escuta") sum(filtrado$NaBiblioteca, na.rm = TRUE) else NA
repeats <- if (foco == "Escuta") length(id) - length(unique(id)) else NA
audit <- data.frame(
  indicador = c("linhas", "registros_principais", "ids_distintos", "cobertura_data", "visualizacoes",
                "escutas_com_vinculo", "repeticoes", "duracao_mediana_min"),
  valor = c(nrow(data), nrow(filtrado), length(unique(id)), mean(!is.na(dates)), views, linked, repeats,
            median(filtrado$Duracao / 60, na.rm = TRUE))
)
stopifnot(audit$valor[2] <= audit$valor[1], audit$valor[3] <= audit$valor[2])
write.csv(audit, file.path(root, "reconciliacao-r.csv"), row.names = FALSE, na = "", fileEncoding = "UTF-8")
if (any(!is.na(dates))) {
  periodo <- format(dates, if (foco == "Faixa de catálogo") "%Y" else "%Y-%m")
  volume <- table(periodo)
  png(file.path(root, "serie-r.png"), width = 1120, height = 540, res = 130, bg = "#faf7fa")
  par(mar = c(7, 4, 3, 1), col.axis = "#46394d", col.lab = "#262031", fg = "#b6a6b6")
  barplot(tail(volume, 12), col = "#ae2358", border = NA, las = 2, ylab = "Registros",
          main = paste(foco, "por período observado"))
  grid(nx = NA, ny = NULL, col = "#f2eaf2", lty = 3)
  dev.off()
}
cat(sprintf("R conferiu %d linhas e %d registros principais.\n", nrow(data), nrow(filtrado)))
