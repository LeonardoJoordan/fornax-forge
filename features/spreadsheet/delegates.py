import re
from PySide6.QtWidgets import (QStyledItemDelegate, QStyle, QStyleOptionViewItem,
                               QApplication, QTextEdit, QToolTip, QAbstractItemDelegate, QComboBox)
from PySide6.QtGui import (QTextDocument, QPalette, QTextCursor, QFont, QPen, QColor, QKeySequence,
                           QTextOption, QPainter)
from PySide6.QtCore import Qt, QEvent, QRectF, QRect, QPointF, Signal
from core.themes import theme_color, themed_style
from core.html_utils import TextOnlyDocument, sanitize_text_html
from core.i18n import tr
from core.organogram import block_name_key
from .headers import is_block_header


RICH_TEXT_STYLESHEET = "b, strong { font-weight: 800; }"
# Destaque discreto: chama a atenção sem cansar a vista.
OVERFLOW_ROW_ALPHA = 46
OVERFLOW_CELL_ALPHA = 72


def overflow_colors():
    row, cell = QColor(theme_color('warning')), QColor(theme_color('danger'))
    row.setAlpha(OVERFLOW_ROW_ALPHA)
    cell.setAlpha(OVERFLOW_CELL_ALPHA)
    return row, cell


def _overflow_columns(view, index):
    overflow = getattr(view, 'text_overflow', None)
    return overflow.get(index.row()) if overflow else None


def rich_text_document(html, font, color, *, no_wrap=False):
    """Monta o documento usado tanto na célula quanto nos testes visuais."""
    doc = TextOnlyDocument()
    doc.setDefaultFont(font)
    doc.setDefaultStyleSheet(
        f"body {{ color: {color}; }} {RICH_TEXT_STYLESHEET}"
    )
    doc.setHtml(sanitize_text_html(html))
    _promote_bold_fragments(doc)
    doc.setDocumentMargin(0 if no_wrap else 2)
    if no_wrap:
        option = doc.defaultTextOption()
        option.setWrapMode(QTextOption.WrapMode.NoWrap)
        doc.setDefaultTextOption(option)
    return doc


def _promote_bold_fragments(document):
    ranges = []
    block = document.begin()
    while block.isValid():
        iterator = block.begin()
        while not iterator.atEnd():
            fragment = iterator.fragment()
            if fragment.isValid() and fragment.charFormat().fontWeight() >= QFont.Weight.Bold:
                ranges.append((fragment.position(), fragment.length()))
            iterator += 1
        block = block.next()
    for position, length in ranges:
        cursor = QTextCursor(document)
        cursor.setPosition(position)
        cursor.setPosition(position + length, QTextCursor.MoveMode.KeepAnchor)
        fmt = cursor.charFormat()
        fmt.setFontWeight(QFont.Weight.ExtraBold)
        cursor.mergeCharFormat(fmt)

