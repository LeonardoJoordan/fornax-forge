"""Roteiro de estresse do FORNAX aberto: procura travamentos e janelas paradas.

Abre o programa numa pasta isolada (biblioteca, preferências e canal de
controle próprios, sem tocar nos dados da pessoa), cria os modelos de exemplo
e, pelo controle local, faz o que uma pessoa faria com pressa: troca de
modelo seguidamente, preenche a tabela, gera PNG e PDF, pede capturas de tela
durante a geração e abre o editor. No Windows também minimiza e restaura a
janela o tempo todo. Contexto e resultados em docs/TRAVAMENTOS_E_FECHAMENTOS.md.

Do código-fonte (com registro das pilhas Python quando a interface para):

    python tools/diagnostico_travamentos.py

Do programa instalado (só detecta; não há pilhas):

    python tools/diagnostico_travamentos.py --programa "C:/Program Files/FORNAX Forge/FORNAX_Forge.exe"

Sai com código 1 se o programa travar ou fechar sozinho.
"""
from __future__ import annotations

import argparse
import os
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
EXAMPLES = ("internship-certificate", "identification-prism", "formal-invitation",
            "praise-reference", "corporate-organogram")
# Nome próprio do canal de controle a cada execução: não disputa com o
# FORNAX da pessoa nem com um programa de teste que ficou para trás.
USER_TAG = f"fornaxdiag{os.getpid()}"


# ---------------------------------------------------------------------------
# Dentro do processo do programa: vigia e pulso da interface
# ---------------------------------------------------------------------------

def run_watched_app(log_path: str) -> int:
    """Abre o FORNAX com ``faulthandler`` e mede as paradas da interface.

    ``dump_traceback_later`` roda numa thread em C, sem o GIL: dispara mesmo
    quando o Python inteiro está parado. Um ``QTimer`` da interface o rearma
    a cada segundo; se ela parar por ``FORNAX_DIAG_VIGIA`` segundos, as pilhas
    de todas as threads vão para o registro. Um pulso de 100 ms anota cada
    parada maior que 1 s. Nada da planilha é registrado.
    """
    import faulthandler
    log = open(log_path, "a", buffering=1, encoding="utf-8")
    log.write(f"=== início {time.strftime('%Y-%m-%d %H:%M:%S')} ===\n")
    pid_file = os.environ.get("FORNAX_DIAG_PID_FILE")
    if pid_file:
        # No Windows, o python do venv abre outro processo: as janelas são deste.
        Path(pid_file).write_text(str(os.getpid()), encoding="utf-8")
    faulthandler.enable(file=log, all_threads=True)
    watchdog = int(os.environ.get("FORNAX_DIAG_VIGIA", "30"))
    sys.argv = [str(REPO / "main.py")]
    sys.path.insert(0, str(REPO))
    import features.workspace.main as app_main
    from PySide6.QtCore import QTimer

    threads = os.environ.get("FORNAX_DIAG_THREADS")
    if threads:
        import features.generator.manager as manager
        manager.generation_thread_count = lambda cpu_count=None: int(threads)

    if os.environ.get("FORNAX_DIAG_EXCECOES"):
        # Só com --excecoes: a mensagem completa pode trazer texto do modelo.
        import traceback
        original_handler = app_main.global_exception_handler

        def logging_handler(kind, value, trace):
            log.write(f"--- exceção {time.strftime('%H:%M:%S')}\n"
                      + "".join(traceback.format_exception(kind, value, trace)))
            original_handler(kind, value, trace)

        app_main.global_exception_handler = logging_handler

    original_exec = app_main.FornaxApplication.exec
    last_pulse = [None]

    def watched_exec(application):
        def rearm():
            faulthandler.dump_traceback_later(watchdog, repeat=False, file=log)

        def pulse():
            now = time.perf_counter()
            if last_pulse[0] is not None and now - last_pulse[0] > 1.0:
                log.write(f"PARADA {now - last_pulse[0]:.1f}s às {time.strftime('%H:%M:%S')}\n")
            last_pulse[0] = now

        application._diag_timers = []
        for interval, callback in ((1000, rearm), (100, pulse)):
            timer = QTimer(application)
            timer.timeout.connect(callback)
            timer.start(interval)
            application._diag_timers.append(timer)
        rearm()
        try:
            return original_exec()  # QApplication.exec é estático no PySide6
        finally:
            faulthandler.cancel_dump_traceback_later()

    app_main.FornaxApplication.exec = watched_exec
    code = app_main.main()
    log.write(f"=== saiu com {code} {time.strftime('%H:%M:%S')} ===\n")
    return code


