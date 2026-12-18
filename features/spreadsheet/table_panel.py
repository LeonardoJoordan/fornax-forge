import re

from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTableWidget, 
                               QTableWidgetItem, QApplication, QMenu, QPushButton, QSpinBox,
                               QAbstractItemView, QHeaderView, QStyle,
                               QStyleOptionHeader, QComboBox)
from PySide6.QtGui import QKeySequence, QFontMetrics, QAction
from PySide6.QtCore import Qt, QTimer, QRect, Signal, QSignalBlocker

from .clipboard import parse_clipboard_html_table, parse_tsv, parse_clipboard_html_fragment
from .delegates import HTMLDelegate
from .copy_export import selection_mime_data
from .headers import is_quantity_header, is_signature_header, is_block_header
from core.i18n import tr
from core.resources import action_icon_path, align_icon_path, object_icon_path
from core.theme_icons import themed_svg_icon
from features.generator.job import MAX_COPIES_PER_ROW, copies_exceed_limit


class DataHeaderView(QHeaderView):
    """Cabeçalho que torna somente o ícone da assinatura acionável."""

    signatureIconClicked = Signal(int)

    def __init__(self, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.setMouseTracking(True)
        self._pressed_signature_column = -1

    def signature_icon_rect(self, logical_index):
        model = self.model()
        if model is None or logical_index < 0:
            return QRect()
        header_item = self.parent().horizontalHeaderItem(logical_index)
        if not is_signature_header(header_item) or header_item.icon().isNull():
            return QRect()

        left = self.sectionViewportPosition(logical_index)
        width = self.sectionSize(logical_index)
        height = self.height()
        option = QStyleOptionHeader()
        self.initStyleOptionForIndex(option, logical_index)
        option.rect = QRect(left, 0, width, height)
        label_rect = self.style().subElementRect(
            QStyle.SubElement.SE_HeaderLabel, option, self
        )
        extent = self.style().pixelMetric(QStyle.PixelMetric.PM_SmallIconSize, None, self)
        extent = max(12, min(extent, height - 8))
        x = label_rect.left()
        y = (height - extent) // 2
        # O SVG possui respiro transparente próprio. A tolerância horizontal
        # cobre esse espaço sem transformar o texto do título em botão.
        return QRect(x, y - 3, extent + 14, extent + 6)

    def mousePressEvent(self, event):
        logical = self.logicalIndexAt(event.position().toPoint())
        if (event.button() == Qt.MouseButton.LeftButton
                and self.signature_icon_rect(logical).contains(event.position().toPoint())):
            self._pressed_signature_column = logical
            event.accept()
            return
        self._pressed_signature_column = -1
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        logical = self.logicalIndexAt(event.position().toPoint())
        if (event.button() == Qt.MouseButton.LeftButton
                and logical == self._pressed_signature_column
                and self.signature_icon_rect(logical).contains(event.position().toPoint())):
            self._pressed_signature_column = -1
            self.signatureIconClicked.emit(logical)
            event.accept()
            return
        self._pressed_signature_column = -1
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event):
        logical = self.logicalIndexAt(event.position().toPoint())
        cursor = (
            Qt.CursorShape.PointingHandCursor
            if self.signature_icon_rect(logical).contains(event.position().toPoint())
            else Qt.CursorShape.ArrowCursor
        )
        self.viewport().setCursor(cursor)
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self.viewport().unsetCursor()
        super().leaveEvent(event)


