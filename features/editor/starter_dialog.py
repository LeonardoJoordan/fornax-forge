"""Escolha visual de exemplos locais antes de iniciar uma nova composição."""
import math
from hashlib import sha256

from PySide6.QtCore import Qt, Signal, QSize, QSizeF, QRectF, QRect, QTimer, QEvent, QPoint, QLocale, QSignalBlocker
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QPen, QPageSize
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QLabel, QListWidget, QListWidgetItem,
                              QListView, QDialogButtonBox, QHBoxLayout, QSpinBox,
                              QStyledItemDelegate, QStyle, QStackedWidget, QWidget, QFrame)

from core.i18n import tr, current_locale
from core.themes import themed_style, theme_color, theme_manager
from core.dialog_buttons import style_dialog_button_box
from core.starter_templates import (starter_catalog, model_from_starter, organogram_from_starter,
                                    blank_model_document, LONG_TEXT_PAGE_MM)
from core.organogram import board_bounds, UNITS_PER_MM
from core.model_document import adapt_model_page, DEFAULT_NEW_MODEL_SIZE_MM
from core.model_types import MODEL_TYPES, type_title, type_description, CARDS, LONG_TEXT, ORGANOGRAM
from core.resources import object_icon_path, align_icon_path
from core.theme_icons import themed_svg_icon
from features.generator.renderer import NativeRenderer
from features.generator.organogram import OrganogramRenderer
from .starter_cache import window_cache, asset_snapshot, digest


TEMPLATE_DIMENSIONS_ROLE = Qt.ItemDataRole.UserRole + 2


def starter_dimensions(document):
    """Medidas físicas em largura × altura, com formato de papel quando exato."""
    if document.get('organogram') is not None:
        bounds = board_bounds(document['organogram'])
        width, height = bounds.width() / UNITS_PER_MM, bounds.height() / UNITS_PER_MM
    else:
        width, height = document.get('target_w_mm'), document.get('target_h_mm')
    if width is None or height is None:
        return tr('Dimensões ajustáveis')
    decimal = QLocale(current_locale()).decimalPoint()
    def number(value):
        return f'{value:.2f}'.rstrip('0').rstrip('.').replace('.', decimal)
    dimensions = f'{number(width)} × {number(height)} mm'
    # Ordenar apenas para reconhecer o formato; a legenda conserva a orientação.
    paper = QPageSize(QSizeF(min(width, height), max(width, height)),
                      QPageSize.Unit.Millimeter, '', QPageSize.SizeMatchPolicy.ExactMatch)
    if paper.id() != QPageSize.PageSizeId.Custom:
        dimensions += f' ({paper.name()})'
    return dimensions


def starter_thumbnail(document, provider=None):
    if document.get("organogram") is not None:
        # Usa a prévia completa para conservar camadas, textos e imagens do quadro.
        renderer = OrganogramRenderer(document, [], asset_provider=provider,
                                     layout_preview=True, fixed_layout=True)
        return QPixmap.fromImage(renderer.preview(max_side=320))
    renderer = NativeRenderer(adapt_model_page(document), asset_provider=provider)
    return renderer.render_to_pixmap(row_rich=None, max_side=320)