# ---------------------------------------------------------------------------
# Fora: ambiente isolado, controle e janelas
# ---------------------------------------------------------------------------

def say(*parts):
    print(time.strftime("%H:%M:%S"), *parts, flush=True)


def isolated_environment(root: Path) -> dict:
    env = dict(os.environ)
    env.pop("QT_QPA_PLATFORM", None)  # janela de verdade
    env["FORNAX_SETTINGS_DIR"] = str(root / "settings")
    home = root / "home"
    env["HOME"] = env["USERPROFILE"] = str(home)
    if sys.platform == "win32":
        env["APPDATA"] = str(root / "appdata")
        env["LOCALAPPDATA"] = str(root / "local")
        env["USERNAME"] = USER_TAG  # nome do canal de controle, separado do da pessoa
    else:
        runtime = root / "runtime"
        runtime.mkdir(mode=0o700, exist_ok=True)
        env["XDG_RUNTIME_DIR"] = str(runtime)
        env["XDG_DATA_HOME"] = str(root / "data")
        env["XDG_CONFIG_HOME"] = str(root / "config")
        env["XDG_STATE_HOME"] = str(root / "state")
        env["XDG_CACHE_HOME"] = str(root / "cache")
    for name in ("settings", "home", "appdata", "local", "data", "config", "state", "cache", "saida", "imagens"):
        (root / name).mkdir(exist_ok=True)
    return env


def request(action, *, timeout=20, **parameters):
    from features.workspace.live_control import LiveControlError, send_request
    try:
        return send_request({"acao": action, **parameters}, timeout_ms=int(timeout * 1000))
    except LiveControlError as error:
        return {"ok": False, "erro": {"codigo": error.code, "mensagem": error.message}}


def timed_out(answer):
    return (answer.get("erro") or {}).get("codigo") == "timeout"


class Windows:
    """Minimiza e restaura as janelas do processo (só no Windows)."""

    def __init__(self, pid_file: Path, fallback_pid: int):
        self.pid_file, self.fallback_pid = pid_file, fallback_pid
        self.available = sys.platform == "win32"

    def _pid(self):
        try:
            return int(self.pid_file.read_text(encoding="utf-8").strip())
        except (OSError, ValueError, IndexError):
            return self.fallback_pid

    def _handles(self):
        import ctypes
        import ctypes.wintypes as wintypes
        user32 = ctypes.windll.user32
        pid, found = self._pid(), []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def visit(hwnd, _):
            owner = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if owner.value == pid and (user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd)):
                if user32.GetWindowTextLengthW(hwnd) > 0:
                    found.append(hwnd)
            return True

        user32.EnumWindows(visit, 0)
        return found

    def responds(self, hwnd, timeout_ms=5000):
        """Se a janela processa mensagens; ``ShowWindow`` numa travada bloquearia."""
        import ctypes
        user32 = ctypes.windll.user32
        if not user32.IsWindow(hwnd):
            return True  # a janela fechou no meio do caminho
        result = ctypes.c_size_t()
        # WM_NULL com SMTO_ABORTIFHUNG: volta logo se o Windows já a vê travada.
        if user32.SendMessageTimeoutW(hwnd, 0, 0, 0, 0x0002, timeout_ms, ctypes.byref(result)):
            return True
        return not user32.IsWindow(hwnd)

    def flap(self, seconds, label):
        """Minimiza e restaura sem esperar; mede quanto a janela leva para responder."""
        if not self.available:
            time.sleep(seconds)
            return True
        import ctypes
        user32 = ctypes.windll.user32
        start, slowest = time.time(), 0.0
        while time.time() - start < seconds:
            for command in (6, 9):  # SW_MINIMIZE, SW_RESTORE
                for hwnd in self._handles():
                    user32.ShowWindowAsync(hwnd, command)
                    began = time.time()
                    if not self.responds(hwnd):
                        say(f"  {label}: janela sem responder há mais de 5 s")
                        return False
                    slowest = max(slowest, time.time() - began)
                time.sleep(random.uniform(0.05, 0.4))
        if slowest > 1:
            say(f"  {label}: a janela levou até {slowest:.1f}s para responder")
        return True


