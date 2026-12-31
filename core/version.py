"""Versão do produto; os identificadores persistentes não dependem dela."""

APP_VERSION = "1.4.4-alpha.2.1"

# O Windows e o macOS só aceitam números na versão do executável: 1.4.4.
NUMERIC_VERSION = APP_VERSION.partition("-")[0]