class RichTableWidget(QTableWidget):
    RICH_ROLE = Qt.ItemDataRole.UserRole
    signatureColumnToggled = Signal(int, bool)
    # Linha e valor digitado/colado acima do limite de cópias por linha.
    quantityLimited = Signal(int, str)
    # None indica alteração estrutural; set contém coordenadas lógicas alteradas.
    dataBatchChanged = Signal(object)

    def _signature_columns(self):
        return [
            column for column in range(self.columnCount())
            if is_signature_header(self.horizontalHeaderItem(column))
        ]

    @staticmethod
    def _signature_item(state=Qt.CheckState.Checked):
        item = QTableWidgetItem("")
        item.setFlags(
            Qt.ItemFlag.ItemIsUserCheckable
            | Qt.ItemFlag.ItemIsEnabled
            | Qt.ItemFlag.ItemIsSelectable
        )
        item.setCheckState(state)
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        item.setToolTip(tr("Marque para incluir esta assinatura neste item."))
        return item

    def _initialize_functional_cells(self, row, signature_defaults=None):
        if self.columnCount() and is_quantity_header(self.horizontalHeaderItem(0).text()):
            if self.item(row, 0) is None:
                qty_item = QTableWidgetItem("1")
                qty_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.setItem(row, 0, qty_item)
        for column in self._signature_columns():
            if self.item(row, column) is not None:
                continue
            state = Qt.CheckState.Checked
            if signature_defaults and column in signature_defaults:
                state = signature_defaults[column]
            elif row > 0 and self.item(0, column):
                state = self.item(0, column).checkState()
            self.setItem(row, column, self._signature_item(state))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.batch_editing = False
        # Textos longos: um documento por vez, sempre numa única linha.
        self.single_row = False
        # {linha: {colunas}} das linhas cujo texto não cabe no modelo.
        self.text_overflow = {}
        self.block_names = ()
        self._block_press_position = None
        header = DataHeaderView(self)
        self.setHorizontalHeader(header)
        header.setSectionsClickable(True)
        header.signatureIconClicked.connect(self.toggle_signature_column)
        self._html_delegate = HTMLDelegate(self)
        self.setItemDelegate(self._html_delegate)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._full_content_mode = False
        self._pending_height_rows = set()
        self._row_height_timer = QTimer(self)
        self._row_height_timer.setSingleShot(True)
        self._row_height_timer.setInterval(60)
        self._row_height_timer.timeout.connect(self._resize_pending_rows)
        self.itemChanged.connect(self._force_qty_alignment)
        self.itemChanged.connect(self._on_item_row_changed)
        self.horizontalHeader().sectionResized.connect(self._queue_all_row_heights)
        self.model().rowsInserted.connect(self._on_rows_inserted)

    def set_text_overflow(self, overflow):
        overflow = {row: frozenset(columns) for row, columns in (overflow or {}).items()}
        if overflow != self.text_overflow:
            self.text_overflow = overflow
            self.viewport().update()

    def _on_item_row_changed(self, item):
        self._queue_row_height_update({item.row()})

    def _on_rows_inserted(self, parent, first, last):
        self._queue_row_height_update(range(first, last + 1))

    def set_block_names(self, names):
        self.block_names = tuple(names)

    def mousePressEvent(self, event):
        self._block_press_position = (
            event.position().toPoint()
            if event.button() == Qt.MouseButton.LeftButton else None
        )
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        pressed = self._block_press_position
        self._block_press_position = None
        position = event.position().toPoint()
        index = self.indexAt(position)
        super().mouseReleaseEvent(event)
        if (pressed is not None and event.button() == Qt.MouseButton.LeftButton
                and event.modifiers() == Qt.KeyboardModifier.NoModifier
                and (position - pressed).manhattanLength() < QApplication.startDragDistance()
                and index.isValid() and index == self.indexAt(pressed)
                and is_block_header(self.horizontalHeaderItem(index.column()))
                and len(self.selectedIndexes()) == 1):
            self.edit(index)
            editor = self.indexWidget(index)
            if isinstance(editor, QComboBox):
                editor.showPopup()

    def toggle_signature_column(self, column):
        """Marca todas quando houver alguma desmarcada; senão, desmarca todas."""
        if not (0 <= column < self.columnCount()):
            return
        if not is_signature_header(self.horizontalHeaderItem(column)):
            return

        self._initialize_functional_cells_for_all_rows()
        items = [self.item(row, column) for row in range(self.rowCount())]
        if not items:
            return
        checked = not all(
            item.checkState() == Qt.CheckState.Checked for item in items
        )
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        with QSignalBlocker(self):
            for item in items:
                item.setCheckState(state)
        self.viewport().update()
        self.signatureColumnToggled.emit(column, checked)

    def _initialize_functional_cells_for_all_rows(self):
        for row in range(self.rowCount()):
            self._initialize_functional_cells(row)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        has_selection = bool(self.selectedIndexes())
        act_copy = menu.addAction(tr("Copiar"))
        act_copy.setShortcut(QKeySequence.StandardKey.Copy)
        act_copy.setEnabled(has_selection)
        act_copy.triggered.connect(lambda: self._copy_to_clipboard())
        act_headers = menu.addAction(tr("Copiar com cabeçalhos"))
        act_headers.setEnabled(has_selection)
        act_headers.triggered.connect(lambda: self._copy_to_clipboard(include_headers=True))
        act_all = menu.addAction(tr("Selecionar tudo"))
        act_all.setShortcut(QKeySequence.StandardKey.SelectAll)
        act_all.setEnabled(bool(self.rowCount() and self.columnCount()))
        act_all.triggered.connect(self.selectAll)
        menu.addSeparator()
        act_bold = QAction(tr("Negrito (Ctrl+B)"), self)
        act_bold.triggered.connect(lambda: self._toggle_format("b"))
        act_italic = QAction(tr("Itálico (Ctrl+I)"), self)
        act_italic.triggered.connect(lambda: self._toggle_format("i"))
        act_underline = QAction(tr("Sublinhado (Ctrl+U)"), self)
        act_underline.triggered.connect(lambda: self._toggle_format("u"))
        act_clear = QAction(tr("Limpar Formatação"), self)
        act_clear.triggered.connect(self._clear_formatting)

        act_copy.setIcon(themed_svg_icon(action_icon_path('duplicate')))
        act_headers.setIcon(themed_svg_icon(object_icon_path('table')))
        act_all.setIcon(themed_svg_icon(action_icon_path('select-all')))
        act_clear.setIcon(themed_svg_icon(action_icon_path('erase')))
        for action, name in ((act_bold, 'bold'), (act_italic, 'italic'), (act_underline, 'underline')):
            action.setIcon(themed_svg_icon(align_icon_path(name)))
        menu.addActions([act_bold, act_italic, act_underline])
        menu.addSeparator()
        menu.addAction(act_clear)
        menu.exec(event.globalPos())

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.StandardKey.Copy):
            self._copy_to_clipboard()
            return
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            key = event.key()
            if key == Qt.Key.Key_B:
                self._toggle_format("b")
                return
            elif key == Qt.Key.Key_I:
                self._toggle_format("i")
                return
            elif key == Qt.Key.Key_U:
                self._toggle_format("u")
                return
        
        if event.matches(QKeySequence.StandardKey.Paste):
            self._paste_from_clipboard()
            return

        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self._handle_delete()
            return

        super().keyPressEvent(event)

    def _copy_to_clipboard(self, *, include_headers=False):
        selected = {(index.row(), index.column()) for index in self.selectedIndexes()}
        if not selected:
            return
        rows = sorted({row for row, _ in selected}, key=self.verticalHeader().visualIndex)
        columns = sorted({column for _, column in selected}, key=self.horizontalHeader().visualIndex)
        cells = []
        if include_headers:
            cells.append([(self.horizontalHeaderItem(column).text()
                           if self.horizontalHeaderItem(column) else '', None)
                          for column in columns])
        for row in rows:
            values = []
            for column in columns:
                item = self.item(row, column) if (row, column) in selected else None
                if item is None:
                    values.append(('', None))
                elif is_signature_header(self.horizontalHeaderItem(column)):
                    values.append(('TRUE' if item.checkState() == Qt.CheckState.Checked else 'FALSE', None))
                else:
                    rich = None if is_block_header(self.horizontalHeaderItem(column)) else item.data(self.RICH_ROLE)
                    values.append((item.text(), rich))
            cells.append(values)
        QApplication.clipboard().setMimeData(selection_mime_data(cells))

    def _add_rows(self, count: int):
        if self.single_row:
            return
        for _ in range(count):
            row_idx = self.rowCount()
            self.insertRow(row_idx)
            self._initialize_functional_cells(row_idx)

    def _duplicate_selected_rows(self):
        if self.single_row:
            return
        indexes = self.selectionModel().selectedIndexes()
        if not indexes: return
        
        rows_to_dup = sorted(list(set(idx.row() for idx in indexes)), reverse=True)
        cols = self.columnCount()
        
        for r in rows_to_dup:
            new_row = r + 1
            self.insertRow(new_row)
            
            for c in range(cols):
                old_item = self.item(r, c)
                if not old_item:
                    continue
                
                new_item = QTableWidgetItem(old_item.text())
                
                if is_signature_header(self.horizontalHeaderItem(c)):
                    new_item.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                    new_item.setCheckState(old_item.checkState())
                    new_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                
                # Caso especial: Coluna de Qtd ou texto comum (copia alinhamento)
                else:
                    new_item.setTextAlignment(Qt.AlignmentFlag(old_item.textAlignment()))

                # Preserva os dados Rich Text (HTML) se existirem
                rich_data = old_item.data(self.RICH_ROLE)
                if rich_data:
                    new_item.setData(self.RICH_ROLE, rich_data)
                        
                self.setItem(new_row, c, new_item)

    def _delete_selected_rows_action(self):
        if self.single_row:
            return
        # selectedIndexes pega as coordenadas visuais, mesmo se a célula estiver virgem/vazia
        indexes = self.selectionModel().selectedIndexes()
        if not indexes: return
        
        rows_to_del = sorted(list(set(idx.row() for idx in indexes)), reverse=True)
        
        for r in rows_to_del:
            self.removeRow(r)
            
        # Se a tabela ficar vazia, recria a linha inicial padrão
        if self.rowCount() == 0:
            self.insertRow(0)
            self._initialize_functional_cells(0)

    def _handle_delete(self):
        sel_rows = self.selectionModel().selectedRows()
        if sel_rows:
            rows_to_del = sorted([idx.row() for idx in sel_rows], reverse=True)
            for r in rows_to_del:
                self.removeRow(r)
            if self.rowCount() == 0:
                self.insertRow(0)
                self._initialize_functional_cells(0)
        else:
            for item in self.selectedItems():
                item.setText("")
                item.setData(self.RICH_ROLE, None)

    def _paste_from_clipboard(self):
        md = QApplication.clipboard().mimeData()
        if not md: return

        from .clipboard import parse_clipboard_mime_data
        grid_struct = parse_clipboard_mime_data(md)

        if not grid_struct: return

        old_rows = self.rowCount()
        self._paste_changed_cells = set()
        self.batch_editing = True
        blocked = self.blockSignals(True)
        try:
            self._paste_grid(grid_struct)
        finally:
            self.blockSignals(blocked)
            self.batch_editing = False
            changed = self._paste_changed_cells
            self._paste_changed_cells = set()
            self._queue_row_height_update({row for row, _ in changed})
            if self.rowCount() != old_rows:
                self.dataBatchChanged.emit(None)
            elif changed:
                self.dataBatchChanged.emit(changed)

    def _paste_grid(self, grid_struct):
        header = self.horizontalHeader()
        signature_columns = set(self._signature_columns())

        # --- LÓGICA DE PREENCHIMENTO EM MASSA (1 célula copiada -> Várias selecionadas) ---
        is_single_cell = (len(grid_struct) == 1 and len(grid_struct[0]) == 1)
        selected_indexes = self.selectionModel().selectedIndexes()
        
        if is_single_cell and len(selected_indexes) > 1:
            val_plain = grid_struct[0][0].plain
            val_rich = grid_struct[0][0].html_for_document()
            
            affected_cols_logical = set()
            for idx in selected_indexes:
                r = idx.row()
                # QModelIndex já usa índices lógicos, mesmo após reordenar colunas.
                c_logical = idx.column()
                
                if c_logical in signature_columns:
                    continue  # Protege a checkbox
                    
                item = self.item(r, c_logical)
                if item is None:
                    item = QTableWidgetItem()
                    self.setItem(r, c_logical, item)
                    
                item.setText(val_plain)
                item.setData(self.RICH_ROLE, val_rich)
                self._force_qty_alignment(item)
                self._paste_changed_cells.add((r, c_logical))
                affected_cols_logical.add(c_logical)
                
            if affected_cols_logical:
                # Autoajuste de colunas baseado nas recém alteradas
                QTimer.singleShot(0, self, lambda: self._autofit_columns_after_paste(
                    affected_cols_logical, 0, self.rowCount() - 1, padding_px=20
                ))
            return

        # --- LÓGICA PADRÃO DE COLAGEM (Tabela/Bloco) ---
        curr = self.currentIndex()
        if not curr.isValid():
            start_row = 0
            start_col_logical = 0
        else:
            start_row = curr.row()
            start_col_logical = curr.column()

        start_visual_col = header.visualIndex(start_col_logical)
        
        # Colunas funcionais de assinatura não recebem texto colado.
        while start_col_logical in signature_columns:
            start_visual_col += 1
            if start_visual_col >= self.columnCount():
                return
            start_col_logical = header.logicalIndex(start_visual_col)
            
        if self.single_row:
            # Uma linha só: o resto do que foi colado não cabe aqui.
            grid_struct = grid_struct[:max(0, self.rowCount() - start_row)]
            if not grid_struct:
                return
        required_rows = start_row + len(grid_struct)
        if required_rows > self.rowCount():
            self.setRowCount(required_rows)

        affected_cols_logical = set()
        row_end = start_row + len(grid_struct) - 1
        paste_columns = min(max(map(len, grid_struct), default=0), self.columnCount() - start_visual_col)
        from .clipboard import CellValue
        blank_cell = CellValue('', '')

        for r, row_data in enumerate(grid_struct):
            dest_row = start_row + r
            self._initialize_functional_cells(dest_row)

            for c in range(paste_columns):
                cell_data = row_data[c] if c < len(row_data) else blank_cell
                target_visual_col = start_visual_col + c
                dest_col_logical = header.logicalIndex(target_visual_col)
                if dest_col_logical in signature_columns:
                    continue
                item = self.item(dest_row, dest_col_logical)
                if item is None:
                    item = QTableWidgetItem()
                    self.setItem(dest_row, dest_col_logical, item)

                item.setText(cell_data.plain)
                item.setData(self.RICH_ROLE, cell_data.html_for_document())
                self._force_qty_alignment(item)
                self._paste_changed_cells.add((dest_row, dest_col_logical))

                affected_cols_logical.add(dest_col_logical)

        if affected_cols_logical:
            QTimer.singleShot(0, self, lambda: self._autofit_columns_after_paste(
                affected_cols_logical, start_row, row_end, padding_px=20
            ))

    def _toggle_word_wrap(self, state: bool):
        self._full_content_mode = bool(state)
        self.setWordWrap(state)
        if state:
            self.setTextElideMode(Qt.TextElideMode.ElideNone)
            self._queue_all_row_heights()
        else:
            self._row_height_timer.stop()
            self._pending_height_rows.clear()
            self.setTextElideMode(Qt.TextElideMode.ElideRight)
            for r in range(self.rowCount()):
                self.setRowHeight(r, self.verticalHeader().defaultSectionSize())

    def _queue_row_height_update(self, rows):
        if not self._full_content_mode:
            return
        self._pending_height_rows.update(
            row for row in rows if 0 <= row < self.rowCount()
        )
        self._row_height_timer.start()

    def _queue_all_row_heights(self, *_):
        self._queue_row_height_update(range(self.rowCount()))

    def _resize_pending_rows(self):
        if not self._full_content_mode:
            return
        rows = sorted(self._pending_height_rows)
        self._pending_height_rows.clear()
        for row in rows:
            if row >= self.rowCount():
                continue
            needs_expansion = False
            for column in range(self.columnCount()):
                item = self.item(row, column)
                if not item:
                    continue
                text = item.text()
                available = max(1, self.columnWidth(column) - 20)
                if '\n' in text or self.fontMetrics().horizontalAdvance(text) > available:
                    needs_expansion = True
                    break
            if not needs_expansion:
                self.setRowHeight(row, self.verticalHeader().defaultSectionSize())
                continue
            self.resizeRowToContents(row)
            self.setRowHeight(row, max(self.verticalHeader().defaultSectionSize(), self.rowHeight(row) + 8))

    def _toggle_format(self, tag: str):
        items = self.selectedItems()
        if not items: return

        start_tag = f"<{tag}>"
        end_tag = f"</{tag}>"

        for item in items:
            current_html = item.data(self.RICH_ROLE)
            if not current_html:
                current_html = item.text()

            check = current_html.strip()
            if check.startswith(start_tag) and check.endswith(end_tag):
                new_html = check[len(start_tag):-len(end_tag)]
            else:
                new_html = f"{start_tag}{check}{end_tag}"

            item.setData(self.RICH_ROLE, new_html)
        self.viewport().update()

    def _clear_formatting(self):
        for item in self.selectedItems():
            text = item.text()
            item.setData(self.RICH_ROLE, None)
            item.setText(text)

    def _force_qty_alignment(self, item):
        # Na coluna Cópias (a primeira, quando existe), centraliza sem loop de sinais.
        header = self.horizontalHeaderItem(0) if item.column() == 0 else None
        if header is not None and is_quantity_header(header.text()):
            limited = copies_exceed_limit(item.text())
            requested = item.text().strip()
            with QSignalBlocker(self):
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if limited:
                    # Corrige antes que prévia e geração expandam o valor.
                    item.setText(str(MAX_COPIES_PER_ROW))
                    item.setData(self.RICH_ROLE, None)
            if limited:
                self.quantityLimited.emit(item.row(), requested)

    def _text_width_px(self, text: str) -> int:
        fm = QFontMetrics(self.font())
        lines = (text or "").splitlines() or [""]
        return max(fm.horizontalAdvance(line) for line in lines)

    def _autofit_columns_after_paste(self, cols_logical: set[int], row_start: int, row_end: int, padding_px: int = 20):
        header = self.horizontalHeader()
        for col in cols_logical:
            header_item = self.horizontalHeaderItem(col)
            best = self._text_width_px(header_item.text() if header_item else "")
            for r in range(row_start, row_end + 1):
                it = self.item(r, col)
                if it is None: continue
                w = self._text_width_px(it.text())
                if w > best: best = w
            desired = best + padding_px
            if desired > self.columnWidth(col):
                self.setColumnWidth(col, desired)
                    

