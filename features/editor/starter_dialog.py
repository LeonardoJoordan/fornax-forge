"""Escolha visual de exemplos locais antes de iniciar uma nova composição."""
import math
from hashlib import sha256

from PySide6.QtCore import Qt, QSize, QSizeF, QRectF, QRect, QTimer, QEvent, QPoint, QLocale, QSignalBlocker
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QPen, QPageSize, QLinearGradient, QFont
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QLabel, QListWidget, QListWidgetItem,
                              QListView, QDialogButtonBox, QHBoxLayout, QSpinBox,
                              QStyledItemDelegate, QStyle, QStackedWidget, QWidget, QAbstractButton, QSizePolicy)

from core.i18n import tr, current_locale
from core.themes import graphite_sheet, is_light_theme, sheet_color, themed_style, theme_manager
from core.backlight import install_backlight
from core.control_sizes import FIELD
from core.dialog_buttons import NEUTRAL_STYLE, style_dialog_button_box
from core.starter_templates import (starter_catalog, model_from_starter, organogram_from_starter,
                                    blank_model_document, LONG_TEXT_PAGE_MM)
from core.organogram import board_bounds, UNITS_PER_MM
from core.model_document import adapt_model_page, DEFAULT_NEW_MODEL_SIZE_MM
from core.model_types import MODEL_TYPES, type_title, type_description, CARDS, LONG_TEXT, ORGANOGRAM
from core.resources import ICONS_DIR, navigation_icon_path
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
    fitted = pixmap.scaled(QSize(308, 220), Qt.AspectRatioMode.KeepAspectRatio,
                          Qt.TransformationMode.SmoothTransformation)
    paper = fitted.rect()
    paper.moveCenter(thumbnail.rect().center())
    with QPainter(thumbnail) as painter:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 20))
        for pad in range(4):
            painter.drawRect(paper.adjusted(-pad, 2 - pad, pad, 2 + pad))
        painter.drawPixmap(paper.topLeft(), fitted)
    return QIcon(thumbnail)