def stop_process(process):
    if process.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
    else:
        process.terminate()
        try:
            process.wait(10)
        except subprocess.TimeoutExpired:
            process.kill()


def exercise(process, windows, rounds, switches, images: Path) -> str | None:
    """Faz o roteiro; devolve a descrição do problema ou ``None``."""
    alive = lambda: process.poll() is None  # noqa: E731
    models = request("modelos")
    names = models.get("modelos", []) if models.get("ok") else []
    say("modelos:", ", ".join(names))

    stop = threading.Event()

    def keep_flapping():
        while not stop.is_set():
            windows.flap(1, "troca de modelo")

    flapper = threading.Thread(target=keep_flapping, daemon=True)
    flapper.start()
    try:
        for index in range(switches):
            if not alive():
                return "fechou durante as trocas de modelo"
            answer = request("selecionar_modelo", nome=names[index % len(names)], descartar=True)
            if timed_out(answer):
                return "travou ao trocar de modelo"
            time.sleep(random.uniform(0.0, 0.25))
    finally:
        stop.set()
        flapper.join(10)
    say(f"{switches} trocas de modelo: ok")

    for round_number in range(rounds):
        for name in names:
            if not alive():
                return "fechou sozinho"
            chosen = request("selecionar_modelo", nome=name, descartar=True)
            if not chosen.get("ok"):
                say(f"[{round_number}] {name}: não abriu ({(chosen.get('erro') or {}).get('codigo')})")
                continue
            state = request("estado")
            columns = [c for c in state.get("planilha", {}).get("colunas", []) if c != "Cópias"]
            count = 120 if state.get("tipo_de_modelo") == "cartoes" else 1
            if state.get("tipo_de_modelo") == "organograma":
                request("pasta_imagens", pasta=str(images))  # sem fotos: só a moldura
            request("planilha_definir", linhas=[{c: f"{c} {i} ação" for c in columns} for i in range(count)])
            for output_format in ("png", "pdf"):
                request("formato", formato=output_format)
                started = request("gerar", confirmar=True)
                problems = (started.get("erro") or {}).get("detalhes")
                if (started.get("erro") or {}).get("codigo") == "dynamic_images_unresolved" and problems:
                    # Sem fotos: deixa vazios os campos de imagem e gera só a moldura.
                    photo_fields = {item["field"] for item in problems}
                    request("planilha_definir", linhas=[
                        {c: "" if c in photo_fields else f"{c} {i} ação" for c in columns} for i in range(count)])
                    started = request("gerar", confirmar=True)
                if not started.get("ok"):
                    say(f"[{round_number}] {name} {output_format}: não gerou ({started.get('erro', {}).get('codigo')})")
                    continue
                begin = time.time()
                stop.clear()

                def capture_repeatedly():
                    while not stop.is_set():
                        if timed_out(request("captura", timeout=15)):
                            say("  captura sem resposta em 15 s")
                        time.sleep(0.2)

                capturer = threading.Thread(target=capture_repeatedly, daemon=True)
                capturer.start()
                try:
                    while alive():
                        windows.flap(2, "geração")
                        answer = request("estado", timeout=60)
                        if timed_out(answer):
                            return f"travou gerando {output_format.upper()} de {name}"
                        if not answer.get("gerando"):
                            break
                finally:
                    stop.set()
                    capturer.join(20)
                say(f"[{round_number}] {name} {output_format}: {time.time() - begin:.1f}s")
            if alive() and request("abrir_editor").get("ok"):
                windows.flap(4, "editor aberto")
    return None if alive() else "fechou sozinho"


