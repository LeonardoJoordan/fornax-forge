"""Window placement: first opening and replacement of one window by another."""

# Barra de título e bordas: o sistema só as acrescenta depois de abrir a janela.
FRAME_WIDTH, FRAME_HEIGHT = 16, 48


def _room(screen):
    """O que sobra para a janela, sem a barra de tarefas nem a barra de título."""
    return screen.width() - FRAME_WIDTH, screen.height() - FRAME_HEIGHT


def resize_within_screen(dialog, width, height):
    """O tamanho pedido ou, em telas menores, o que couber na tela da janela de origem.

    O Qt já abre a janela no centro da outra e dentro da tela, mas não a encolhe: em
    1366 × 768, o OK e o Cancelar ficavam atrás da barra de tarefas.
    """
    room = _room((dialog.parentWidget() or dialog).screen().availableGeometry())
    dialog.resize(min(width, room[0]), min(height, room[1]))


def open_within_screen(window, size, minimum):
    """Primeira abertura: o tamanho pedido ou, em telas menores, o que couber.

    Em 1366 × 768, comum em computadores antigos, a janela passava da tela e
    escondia "Gerar material". Centralizar evita que o sistema a abra mais para
    baixo e esconda o botão do mesmo jeito.
    """
    screen = window.screen().availableGeometry()
    room = _room(screen)
    window.setMinimumSize(min(minimum[0], room[0]), min(minimum[1], room[1]))
    window.resize(min(size[0], room[0]), min(size[1], room[1]))
    window.move(screen.x() + (room[0] - window.width()) // 2,
                screen.y() + (room[1] - window.height()) // 2)


def transfer_window_geometry(source, target):
    # Qt's geometry snapshot includes the normal placement and maximized /
    # fullscreen state. restoreGeometry also handles native window placement;
    # setGeometry + setWindowState on a hidden Windows window can leave its
    # native client area maximized while QWidget keeps the restored size.
    target.restoreGeometry(source.saveGeometry())