def blank_tile_pixmap(portrait=False):
    """Folha em branco com um "+", na orientação do tipo escolhido."""
    width, height = (103, 145) if portrait else (200, 145)
    blank = QPixmap(width * 2, height * 2)
    blank.fill(Qt.GlobalColor.white)
    with QPainter(blank) as painter:
        painter.scale(2, 2)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#c3ccda"), 1, Qt.PenStyle.DashLine))
        painter.drawRoundedRect(7, 7, width - 14, height - 14, 3, 3)
        painter.translate(width / 2, height / 2)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#edf1f7"))
        painter.drawEllipse(QPoint(), 20, 20)
        painter.setPen(QPen(QColor("#54647c"), 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(-9, 0, 9, 0)
        painter.drawLine(0, -9, 0, 9)
    return blank


class StarterTileDelegate(QStyledItemDelegate):
    """Centraliza imagem e legenda em cada célula, mantendo as cores da arte."""

    def paint(self, painter, option, index):
        painter.save()
        try:
            painter.setClipRect(option.rect)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            tile = QRectF(option.rect).adjusted(6, 6, -6, -6)
            selected = bool(option.state & QStyle.StateFlag.State_Selected)
            hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
            edge = 'accent' if selected else 'border_strong' if hovered else 'border'
            painter.setBrush(QColor(sheet_color('hover' if hovered or selected else 'button')))
            painter.setPen(QPen(QColor(sheet_color(edge)), 1))
            painter.drawRoundedRect(tile, 12, 12)
            if selected:
                painter.save()
                painter.translate(tile.right() - 17, tile.top() + 17)
                painter.setBrush(QColor(sheet_color('accent')))
                painter.drawEllipse(QPoint(), 9, 9)
                painter.setPen(QPen(QColor(sheet_color('on_accent')), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawPolyline([QPoint(-4, 0), QPoint(-1, 3), QPoint(4, -3)])
                painter.restore()
            dimensions = str(index.data(TEMPLATE_DIMENSIONS_ROLE) or '')
            title_font = QFont(option.font)
            title_font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(title_font)
            title = str(index.data(Qt.ItemDataRole.DisplayRole) or '')
            flags = Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap
            metrics = painter.fontMetrics()
            caption_height = min(metrics.height() * 2, metrics.boundingRect(
                QRect(0, 0, int(tile.width()) - 16, metrics.height() * 2), flags, title).height())
            dimensions_height = option.fontMetrics.height() if dimensions else 0
            dimensions_gap = 4 if dimensions else 0
            label_height = 10 + caption_height + dimensions_gap + dimensions_height
            image_size = QSize(320, 232).scaled(
                QSize(max(1, int(tile.width() - 48)), max(1, int(tile.height() - label_height - 22))),
                Qt.AspectRatioMode.KeepAspectRatio,
            )
            top = tile.center().y() - (image_size.height() + label_height) / 2
            image_rect = QRectF(tile.center().x() - image_size.width() / 2, top,
                                image_size.width(), image_size.height())
            icon = index.data(Qt.ItemDataRole.DecorationRole)
            if isinstance(icon, QIcon):
                icon.paint(painter, image_rect.toRect(), Qt.AlignmentFlag.AlignCenter, QIcon.Mode.Normal)
            painter.setPen(QColor(sheet_color('text')))
            caption = QRectF(tile.left() + 8, image_rect.bottom() + 10, tile.width() - 16, caption_height)
            painter.drawText(caption, flags, title)
            if dimensions:
                size_rect = QRectF(caption.left(), caption.bottom() + dimensions_gap,
                                   caption.width(), dimensions_height)
                painter.setFont(option.font)
                painter.setPen(QColor(sheet_color('muted')))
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
        margin = max(0, (viewport.width() - size.width() * columns) // 2)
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
            self.setPositionForIndex(QPoint(margin + column * size.width() + offset, row * size.height()),
                                     self.model().index(index, 0))
        self.viewport().update()


# A luz acompanha a cor dos brilhos de cada ilustração.
_TYPE_COLORS = {CARDS: '#BAABFF', LONG_TEXT: '#FFB06A', ORGANOGRAM: '#6CDAC7'}


def _illustration(kind):
    return QIcon(str(ICONS_DIR / 'starters' / f'{kind}.svg'))


class ModelTypeCard(QAbstractButton):
    """Toda a linha é um botão, inclusive a ilustração e a descrição."""

    def __init__(self, kind, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.setObjectName('modelTypeCard')
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAccessibleName(type_title(kind))
        self.setAccessibleDescription(type_description(kind))
        self.setToolTip(type_description(kind))
        self.art = _illustration(kind)
        self.arrow = themed_svg_icon(navigation_icon_path('chevron-right'), 'muted')
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        layout = QVBoxLayout(self)
        layout.setSpacing(6)
        layout.addStretch()
        self.title = QLabel(type_title(kind))
        self.description = QLabel(type_description(kind))
        for label in (self.title, self.description):
            label.setWordWrap(True)
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            layout.addWidget(label)
        layout.addStretch()
        self.title.setObjectName('typeTitle')
        self.description.setObjectName('typeDescription')
        color = _TYPE_COLORS[kind]
        self.light = install_backlight(self, radius=13, active=color, hover=color)
        theme_manager().changed.connect(self.update)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        width = min(176, self.width() // 4, int(self.height() * 1.35))
        self.layout().setContentsMargins(width + 18, 6, 55, 6)

    def paintEvent(self, event):
        ink = QColor(_TYPE_COLORS[self.kind])
        if is_light_theme(theme_manager().current['colors']):
            ink = ink.darker(180)
        state, hovered = self.light.state()
        base = QColor(sheet_color('hover' if hovered else 'button'))
        tint = QColor.fromRgbF(*(a * .16 + b * .84 for a, b in zip(ink.getRgbF()[:3], base.getRgbF()[:3])))
        width = self.layout().contentsMargins().left() - 18
        gradient = QLinearGradient(0, 0, width * 1.65, 0)
        gradient.setColorAt(0, tint)
        gradient.setColorAt(1, base)
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setBrush(gradient)
            painter.setPen(ink if state else QColor(sheet_color('border')))
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 13, 13)
            height = int(width * .7)
            self.art.paint(painter, QRect(9, (self.height() - height) // 2, width, height))
            self.arrow.paint(painter, QRect(self.width() - 39, (self.height() - 18) // 2, 18, 18))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
            return
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            self.focusNextPrevChild(event.key() in (Qt.Key.Key_Right, Qt.Key.Key_Down))
            return
        super().keyPressEvent(event)


_STARTER_STYLE = """
QDialog, QStackedWidget, QWidget#starterPage { background: @surface@; }
QLabel { background: transparent; color: @text@; }
QLabel#starterTitle { font-size: 22px; font-weight: 700; }
QLabel#starterHint, QLabel#typeDescription { color: @muted@; font-size: 13px; }
QLabel#typeTitle { font-size: 17px; font-weight: 600; }
QLabel#starterDetails { color: @muted@; font-size: 12px; }
QListWidget#starterGallery { background: @surface@; color: @text@; border: none; outline: none; }
QFrame#compact { background: @field@; border: 1px solid @border@; border-radius: 7px; }
QFrame#compact:hover { border-color: @border_strong@; }
QFrame#compact[focused="true"] { border-color: @accent@; }
QFrame#compact QSpinBox { color: @text@; background: transparent; border: none; padding: 0; min-height: 0; }
QFrame#compact QLabel { color: @muted@; }
"""


class StarterDialog(QDialog):
    def __init__(self, kind, parent=None, *, document=None, model_type=None):
        super().__init__(parent)
        if model_type is not None and model_type not in MODEL_TYPES:
            raise ValueError(tr("Tipo de modelo desconhecido: {tipo!r}.").format(tipo=model_type))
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
        themed_style(self, graphite_sheet(_STARTER_STYLE))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 22, 18, 18)
        outer.setSpacing(10)
        self.pages = QStackedWidget(self)
        outer.addWidget(self.pages, 1)
        self.type_page = self._build_type_page()
        self.pages.addWidget(self.type_page)
        gallery_page = QWidget(self)
        gallery_page.setObjectName('starterPage')
        layout = QVBoxLayout(gallery_page)
        layout.setContentsMargins(0, 0, 0, 0)
        self.pages.addWidget(gallery_page)
        header = QHBoxLayout()
        header.setContentsMargins(8, 0, 8, 6)
        header.setSpacing(12)
        self.gallery_mark = QLabel()
        header.addWidget(self.gallery_mark)
        heading = QVBoxLayout()
        header.addLayout(heading, 1)
        layout.addLayout(header)
        self.gallery_title = title = QLabel(tr("Escolha um ponto de partida"))
        title.setObjectName('starterTitle')
        heading.addWidget(title)
        hint = QLabel(tr("Escolha um exemplo e personalize no editor.") if kind == "model" else
                      tr("Escolha uma estrutura. Todos os blocos usarão o cartão da Página 1."))
        hint.setObjectName('starterHint')
        hint.setWordWrap(True)
        heading.addWidget(hint)
        self.gallery = StarterGallery()
        self.gallery.setObjectName("starterGallery")
        self.gallery.setViewMode(QListView.ViewMode.IconMode)
        self.gallery.setResizeMode(QListView.ResizeMode.Adjust)
        self.gallery.setIconSize(QSize(200, 145))
        self.gallery.setGridSize(QSize(245, 210))
        self.gallery.setWordWrap(True)
        self.gallery.setUniformItemSizes(True)
        layout.addWidget(self.gallery, 1)
        self.details = QLabel(objectName='starterDetails')
        self.details.setWordWrap(True)
        self.details.setMinimumHeight(2 * self.details.fontMetrics().height())
        layout.addWidget(self.details)
        self.grid_controls = QWidget()
        controls = QHBoxLayout(self.grid_controls)
        controls.setContentsMargins(0, 0, 0, 0)
        self.columns, self.rows = QSpinBox(self.grid_controls), QSpinBox(self.grid_controls)
        for spin, value in ((self.columns, 5), (self.rows, 4)):
            spin.setRange(1, 100)
            spin.setValue(value)
            spin.setKeyboardTracking(False)
        if kind == 'organogram':
            from .frontend import compact
            controls.addWidget(compact(tr("Colunas"), self.columns, width=116, height=FIELD))
            controls.addWidget(compact(tr("Linhas"), self.rows, width=116, height=FIELD))
        controls.addStretch()
        self.grid_controls.hide()
        layout.addWidget(self.grid_controls)
        self.error = QLabel()
        self.error.hide()
        self.error.setWordWrap(True)
        themed_style(self.error, "color: @danger@;")
        layout.addWidget(self.error)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Usar modelo") if kind == "model" else tr("Usar estrutura"))
        self.back_button = self.buttons.addButton(tr("Voltar"), QDialogButtonBox.ButtonRole.ResetRole)
        self.back_button.setIcon(themed_svg_icon(navigation_icon_path('chevron-back'), 'icon'))
        themed_style(self.back_button, graphite_sheet(NEUTRAL_STYLE))
        install_backlight(self.back_button)
        self.back_button.setToolTip(tr("Voltar à escolha do tipo de modelo"))
        self.back_button.clicked.connect(self.show_type_page)
        style_dialog_button_box(self.buttons)
        self.back_button.setFixedHeight(self.buttons.button(QDialogButtonBox.StandardButton.Cancel).height())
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
        page = QWidget(self, objectName='starterPage')
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 0, 8, 8)
        layout.setSpacing(8)
        title = QLabel(tr("Que tipo de modelo você vai criar?"), page)
        title.setObjectName('starterTitle')
        layout.addWidget(title)
        hint = QLabel(tr("Cada tipo abre um editor com as ferramentas da sua finalidade. "
                         "O tipo não muda depois."), page)
        hint.setObjectName('starterHint')
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addSpacing(6)
        self.type_buttons = {}
        for kind in MODEL_TYPES:
            card = ModelTypeCard(kind, page)
            card.clicked.connect(lambda checked=False, chosen=kind: self.choose_model_type(chosen))
            self.type_buttons[kind] = card
            layout.addWidget(card, 1)
        return page

    def show_type_page(self):
        self.pages.setCurrentWidget(self.type_page)
        self.setWindowTitle(tr("Novo modelo"))
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).hide()
        self.back_button.hide()
        self.type_buttons[self.model_type or CARDS].setFocus()

    def choose_model_type(self, kind):
        if kind not in MODEL_TYPES:
            raise ValueError(tr("Tipo de modelo desconhecido: {tipo!r}.").format(tipo=kind))
        if kind != self.model_type or not self.gallery.count():
            self.model_type = kind
            self._populate_gallery()
        self._type_chosen_here = True
        self._show_gallery()

    def _show_gallery(self):
        if not self.gallery.count():
            self._populate_gallery()
        icon = _illustration(self.model_type or ORGANOGRAM)
        self.gallery_mark.setPixmap(icon.pixmap(QSize(80, 56), self.devicePixelRatioF()))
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
                raise PermissionError(tr('A autorização do modelo não está mais disponível.'))
            scope = ('organogram', digest(self.document), authorization)
        self._preview_cache.bind(scope, self._preview_validator)

    def _cached_thumbnail(self, preview, provider, template, *, source_stamp=None):
        if not self._starter_valid or (self._preview_validator and not self._preview_validator()):
            self._discard_starter_preview()
            raise PermissionError(tr('A autorização do modelo não está mais disponível.'))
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
        self.grid_controls.setVisible(grid)
        self.details.setText(item.data(Qt.ItemDataRole.UserRole + 1))
        self._show_error(self._catalog_error)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(True)
        if grid:
            self._update_grid_preview()

    def _show_error(self, message):
        self.error.setText(message)
        self.error.setVisible(bool(message))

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
            self._show_error(self._catalog_error)
            self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(True)
        except Exception as error:
            self._show_error(str(error))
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
            self._show_error(str(error))
