"""Versão do produto; os identificadores persistentes não dependem dela."""

APP_VERSION = "1.4.4"

# O Windows e o macOS só aceitam números na versão do executável; um "-alpha.1" sai aqui.
NUMERIC_VERSION = APP_VERSION.partition("-")[0]
