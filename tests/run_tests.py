"""Executa a suíte em paralelo, um processo por arquivo de teste.

Uso (na raiz do projeto)::

    .venv/bin/python tests/run_tests.py            # todos os arquivos
    .venv/bin/python tests/run_tests.py cli tabela # só arquivos cujo nome contém "cli" ou "tabela"
    .venv/bin/python tests/run_tests.py -j 4       # limita a 4 processos

Por que um processo por arquivo: janelas Qt criadas por um teste não são
destruídas sem o laço de eventos. Em um único processo elas se acumulam e cada
troca de tema passa a re-estilizar dezenas de milhares de widgets, levando a
suíte de poucos minutos para mais de 40. Processos separados eliminam esse
acúmulo, impedem que um teste dependa de outro e usam todos os núcleos.

Cada processo recebe pastas pessoais temporárias (HOME/XDG/APPDATA, TMPDIR e
FORNAX_SETTINGS_DIR): os testes nunca leem nem alteram a biblioteca, as
preferências ou os logs reais do usuário, inclusive no macOS e no Windows, onde
as preferências nativas ficam fora da pasta pessoal.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = TESTS_DIR.parent


def _isolated_environment(home: Path) -> dict:
    env = dict(os.environ)
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    # Preferências em .ini dentro da pasta temporária: no macOS e no Windows as
    # nativas (plist e registro) ignoram HOME/APPDATA e seriam as reais.
    env["FORNAX_SETTINGS_DIR"] = str(home / "settings")
    # Temporários dentro da pasta isolada e pelo caminho real: no macOS /var é
    # um link para /private/var, e caminhos resolvidos pelo programa não
    # bateriam com os montados pelos testes.
    temporary = home / "tmp"
    temporary.mkdir(exist_ok=True)
    for name in ("TMPDIR", "TEMP", "TMP"):
        env[name] = str(temporary)
    if sys.platform != "win32":
        # Cada janela inicia o controle local. Um processo de teste nunca deve
        # disputar o canal da sessão real nem o dos outros testes no Linux.
        env["XDG_RUNTIME_DIR"] = str(home)
        env["HOME"] = str(home)
        env["XDG_CONFIG_HOME"] = str(home / ".config")
        env["XDG_DATA_HOME"] = str(home / ".local" / "share")
        env["XDG_CACHE_HOME"] = str(home / ".cache")
    else:
        env["APPDATA"] = str(home / "AppData" / "Roaming")
        env["LOCALAPPDATA"] = str(home / "AppData" / "Local")
        if env["QT_QPA_PLATFORM"] == "offscreen":
            # Sem janela, o Qt não encontra as fontes do Windows: o texto não é
            # desenhado, e os testes de PDF e de imagem com texto falham.
            fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
            env.setdefault("QT_QPA_FONTDIR", str(fonts))
    return env


def run_module(path: Path, timeout: int) -> tuple[str, int, float, str]:
    start = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="fornax-test-") as home:
        home = os.path.realpath(home)
        command = [sys.executable, "-m", "unittest", "discover", "-s", str(TESTS_DIR),
                   "-t", str(TESTS_DIR), "-p", path.name]
        try:
            completed = subprocess.run(
                command, cwd=PROJECT_ROOT, env=_isolated_environment(Path(home)),
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                encoding="utf-8", errors="replace", timeout=timeout,
            )
            code, output = completed.returncode, completed.stdout
        except subprocess.TimeoutExpired as error:
            code = -1
            output = (error.stdout or "") + f"\nTEMPO ESGOTADO após {timeout}s\n"
            if isinstance(output, bytes):
                output = output.decode("utf-8", "replace")
    return path.stem, code, time.perf_counter() - start, output


def _summary_line(output: str) -> str:
    lines = [line for line in output.splitlines() if line.startswith(("Ran ", "OK", "FAILED"))]
    return " ".join(lines[-2:]) if lines else ""


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("filtros", nargs="*", help="Partes do nome dos arquivos de teste.")
    parser.add_argument("-j", "--processos", type=int,
                        default=max(1, min(12, (os.cpu_count() or 2) // 2)),
                        help="Processos simultâneos (padrão: metade dos núcleos, até 12).")
    parser.add_argument("--tempo-limite", type=int, default=900,
                        help="Segundos por arquivo antes de considerá-lo travado.")
    parser.add_argument("-v", "--detalhado", action="store_true",
                        help="Mostra a saída completa também dos arquivos aprovados.")
    args = parser.parse_args(argv)

    modules = sorted(TESTS_DIR.glob("test_*.py"))
    if args.filtros:
        modules = [m for m in modules if any(f in m.stem for f in args.filtros)]
    if not modules:
        print("Nenhum arquivo de teste corresponde aos filtros.")
        return 1
    # Arquivos maiores primeiro: costumam ser os mais lentos e equilibram a fila.
    modules.sort(key=lambda path: path.stat().st_size, reverse=True)

    start = time.perf_counter()
    failures = []
    total_tests = 0
    with ThreadPoolExecutor(max_workers=args.processos) as pool:
        futures = [pool.submit(run_module, module, args.tempo_limite) for module in modules]
        for future in as_completed(futures):
            name, code, elapsed, output = future.result()
            summary = _summary_line(output)
            for line in output.splitlines():
                if line.startswith("Ran "):
                    total_tests += int(line.split()[1])
            status = "ok   " if code == 0 else "FALHA"
            print(f"{status} {elapsed:6.1f}s  {name}  {summary}", flush=True)
            if code != 0:
                failures.append((name, output))
            elif args.detalhado:
                print(output)

    for name, output in failures:
        print(f"\n{'=' * 70}\n{name}\n{'=' * 70}")
        print("\n".join(line for line in output.splitlines()
                        if "This plugin does not support" not in line))
    elapsed = time.perf_counter() - start
    print(f"\n{len(modules)} arquivos, {total_tests} testes em {elapsed:.1f}s; "
          f"{len(failures)} arquivo(s) com falha.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