def thumbnail_icon(pixmap):
    """Área uniforme evita que o estilo do Qt recorte exemplos horizontais."""
    thumbnail = QPixmap(320, 232)
    thumbnail.fill(Qt.GlobalColor.transparent)
    fitted = pixmap.scaled(QSize(316, 228), Qt.AspectRatioMode.KeepAspectRatio,
                          Qt.TransformationMode.SmoothTransformation)
    painter = QPainter(thumbnail)
    painter.drawPixmap((320 - fitted.width()) // 2, (232 - fitted.height()) // 2, fitted)
    painter.end()
    return QIcon(thumbnail)


def blank_tile_pixmap(portrait=False):
    """Folha em branco com um "+", na orientação do tipo escolhido."""
    width, height = (103, 145) if portrait else (200, 145)
    blank = QPixmap(width, height)
    blank.fill(Qt.GlobalColor.white)
    painter = QPainter(blank)
    painter.setPen(QColor("#aab7c1"))
    painter.drawRect(1, 1, width - 3, height - 3)
    middle_x, middle_y = width // 2, height // 2
    painter.drawLine(middle_x - 10, middle_y, middle_x + 10, middle_y)
    painter.drawLine(middle_x, middle_y - 10, middle_x, middle_y + 10)
    painter.end()
    return blank


class StarterTileDelegate(QStyledItemDelegate):
    """Centraliza imagem e legenda em cada célula, mantendo as cores da arte."""

    def paint(self, painter, option, index):
        painter.save()
        try:
            painter.setClipRect(option.rect)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            offset = getattr(self.parent(), '_tile_offset', 0)
            tile = QRectF(option.rect).adjusted(12 + offset, 10, -12 + offset, -10)
            selected = bool(option.state & QStyle.StateFlag.State_Selected)
            hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
            if selected or hovered:
                painter.setBrush(QColor(theme_color('hover')))
                painter.setPen(QPen(QColor(theme_color('accent' if selected else 'border_strong')), 2 if selected else 1))
                painter.drawRoundedRect(tile, 7, 7)
            dimensions = str(index.data(TEMPLATE_DIMENSIONS_ROLE) or '')
            caption_height = option.fontMetrics.height() * 2
            dimensions_height = option.fontMetrics.height() if dimensions else 0
            dimensions_gap = 4 if dimensions else 0
            label_height = 10 + caption_height + dimensions_gap + dimensions_height
            image_size = QSize(320, 232).scaled(
                QSize(max(1, int(tile.width() - 24)), max(1, int(tile.height() - label_height - 16))),
                Qt.AspectRatioMode.KeepAspectRatio,
            )
            top = tile.center().y() - (image_size.height() + label_height) / 2
            image_rect = QRectF(tile.center().x() - image_size.width() / 2, top,
                                image_size.width(), image_size.height())
            icon = index.data(Qt.ItemDataRole.DecorationRole)
            if isinstance(icon, QIcon):
                icon.paint(painter, image_rect.toRect(), Qt.AlignmentFlag.AlignCenter, QIcon.Mode.Normal)
            painter.setFont(option.font)
            painter.setPen(QColor(theme_color('text')))
            caption = QRectF(tile.left() + 8, image_rect.bottom() + 10, tile.width() - 16, caption_height)
            title = str(index.data(Qt.ItemDataRole.DisplayRole) or '')
            flags = Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap
            painter.drawText(caption, flags, title)
            if dimensions:
                actual_height = min(caption_height, option.fontMetrics.boundingRect(
                    QRect(0, 0, int(caption.width()), caption_height), flags, title).height())
                size_rect = QRectF(caption.left(), caption.top() + actual_height + dimensions_gap,
                                   caption.width(), dimensions_height)
                painter.setPen(QColor(theme_color('muted')))
                painter.drawText(size_rect, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                                 option.fontMetrics.elidedText(dimensions, Qt.TextElideMode.ElideRight, int(size_rect.width())))
        finally:
            painter.restore()


class StarterGallery(QListWidget):
    """Divide o espaço visível igualmente; telas pequenas mantêm a rolagem."""

    def __init__(self):
        super().__init__()
        self.setItemDelegate(StarterTileDelegate(self))
        self.setSpacing(0)
        self.setMouseTracking(True)
        self.setMovement(QListView.Movement.Snap)
        self.setDragEnabled(False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._layout_timer = QTimer(self)
        self._layout_timer.setSingleShot(True)
        self._layout_timer.timeout.connect(self._distribute_tiles)
        self.model().rowsInserted.connect(lambda *_: self._layout_timer.start(0))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._layout_timer.start(0)

    def viewportEvent(self, event):
        result = super().viewportEvent(event)
        if event.type() == QEvent.Type.Resize and hasattr(self, '_layout_timer'):
            self._layout_timer.start(0)
        return result

    def _distribute_tiles(self):
        if not self.count():
            return
        viewport = self.viewport().size()
        # O QListView reserva espaço para a barra ao calcular a quebra de linha,
        # mesmo antes de exibi-la. Usar a área máxima evita alternar a grade
        # entre duas e três colunas durante o ajuste das barras de rolagem.
        maximum = self.maximumViewportSize()
        scrollbar = self.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent)
        width, height = max(1, maximum.width() - scrollbar - 4), max(1, maximum.height() - 4)
        max_columns = min(self.count(), max(1, width // 220))
        rows = math.ceil(self.count() / max_columns)
        columns = math.ceil(self.count() / rows)
        size = QSize(max(1, width // columns), max(190, height // rows))
        self._tile_offset = max(0, (viewport.width() - size.width() * columns) / 2)
        if self.gridSize() != size:
            self.setGridSize(size)
            for row in range(self.count()):
                self.item(row).setSizeHint(size)
            self.doItemsLayout()
        # Centraliza também uma última linha incompleta (por exemplo, três
        # estruturas na primeira linha e duas na segunda).
        last_count = self.count() % columns
        for index in range(self.count()):
            row, column = divmod(index, columns)
            offset = (columns - last_count) * size.width() // 2 if last_count and row == rows - 1 else 0
            self.setPositionForIndex(QPoint(column * size.width() + offset, row * size.height()),
                                     self.model().index(index, 0))
        self.viewport().update()


TYPE_ICONS = {
    CARDS: lambda: object_icon_path('square-user-round'),
    LONG_TEXT: lambda: align_icon_path('paragraph'),
    ORGANOGRAM: lambda: object_icon_path('organogram'),
}


class ModelTypeCard(QFrame):
    """Cartão quadrado de um tipo de modelo: ícone, nome e para que serve.

    É um QFrame, e não um QPushButton, porque o estilo comum das janelas fixa
    a altura e o enchimento dos botões, o que esmagava o conteúdo.
    """
    clicked = Signal()

    def __init__(self, kind, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.setObjectName('modelTypeCard')
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setAccessibleName(type_title(kind))
        self.setAccessibleDescription(type_description(kind))
        self.setToolTip(type_description(kind))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 22, 18, 18)
        layout.setSpacing(10)
        self.icon = QLabel(self)
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon.setFixedHeight(72)
        self.title = QLabel(type_title(kind), self)
        self.title.setWordWrap(True)
        self.title.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        themed_style(self.title, "font-size: 16px; font-weight: 700; color: @text@; background: transparent;"
                                 " border: none;")
        self.description = QLabel(type_description(kind), self)
        self.description.setWordWrap(True)
        self.description.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        themed_style(self.description, "color: @muted@; background: transparent; border: none;")
        layout.addWidget(self.icon)
        layout.addWidget(self.title)
        layout.addWidget(self.description, 1)
        for label in (self.icon, self.title, self.description):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._refresh_icon()
        _connect_theme(self, self._refresh_icon)
        themed_style(self, "QFrame#modelTypeCard { background: @surface@; border: 1px solid @border@;"
                           " border-radius: 14px; }"
                           " QFrame#modelTypeCard:hover { background: @hover@; border-color: @border_strong@; }"
                           " QFrame#modelTypeCard:focus { border: 2px solid @accent@; }")

    def _refresh_icon(self):
        self.icon.setPixmap(themed_svg_icon(TYPE_ICONS[self.kind]()).pixmap(QSize(56, 56)))

    def click(self):
        self.clicked.emit()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.click()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.click()
            return
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            # Setas andam entre os cartões, como numa linha de botões.
            self.focusNextPrevChild(event.key() == Qt.Key.Key_Right)
            return
        super().keyPressEvent(event)


def _connect_theme(widget, callback):
    """Refaz o ícone ao trocar de tema enquanto o cartão existir."""
    from shiboken6 import isValid
    manager = theme_manager()

    def refresh():
        if isValid(widget):
            callback()

    def disconnect(*_):
        try:
            manager.changed.disconnect(refresh)
        except Exception:  # O gerenciador pode já ter sido destruído.
            pass
    manager.changed.connect(refresh)
    widget.destroyed.connect(disconnect)


class ModelTypeRow(QWidget):
    """Três cartões lado a lado, sempre quadrados e centralizados."""

    GAP = 16
    MAX_SIDE = 300

    def __init__(self, cards, parent=None):
        super().__init__(parent)
        self.cards = cards
        for card in cards:
            card.setParent(self)
        self.setMinimumHeight(200)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        count = len(self.cards)
        side = int(min(self.MAX_SIDE, (self.width() - self.GAP * (count - 1)) / count, self.height()))
        side = max(1, side)
        # Quadrados quando cabe; em janelas pequenas, mais altos que largos
        # para o texto não ser cortado.
        needed = max(card.layout().totalHeightForWidth(side) for card in self.cards)
        height = max(1, min(max(side, needed), self.height()))
        left = (self.width() - (side * count + self.GAP * (count - 1))) // 2
        top = max(0, (self.height() - height) // 2)
        for index, card in enumerate(self.cards):
            card.setGeometry(left + index * (side + self.GAP), top, side, height)


class StarterDialog(QDialog):
    def __init__(self, kind, parent=None, *, document=None, model_type=None):
        super().__init__(parent)
        if model_type is not None and model_type not in MODEL_TYPES:
            raise ValueError(f"Tipo de modelo desconhecido: {model_type!r}.")
        self.kind, self.document = kind, document
        # "Novo modelo" começa pela escolha do tipo, a menos que ele já venha dado.
        self.model_type = model_type
        self._type_chosen_here = False
        self.result_document = self.asset_provider = None
        self._templates = {}
        self._starter_valid = True
        self._preview_assets = None
        self._preview_validator = None
        self._preview_cache = window_cache(parent or self)
        self.setWindowTitle(tr("Novo modelo") if kind == "model" else tr("Adicionar organograma"))
        self.resize(820, 620)
        self.setMinimumSize(620, 440)
        outer = QVBoxLayout(self)
        self.pages = QStackedWidget(self)
        outer.addWidget(self.pages, 1)
        self.type_page = self._build_type_page()
        self.pages.addWidget(self.type_page)
        gallery_page = QWidget(self)
        layout = QVBoxLayout(gallery_page)
        layout.setContentsMargins(0, 0, 0, 0)
        self.pages.addWidget(gallery_page)
        self.gallery_title = title = QLabel(tr("Escolha um ponto de partida"))
        themed_style(title, "font-size: 20px; font-weight: 700; color: @text@;")
        layout.addWidget(title)
        hint = QLabel(tr("Escolha um exemplo e personalize no editor.") if kind == "model" else
                      tr("Escolha uma estrutura. Todos os blocos usarão o cartão da Página 1."))
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.gallery = StarterGallery()
        self.gallery.setObjectName("starterGallery")
        self.gallery.setViewMode(QListView.ViewMode.IconMode)
        self.gallery.setResizeMode(QListView.ResizeMode.Adjust)
        self.gallery.setIconSize(QSize(200, 145))
        self.gallery.setGridSize(QSize(245, 210))
        self.gallery.setWordWrap(True)
        self.gallery.setUniformItemSizes(True)
        themed_style(self.gallery, "QListWidget { background: @surface@; color: @text@; border: 1px solid @border@; border-radius: 8px; }")
        layout.addWidget(self.gallery, 1)
        self.details = QLabel()
        self.details.setWordWrap(True)
        layout.addWidget(self.details)
        self.grid_controls = QHBoxLayout()
        self.columns, self.rows = QSpinBox(), QSpinBox()
        for spin, value in ((self.columns, 5), (self.rows, 4)):
            spin.setRange(1, 100)
            spin.setValue(value)
            spin.setKeyboardTracking(False)
        self.grid_labels = [QLabel(tr("Colunas")), QLabel(tr("Linhas"))]
        for label, control in zip(self.grid_labels, (self.columns, self.rows)):
            self.grid_controls.addWidget(label)
            self.grid_controls.addWidget(control)
        self.grid_controls.addStretch()
        layout.addLayout(self.grid_controls)
        self.error = QLabel()
        self.error.setWordWrap(True)
        themed_style(self.error, "color: @danger@;")
        layout.addWidget(self.error)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Usar modelo") if kind == "model" else tr("Usar estrutura"))
        self.back_button = self.buttons.addButton(tr("Voltar"), QDialogButtonBox.ButtonRole.ResetRole)
        self.back_button.setToolTip(tr("Voltar à escolha do tipo de modelo"))
        self.back_button.clicked.connect(self.show_type_page)
        style_dialog_button_box(self.buttons)
        outer.addWidget(self.buttons)
        self.gallery.currentItemChanged.connect(self._selection_changed)
        self.gallery.itemDoubleClicked.connect(lambda *_: self.accept())
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self._grid_timer = QTimer(self)
        self._grid_timer.setSingleShot(True)
        self._grid_timer.setInterval(100)
        self._grid_timer.timeout.connect(self._update_grid_preview)
        self.columns.valueChanged.connect(lambda *_: self._grid_timer.start())
        self.rows.valueChanged.connect(lambda *_: self._grid_timer.start())
        # Vincular o cache antes de registrar o diálogo: o vínculo limpa os
        # diálogos registrados no escopo anterior.
        self._cache_error = None
        try:
            self._bind_preview_cache()
        except Exception as error:
            self._starter_valid = False
            self._cache_error = str(error)
        self._preview_cache.dialogs.add(self)
        if kind == "model" and model_type is None:
            self.show_type_page()
        else:
            self._show_gallery()

    def _build_type_page(self):
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        title = QLabel(tr("Que tipo de modelo você vai criar?"), page)
        themed_style(title, "font-size: 20px; font-weight: 700; color: @text@;")
        layout.addWidget(title)
        hint = QLabel(tr("Cada tipo abre um editor com as ferramentas da sua finalidade. "
                         "O tipo não muda depois."), page)
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.type_buttons = {}
        for kind in MODEL_TYPES:
            card = ModelTypeCard(kind)
            card.clicked.connect(lambda chosen=kind: self.choose_model_type(chosen))
            self.type_buttons[kind] = card
        row = ModelTypeRow(list(self.type_buttons.values()), page)
        layout.addSpacing(12)
        layout.addWidget(row, 1)
        return page

    def show_type_page(self):
        self.pages.setCurrentWidget(self.type_page)
        self.setWindowTitle(tr("Novo modelo"))
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).hide()
        self.back_button.hide()
        self.type_buttons[self.model_type or CARDS].setFocus()

    def choose_model_type(self, kind):
        if kind not in MODEL_TYPES:
            raise ValueError(f"Tipo de modelo desconhecido: {kind!r}.")
        if kind != self.model_type or not self.gallery.count():
            self.model_type = kind
            self._populate_gallery()
        self._type_chosen_here = True
        self._show_gallery()

    def _show_gallery(self):
        if not self.gallery.count():
            self._populate_gallery()
        self.pages.setCurrentIndex(1)
        if self.kind == "model" and self.model_type:
            self.setWindowTitle(tr("Novo modelo — {tipo}").format(tipo=type_title(self.model_type)))
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).show()
        self.back_button.setVisible(self._type_chosen_here)
        self.gallery.setFocus()

    def _blank_dimensions(self):
        kind = self.model_type or CARDS
        if self.kind != "model" or kind == ORGANOGRAM:
            return tr('Dimensões ajustáveis')  # O quadro cresce com os blocos.
        width, height = LONG_TEXT_PAGE_MM if kind == LONG_TEXT else DEFAULT_NEW_MODEL_SIZE_MM
        return starter_dimensions({'target_w_mm': width, 'target_h_mm': height})

    def _populate_gallery(self):
        """Monta a galeria do tipo atual: em branco primeiro, depois os exemplos."""
        kind, document, parent = self.kind, self.document, self.parent()
        self._grid_timer.stop()
        with QSignalBlocker(self.gallery):
            self.gallery.clear()
        self._templates = {}
        portrait = kind == "model" and self.model_type == LONG_TEXT
        self._add_tile(None, tr("Começar em branco"), tr("Crie sua própria composição no editor."),
                       blank_tile_pixmap(portrait), self._blank_dimensions())
        errors = []
        if self._cache_error:
            errors.append(self._cache_error)
        try:
            if not self._starter_valid:
                templates = ()
            elif kind == "model":
                templates = starter_catalog(kind, model_type=self.model_type or CARDS)
            else:
                templates = starter_catalog(kind)
        except Exception as error:
            templates = ()
            errors.append(str(error))
        for template in templates:
            try:
                source_stamp = sha256(template.path.read_bytes()).hexdigest()
                preview, provider = (model_from_starter(template) if kind == "model" else
                                     (organogram_from_starter(document, template,
                                         columns=self.columns.value() if template.configurable_grid else None,
                                         rows=self.rows.value() if template.configurable_grid else None),
                                      getattr(parent, "_fornax_asset_provider", None)))
                self._templates[template.id] = template
                self._add_tile(template.id, tr(template.title), tr(template.description), self._cached_thumbnail(preview, provider, template, source_stamp=source_stamp),
                               starter_dimensions(preview))
            except Exception as error:
                errors.append(f"{template.title}: {error}")
        self._catalog_error = "\n".join(errors)
        self.gallery.setCurrentRow(0)
        self._selection_changed(self.gallery.currentItem(), None)

    def _bind_preview_cache(self):
        scope = ('model',)
        if self.kind == 'organogram':
            parent = self.parent()
            manager = getattr(parent, '_fornax_session_manager', None)
            path = getattr(parent, '_fornax_path', None)
            authorization = None
            if path and manager:
                token = manager.issue_token(path)
                authorization = (token.model_id, token.revision_id, token.generation)
                self._preview_validator = lambda: manager.token_is_current(token)
            elif getattr(parent, '_fornax_mode', None) in ('full', 'signatures'):
                raise PermissionError('A autorização do modelo não está mais disponível.')
            scope = ('organogram', digest(self.document), authorization)
        self._preview_cache.bind(scope, self._preview_validator)

    def _cached_thumbnail(self, preview, provider, template, *, source_stamp=None):
        if not self._starter_valid or (self._preview_validator and not self._preview_validator()):
            self._discard_starter_preview()
            raise PermissionError('A autorização do modelo não está mais disponível.')
        source = sha256(template.path.read_bytes()).hexdigest()
        # Não publicar uma miniatura sob a identidade de um exemplo substituído
        # entre sua leitura e a renderização. A próxima abertura usa o novo arquivo.
        if source_stamp is not None and source != source_stamp:
            return starter_thumbnail(preview, provider)
        parameters = ((self.columns.value(), self.rows.value()) if template.configurable_grid else None)
        recipe = [self.kind, source, self.document if self.kind == 'organogram' else preview, parameters]
        assets = None
        if self.kind == 'organogram':
            # Um snapshot do cartão alimenta os cinco exemplos desta abertura.
            if self._preview_assets is None:
                self._preview_assets = asset_snapshot(preview, provider)
            assets = self._preview_assets
        return self._preview_cache.preview(preview, provider, recipe, starter_thumbnail, assets=assets)

    def _discard_starter_preview(self):
        self._starter_valid = False
        self.document = self._preview_assets = self._preview_validator = None
        self.result_document = self.asset_provider = None
        for row in range(self.gallery.count()):
            self.gallery.item(row).setIcon(QIcon())
        self.reject()

    def done(self, result):
        if hasattr(self, '_grid_timer'):
            self._grid_timer.stop()
        self.document = self._preview_assets = None
        if result != QDialog.DialogCode.Accepted:
            self._preview_validator = None
            self.result_document = self.asset_provider = None
            self._preview_cache.dialogs.discard(self)
        # Só o resultado aceito fica disponível até sua transferência ao editor.
        for row in range(self.gallery.count()):
            self.gallery.item(row).setIcon(QIcon())
        super().done(result)
        if result != QDialog.DialogCode.Accepted:
            self.deleteLater()

    def take_result(self):
        """Entrega a cópia escolhida e libera o diálogo oculto e seus providers."""
        if self._preview_validator and not self._preview_validator():
            self._discard_starter_preview()
        result = self.result_document, self.asset_provider
        self.result_document = self.asset_provider = self._preview_validator = None
        self._preview_cache.dialogs.discard(self)
        self.deleteLater()
        return result

    def _add_tile(self, identity, title, description, pixmap, dimensions):
        item = QListWidgetItem(thumbnail_icon(pixmap), title)
        item.setSizeHint(QSize(235, 200))
        item.setData(Qt.ItemDataRole.UserRole, identity)
        item.setData(Qt.ItemDataRole.UserRole + 1, description)
        self._set_tile_dimensions(item, dimensions)
        item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.gallery.addItem(item)

    def _set_tile_dimensions(self, item, dimensions):
        item.setData(TEMPLATE_DIMENSIONS_ROLE, dimensions)
        item.setData(Qt.ItemDataRole.AccessibleTextRole, f'{item.text()}\n{dimensions}')
        item.setToolTip(f'{item.data(Qt.ItemDataRole.UserRole + 1)}\n{dimensions}')

    def _selection_changed(self, item, _previous):
        if item is None:
            return
        template = self._templates.get(item.data(Qt.ItemDataRole.UserRole))
        grid = bool(template and template.configurable_grid)
        for widget in (*self.grid_labels, self.columns, self.rows):
            widget.setVisible(grid)
        self.details.setText(item.data(Qt.ItemDataRole.UserRole + 1))
        self.error.setText(self._catalog_error)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(True)
        if grid:
            self._update_grid_preview()

    def _update_grid_preview(self):
        item = self.gallery.currentItem()
        template = self._templates.get(item.data(Qt.ItemDataRole.UserRole)) if item else None
        if not template or not template.configurable_grid:
            return
        try:
            source_stamp = sha256(template.path.read_bytes()).hexdigest()
            self._preview_assets = None
            preview = organogram_from_starter(self.document, template, columns=self.columns.value(), rows=self.rows.value())
            item.setIcon(thumbnail_icon(self._cached_thumbnail(preview, getattr(self.parent(), "_fornax_asset_provider", None), template, source_stamp=source_stamp)))
            self._set_tile_dimensions(item, starter_dimensions(preview))
            self.details.setText(tr("{colunas} × {linhas} · {quantidade} posições. Você poderá ajustar o bloco no editor.").format(colunas=self.columns.value(), linhas=self.rows.value(), quantidade=self.columns.value() * self.rows.value()))
            self.error.setText(self._catalog_error)
            self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(True)
        except Exception as error:
            self.error.setText(str(error))
            self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)

    def accept(self):
        if self.pages.currentWidget() is self.type_page:
            return
        if not self._starter_valid or (self._preview_validator and not self._preview_validator()):
            self._discard_starter_preview()
            return
        item = self.gallery.currentItem()
        if item is None:
            return
        template = self._templates.get(item.data(Qt.ItemDataRole.UserRole))
        try:
            if self.kind == "model":
                kind = self.model_type or CARDS
                if template:
                    self.result_document, self.asset_provider = model_from_starter(template)
                    # Exemplos antigos não trazem o tipo; o catálogo diz qual é.
                    self.result_document["model_type"] = template.model_type or kind
                else:
                    self.result_document, self.asset_provider = blank_model_document(kind), None
            else:
                self.result_document = organogram_from_starter(self.document, template, columns=self.columns.value(), rows=self.rows.value())
            super().accept()
        except Exception as error:
            self.error.setText(str(error))