class TablePanel(QWidget):
    clearRequested = Signal()

    def set_long_text_mode(self, fields=None):
        """Textos longos: uma linha com os campos comuns e, embaixo, a área grande.

        ``fields``: (nome, coluna) dos campos da caixa adaptativa; None volta à
        tabela de sempre.
        """
        long_text = fields is not None
        self.table.single_row = long_text
        for widget in self.row_tools:
            widget.setVisible(not long_text)
        self.btn_clear_data.setVisible(long_text)
        self.lbl_line_tools.setText(tr('DADOS') if long_text else tr('LINHAS'))
        self.sheet_toolbar.reflow()
        self.lbl_row_count.setVisible(not long_text)
        hidden = {column for _name, column in (fields or ())}
        for column in range(self.table.columnCount()):
            self.table.setColumnHidden(column, column in hidden)
        self.long_text_area.set_fields(list(fields or ()))
        self.long_text_area.setVisible(bool(fields))
        self._fit_single_row_table()

    def long_text_active(self):
        return self.table.single_row

    def _fit_single_row_table(self, *_args):
        """Com uma linha só, a tabela ocupa só a altura dela; o resto fica para o texto."""
        table = self.table
        if not (table.single_row and self.long_text_area.editors):
            table.setMaximumHeight(16777215)
            return
        rows = sum(table.rowHeight(row) for row in range(table.rowCount()))
        scrollbar = table.horizontalScrollBar().sizeHint().height()
        table.setMaximumHeight(table.horizontalHeader().height() + rows + scrollbar
                               + 2 * table.frameWidth() + 2)

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Controles lógicos e visuais usados diretamente pelo frontend atual.
        self.spin_add_rows = QSpinBox()
        self.spin_add_rows.setRange(1, 500)
        self.btn_add_rows = QPushButton()
        self.btn_duplicate_row = QPushButton()
        self.btn_delete_rows = QPushButton()
        self.btn_toggle_wrap = QPushButton()
        self.btn_toggle_wrap.setCheckable(True)
        self.table = RichTableWidget(0, 0)
        self.table.horizontalHeader().setSectionsMovable(True)

        self.btn_add_rows.clicked.connect(
            lambda: self.table._add_rows(self.spin_add_rows.value())
        )
        self.btn_duplicate_row.clicked.connect(self.table._duplicate_selected_rows)
        self.btn_delete_rows.clicked.connect(self.table._delete_selected_rows_action)
        self.btn_toggle_wrap.toggled.connect(self.table._toggle_word_wrap)

        from .frontend import install_frontend
        install_frontend(self)
        from .long_text import LongTextArea
        self.long_text_area = LongTextArea(self.table, self)
        self.long_text_area.hide()
        self.layout().insertWidget(self.layout().indexOf(self.table) + 1, self.long_text_area, 2)
        self.btn_clear_data.clicked.connect(self.clearRequested.emit)
        self.table.verticalHeader().sectionResized.connect(self._fit_single_row_table)
