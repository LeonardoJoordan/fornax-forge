"""Arquivo > Salvar item em PDF editável: o item da prévia em um arquivo só."""
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from core.fornax_container import FornaxError
from core.i18n import tr
from features.generator.editable_pdf import check_editable, editable_pdf_name, save_editable_pdf
from features.generator.job import GenerationProblem, check_dynamic_images, expand_records


def item_row(window):
    """Linha da tabela do item que está na prévia, ou None com a tabela vazia."""
    row = window.table_panel.table.currentRow()
    if row >= 0:
        return row
    sources = window._preview_source_rows()
    return sources[min(window._preview_item_index, len(sources) - 1)] if sources else None


def item_data(window, row):
    """Os dados da linha como a geração os lê; a coluna Cópias não conta aqui."""
    record = window._table_records()[row]
    record.copies = 1
    plain, rich, _sources = expand_records([record], window._active_model_slug(), organogram=False)
    return plain[0], rich[0]


def write_item_pdf(window, row, path):
    """Grava sem perguntar nada; serve também ao controle por IA."""
    plain, rich = item_data(window, row)
    photos = window.table_panel.txt_dynamic_image_dir.text().strip()
    document, asset_provider, permission, _folder, _protected = window._generation_source()
    try:
        check_editable(document)
        check_dynamic_images(document, [plain], [row], photos)
        return save_editable_pdf(document, path, plain, rich, asset_provider=asset_provider,
                                 dynamic_image_dir=photos)
    finally:
        if permission is not None:
            permission.close()


def save_item_pdf(window):
    row = item_row(window)
    if row is None:
        QMessageBox.warning(window, tr("Atenção"), tr("Preencha uma linha da tabela antes de salvar o item."))
        return
    path = ask_path(window, editable_pdf_name(window.current_filename_suffix, item_data(window, row)[0]))
    if path is None:
        return
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        saved = write_item_pdf(window, row, path)
    except GenerationProblem as problem:
        failure = problem.title, problem.message
    except PermissionError:
        failure = tr("Não foi possível salvar o PDF"), tr(
            "Se esse PDF estiver aberto em outro programa, feche-o e tente de novo. "
            "Se não estiver, escolha outra pasta.")
    except (FornaxError, OSError, ValueError, MemoryError) as error:
        failure = tr("Não foi possível salvar o PDF"), str(error)
    else:
        failure = None
    finally:
        QApplication.restoreOverrideCursor()
    if failure:
        QMessageBox.warning(window, *failure)
        return
    window.log_panel.append(tr("PDF editável salvo: {arquivo}").format(arquivo=saved.path.name))
    show_saved(window, saved)


def ask_path(window, name):
    folder = Path(window.txt_output_path.text().strip() or ".")
    if not folder.is_absolute() or not folder.is_dir():
        folder = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation))
    dialog = QFileDialog(window, tr("Salvar item em PDF editável"), str(folder), tr("Arquivos PDF (*.pdf)"))
    dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
    dialog.setDefaultSuffix("pdf")
    dialog.selectFile(name)
    chosen = dialog.selectedFiles() if dialog.exec() else []
    dialog.deleteLater()
    return Path(chosen[0]) if chosen else None


def show_saved(window, saved):
    box = QMessageBox(window)
    box.setIcon(QMessageBox.Icon.Information)
    box.setWindowTitle(tr("PDF editável salvo"))
    box.setText(saved.path.name)
    notes = [tr("Os textos podem ser mudados em um programa que edite PDF. Para imprimir, use Gerar material.")]
    if saved.signatures:
        notes.append(tr("A assinatura ficou de fora, com o espaço em branco: neste tipo de PDF, "
                        "qualquer pessoa poderia copiá-la."))
    box.setInformativeText("\n\n".join(notes))
    opening = box.addButton(tr("Abrir PDF"), QMessageBox.ButtonRole.ActionRole)
    box.setDefaultButton(box.addButton(QMessageBox.StandardButton.Ok))
    box.exec()
    if box.clickedButton() is opening:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(saved.path)))
    box.deleteLater()
