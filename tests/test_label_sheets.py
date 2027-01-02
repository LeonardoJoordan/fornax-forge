"""Folhas de etiquetas: medidas exatas, encaixe, verso, links e a tela de escolha."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from copy import deepcopy
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractSpinBox, QComboBox, QMessageBox, QScrollArea
from pypdf import PdfReader

from core.control_sizes import FIELD
from core.fornax_container import save_public_fornax
from core.label_sheets import (CATALOG, LabelSheet, closest_sheet, default_settings, find_code, first_label,
                               place_art, sheet_from_settings, validated_sheet, without_start)
from core import saved_label_sheets
from core.saved_label_sheets import (NameInUse, delete_sheet, find_saved, rename_sheet, save_sheet, saved_like,
                                     saved_sheets)
from core.tiling import UNITS_PER_MM, sheet_margins
from features.cli.edit_base import EditError
from features.cli.editing import apply_operations
from features.generator.export_dialog import ConfigDialog
from features.generator.job import resolve_imposition_settings
from features.generator.label_controls import ROUND_ONLY
from features.generator.output_layout import output_bounds, resolve_output_layout
from features.generator.production_plan import build_imposition_plan
from features.preview.sheet_preview_worker import SheetPreviewWorker
from test_ai_control import run_cli
from test_organogram import board_document, card_document
import test_output_layout as fixtures
import test_output_preview as preview_fixtures

# Tamanho (altura × largura) e quantidade por folha, como no site da Pimaco.
PIMACO_SITE = {
    'A4348': (17, 31, 96), 'A4349': (15, 26, 126), 'A4350': (55.8, 99, 10), 'A4351': (21.2, 38.2, 65),
    'A4354': (25.4, 99, 22), 'A4355': (31, 63.5, 27), 'A4356': (25.4, 63.5, 33), 'A4360': (38.1, 63.5, 21),
    'A4361': (46.5, 63.5, 18), 'A4362': (33.9, 99, 16), 'A4368': (143.4, 199.9, 2)}


def px(mm):
    return round(mm * 300 / 25.4)


def bounds(width, height):
    return QRectF(0, 0, width * UNITS_PER_MM, height * UNITS_PER_MM)


def settings(**labels):
    return dict(layout_mode='auto', enabled=True, mode='labels', labels=labels)


def painted_art(width_mm, height_mm, body='#f2c14e', top='#0e3a5d'):
    """Arte com uma faixa no alto, para saber para que lado ela aponta."""
    image = QImage(px(width_mm), px(height_mm), QImage.Format.Format_ARGB32)
    image.fill(QColor(body))
    painter = QPainter(image)
    painter.fillRect(QRect(0, 0, image.width(), image.height() // 5), QColor(top))
    painter.end()
    return image


def ink(image, area):
    """Retângulo pintado dentro de uma área da folha, em pixels."""
    xs, ys = [], []
    white = QColor('white').rgb()
    middle_y, middle_x = area.center().y(), area.center().x()
    xs = [x for x in range(area.left(), area.right() + 1) if image.pixel(x, middle_y) != white]
    ys = [y for y in range(area.top(), area.bottom() + 1) if image.pixel(middle_x, y) != white]
    return QRect(min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1)


class CatalogTest(unittest.TestCase):
    def test_every_sheet_closes_on_the_page_and_codes_are_unique(self):
        self.assertEqual(len({entry.code for entry in CATALOG}), len(CATALOG))
        for entry in CATALOG:
            with self.subTest(entry.code):
                sheet = validated_sheet(entry.sheet.as_dict())
                self.assertGreaterEqual(min(sheet.right, sheet.bottom), -1e-6)
                self.assertLess(abs(sheet.left - sheet.right), .7)
                if entry.code not in ('8096', '8196', '8296'):  # a folha de disquetes sobra embaixo
                    self.assertLess(abs(sheet.top - sheet.bottom), .7)

    def test_sizes_and_quantities_match_the_manufacturer(self):
        for code, (height, width, quantity) in PIMACO_SITE.items():
            sheet = find_code(code).sheet
            self.assertEqual((sheet.label_h, sheet.label_w, sheet.capacity), (height, width, quantity), code)

    def test_code_is_found_however_it_is_written(self):
        for text in ('a4350', 'Pimaco A4350', 'A4 350', ' A4350 '):
            self.assertEqual(find_code(text).code, 'A4350')
        self.assertIsNone(find_code('9999'))
        self.assertIsNone(find_code(''))

    def test_suggested_sheet_is_the_closest_to_the_art_in_any_orientation(self):
        for size in ((99, 55.8), (55.8, 99)):
            self.assertEqual(closest_sheet(*size).sheet.label_w, 99)
            self.assertEqual(closest_sheet(*size).sheet.label_h, 55.8)

    def test_round_sheets_use_the_diameter_and_are_centered(self):
        round_sheets = {entry.code: entry.sheet for entry in CATALOG if entry.sheet.shape == 'round'}
        self.assertEqual({code: (sheet.label_w, sheet.capacity) for code, sheet in round_sheets.items()},
                         {'6092': (25.4, 63), '6093': (42.33, 24), '6293': (42.33, 24), '6094': (63.5, 12),
                          'A4293': (42, 24)})
        for code, sheet in round_sheets.items():
            self.assertEqual(sheet.label_w, sheet.label_h, code)
            self.assertAlmostEqual(sheet.left, sheet.right, places=2)
            self.assertAlmostEqual(sheet.top, sheet.bottom, places=2)
        # Uma arte quadrada não leva sozinha a uma folha redonda.
        self.assertNotEqual(closest_sheet(42, 42).sheet.shape, 'round')

    def test_shape_is_checked_and_old_settings_have_none(self):
        good = find_code('A4350').sheet.as_dict()
        self.assertEqual(validated_sheet(dict(find_code('A4293').sheet.as_dict())).shape, 'round')
        del good['shape']
        self.assertEqual(validated_sheet(good).shape, 'rounded')
        for wrong in (dict(shape='oval'), dict(shape='round')):  # a 2ª não tem os lados iguais
            with self.subTest(wrong), self.assertRaises(ValueError):
                validated_sheet(dict(good, **wrong))

    def test_known_code_uses_the_measures_of_the_program_and_custom_uses_its_own(self):
        changed = dict(find_code('6180').sheet.as_dict(), left=1)
        self.assertEqual(sheet_from_settings(dict(code='6180', sheet=changed)).left, 4.8)
        self.assertEqual(sheet_from_settings(dict(code='', sheet=changed)).left, 1)

    def test_sheets_that_do_not_fit_explain_by_how_much(self):
        good = find_code('A4350').sheet.as_dict()
        with self.assertRaisesRegex(ValueError, 'largura') as caught:
            validated_sheet(dict(good, columns=3))
        self.assertIn('96,9', str(caught.exception))
        with self.assertRaisesRegex(ValueError, 'altura'):
            validated_sheet(dict(good, rows=6))
        for wrong in (dict(label_w=0), dict(left=-1), dict(columns=0), dict(rows=2.5), dict(page_w=float('nan')),
                      dict(label_h='10'), dict(columns=True)):
            with self.subTest(wrong), self.assertRaises(ValueError):
                validated_sheet(dict(good, **wrong))
        with self.assertRaises(ValueError):
            validated_sheet({})

    def test_first_label_must_exist_in_the_sheet(self):
        sheet = find_code('A4350').sheet
        self.assertEqual(first_label({'start': 10}, sheet), 10)
        for wrong in (0, 11, 1.5, True):
            with self.assertRaises(ValueError):
                first_label({'start': wrong}, sheet)


class ArtPlacementTest(unittest.TestCase):
    sheet = find_code('A4350').sheet  # 99 × 55,8

    def test_art_with_the_label_size_keeps_its_exact_measure(self):
        art = place_art(self.sheet, (99, 55.8))
        self.assertFalse(art.rotated)
        self.assertAlmostEqual(art.width, 99)
        self.assertAlmostEqual(art.height, 55.8)

    def test_orientation_is_automatic_or_chosen(self):
        standing = (55.8, 99)
        self.assertTrue(place_art(self.sheet, standing).rotated)
        self.assertAlmostEqual(place_art(self.sheet, standing).width, 55.8)
        self.assertFalse(place_art(self.sheet, standing, rotation='none').rotated)
        self.assertTrue(place_art(self.sheet, (99, 55.8), rotation='quarter').rotated)
        # Num quadrado, girar não muda nada: a arte fica como no modelo.
        self.assertFalse(place_art(self.sheet, (50, 50)).rotated)

    def test_fits_show_whole_fill_or_stretch(self):
        whole = place_art(self.sheet, (50, 50))
        self.assertAlmostEqual(whole.width, 55.8)
        self.assertEqual(whole.printed_size, (whole.width, whole.height))
        fill = place_art(self.sheet, (50, 50), fit='cover')
        self.assertAlmostEqual(fill.width, 99)
        self.assertEqual(fill.printed_size, (99, 55.8))
        stretch = place_art(self.sheet, (30, 60), fit='stretch')
        self.assertTrue(stretch.rotated)
        self.assertEqual((stretch.width, stretch.height), (55.8, 99))
        self.assertEqual(stretch.printed_size, (99, 55.8))

    def test_border_shrinks_the_art_on_the_four_sides(self):
        art = place_art(self.sheet, (99, 55.8), border_mm=2)
        self.assertLessEqual(art.width, 95)
        self.assertAlmostEqual(art.height, 51.8)
        with self.assertRaisesRegex(ValueError, 'borda'):
            place_art(self.sheet, (99, 55.8), border_mm=28)


class SheetRenderingTest(unittest.TestCase):
    def assembler(self, art=(99, 55.8), **labels):
        labels = {**dict(code='A4350'), **labels}
        return resolve_output_layout(settings(**labels), bounds(*art)).assembler

    def test_each_label_is_printed_in_its_exact_place(self):
        for code in ('A4350', '6180', 'A4351', '8096'):
            sheet = find_code(code).sheet
            assembler = self.assembler((sheet.label_w, sheet.label_h), code=code)
            image = assembler.render_sheet([painted_art(sheet.label_w, sheet.label_h)] * sheet.capacity)
            self.assertEqual((image.width(), image.height()), (px(sheet.page_w), px(sheet.page_h)))
            for slot in (0, sheet.columns - 1, sheet.capacity - 1):
                x, y = sheet.position(slot % sheet.columns, slot // sheet.columns)
                corner = QRect(px(x), px(y), px(sheet.label_w), px(sheet.label_h))
                for dx, dy, painted in ((0, 0, True), (corner.width() - 1, corner.height() - 1, True),
                                        (-2 if sheet.gap_x else -px(x) * (slot % sheet.columns == 0), 0, False)):
                    if (dx, dy, painted) == (0, 0, False):
                        continue
                    color = image.pixelColor(corner.x() + dx, corner.y() + dy)
                    self.assertEqual(color != QColor('white'), painted, (code, slot, dx, dy))

    def test_round_label_is_printed_as_the_whole_rectangle_around_it(self):
        """Cortada na curva, qualquer desvio da impressora deixaria uma linha branca."""
        sheet = find_code('A4293').sheet
        assembler = self.assembler((42, 42), code='A4293')
        image = assembler.render_sheet([painted_art(42, 42)])
        corner = QRect(px(sheet.left), px(sheet.top), px(42), px(42))
        for point in (corner.topLeft(), corner.topRight(), corner.bottomLeft(), corner.bottomRight()):
            self.assertNotEqual(image.pixelColor(point), QColor('white'))
        self.assertEqual(image.pixelColor(corner.topLeft()), painted_art(42, 42).pixelColor(0, 0))

    def test_whole_art_is_centered_and_cover_is_cut_at_the_label(self):
        sheet = find_code('A4350').sheet
        area = QRect(px(4.7), px(9), px(99), px(55.8))
        whole = self.assembler((50, 50)).render_sheet([painted_art(55.8, 55.8)])
        found = ink(whole, area)
        self.assertAlmostEqual(found.width(), px(55.8), delta=1)
        self.assertAlmostEqual(found.center().x(), area.center().x(), delta=1)
        outside = QRect(0, 0, px(105), area.bottom() + 200)
        cover = self.assembler((50, 50), fit='cover').render_sheet([painted_art(99, 99)])
        found = ink(cover, outside)
        self.assertAlmostEqual(found.width(), px(sheet.label_w), delta=1)
        self.assertEqual(cover.pixelColor(area.center().x(), area.top() - 2), QColor('white'))
        self.assertEqual(cover.pixelColor(area.center().x(), area.bottom() + 3), QColor('white'))

    def test_border_and_printer_adjustment_move_only_the_art(self):
        plain = self.assembler(border_mm=3)
        moved = self.assembler(border_mm=3, shift_mm=[1.5, -2])
        art = painted_art(plain.art_w_mm, plain.art_h_mm)
        area = QRect(0, 0, px(104), px(66))
        before, after = ink(plain.render_sheet([art]), area), ink(moved.render_sheet([art]), area)
        self.assertGreaterEqual(before.left(), px(4.7 + 3) - 1)
        self.assertAlmostEqual(after.left() - before.left(), px(1.5), delta=1)
        self.assertAlmostEqual(after.top() - before.top(), -px(2), delta=1)
        self.assertEqual(moved.label_rect_mm(0), plain.label_rect_mm(0))

    def test_standing_art_lies_down_with_the_top_to_the_right(self):
        assembler = self.assembler((55.8, 99))
        self.assertTrue(assembler.rotated)
        image = assembler.render_sheet([painted_art(55.8, 99)])
        middle = px(9 + 55.8 / 2)
        self.assertEqual(image.pixelColor(px(4.7 + 99) - 5, middle), QColor('#0e3a5d'))
        self.assertEqual(image.pixelColor(px(4.7) + 5, middle), QColor('#f2c14e'))

    def test_back_lands_behind_the_front_with_the_tops_together(self):
        """Vira a folha impressa e confere verso com frente, em pé, deitada e girada."""
        irregular = dict(page_w=210, page_h=297, label_w=80, label_h=40, columns=2, rows=4, left=10, top=20,
                         gap_x=8, gap_y=5)
        lying = dict(irregular, page_w=297, page_h=210, columns=3, left=6, rows=3, top=15)
        for name, sheet in (('em pé', irregular), ('deitada', lying)):
            for rotation, art in (('none', (80, 40)), ('quarter', (40, 80))):
                with self.subTest(folha=name, rotacao=rotation):
                    values = settings(code='', sheet=sheet, rotation=rotation, start=2)
                    imposition = resolve_output_layout(values, bounds(*art)).imposition
                    plan = build_imposition_plan(['a', 'b', 'c'], dict(imposition, duplex=True))
                    image = painted_art(*art)
                    def face(slots, back):
                        return plan.assembler.render_sheet(
                            [image if slot else None for slot in slots], preserve_slots=True, back_face=back,
                            rotate_cards_180=back and name == 'deitada')
                    front, back = face(plan.sheets[0].front, False), face(plan.sheets[0].back, True)
                    # A folha deitada é a folha em pé girada: a virada lateral dela é de cima para baixo.
                    axis = Qt.Orientation.Vertical if name == 'deitada' else Qt.Orientation.Horizontal
                    seen = back.flipped(axis)
                    different = sum(front.pixel(x, y) != seen.pixel(x, y)
                                    for x in range(0, front.width(), 23) for y in range(0, front.height(), 23))
                    self.assertLess(different, 30)
                    self.assertEqual(plan.sheets[0].front[0], None)

    def test_links_follow_the_art_turned_moved_and_cut(self):
        for art, fit in (((55.8, 99), 'contain'), ((99, 55.8), 'contain'), ((50, 50), 'cover')):
            assembler = self.assembler(art, fit=fit, border_mm=1)
            image = painted_art(assembler.art_w_mm, assembler.art_h_mm, body='#ffffff')
            links = []
            canvas = (1000, 1000 * art[1] / art[0])
            sheet = assembler.render_sheet([None, image], canvas_size=canvas, out_links=links, card_links=[
                [], [{'url': 'https://exemplo', 'rect': QRectF(0, 0, 1000, canvas[1] / 5)},
                     {'url': 'fora', 'rect': QRectF(-50, -50, 10, 10)}]])
            if fit == 'cover':  # a faixa do alto ficou fora da etiqueta
                self.assertEqual(links, [])
                continue
            self.assertEqual([link['url'] for link in links], ['https://exemplo'])
            rect = links[0]['rect'].toAlignedRect()
            self.assertEqual(sheet.pixelColor(rect.center()), QColor('#0e3a5d'))
            found = ink(sheet, rect.adjusted(-20, -20, 20, 20))
            self.assertLess(max(abs(found.width() - rect.width()), abs(found.height() - rect.height())), 4)


class MainPreviewTest(unittest.TestCase):
    def pages(self, **labels):
        document = card_document()
        imposition = resolve_output_layout(settings(**labels), bounds(90, 50)).imposition
        worker = SheetPreviewWorker(document, [({}, {})] * 30, imposition, None, 1, memory_only=True)
        pages, failures = {}, []
        worker.pageReady.connect(lambda page, face, image, _generation: pages.setdefault((page, face), image))
        worker.pageFailed.connect(lambda *values: failures.append(values))
        worker.run()
        self.assertEqual(failures, [])
        return pages

    def test_print_preview_shows_the_labels_that_the_generation_never_prints(self):
        pages = self.pages(code='A4293', start=3)
        sheet = find_code('A4293').sheet
        def color(page, slot, across, down):
            image, scale = pages[page, 0], pages[page, 0].width() / sheet.page_w
            x, y = sheet.position(slot % sheet.columns, slot // sheet.columns)
            return image.pixelColor(round((x + across * 42) * scale), round((y + down * 42) * scale))
        # O contorno passa pelo alto do círculo, também nas etiquetas vazias.
        for page, slot in ((0, 0), (0, 5), (1, 23)):
            top = {color(page, slot, .5 + step / 200, 0).lightness() for step in range(-10, 11)}
            self.assertLess(min(top), 150, (page, slot))
        used = {color(0, 0, .3 + step / 100, .5).name() for step in range(40)}
        self.assertIn('#e3e6ea', used)
        self.assertNotIn('#e3e6ea', {color(1, 0, .3 + step / 100, .5).name() for step in range(40)})


class PlanTest(unittest.TestCase):
    def plan(self, count, start):
        imposition = resolve_output_layout(settings(code='A4350', start=start), bounds(99, 55.8)).imposition
        return build_imposition_plan(list(range(count)), imposition)

    def test_start_leaves_the_used_labels_blank_only_on_the_first_sheet(self):
        plan = self.plan(14, 8)
        self.assertEqual([len(sheet.front) for sheet in plan.sheets], [10, 10, 1])
        self.assertEqual(plan.sheets[0].front, (None,) * 7 + (0, 1, 2))
        self.assertEqual(plan.sheets[1].front, tuple(range(3, 13)))
        self.assertEqual([plan.sheet_of(item) for item in (0, 2, 3, 12, 13)], [0, 0, 1, 1, 2])
        self.assertEqual([plan.first_item(sheet) for sheet in range(3)], [0, 3, 13])
        self.assertEqual(self.plan(0, 8).sheets, ())

    def test_no_bleed_margin_and_no_crop_marks(self):
        values = dict(settings(code='A4350'), margin_enabled=True, crop_marks=True)
        self.assertEqual(sheet_margins(values), (0, 0))
        assembler = resolve_output_layout(values, bounds(99, 55.8)).assembler
        self.assertFalse(assembler.crop_marks)
        self.assertEqual(assembler.edge_reserve_mm, 0)

    def test_preset_forgets_where_to_start_but_keeps_the_printer_adjustment(self):
        values = settings(code='A4350', start=8, shift_mm=[1, 0])
        values['mode_settings'] = {'labels': deepcopy(values)}
        clean = without_start(values)
        self.assertEqual((clean['labels']['start'], clean['mode_settings']['labels']['labels']['start']), (1, 1))
        self.assertEqual(clean['labels']['shift_mm'], [1, 0])
        self.assertEqual(values['labels']['start'], 8)


class LabelPanelTest(unittest.TestCase):
    setUpClass = classmethod(fixtures.OutputLayoutTest.setUpClass.__func__)
    setUp = fixtures.OutputLayoutTest.setUp
    config = fixtures.OutputLayoutTest.config
    dialog = fixtures.OutputLayoutTest.dialog
    ready = preview_fixtures.OutputPreviewTest.ready

    def labels_panel(self, configuration=None):
        dialog = self.dialog(configuration)
        dialog.show()
        panel = dialog.tiling_panel
        panel.labels_button.click()
        return dialog, panel

    def test_mode_shows_its_own_controls_and_keeps_the_other_modes(self):
        dialog, panel = self.labels_panel(self.config(mode='imposition', target_size_mm=[90, 126]))
        self.assertTrue(panel.valid)
        self.assertEqual([button.isChecked() for button in (panel.items_button, panel.labels_button,
                                                            panel.tiles_button)], [False, True, False])
        self.assertTrue(panel.label_controls.isVisible())
        for hidden in (panel.page_controls, panel.view_mode, panel.position):
            self.assertFalse(hidden.isVisible())
        self.assertFalse(panel.preview.movable)
        self.assertFalse(dialog.get_tiling_settings()['tiling'])
        self.assertTrue(dialog.get_imposition_settings()['enabled'])
        panel.items_button.click()
        self.assertEqual(panel.target_width.value(), 90)
        self.assertNotIn('labels', panel.configuration(include_modes=False))
        self.assertTrue(panel.page_controls.isVisible())
        self.assertFalse(panel.label_controls.isVisible())

    def test_configuration_survives_saving_and_reopening(self):
        dialog, panel = self.labels_panel()
        controls = panel.label_controls
        controls.picker.choose('A4355')
        controls.fit.setCurrentIndex(controls.fit.findData('cover'))
        controls.rotation.setCurrentIndex(controls.rotation.findData('quarter'))
        controls.border.setValue(1.5)
        controls.start.setValue(4)
        controls.shift_y.setValue(-.5)
        saved = controls.configuration()
        reopened = self.dialog(dialog.get_tiling_settings()).tiling_panel
        self.assertTrue(reopened.labels_button.isChecked())
        self.assertEqual(reopened.label_controls.configuration(), saved)
        preset = dialog._get_current_settings()['output_layout']
        self.assertEqual(preset['labels'], dict(saved, start=1))

    def shown_codes(self, picker):
        return [picker.table.item(row, 0).text() for row in range(picker.table.rowCount())
                if not picker.table.isRowHidden(row)]

    def test_typed_code_selects_the_sheet_and_unknown_text_keeps_it(self):
        dialog, panel = self.labels_panel()
        picker = panel.label_controls.picker
        accepted = []
        dialog.accepted.connect(lambda: accepted.append(True))
        picker.search.setFocus()
        for typed, code in (('6180', '6180'), ('618', '6180'), ('pimaco a4356', 'A4356'), ('xyz', 'A4356')):
            picker.search.selectAll()
            QTest.keyClicks(picker.search, typed)
            QTest.keyClick(picker.search, Qt.Key.Key_Return)
            self.assertEqual(panel.label_controls.configuration()['code'], code, typed)
            self.assertEqual(picker.empty.isVisible(), typed == 'xyz')
        self.assertEqual(accepted, [])  # Enter confirma o código, sem fechar a janela
        self.assertEqual(panel.assembler.capacity, 33)

    def test_table_lists_every_sheet_and_filters_by_code_or_by_quantity(self):
        _dialog, panel = self.labels_panel()
        picker = panel.label_controls.picker
        picker.choose('A4350')
        self.assertCountEqual(self.shown_codes(picker), [entry.code for entry in CATALOG])
        row = picker.table.currentRow()
        self.assertEqual([picker.table.item(row, column).text() for column in range(5)],
                         ['A4350', '10', '99,0 mm', '55,8 mm', 'A4'])
        def choose_quantity(count):
            picker.quantity.setCurrentIndex(picker.quantity.findData(count))
            picker.quantity.activated.emit(picker.quantity.currentIndex())
        choose_quantity(33)
        self.assertEqual(self.shown_codes(picker), ['A4256', 'A4356'])
        self.assertEqual(panel.assembler.capacity, 10)  # filtrar não troca a folha escolhida
        picker.table.setCurrentCell(next(row for row in range(picker.table.rowCount())
                                         if not picker.table.isRowHidden(row)), 0)
        self.assertEqual(panel.assembler.capacity, 33)
        # As duas buscas juntas esconderiam o que a pessoa procura: vale a última.
        picker.search.setFocus()
        QTest.keyClicks(picker.search, '6180')
        self.assertEqual((picker.quantity.currentData(), self.shown_codes(picker)), (0, ['6180']))
        choose_quantity(2)
        self.assertEqual(picker.search.text(), '')
        self.assertTrue(self.shown_codes(picker))

    def test_table_shows_every_text_whole(self):
        _dialog, panel = self.labels_panel()
        table = panel.label_controls.picker.table
        for column in range(table.columnCount()):
            self.assertLessEqual(max(table.sizeHintForColumn(column),
                                     table.horizontalHeader().sectionSizeHint(column)), table.columnWidth(column))
        self.assertEqual(table.horizontalHeader().length(), table.viewport().width())
        last = table.item(table.currentRow() + 1, 4)
        QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=table.visualItemRect(last).center())
        self.assertEqual(table.currentRow(), last.row())
        self.assertEqual(table.horizontalScrollBar().value(), 0)

    def test_looking_at_the_ready_sheets_keeps_the_custom_measures(self):
        _dialog, panel = self.labels_panel()
        controls = panel.label_controls
        controls.picker.choose('A4350')
        controls.custom_button.click()
        controls.label_h.setValue(50)
        measured = controls.sheet()
        controls.ready_button.click()
        self.assertEqual(controls.sheet(), find_code('A4350').sheet)
        controls.custom_button.click()
        self.assertEqual(controls.sheet(), measured)
        controls.ready_button.click()
        controls.picker.choose('6180')  # escolheu outra folha: a personalizada parte dela
        controls.custom_button.click()
        self.assertEqual(controls.sheet(), find_code('6180').sheet)
        reopened = self.dialog(panel.configuration()).tiling_panel.label_controls
        self.assertTrue(reopened.custom_button.isChecked())
        self.assertEqual(reopened.configuration(), controls.configuration())

    def test_custom_starts_from_the_chosen_sheet_and_its_measures_always_close(self):
        _dialog, panel = self.labels_panel()
        controls = panel.label_controls
        controls.picker.choose('A4350')
        self.assertFalse(controls.custom.isVisible())
        controls.custom_button.click()
        self.assertTrue(controls.custom.isVisible())
        self.assertEqual(controls.sheet(), find_code('A4350').sheet)
        def total(axis):
            page, label, count, first, last, gap = controls._axis(axis)
            return (first.value() + last.value() + label.value() * count.value()
                    + gap.value() * (count.value() - 1) - page.value())
        controls.left.setValue(6)  # a borda do fim recebe a diferença
        self.assertAlmostEqual(controls.right.value(), 3.4, places=2)
        self.assertAlmostEqual(controls.gap_x.value(), 2.6, places=2)
        controls.right.setValue(5)  # o espaço do meio se ajusta
        self.assertAlmostEqual(controls.gap_x.value(), 1, places=2)
        self.assertAlmostEqual(controls.left.value(), 6, places=2)
        controls.gap_x.setValue(3)
        self.assertAlmostEqual(controls.right.value(), 3, places=2)
        controls.rows.setValue(4)  # a grade centralizada continua no centro
        self.assertAlmostEqual(controls.top.value(), controls.bottom.value(), places=1)
        controls.columns.setValue(1)
        controls.right.setValue(50)  # com uma coluna, a própria etiqueta anda
        self.assertAlmostEqual(controls.left.value(), 61, places=2)
        for axis in 'xy':
            self.assertAlmostEqual(total(axis), 0, delta=.03)
        self.assertTrue(panel.valid)

    def test_sheet_that_does_not_fit_warns_in_the_preview_and_blocks_ok(self):
        dialog, panel = self.labels_panel()
        controls = panel.label_controls
        controls.picker.choose('A4350')
        controls.custom_button.click()
        controls.columns.setValue(3)
        self.assertFalse(panel.valid)
        self.assertIn('não cabem', panel.error.text())
        ok = dialog.buttonBox.buttons()[0]
        self.assertFalse(ok.isEnabled())
        controls.columns.setValue(2)
        self.assertTrue(panel.valid)
        self.assertTrue(ok.isEnabled())
        self.assertAlmostEqual(controls.left.value(), 4.7, places=2)

    def test_first_label_never_passes_the_sheet(self):
        _dialog, panel = self.labels_panel()
        controls = panel.label_controls
        controls.picker.choose('6180')
        controls.start.setValue(28)
        controls.picker.choose('A4350')
        self.assertEqual(controls.start.value(), 10)
        self.assertTrue(panel.valid)

    def test_preview_shows_the_art_in_the_labels_and_the_used_ones_marked(self):
        _dialog, panel = self.labels_panel()
        panel.label_controls.picker.choose('A4350')
        panel.label_controls.start.setValue(2)
        self.ready(panel)
        preview = panel.preview
        image = preview.grab().toImage()
        def color(slot):
            rect = panel.assembler.label_rect_mm(slot)
            spot = preview.map_rect(QRectF(rect.x() * UNITS_PER_MM, rect.y() * UNITS_PER_MM,
                                           rect.width() * UNITS_PER_MM, rect.height() * UNITS_PER_MM))
            pixels = [image.pixelColor(x, y) for x in range(round(spot.left()) + 3, round(spot.right()) - 3, 2)
                      for y in range(round(spot.top()) + 3, round(spot.bottom()) - 3, 2)]
            return {pixel.name() for pixel in pixels}
        self.assertIn('#e3e6ea', color(0))
        self.assertNotIn('#e3e6ea', color(1))

    def test_preview_shows_the_circle_and_fades_what_falls_outside(self):
        _dialog, panel = self.labels_panel()
        panel.label_controls.picker.choose('A4293')
        panel.label_controls.fit.setCurrentIndex(panel.label_controls.fit.findData('cover'))
        self.assertIn('redondas', panel.summary.text())
        self.assertTrue(panel.label_controls.round_hint.isVisible())
        self.ready(panel)
        preview = panel.preview
        def colors():
            """O canto do retângulo, o meio da etiqueta e a linha do círculo."""
            image = preview.grab().toImage()
            rect = panel.assembler.label_rect_mm(5)
            spot = preview.map_rect(QRectF(rect.x() * UNITS_PER_MM, rect.y() * UNITS_PER_MM,
                                           rect.width() * UNITS_PER_MM, rect.height() * UNITS_PER_MM)).toRect()
            # Em cada ângulo, a linha pode cair 1 pixel para dentro ou para fora.
            circle = [[image.pixelColor((QPointF(spot.center()) + QPointF(math.cos(turn), math.sin(turn))
                                         * (spot.width() / 2 + step)).toPoint()) for step in (-1, 0, 1)]
                      for turn in (math.radians(angle) for angle in range(0, 360, 5))]
            return image.pixelColor(spot.topLeft() + QPoint(3, 3)), image.pixelColor(spot.center()), circle
        with patch('features.generator.tiling_panel.paint_label_shapes', lambda *_args, **_options: None):
            plain = colors()
        shown = colors()
        self.assertGreater(shown[0].lightness(), plain[0].lightness())
        self.assertEqual(shown[1], plain[1])
        changed = sum(before != after for before, after in zip(plain[2], shown[2]))
        self.assertGreater(changed, len(plain[2]) * .9)
        panel.label_controls.picker.choose('A4350')
        self.assertNotIn('redondas', panel.summary.text())
        self.assertFalse(panel.label_controls.round_hint.isVisible())

    def test_custom_round_label_asks_only_for_the_diameter(self):
        _dialog, panel = self.labels_panel()
        controls = panel.label_controls
        controls.picker.choose('A4350')
        controls.custom_button.click()
        self.assertTrue(controls.size_row.isVisible())
        controls.shape.setCurrentIndex(controls.shape.findData('round'))
        self.assertFalse(controls.size_row.isVisible())
        self.assertEqual(controls.diameter.value(), 55.8)
        controls.diameter.setValue(50)
        sheet = controls.sheet()
        self.assertEqual((sheet.label_w, sheet.label_h, sheet.shape), (50, 50, 'round'))
        self.assertAlmostEqual(sheet.right, controls.right.value(), places=2)
        self.assertAlmostEqual(sheet.bottom, controls.bottom.value(), places=2)
        self.assertTrue(panel.valid)
        reopened = self.dialog(panel.configuration()).tiling_panel.label_controls
        self.assertEqual(reopened.sheet(), sheet)
        self.assertTrue(reopened.diameter_row.isVisibleTo(reopened))
        controls.shape.setCurrentIndex(controls.shape.findData('square'))
        self.assertTrue(controls.size_row.isVisible())
        self.assertEqual(controls.sheet().shape, 'square')

    def test_clearing_the_search_goes_back_to_the_chosen_sheet(self):
        _dialog, panel = self.labels_panel()
        picker = panel.label_controls.picker
        picker.quantity.setCurrentIndex(picker.quantity.findData(ROUND_ONLY))
        picker.quantity.activated.emit(picker.quantity.currentIndex())
        self.assertEqual(self.shown_codes(picker), ['A4293', '6092', '6093', '6094', '6293'])
        picker.choose('7187')
        shown = picker.table.visualItemRect(picker.table.item(picker.table.currentRow(), 0))
        self.assertTrue(picker.table.viewport().rect().contains(shown))

    def test_controls_have_the_standard_height(self):
        _dialog, panel = self.labels_panel()
        controls = panel.label_controls
        controls.custom_button.click()
        self.app.processEvents()
        for combo in controls.findChildren(QComboBox):
            self.assertEqual(combo.height(), FIELD)
        fields = controls.findChildren(QAbstractSpinBox)
        self.assertEqual(len(fields), 17)
        for field in fields:
            self.assertEqual(field.value_frame.height(), FIELD)

    def test_organogram_has_no_labels(self):
        from features.generator.organogram import OrganogramRenderer
        renderer = OrganogramRenderer(board_document(), [], [], layout_preview=True, fixed_layout=True)
        dialog = ConfigDialog(None, 'Quadro', ['nome'], tile_renderer=renderer, current_tiling=self.config())
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.tiling_panel.stop_preview)
        dialog.show()
        self.assertFalse(dialog.tiling_panel.labels_button.isVisible())
        self.assertTrue(dialog.tiling_panel.tiles_button.isVisible())


MARKET = LabelSheet(210.0, 297.0, 50.0, 30.0, 3, 8, 15.0, 15.0, 5.0, 2.0)
POTS = LabelSheet(210.0, 297.0, 40.0, 40.0, 4, 6, 15.0, 15.0, 5.0, 5.0, 'round')


class OwnFolder(unittest.TestCase):
    """Cada teste com a própria pasta de dados, sem nenhuma folha salva."""

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / 'label_sheets.json'
        patcher = patch.object(saved_label_sheets, 'get_app_data_dir', lambda: Path(folder.name))
        patcher.start()
        self.addCleanup(patcher.stop)


class SavedSheetsTest(OwnFolder):
    def names(self):
        return [entry.code for entry in saved_sheets()]

    def test_sheets_are_kept_with_exact_measures_and_only_name_and_measures(self):
        self.assertEqual(saved_sheets(), [])
        save_sheet('  Etiqueta   do mercado ', MARKET)
        save_sheet('Água', POTS)
        self.assertEqual(self.names(), ['Água', 'Etiqueta do mercado'])
        self.assertEqual(find_saved('etiqueta do mercado').sheet, MARKET)
        self.assertEqual((find_saved('agua').sheet, find_saved('agua').paper), (POTS, 'A4'))
        stored = json.loads(self.file.read_text(encoding='utf-8'))
        self.assertEqual([set(item) for item in stored['sheets']], [{'name', 'sheet'}] * 2)
        self.assertEqual(set(stored['sheets'][0]['sheet']), set(MARKET.as_dict()))

    def test_names_are_unique_short_and_never_a_code_of_the_program(self):
        save_sheet('Mercado', MARKET)
        with self.assertRaises(NameInUse) as used:
            save_sheet('MERCADO', POTS)
        self.assertEqual(used.exception.entry.sheet, MARKET)
        self.assertEqual(save_sheet('MERCADO', POTS, replace=True).sheet, POTS)
        self.assertEqual(self.names(), ['MERCADO'])
        for name in ('', '   ', '6180', 'Pimaco a4350', 'x' * 41):
            with self.subTest(name), self.assertRaises(ValueError):
                save_sheet(name, MARKET)
        with self.assertRaises(ValueError):
            save_sheet('Não cabe', LabelSheet(210, 297, 80, 30, 3, 8, 15, 15))
        self.assertEqual(self.names(), ['MERCADO'])

    def test_rename_and_delete(self):
        save_sheet('Mercado', MARKET)
        save_sheet('Potes', POTS)
        with self.assertRaises(NameInUse):
            rename_sheet('Potes', 'mercado')
        self.assertEqual(rename_sheet('Mercado', 'mercado').code, 'mercado')  # só as maiúsculas
        self.assertEqual(rename_sheet('mercado', 'Feira').sheet, MARKET)
        self.assertEqual(self.names(), ['Feira', 'Potes'])
        delete_sheet('Feira')
        self.assertEqual(self.names(), ['Potes'])
        for action in (lambda: delete_sheet('Feira'), lambda: rename_sheet('Feira', 'Outra')):
            with self.assertRaises(ValueError):
                action()

    def test_damaged_file_never_stops_the_program_nor_is_erased(self):
        save_sheet('Mercado', MARKET)
        stored = json.loads(self.file.read_text(encoding='utf-8'))
        stored['sheets'] += [{'name': 'Sem medidas'}, 7, {'name': '', 'sheet': MARKET.as_dict()},
                             {'name': 'Grande', 'sheet': dict(MARKET.as_dict(), columns=9)}]
        self.file.write_text(json.dumps(stored), encoding='utf-8')
        self.assertEqual(self.names(), ['Mercado'])
        for damaged in ('{"sheets": [', '[]', '{"sheets": 3}', ''):
            self.file.write_text(damaged, encoding='utf-8')
            self.assertEqual(saved_sheets(), [], damaged)
        self.file.write_text('{"sheets": [', encoding='utf-8')
        save_sheet('Nova', POTS)
        self.assertEqual(self.names(), ['Nova'])
        self.assertEqual(self.file.with_name('label_sheets.json.bak').read_text(encoding='utf-8'), '{"sheets": [')

    def test_sheet_is_found_by_its_measures(self):
        save_sheet('Mercado', MARKET)
        save_sheet('Potes', POTS)
        whole = {name: int(value) if isinstance(value, float) else value for name, value in MARKET.as_dict().items()}
        self.assertEqual(saved_like(LabelSheet(**whole)).code, 'Mercado')
        self.assertIsNone(saved_like(LabelSheet(**dict(MARKET.as_dict(), gap_y=2.01))))
        self.assertIsNone(saved_like(LabelSheet(**dict(POTS.as_dict(), shape='square'))))


class SavedSheetsPanelTest(OwnFolder):
    setUpClass = classmethod(fixtures.OutputLayoutTest.setUpClass.__func__)
    config = fixtures.OutputLayoutTest.config
    dialog = fixtures.OutputLayoutTest.dialog
    labels_panel = LabelPanelTest.labels_panel
    shown_codes = LabelPanelTest.shown_codes

    def setUp(self):
        OwnFolder.setUp(self)
        fixtures.OutputLayoutTest.setUp(self)

    def answering(self, *names, yes=True):
        """As respostas da pessoa às perguntas do nome e da confirmação."""
        left, self.asked = list(names), []

        def get_text(_parent, _title, _label, text=''):
            self.asked.append(text)
            return (left.pop(0), True) if left else ('', False)

        def question(*args):
            self.asked.append(args[2])
            return QMessageBox.StandardButton.Yes if yes else QMessageBox.StandardButton.No
        return (patch('features.generator.label_controls.get_text', get_text),
                patch.object(QMessageBox, 'question', question),
                patch.object(QMessageBox, 'warning', lambda *args: self.asked.append(args[2])))

    def click(self, button, *names, yes=True):
        text, question, warning = self.answering(*names, yes=yes)
        with text, question, warning:
            button.click()
        return self.asked

    def measured(self, controls):
        controls.custom_button.click()
        controls._show_sheet(MARKET)
        controls._notify()

    def test_saved_sheet_opens_the_list_first_and_serves_every_model(self):
        dialog, panel = self.labels_panel()
        controls = panel.label_controls
        self.assertFalse(controls.picker.saved_actions.isVisible())
        self.measured(controls)
        scroll = panel.findChild(QScrollArea).verticalScrollBar()
        scroll.setValue(scroll.maximum())
        self.click(controls.save_button, 'Etiqueta do mercado')
        self.assertTrue(controls.ready_button.isChecked())
        self.assertEqual(scroll.value(), 0)
        self.assertEqual(self.shown_codes(controls.picker)[:2], ['Etiqueta do mercado', 'A4248'])
        self.assertEqual(controls.sheet(), MARKET)
        # O modelo leva as medidas, e não o nome, para sair igual em outro computador.
        self.assertEqual((controls.configuration()['code'], controls.configuration()['sheet']),
                         ('', MARKET.as_dict()))
        self.assertEqual(panel.assembler.capacity, 24)
        other = self.labels_panel()[1].label_controls
        self.assertNotEqual(other.sheet(), MARKET)
        other.picker.choose('etiqueta do MERCADO')
        self.assertEqual(other.sheet(), MARKET)
        again = self.dialog(dialog.get_tiling_settings()).tiling_panel.label_controls
        self.assertTrue(again.ready_button.isChecked())
        self.assertEqual(again.picker.entry().code, 'Etiqueta do mercado')

    def test_rename_and_delete_only_for_the_saved_ones(self):
        save_sheet('Mercado', MARKET)
        controls = self.labels_panel()[1].label_controls
        picker = controls.picker
        picker.choose('6180')
        self.assertTrue(picker.saved_actions.isVisible())
        self.assertFalse(picker.rename_button.isEnabled() or picker.delete_button.isEnabled())
        picker.choose('Mercado')
        self.assertTrue(picker.rename_button.isEnabled() and picker.delete_button.isEnabled())
        self.assertEqual(self.click(picker.rename_button, 'Feira')[0], 'Mercado')
        self.assertEqual((picker.entry().code, controls.sheet()), ('Feira', MARKET))
        self.click(picker.delete_button, yes=False)
        self.assertEqual(picker.entry().code, 'Feira')
        self.click(picker.delete_button)
        self.assertEqual(saved_sheets(), [])
        # As medidas ficam nos campos: a saída não muda sozinha, e dá para salvar de novo.
        self.assertTrue(controls.custom_button.isChecked())
        self.assertEqual(controls.sheet(), MARKET)
        self.assertFalse(picker.saved_actions.isVisible())
        self.assertNotIn('Feira', self.shown_codes(picker))

    def test_same_name_asks_before_changing_the_measures(self):
        save_sheet('Mercado', MARKET)
        controls = self.labels_panel()[1].label_controls
        controls.picker.choose('Mercado')
        controls.custom_button.click()
        self.assertEqual(controls.sheet(), MARKET)
        controls.label_h.setValue(29)
        changed = controls.sheet()
        asked = self.click(controls.save_button, 'mercado', yes=False)
        self.assertEqual((asked[0], asked[-1]), ('Mercado', 'mercado'))  # o nome dela já vem escrito
        self.assertEqual(find_saved('Mercado').sheet, MARKET)
        self.click(controls.save_button, '6180', '', 'Mercado')
        self.assertEqual(find_saved('Mercado').sheet, changed)
        self.assertEqual(len(saved_sheets()), 1)

    def test_sheet_that_does_not_fit_cannot_be_saved(self):
        controls = self.labels_panel()[1].label_controls
        self.measured(controls)
        self.assertTrue(controls.save_button.isEnabled())
        controls.columns.setValue(9)
        self.assertFalse(controls.save_button.isEnabled())

    def test_search_finds_the_name_without_accents_and_the_quantity(self):
        save_sheet('Farmácia — potes', POTS)
        save_sheet('Mercado', LabelSheet(100.0, 150.0, 45.0, 20.0, 2, 7, 5.0, 5.0))
        picker = self.labels_panel()[1].label_controls.picker
        picker.choose('6180')
        picker.search.setFocus()
        QTest.keyClicks(picker.search, 'farmacia')
        self.assertEqual(self.shown_codes(picker), ['Farmácia — potes'])
        self.assertEqual(picker.entry().code, '6180')
        picker.choose('Mercado')
        QTest.keyClicks(picker.search, 'farmacia')
        self.assertFalse(picker.delete_button.isEnabled())  # apagaria a escolhida, que a busca escondeu
        QTest.keyClick(picker.search, Qt.Key.Key_Return)
        self.assertEqual(picker.entry().code, 'Farmácia — potes')
        picker.quantity.setCurrentIndex(picker.quantity.findData(14))
        picker.quantity.activated.emit(picker.quantity.currentIndex())
        self.assertEqual(self.shown_codes(picker)[0], 'Mercado')
        self.assertEqual(picker.table.item(0, 4).text() and picker.table.item(1, 4).text(), 'Outro')

    def test_long_name_is_drawn_across_the_columns(self):
        save_sheet('W' * 12, MARKET)
        picker = self.labels_panel()[1].label_controls.picker
        picker.choose('6180')
        picker.table.scrollToTop()
        self.app.processEvents()
        table = picker.table
        second = table.visualItemRect(table.item(0, 1))
        image = table.viewport().grab().toImage()

        def inked(top, height):
            base = image.pixelColor(second.left() + 2, second.top() + 2)
            return any(image.pixelColor(x, y) != base for x in range(second.left() + 2, second.left() + 20)
                       for y in range(top, top + height))
        half = second.height() // 2
        self.assertTrue(inked(second.top() + 2, half - 4))  # o nome passa da coluna do código
        self.assertFalse(inked(second.top() + half + 2, half - 6))  # embaixo, só o número, à direita
        self.assertLessEqual(table.sizeHintForColumn(0), table.columnWidth(0))


class SavedSheetsCommandTest(OwnFolder):
    MEASURES = {'folha_largura_mm': 210, 'folha_altura_mm': 297, 'etiqueta_largura_mm': 50, 'etiqueta_altura_mm': 30,
                'colunas': 3, 'linhas': 8, 'borda_esquerda_mm': 15, 'borda_cima_mm': 15, 'espaco_colunas_mm': 5,
                'espaco_linhas_mm': 2}

    @staticmethod
    def run_labels(*arguments):
        return run_cli('etiquetas', *arguments)

    def test_everything_the_screen_does(self):
        measures = json.dumps(self.MEASURES)
        code, answer = self.run_labels('--salvar', 'Mercado', '--medidas', measures)
        self.assertEqual((code, answer['folha']['salva'], answer['folha']['por_folha']), (0, True, 24))
        self.assertEqual(saved_sheets()[0].sheet.as_dict(), MARKET.as_dict())
        code, answer = self.run_labels('--salvar', 'mercado', '--medidas', measures)
        self.assertEqual((code != 0, answer['erro']['codigo']), (True, 'name_in_use'))
        self.assertEqual(self.run_labels('--salvar', 'mercado', '--medidas', measures, '--substituir')[0], 0)
        self.assertEqual(self.run_labels('--renomear', 'mercado', '--novo-nome', 'Feira')[0], 0)
        self.assertEqual(self.run_labels('--filtro', 'fei')[1]['etiquetas'][0]['codigo'], 'Feira')
        self.assertEqual(self.run_labels('--excluir', 'Feira')[0], 0)
        self.assertEqual(saved_sheets(), [])
        for wrong in (('--salvar', 'X'), ('--medidas', measures), ('--salvar', 'X', '--medidas', '{"cor": 1}'),
                      ('--salvar', 'X', '--medidas', '[]'), ('--excluir', 'Nada'), ('--renomear', 'Nada'),
                      ('--salvar', 'X', '--excluir', 'Y', '--medidas', measures)):
            with self.subTest(wrong):
                self.assertNotEqual(self.run_labels(*wrong)[0], 0)

    def test_model_uses_a_saved_sheet_by_name_and_keeps_its_measures(self):
        save_sheet('Mercado', MARKET)
        document, report, _files = apply_operations(
            card_document(), [{'op': 'saida', 'etiquetas': {'codigo': 'mercado'}}])
        self.assertEqual((report[0]['etiquetas']['codigo'], report[0]['etiquetas']['folha_salva']),
                         ('personalizada', 'Mercado'))
        self.assertEqual(document['imposition_settings']['active_preset_name'], 'Etiquetas Mercado')
        labels = document['tiling_settings']['labels']
        self.assertEqual((labels['code'], labels['sheet']), ('', MARKET.as_dict()))
        delete_sheet('Mercado')
        self.assertEqual(sheet_from_settings(labels), MARKET)


class LabelOperationTest(unittest.TestCase):
    def apply(self, labels, document=None):
        return apply_operations(document or card_document(), [{'op': 'saida', 'etiquetas': labels}])

    def test_operation_configures_the_same_output_as_the_screen(self):
        document, report, _files = self.apply({'codigo': '6180', 'orientacao': 'girada', 'comecar_em': 3,
                                               'encaixe': 'preencher', 'borda_arte_mm': 1, 'ajuste_mm': [0.5, 0]})
        self.assertEqual(report[0]['etiquetas']['por_folha'], 30)
        self.assertTrue(report[0]['etiquetas']['arte_girada'])
        imposition = resolve_imposition_settings(document, None, document['tiling_settings'])
        self.assertEqual(imposition['labels']['start'], 3)
        stored = document['imposition_settings']
        self.assertEqual(stored['active_preset_name'], 'Etiquetas 6180')
        self.assertEqual(stored['presets']['Etiquetas 6180']['output_layout']['labels']['start'], 1)
        again, report, _files = self.apply({'comecar_em': 9}, document)
        self.assertEqual(again['tiling_settings']['labels']['code'], '6180')
        self.assertEqual(again['tiling_settings']['labels']['border_mm'], 1)
        off = self.apply(None, again)[0]
        self.assertNotIn('tiling_settings', off)
        self.assertFalse(off['imposition_settings']['enabled'])

    def test_round_labels_by_code_or_by_diameter(self):
        self.assertEqual(self.apply({'codigo': '6093'})[0]['tiling_settings']['labels']['sheet']['shape'], 'round')
        custom = {'codigo': 'personalizada', 'folha_largura_mm': 210, 'folha_altura_mm': 297, 'diametro_mm': 50,
                  'colunas': 3, 'linhas': 5, 'borda_esquerda_mm': 20, 'borda_cima_mm': 10, 'espaco_colunas_mm': 10,
                  'espaco_linhas_mm': 5}
        sheet = self.apply(custom)[0]['tiling_settings']['labels']['sheet']
        self.assertEqual((sheet['label_w'], sheet['label_h'], sheet['shape']), (50, 50, 'round'))
        del custom['diametro_mm']
        custom.update(etiqueta_largura_mm=50, etiqueta_altura_mm=40, formato='reta')
        self.assertEqual(self.apply(custom)[0]['tiling_settings']['labels']['sheet']['shape'], 'square')
        for wrong in ('redonda', 'estrela'):
            with self.subTest(wrong), self.assertRaises((EditError, ValueError)):
                self.apply(dict(custom, formato=wrong))

    def test_custom_sheet_and_mistakes(self):
        custom = {'codigo': 'personalizada', 'folha_largura_mm': 210, 'folha_altura_mm': 297,
                  'etiqueta_largura_mm': 50, 'etiqueta_altura_mm': 50, 'colunas': 3, 'linhas': 5,
                  'borda_esquerda_mm': 20, 'borda_cima_mm': 10, 'espaco_colunas_mm': 10, 'espaco_linhas_mm': 5}
        document = self.apply(custom)[0]
        layout = resolve_output_layout(document['tiling_settings'], output_bounds(document))
        self.assertEqual(layout.assembler.labels, LabelSheet(210, 297, 50, 50, 3, 5, 20, 10, 10, 5))
        for wrong in ({'codigo': '9999'}, {'codigo': '6180', 'colunas': 4}, dict(custom, colunas=9),
                      dict(custom, linhas=2.5), {'folha': '6180'}, {'codigo': '6180', 'comecar_em': 31},
                      {'encaixe': 'torto'}, 'A4350'):
            with self.subTest(wrong), self.assertRaises(EditError):
                self.apply(wrong)
        with self.assertRaises(EditError):
            self.apply({'codigo': '6180'}, board_document())

    def test_default_settings_are_valid_for_any_art(self):
        for size in ((10, 10), (210, 297), (54, 86), (500, 30)):
            self.assertIsNotNone(resolve_output_layout(settings(**default_settings(*size)), bounds(*size)).assembler)


class LabelGenerationTest(unittest.TestCase):
    """Do arquivo do modelo ao material pronto, como a pessoa usa."""

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.enterContext(patch('core.paths._data_home', return_value=self.root / 'data'))

    def generate(self, labels, mode, rows=3, size=(30, 60)):
        from features.cli.authoring import blank_document
        document = apply_operations(blank_document('m', *size), [
            {'op': 'documento', 'cor_fundo': '#f2c14e'},
            {'op': 'adicionar_forma', 'forma': 'retangulo', 'x_mm': 0, 'y_mm': 0, 'largura_mm': size[0],
             'altura_mm': size[1] / 5, 'cor_preenchimento': '#0e3a5d'},
            {'op': 'saida', 'etiquetas': labels}])[0]
        save_public_fornax(document, self.root / 'm.fornax')
        data = self.root / 'dados.csv'
        data.write_text('nome\n' + ''.join(f'Pessoa {index}\n' for index in range(rows)), encoding='utf-8')
        code, result = run_cli('gerar', self.root / 'm.fornax', '--dados', data, '--saida', self.root / 'saida',
                               '--formato', mode)
        self.assertEqual(code, 0, result)
        return [Path(path) for path in result['arquivos']]

    def test_png_has_the_sheet_size_and_the_art_turned_inside_the_label(self):
        files = self.generate({'codigo': '6180', 'comecar_em': 30}, 'png')
        self.assertEqual(len(files), 2)
        first, second = (QImage(str(path)) for path in sorted(files))
        self.assertEqual((first.width(), first.height()), (2550, 3300))
        sheet = find_code('6180').sheet
        x, y = sheet.position(2, 9)
        area = QRect(px(x), px(y), px(66.7), px(25.4))
        found = ink(first, area)  # a arte de 30 × 60 deitada, com 50,8 × 25,4 mm
        self.assertAlmostEqual(found.width(), px(50.8), delta=2)
        self.assertAlmostEqual(found.height(), px(25.4), delta=1)
        self.assertAlmostEqual(found.center().x(), area.center().x(), delta=1)
        self.assertEqual(first.pixelColor(found.right() - 6, area.center().y()), QColor('#0e3a5d'))
        self.assertEqual(first.pixelColor(px(20), px(20)), QColor('white'))
        self.assertNotEqual(second.pixelColor(px(4.8 + 33), px(20)), QColor('white'))

    def test_grouped_pdf_keeps_the_page_in_millimeters(self):
        files = self.generate({'codigo': 'A4350'}, 'pdf-agrupado', rows=11)
        reader = PdfReader(files[0])
        self.assertEqual(len(reader.pages), 2)
        box = reader.pages[0].mediabox
        self.assertAlmostEqual(float(box.width) * 25.4 / 72, 210, delta=.2)
        self.assertAlmostEqual(float(box.height) * 25.4 / 72, 297, delta=.2)


if __name__ == '__main__':
    unittest.main()
