"""Solta os objetos que o programa compilado prendia na memória para sempre.

Só existe no programa instalado, compilado pelo Nuitka. No código-fonte, nada
aqui tem efeito.

Ao compilar, o Nuitka troca ``SignalInstance.connect`` por uma versão que guarda
cada método ligado a um sinal numa lista, ``_protected``, e nunca a esvazia. O
método segura o objeto dele: cada geração deixava cerca de 30 MB na memória, e
cada editor fechado, 3 MB, até o programa encerrar ou a memória acabar.

**Não apagar os itens da lista.** Ela compensa um erro do PySide 6.11: ao
desfazer a ligação com um método compilado de um objeto que não é ``QObject``
(aqui, a caixa de texto do editor, ``DesignerBox``), o PySide solta uma
referência da função que nunca pegou. Sem a compensação, a função é destruída
ainda em uso e o programa cai sem aviso. Por isso cada método é trocado só pela
função dele: a conta continua certa, e o objeto fica livre.

A troca supõe que a classe do objeto exista até o fim do programa. Não ligue
sinais a métodos de classes criadas dentro de funções, a menos que sejam
``QObject``.
"""

from __future__ import annotations

from PySide6.QtCore import SignalInstance


def _held_methods() -> list | None:
    """A lista do Nuitka, ou None no código-fonte."""
    names = getattr(SignalInstance.connect, "__globals__", None)
    held = names.get("_protected") if isinstance(names, dict) else None
    return held if isinstance(held, list) else None


def release_connected_objects() -> int:
    """Solta os objetos guardados e devolve quantos eram.

    Chamar na thread da interface: objetos do Qt sem outro dono são destruídos
    aqui mesmo.
    """
    held = _held_methods()
    if not held:
        return 0
    # Outra thread pode acrescentar itens durante a troca: só mexe nos já vistos.
    seen = held[:]
    functions = [getattr(method, "im_func", method) for method in seen]
    held[:len(seen)] = functions
    return sum(function is not method for function, method in zip(functions, seen))