class RichTextEditor(QTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptRichText(True)
        self.document().setDefaultStyleSheet(RICH_TEXT_STYLESHEET)
        self.setFrameShape(QTextEdit.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        
    def insertFromMimeData(self, source):
        from .clipboard import paste_into_text_editor
        paste_into_text_editor(self, source)

    def keyPressEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            key = event.key()
            if key == Qt.Key.Key_B:
                self._toggle_weight()
                return
            elif key == Qt.Key.Key_I:
                self._toggle_italic()
                return
            elif key == Qt.Key.Key_U:
                self._toggle_underline()
                return
        super().keyPressEvent(event)

    def _toggle_weight(self):
        fmt = self.currentCharFormat()
        new_weight = QFont.Weight.Normal if fmt.fontWeight() > QFont.Weight.Normal else QFont.Weight.ExtraBold
        fmt.setFontWeight(new_weight)
        self.mergeCurrentCharFormat(fmt)

    def _toggle_italic(self):
        fmt = self.currentCharFormat()
        fmt.setFontItalic(not fmt.fontItalic())
        self.mergeCurrentCharFormat(fmt)

    def _toggle_underline(self):
        fmt = self.currentCharFormat()
        fmt.setFontUnderline(not fmt.fontUnderline())
        self.mergeCurrentCharFormat(fmt)

class BlockSelector(QComboBox):
    pasteRequested = Signal()
    copyRequested = Signal()
    selectAllRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('blockDestinationEditor')
        themed_style(self, '''
            QComboBox#blockDestinationEditor {
                min-height: 0; min-width: 0; padding: 0 24px 0 7px;
                border: 1px solid @accent@; border-radius: 0;
                background: @field@; color: @text@; combobox-popup: 0;
            }
        ''')
        self._popup_view = self.view()
        self._popup_view.installEventFilter(self)

    def eventFilter(self, watched, event):
        if watched == self._popup_view and event.type() == QEvent.Type.KeyPress:
            for shortcut, signal in ((QKeySequence.StandardKey.Paste, self.pasteRequested),
                                     (QKeySequence.StandardKey.Copy, self.copyRequested),
                                     (QKeySequence.StandardKey.SelectAll, self.selectAllRequested)):
                if event.matches(shortcut):
                    signal.emit()
                    return True
        return super().eventFilter(watched, event)

class HTMLDelegate(QStyledItemDelegate):
    @staticmethod
    def _is_checked(value):
        numeric = value.value if hasattr(value, 'value') else int(value)
        return numeric == Qt.CheckState.Checked.value

    @staticmethod
    def _check_rect(option):
        size = 14
        return QRect(
            option.rect.center().x() - size // 2,
            option.rect.center().y() - size // 2,
            size,
            size,
        )

    def eventFilter(self, editor, event):
        if isinstance(editor, QComboBox) and event.type() == QEvent.Type.KeyPress:
            if event.matches(QKeySequence.StandardKey.Paste):
                # A colagem continua indo para a tabela inteira, mesmo com o menu aberto.
                self._paste_block_data(editor)
                return True
            if event.matches(QKeySequence.StandardKey.Copy):
                self._finish_block_shortcut(editor, self.parent()._copy_to_clipboard)
                return True
            if event.matches(QKeySequence.StandardKey.SelectAll):
                self._finish_block_shortcut(editor, self.parent().selectAll)
                return True
        if isinstance(editor, RichTextEditor) and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    # A tecla chega ao QTextEdit e vira uma quebra de linha.
                    return False
                self.commitData.emit(editor)
                self.closeEditor.emit(editor, QAbstractItemDelegate.EndEditHint.NoHint)
                return True
        return super().eventFilter(editor, event)

    def helpEvent(self, event, view, option, index):
        columns = _overflow_columns(view, index)
        if columns and index.column() in columns:
            QToolTip.showText(event.globalPos(), tr(
                'Este texto não cabe no espaço reservado no modelo e pode ficar cortado '
                'ou sobrepor outros elementos na arte final.'), view, option.rect)
            return True
        if index.data(Qt.ItemDataRole.CheckStateRole) is not None:
            tooltip = str(index.data(Qt.ItemDataRole.ToolTipRole) or '')
            if tooltip:
                QToolTip.showText(event.globalPos(), tooltip, view, option.rect)
                return True
            return False
        text = str(index.data(Qt.ItemDataRole.DisplayRole) or '')
        available = max(0, option.rect.width() - 20)
        clipped = '\n' in text or option.fontMetrics.horizontalAdvance(text) > available
        if clipped and text:
            QToolTip.showText(event.globalPos(), text, view, option.rect)
            return True
        QToolTip.hideText()
        return False

    def paint(self, painter, option, index):
        columns = _overflow_columns(self.parent(), index)
        if columns is not None:
            row_color, cell_color = overflow_colors()
            painter.fillRect(option.rect, cell_color if index.column() in columns else row_color)
        options = option
        self.initStyleOption(options, index)
        style = options.widget.style() if options.widget else QApplication.style()

        check_state = index.data(Qt.ItemDataRole.CheckStateRole)
        if check_state is not None:
            self._paint_centered_check(painter, options, index, check_state, style)
            return

        if is_block_header(self.parent().horizontalHeaderItem(index.column())):
            self._paint_block_cell(painter, options, index, style)
            self._paint_current(painter, options, index)
            return

        rich_text = index.data(Qt.ItemDataRole.UserRole)

        # No modo compacto cada célula continua em uma única linha, mas agora
        # preserva negrito, itálico e sublinhado do conteúdo rico.
        if not options.widget or not options.widget.wordWrap():
            if rich_text:
                self._paint_compact_rich_text(painter, options, index, rich_text, style)
                self._paint_current(painter, options, index)
                return
            text = str(index.data(Qt.ItemDataRole.DisplayRole) or '')
            options.text = re.sub(r'\s*[\r\n]+\s*', ' ', text)
            options.features &= ~QStyleOptionViewItem.ViewItemFeature.WrapText
            options.displayAlignment = (
                options.displayAlignment & Qt.AlignmentFlag.AlignHorizontal_Mask
            ) | Qt.AlignmentFlag.AlignVCenter
            style.drawControl(QStyle.ControlElement.CE_ItemViewItem, options, painter, options.widget)
            self._paint_current(painter, options, index)
            return
        
        if not rich_text:
            super().paint(painter, options, index)
            self._paint_current(painter, options, index)
            return

        painter.save()
        style.drawPrimitive(QStyle.PrimitiveElement.PE_PanelItemViewItem, options, painter, options.widget)

        selected = bool(options.state & QStyle.StateFlag.State_Selected)
        role = QPalette.ColorRole.HighlightedText if selected else QPalette.ColorRole.Text
        text_color = options.palette.color(QPalette.ColorGroup.Normal, role).name()
        doc = rich_text_document(rich_text, options.font, text_color)
        doc.setTextWidth(options.rect.width())

        content_height = doc.size().height()
        y_offset = max(0, (options.rect.height() - content_height) / 2)
        
        painter.translate(options.rect.left(), options.rect.top() + y_offset)
        painter.setClipRect(0, 0, options.rect.width(), options.rect.height())
        doc.drawContents(painter)
        painter.restore()
        self._paint_current(painter, options, index)

    def _paint_block_cell(self, painter, options, index, style):
        style.drawPrimitive(QStyle.PrimitiveElement.PE_PanelItemViewItem,
                            options, painter, options.widget)
        label = QStyleOptionViewItem(options)
        label.rect.adjust(0, 0, -22, 0)
        label.features |= QStyleOptionViewItem.ViewItemFeature.HasDisplay
        label.features &= ~QStyleOptionViewItem.ViewItemFeature.WrapText
        label.displayAlignment = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        text = str(index.data(Qt.ItemDataRole.DisplayRole) or '')
        label.text = text if text.strip() else tr('Selecione um bloco')
        if not text.strip():
            muted = QColor(theme_color('muted'))
            label.palette.setColor(QPalette.ColorRole.Text, muted)
            label.palette.setColor(QPalette.ColorRole.HighlightedText, muted)
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, label, painter, options.widget)
        center = options.rect.center()
        x, y = options.rect.right() - 12, center.y()
        painter.save()
        color = (options.palette.color(QPalette.ColorRole.HighlightedText)
                 if options.state & QStyle.StateFlag.State_Selected else QColor(theme_color('muted')))
        painter.setPen(QPen(color, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                            Qt.PenJoinStyle.RoundJoin))
        painter.drawPolyline([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)])
        painter.restore()

    def _paint_centered_check(self, painter, options, index, check_state, style):
        style.drawPrimitive(
            QStyle.PrimitiveElement.PE_PanelItemViewItem,
            options,
            painter,
            options.widget,
        )
        rect = self._check_rect(options)
        checked = self._is_checked(check_state)
        enabled = bool(index.flags() & Qt.ItemFlag.ItemIsEnabled)
        border = theme_color('accent') if checked else theme_color('border_strong')
        fill = theme_color('accent') if checked else theme_color('field')
        if not enabled:
            border = fill = theme_color('disabled')

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QPen(QColor(border), 1))
        painter.setBrush(QColor(fill))
        painter.drawRoundedRect(QRectF(rect), 3, 3)
        if checked:
            painter.setPen(QPen(
                QColor(theme_color('on_accent')),
                2,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            ))
            painter.drawPolyline([
                QPointF(rect.left() + 3, rect.top() + 7),
                QPointF(rect.left() + 6, rect.top() + 10),
                QPointF(rect.left() + 11, rect.top() + 4),
            ])
        painter.restore()
        self._paint_current(painter, options, index)

    def editorEvent(self, event, model, option, index):
        check_state = index.data(Qt.ItemDataRole.CheckStateRole)
        if check_state is None:
            return super().editorEvent(event, model, option, index)
        if not (index.flags() & Qt.ItemFlag.ItemIsEnabled
                and index.flags() & Qt.ItemFlag.ItemIsUserCheckable):
            return False

        activate = False
        if event.type() == QEvent.Type.MouseButtonRelease:
            activate = (
                event.button() == Qt.MouseButton.LeftButton
                and self._check_rect(option).adjusted(-4, -4, 4, 4).contains(
                    event.position().toPoint()
                )
            )
        elif event.type() == QEvent.Type.KeyPress:
            activate = event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Select)
        if not activate:
            return False

        state = (
            Qt.CheckState.Unchecked
            if self._is_checked(check_state)
            else Qt.CheckState.Checked
        )
        return model.setData(index, state, Qt.ItemDataRole.CheckStateRole)

    def _paint_compact_rich_text(self, painter, options, index, rich_text, style):
        style.drawPrimitive(
            QStyle.PrimitiveElement.PE_PanelItemViewItem,
            options,
            painter,
            options.widget,
        )
        selected = bool(options.state & QStyle.StateFlag.State_Selected)
        role = QPalette.ColorRole.HighlightedText if selected else QPalette.ColorRole.Text
        text_color = options.palette.color(QPalette.ColorGroup.Normal, role)
        doc = rich_text_document(rich_text, options.font, text_color.name(), no_wrap=True)

        content = options.rect.adjusted(8, 0, -8, 0)
        available = max(0, content.width())
        clipped = doc.idealWidth() > available
        ellipsis = '…'
        ellipsis_width = options.fontMetrics.horizontalAdvance(ellipsis) if clipped else 0
        draw_width = max(0, available - ellipsis_width)
        doc.setTextWidth(max(doc.idealWidth(), 1))
        content_height = doc.size().height()
        y_offset = max(0, (content.height() - content_height) / 2)

        painter.save()
        painter.translate(content.left(), content.top() + y_offset)
        painter.setClipRect(QRectF(0, 0, draw_width, content.height()))
        doc.drawContents(painter)
        painter.restore()

        if clipped:
            painter.save()
            painter.setPen(text_color)
            ellipsis_rect = QRectF(
                content.right() - ellipsis_width + 1,
                content.top(),
                ellipsis_width,
                content.height(),
            )
            painter.drawText(ellipsis_rect, Qt.AlignmentFlag.AlignVCenter, ellipsis)
            painter.restore()

    def _paint_current(self, painter, option, index):
        if option.widget and option.widget.currentIndex() == index:
            painter.save()
            painter.setPen(QPen(QColor(theme_color('accent')), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(option.rect.adjusted(1, 1, -1, -1))
            painter.restore()

    def createEditor(self, parent, option, index):
        if index.data(Qt.ItemDataRole.CheckStateRole) is not None:
            return None
        if is_block_header(self.parent().horizontalHeaderItem(index.column())):
            editor = BlockSelector(parent)
            editor.addItem(tr("Sem bloco"), "")
            for name in self.parent().block_names:
                editor.addItem(name, name)
            editor.setMaxVisibleItems(12)
            editor.activated.connect(self._commit_block_editor)
            editor.pasteRequested.connect(self._paste_block_editor)
            editor.copyRequested.connect(self._copy_block_editor)
            editor.selectAllRequested.connect(self._select_all_block_editor)
            return editor
        editor = RichTextEditor(parent)
        # Se for a coluna 0 (Cópias), força o alinhamento central no editor
        if index.column() == 0:
            editor.setAlignment(Qt.AlignmentFlag.AlignCenter)
        return editor
    
    def updateEditorGeometry(self, editor, option, index):
        if isinstance(editor, BlockSelector):
            editor.setFont(option.font)
            editor.setGeometry(option.rect.adjusted(1, 1, -1, -1))
        else:
            editor.setGeometry(option.rect)

    def setEditorData(self, editor, index):
        if isinstance(editor, QComboBox):
            editor.setProperty("blockActivated", False)
            text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
            selected = next((i for i in range(1, editor.count())
                             if block_name_key(editor.itemData(i)) == block_name_key(text)), -1)
            editor.setPlaceholderText(text or tr("Selecione um bloco"))
            editor.setCurrentIndex(selected)
            return
        html = index.data(Qt.ItemDataRole.UserRole)
        text = index.data(Qt.ItemDataRole.DisplayRole)
        if html:
            editor.setHtml(html)
        else:
            editor.setText(text)
        editor.moveCursor(QTextCursor.MoveOperation.End)

    def setModelData(self, editor, model, index):
        if isinstance(editor, QComboBox):
            # Abrir e cancelar o menu não corrige nem apaga um nome colado.
            if editor.property("blockActivated"):
                value = editor.currentData()
                model.setData(index, None, Qt.ItemDataRole.UserRole)
                model.setData(index, value, Qt.ItemDataRole.DisplayRole)
            return
        raw_html = editor.toHtml()
        html_content_only = re.sub(r'<(head|style|script)[^>]*>.*?</\1>', '', raw_html, flags=re.IGNORECASE | re.DOTALL)
        plain = editor.toPlainText()
        
        # Como o editor do Qt gera um HTML muito poluído internamente ao editar,
        # limpamos as tags estruturais pesadas e salvamos o fragmento direto
        # Cada parágrafo do editor vira uma quebra; antes, tirar as tags <p>
        # juntava o fim de um parágrafo ao início do seguinte.
        html_content_only = re.sub(r'</p>\s*<p\b[^>]*>', '<br>', html_content_only, flags=re.IGNORECASE)
        clean_html = re.sub(r'</?(html|body|meta|p)[^>]*>', '', html_content_only, flags=re.IGNORECASE).strip()
        
        model.setData(index, clean_html, Qt.ItemDataRole.UserRole)
        model.setData(index, plain, Qt.ItemDataRole.DisplayRole)

    def _commit_block_editor(self, _):
        editor = self.sender()
        editor.setProperty("blockActivated", True)
        self.commitData.emit(editor)
        self.closeEditor.emit(editor, QAbstractItemDelegate.EndEditHint.NoHint)

    def _paste_block_editor(self):
        self._paste_block_data(self.sender())

    def _paste_block_data(self, editor):
        self._finish_block_shortcut(editor, self.parent()._paste_from_clipboard)

    def _copy_block_editor(self):
        self._finish_block_shortcut(self.sender(), self.parent()._copy_to_clipboard)

    def _select_all_block_editor(self):
        self._finish_block_shortcut(self.sender(), self.parent().selectAll)

    def _finish_block_shortcut(self, editor, action):
        editor.hidePopup()
        self.closeEditor.emit(editor, QAbstractItemDelegate.EndEditHint.NoHint)
        action()
