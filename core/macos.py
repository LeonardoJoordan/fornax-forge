"""Ajustes que fazem o FORNAX Forge se comportar como um programa nativo do macOS.

Tudo aqui é inofensivo nas outras plataformas: as funções simplesmente não
fazem nada fora do macOS.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import re
import sys

IS_MACOS = sys.platform == "darwin"


def set_process_name(name: str) -> bool:
    """Mostra ``name`` na barra de menus em vez de "python".

    Rodando pelo código, o macOS usa o nome do executável do Python no menu do
    aplicativo ("Sobre python", "Encerrar python"). O pacote .app já traz o
    nome certo no Info.plist; aqui o mesmo valor é colocado no dicionário do
    pacote principal, antes de o Qt montar o menu. Deve ser chamado antes de
    criar a QApplication. Retorna True quando o nome foi aplicado.
    """
    if not IS_MACOS:
        return False
    objc_path = ctypes.util.find_library("objc")
    foundation_path = ctypes.util.find_library("Foundation")
    # Sem as bibliotecas, LoadLibrary(None) carregaria o próprio processo (no
    # Linux) em vez de falhar; os testes simulam o macOS em outras plataformas.
    if not objc_path or not foundation_path:
        return False
    try:
        objc = ctypes.cdll.LoadLibrary(objc_path)
        ctypes.cdll.LoadLibrary(foundation_path)
        objc.objc_getClass.restype = ctypes.c_void_p
    except (OSError, TypeError, AttributeError):
        return False
    objc.objc_getClass.argtypes = [ctypes.c_char_p]
    objc.sel_registerName.restype = ctypes.c_void_p
    objc.sel_registerName.argtypes = [ctypes.c_char_p]
    address = ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value
    send = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(address)
    send_text = ctypes.CFUNCTYPE(
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p)(address)
    send_object = ctypes.CFUNCTYPE(
        ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(address)
    send_pair = ctypes.CFUNCTYPE(
        None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(address)

    def selector(text: str):
        return objc.sel_registerName(text.encode())

    def string(text: str):
        return send_text(objc.objc_getClass(b"NSString"),
                         selector("stringWithUTF8String:"), text.encode("utf-8"))

    bundle = send(objc.objc_getClass(b"NSBundle"), selector("mainBundle"))
    info = send(bundle, selector("infoDictionary")) if bundle else None
    if not info:
        return False
    # O dicionário é mutável na prática; conferir evita uma exceção do
    # Objective-C (que derrubaria o processo) se algum dia deixar de ser.
    setter = selector("setObject:forKey:")
    if not send_object(info, selector("respondsToSelector:"), setter):
        return False
    send_pair(info, setter, string(name), string("CFBundleName"))
    return True


_COMBINATION = re.compile(r"\bCtrl((?:\+(?:Shift|Alt))*)\+(?=\S)")


def native_shortcut_text(text: str, macos: bool = IS_MACOS) -> str:
    """Troca "Ctrl+V" por "⌘V" nos textos exibidos no macOS.

    No macOS o Qt já associa Ctrl a ⌘ (atalhos, Ctrl + clique e Ctrl + roda);
    só os textos escritos à mão (dicas, tutoriais e ajuda) precisam da troca.
    Combinações seguem a ordem da Apple: ⌥ Option, ⇧ Shift e ⌘ Command.
    Formas soltas, como "Ctrl + clique" ou "Segure Ctrl", viram "⌘ + clique"
    e "Segure ⌘".
    """
    if not macos or "Ctrl" not in text:
        return text

    def combination(match: re.Match) -> str:
        modifiers = match.group(1)
        return ("⌥" if "Alt" in modifiers else "") + ("⇧" if "Shift" in modifiers else "") + "⌘"

    return re.sub(r"\bCtrl\b", "⌘", _COMBINATION.sub(combination, text))
