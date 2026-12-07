"""Entrada oficial do FORNAX Forge.

Sem argumentos (ou com arquivos .fornax/.zip) abre a interface. Com um
comando como ``gerar`` ou ``inspecionar`` funciona sem janela; veja
``main.py comandos``.
"""
import sys

from core.qt_bootstrap import configure_qt_environment

configure_qt_environment()


if __name__ == "__main__":
    from features.cli.app import is_cli_invocation
    if is_cli_invocation(sys.argv):
        from features.cli.app import main as cli_main
        sys.exit(cli_main(sys.argv[1:]))
    from features.workspace.main import main
    sys.exit(main())