def main() -> int:
    if len(sys.argv) == 3 and sys.argv[1] == "--dentro":
        return run_watched_app(sys.argv[2])
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--programa", help="Executável instalado (sem ele, usa o código-fonte).")
    parser.add_argument("--rodadas", type=int, default=1)
    parser.add_argument("--trocas", type=int, default=60, help="Trocas rápidas de modelo.")
    parser.add_argument("--threads", type=int, help="Threads de geração (simula PCs com menos núcleos).")
    parser.add_argument("--vigia", type=int, default=30, help="Segundos parada até registrar as pilhas.")
    parser.add_argument("--pasta", help="Pasta de trabalho (padrão: temporária, apagada no fim).")
    parser.add_argument("--manter", action="store_true", help="Não apagar a pasta de trabalho.")
    parser.add_argument("--excecoes", action="store_true",
                        help="Registrar a mensagem completa das exceções (pode conter texto do modelo).")
    options = parser.parse_args()

    root = Path(options.pasta or tempfile.mkdtemp(prefix="fornax-diagnostico-")).resolve()
    root.mkdir(parents=True, exist_ok=True)
    env = isolated_environment(root)
    os.environ.update({key: value for key, value in env.items() if key != "QT_QPA_PLATFORM"})
    sys.path.insert(0, str(REPO))
    log_path = root / "pilhas.log"

    if options.programa:
        launch = [options.programa]
    else:
        launch = [sys.executable, "-X", "faulthandler", str(Path(__file__).resolve()), "--dentro", str(log_path)]
        env["FORNAX_DIAG_VIGIA"] = str(options.vigia)
        env["FORNAX_DIAG_PID_FILE"] = str(root / "pid.txt")
        if options.threads:
            env["FORNAX_DIAG_THREADS"] = str(options.threads)
        if options.excecoes:
            env["FORNAX_DIAG_EXCECOES"] = "1"
    cli = [options.programa] if options.programa else [sys.executable, str(REPO / "main.py")]
    for example in EXAMPLES:
        subprocess.run([*cli, "--json", "criar", f"Diagnóstico {example}", "--exemplo", example],
                       env=env, capture_output=True, check=False)

    say("pasta de trabalho:", root)
    process = subprocess.Popen(launch, env=env, stdout=subprocess.DEVNULL,
                               stderr=open(root / "saida_de_erro.txt", "ab"))
    problem = None
    try:
        for _ in range(240):
            if process.poll() is not None or request("estado", timeout=3).get("ok"):
                break
            time.sleep(0.5)
        if process.poll() is not None:
            problem = f"fechou ao abrir (código {process.returncode})"
        else:
            request("pasta_saida", pasta=str(root / "saida"))
            windows = Windows(root / "pid.txt", process.pid)
            if not windows.available:
                say("minimizar/restaurar automático só no Windows; aqui só gera e captura")
            problem = exercise(process, windows, options.rodadas, options.trocas, root / "imagens")
            if problem and problem.startswith("travou") and not options.programa:
                say(f"esperando {options.vigia + 5}s para o vigia registrar as pilhas…")
                time.sleep(options.vigia + 5)
    finally:
        code = process.poll()
        stop_process(process)
        shutil.rmtree(root / "saida", ignore_errors=True)

    if code is not None and problem is None:
        problem = f"fechou sozinho (código {code} = {code & 0xFFFFFFFF:#x})"
    pauses = []
    if log_path.exists():
        text = log_path.read_text(encoding="utf-8", errors="replace")
        pauses = [float(line.split()[1].rstrip("s")) for line in text.splitlines() if line.startswith("PARADA")]
    say(f"interface parada mais de 1 s: {len(pauses)} vez(es)"
        + (f", a maior {max(pauses):.1f}s" if pauses else ""))
    say("RESULTADO:", problem or "sem travamentos nem fechamentos")
    if not options.manter and not options.pasta and problem is None:
        shutil.rmtree(root, ignore_errors=True)
    elif log_path.exists():
        say("pilhas e paradas:", log_path)
    return 1 if problem else 0


if __name__ == "__main__":
    sys.exit(main())
