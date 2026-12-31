from core.control_sizes import BUTTON, FIELD, PREVIEW
from core.spinbox_buttons import hide_spin_buttons
from core.themes import paint_paper_shadow, themed_style, theme_color, theme_manager
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
                               QButtonGroup, QComboBox, QPushButton, QSpinBox, QStackedWidget)
from PySide6.QtCore import Qt, Signal, QSignalBlocker, QSize, QRectF
from PySide6.QtGui import (
    QFontMetrics, QImageReader, QPainter, QPixmap, QRegion, QResizeEvent,
)
from pathlib import Path
from core.resources import navigation_icon_path
from core.theme_icons import themed_svg_icon
from core.i18n import tr

class ResizingLabel(QLabel):
    """QLabel que redimensiona a imagem interna automaticamente mantendo proporção."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumHeight(200)
        self._pixmap = None

    def set_image_path(self, path: str):
        image_path = Path(path) if path else None
        if not image_path or not image_path.exists():
            self._pixmap = None
            self.setText(tr("Sem imagem"))
            return

        reader = QImageReader(str(image_path))
        reader.setAutoTransform(True)
        image = reader.read()
        if image.isNull():
            self._pixmap = None
            self.setText(tr("Erro na prévia"))
            return

        self._pixmap = QPixmap.fromImage(image)
        self._update_view()

    def set_pixmap_direct(self, pixmap: QPixmap):
        if not pixmap or pixmap.isNull():
            self._pixmap = None
            self.setText(tr("Erro na prévia"))
        else:
            self._pixmap = pixmap
            self._update_view()

    def set_message(self, text: str):
        self._pixmap = None
        self.setText(text)

    def resizeEvent(self, event: QResizeEvent):
        self._update_view()
        super().resizeEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._pixmap is None or theme_manager().theme_id != 'graphite':
            return
        # O contorno fica só na margem, sem alterar a imagem da prévia.
        page = self.style().itemPixmapRect(self.contentsRect(), self.alignment(), self.pixmap())
        with QPainter(self) as painter:
            painter.setClipRegion(event.region().subtracted(QRegion(page)))
            paint_paper_shadow(painter, QRectF(page), QRectF(event.rect()))

    def _update_view(self):
        if self._pixmap and not self._pixmap.isNull():
            w = max(1, self.contentsRect().width())
            h = max(1, self.contentsRect().height())
            scaled = self._pixmap.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            super().setPixmap(scaled)
        elif not self.text():
            self.setText(tr("Sem prévia"))

    
class PreviewPanel(QWidget):
    modeChanged = Signal(str)
    indexRequested = Signal(int)
    pageChanged = Signal(int)
    newModelRequested = Signal()

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.cbo_models = QComboBox()
        self.cbo_models.setMinimumHeight(FIELD)

        self.page_selector = QWidget()
        self.page_selector.setObjectName("previewFaces")
        page_selector_layout = QHBoxLayout(self.page_selector)
        # Repete a folga inferior da navegação para os seletores de face.
        # Como a prévia ocupa o espaço elástico, ela é quem cede esses pixels;
        # o topo do painel continua alinhado com a tabela de dados.
        page_selector_layout.setContentsMargins(0, 8, 0, 8)
        page_selector_layout.setSpacing(5)
        page_selector_layout.addStretch(1)
        self.btn_front = QPushButton(tr("Frente"))
        self.btn_back = QPushButton(tr("Verso"))
        self.btn_item = QPushButton(tr("Item"))
        self.btn_print = QPushButton(tr("Impressão"))
        self.view_buttons = (self.btn_front, self.btn_back, self.btn_item, self.btn_print)
        self._size_view_buttons()
        for index, button in enumerate((self.btn_front, self.btn_back)):
            button.clicked.connect(lambda checked=False, value=index: self.pageChanged.emit(value))
            page_selector_layout.addWidget(button)
        page_selector_layout.addStretch(1)
        layout.addWidget(self.page_selector)

        self.preview = ResizingLabel()
        self.preview.setText(tr("Nenhum modelo selecionado"))
        self.preview.setFrameShape(QFrame.Shape.NoFrame)
        self.preview.setContentsMargins(16, 14, 16, 14)
        themed_style(self.preview, "background-color: @canvas@; border: none;")
        self.preview_stack = QStackedWidget()
        self.preview_stack.addWidget(self.preview)
        self.empty_library = QWidget()
        empty_layout = QVBoxLayout(self.empty_library)
        empty_layout.addStretch()
        notice = QFrame()
        notice.setObjectName('emptyLibraryNotice')
        notice.setMaximumWidth(330)
        themed_style(notice, 'QFrame#emptyLibraryNotice { background: @surface@; border: 1px solid @border@; border-radius: 10px; }')
        notice_layout = QVBoxLayout(notice)
        notice_layout.setContentsMargins(30, 48, 30, 48)
        notice_layout.setSpacing(18)
        title = QLabel(tr('Crie um modelo para começar'))
        title.setWordWrap(True)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        themed_style(title, 'font-size: 18px; font-weight: bold;')
        notice_layout.addWidget(title)
        hint = QLabel(tr('Escolha um ponto de partida em Novo modelo ou importe um modelo existente.'))
        hint.setWordWrap(True)
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        notice_layout.addWidget(hint)
        self.btn_create_model = QPushButton(tr('Criar modelo'))
        self.btn_create_model.setObjectName('primary')
        self.btn_create_model.clicked.connect(self.newModelRequested)
        notice_layout.addWidget(self.btn_create_model)
        empty_layout.addWidget(notice, 0, Qt.AlignmentFlag.AlignCenter)
        empty_layout.addStretch()
        self.preview_stack.addWidget(self.empty_library)
        layout.addWidget(self.preview_stack, 1)

        navigation_bar = QHBoxLayout()
        navigation_bar.setContentsMargins(8, 7, 8, 8)
        navigation_bar.setSpacing(0)

        # Em larguras pequenas, a margem esquerda cede espaço à contagem.
        # Nas demais, equilibra a ação contextual para centralizar a navegação.
        self.unlock_balance_spacer = QWidget()
        self.unlock_balance_spacer.setObjectName("modelLockBalance")
        self.unlock_balance_spacer.setMaximumWidth(150)
        self.unlock_balance_spacer.setEnabled(False)
        navigation_bar.addWidget(self.unlock_balance_spacer, 1)

        navigation_stack = QVBoxLayout()
        navigation_stack.setContentsMargins(0, 0, 0, 0)
        navigation_stack.setSpacing(4)

        page_navigation = QHBoxLayout()
        page_navigation.setContentsMargins(0, 0, 0, 0)
        page_navigation.setSpacing(3)
        page_navigation.addStretch(1)

        self.btn_previous = QPushButton()
        self.btn_previous.setObjectName("previewPrevious")
        self.btn_previous.setFixedSize(PREVIEW, PREVIEW)
        self.btn_previous.setToolTip(tr("Item anterior"))
        page_navigation.addWidget(self.btn_previous)

        self.lbl_navigation_kind = QLabel(tr("Item"))
        self.lbl_navigation_kind.setObjectName("previewNavigationLabel")
        # Largura do maior nome no idioma escolhido, para as setas não mudarem de
        # lugar ao trocar de modo. "Elemento", em espanhol, não cabia em 48 px.
        self.lbl_navigation_kind.ensurePolished()
        metrics = self.lbl_navigation_kind.fontMetrics()
        widest = max(metrics.horizontalAdvance(tr(kind)) for kind in ("Item", "Folha", "Quadro"))
        self.lbl_navigation_kind.setFixedWidth(max(48, widest + 12))
        self.lbl_navigation_kind.setAlignment(Qt.AlignmentFlag.AlignCenter)
        page_navigation.addWidget(self.lbl_navigation_kind)

        self.spin_navigation = QSpinBox()
        self.spin_navigation.setObjectName("previewNavigationIndex")
        hide_spin_buttons(self.spin_navigation)
        self.spin_navigation.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.spin_navigation.setFixedSize(56, PREVIEW)
        self.spin_navigation.setRange(1, 1)
        self.spin_navigation.valueChanged.connect(lambda value: self.indexRequested.emit(value - 1))
        page_navigation.addWidget(self.spin_navigation)

        self.lbl_navigation_total = QLabel(tr("de {total}").format(total=0))
        self.lbl_navigation_total.setObjectName("previewNavigationLabel")
        self.lbl_navigation_total.setFixedWidth(60)
        self.lbl_navigation_total.setAlignment(Qt.AlignmentFlag.AlignCenter)
        page_navigation.addWidget(self.lbl_navigation_total)

        self.btn_next = QPushButton()
        self.btn_next.setObjectName("previewNext")
        self.btn_next.setFixedSize(PREVIEW, PREVIEW)
        self.btn_next.setToolTip(tr("Próximo item"))
        page_navigation.addWidget(self.btn_next)
        page_navigation.addStretch(1)
        navigation_stack.addLayout(page_navigation)

        mode_navigation = QHBoxLayout()
        mode_navigation.setContentsMargins(0, 0, 0, 0)
        mode_navigation.setSpacing(5)
        mode_navigation.addStretch(1)
        # O grupo mantém sempre um dos dois marcado, também ao clicar no atual.
        self.mode_group = QButtonGroup(self)
        for button, mode in ((self.btn_item, "item"), (self.btn_print, "sheet")):
            self.mode_group.addButton(button)
            button.clicked.connect(lambda checked=False, value=mode: self.modeChanged.emit(value))
            mode_navigation.addWidget(button)
        mode_navigation.addStretch(1)
        navigation_stack.addLayout(mode_navigation)
        navigation_bar.addLayout(navigation_stack, 1)
        navigation_bar.addSpacing(6)

        self.unlock_action_slot = QWidget()
        self.unlock_action_slot.setObjectName("modelLockActionSlot")
        self.unlock_action_slot.setFixedWidth(144)
        unlock_action_layout = QHBoxLayout(self.unlock_action_slot)
        unlock_action_layout.setContentsMargins(0, 0, 0, 0)
        self.btn_unlock_model = QPushButton(tr("Desbloquear modelo"))
        self.btn_unlock_model.setObjectName("unlockModel")
        self.btn_unlock_model.setFixedSize(144, BUTTON)
        self.btn_unlock_model.setVisible(False)
        unlock_action_layout.addWidget(self.btn_unlock_model)
        navigation_bar.addWidget(
            self.unlock_action_slot, 0,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
        )
        self.navigation_widget = QWidget()
        self.navigation_widget.setObjectName("previewNavigation")
        self.navigation_widget.setLayout(navigation_bar)
        layout.addWidget(self.navigation_widget)

        self.btn_previous.clicked.connect(lambda: self.indexRequested.emit(self.spin_navigation.value() - 2))
        self.btn_next.clicked.connect(lambda: self.indexRequested.emit(self.spin_navigation.value()))
        def refresh_navigation_icons():
            self.btn_previous.setIcon(themed_svg_icon(navigation_icon_path("left-arrow")))
            self.btn_previous.setIconSize(QSize(16, 16))
            self.btn_next.setIcon(themed_svg_icon(navigation_icon_path("right-arrow")))
            self.btn_next.setIconSize(QSize(16, 16))
        refresh_navigation_icons()
        manager = theme_manager()
        manager.changed.connect(refresh_navigation_icons)
        def disconnect_navigation_icons():
            try:
                manager.changed.disconnect(refresh_navigation_icons)
            except (RuntimeError, TypeError):
                pass
        self.destroyed.connect(disconnect_navigation_icons)
        self.set_navigation("item", 0, 0, sheet_available=False)
        self.set_page_navigation(1, 0)

    def set_model_lock_state(self, visible: bool, *, unlocked: bool = False):
        """Alterna a ação de segurança sem deslocar a navegação central."""
        self.btn_unlock_model.setVisible(visible)
        self.btn_unlock_model.setEnabled(True)
        self.btn_unlock_model.setText(
            tr("Bloquear modelo") if unlocked else tr("Desbloquear modelo")
        )
        self.btn_unlock_model.setToolTip(
            tr("Remover imediatamente o acesso ao conteúdo protegido") if unlocked else
            tr("Digite a senha para acessar o modelo completo")
        )

    def _size_view_buttons(self):
        """Frente, Verso, Item e Impressão com o mesmo tamanho em cada idioma."""
        font = self.btn_item.font()
        font.setPixelSize(12)
        metrics = QFontMetrics(font)
        width = max(84, 24 + max(metrics.horizontalAdvance(button.text()) for button in self.view_buttons))
        for button in self.view_buttons:
            button.setObjectName("previewPageButton")
            button.setCheckable(True)
            button.setFixedSize(width, PREVIEW)

    def set_navigation(self, mode: str, index: int, total: int, *, sheet_available: bool,
                       organogram: bool = False):
        wanted = "sheet" if mode == "sheet" and sheet_available else "item"
        self.btn_print.setEnabled(sheet_available)
        (self.btn_print if wanted == "sheet" else self.btn_item).setChecked(True)

        total = max(0, total)
        index = min(max(0, index), max(0, total - 1))
        with QSignalBlocker(self.spin_navigation):
            self.spin_navigation.setRange(1, max(1, total))
            self.spin_navigation.setValue(index + 1)
        self.lbl_navigation_kind.setText(
            (tr("Quadro") if organogram else tr("Folha")) if wanted == "sheet" else tr("Item")
        )
        self.lbl_navigation_total.setText(tr("de {total}").format(total=total))
        self.spin_navigation.setToolTip(
            (tr("Organograma completo") if organogram else tr("Número da folha física"))
            if wanted == "sheet" else
            (tr("Cada linha corresponde a um cartão") if organogram else tr("Cada cópia é contada como um item"))
        )
        enabled = total > 0
        self.spin_navigation.setEnabled(enabled)
        self.btn_previous.setEnabled(enabled and index > 0)
        self.btn_next.setEnabled(enabled and index + 1 < total)
        self.btn_item.setToolTip(
            tr("Ver o cartão da Página 1") if organogram else tr("Ver um item por vez")
        )
        self.btn_print.setToolTip(
            tr("Ver o organograma completo") if organogram else
            tr("Ver a folha como ela será impressa") if sheet_available else
            tr("Escolha uma predefinição de impressão para ver a folha pronta")
        )

    def set_page_navigation(self, page_count: int, current_page: int):
        visible = page_count > 1
        self.page_selector.setVisible(visible)
        current_page = 1 if visible and current_page == 1 else 0
        with QSignalBlocker(self.btn_front):
            self.btn_front.setChecked(current_page == 0)
        with QSignalBlocker(self.btn_back):
            self.btn_back.setChecked(current_page == 1)

    def set_preview_text(self, text: str):
        self.set_empty_library(False)
        self.preview.set_message(text)

    def set_preview_image(self, path: str):
        self.set_empty_library(False)
        self.preview.set_image_path(path)

    def set_preview_pixmap(self, pixmap: QPixmap):
        self.set_empty_library(False)
        self.preview.set_pixmap_direct(pixmap)

    def set_empty_library(self, empty: bool):
        self.preview_stack.setCurrentWidget(self.empty_library if empty else self.preview)
        self.navigation_widget.setVisible(not empty)
        self.cbo_models.setEnabled(not empty)
        self.btn_item.setEnabled(not empty)
        if empty:
            self.preview.set_message('')
            self.set_navigation('item', 0, 0, sheet_available=False)
            self.set_page_navigation(1, 0)
            self.set_model_lock_state(False)
