"""Suporte: o e-mail pronto, o relatório de erro e os passos de cada assunto."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from PySide6.QtCore import QSettings, QTimer, QUrl
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox

from core import support
from core.i18n import initialize_i18n
from core.diagnostic_logs import append_diagnostic_log, save_crash_report
from core.version import APP_VERSION
from features.support import support_dialog
from features.support.support_dialog import SupportDialog, show_support
from qt_waiting import wait_until
from tutorial_driver import PhaseCase


def texts(widget):
    return "\n".join(label.text() for label in widget.findChildren(QLabel))


class SupportCase(unittest.TestCase):
    """Pastas isoladas, e nenhum programa de verdade aberto durante os testes."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.desktop = self.root / "Desktop"
        self.desktop.mkdir()
        self.enterContext(patch("core.paths._data_home", return_value=self.root / "data"))
        fallback = self.root / "fallback"
        fallback.mkdir()
        self.enterContext(patch.object(support, "get_fallback_logs_dir", return_value=fallback))
        self.enterContext(patch.object(support, "desktop_dir", return_value=self.desktop))
        self.opened, self.mail_works = [], True
        self.enterContext(patch.object(support_dialog.QDesktopServices, "openUrl", self.open_url))

    def open_url(self, address):
        self.opened.append(address)
        return self.mail_works

    def crash(self):
        try:
            raise RuntimeError("Maria da Silva, nota 9,5")
        except RuntimeError as error:
            return save_crash_report(type(error), error.__traceback__)


class LanguageTest(SupportCase):
    def test_mail_and_report_follow_the_language_of_the_program(self):
        settings = QSettings(str(self.root / "language.ini"), QSettings.Format.IniFormat)

        def select(locale):
            settings.setValue("language/locale", locale)
            initialize_i18n(self.app, settings)
        self.addCleanup(select, "pt_BR")
        self.crash()
        for locale, label, question, heading, section, name in (
            ("pt_BR", "Erro", "O que eu estava fazendo:", "Relatório de erro do FORNAX Forge",
             "Erros do programa", "relatorio-fornax-"),
            ("en_US", "Error", "What I was doing:", "FORNAX Forge error report", "Program errors", "fornax-report-"),
            ("es_ES", "Error", "Qué estaba haciendo:", "Informe de error de FORNAX Forge",
             "Errores del programa", "informe-fornax-"),
        ):
            with self.subTest(locale=locale):
                select(locale)
                for address in (support.mail_url(support.ERROR), support.gmail_url(support.ERROR)):
                    fields = parse_qs(urlsplit(address).query)
                    subject = (fields.get("subject") or fields["su"])[0]
                    self.assertTrue(subject.startswith(f"[FORNAX Forge] {label} ("))
                    self.assertTrue(fields["body"][0].startswith(question))
                    self.assertIn(locale, fields["body"][0])
                path = support.save_error_report()
                self.assertTrue(path.name.startswith(name))
                content = path.read_text(encoding="utf-8")
                self.assertTrue(content.startswith(heading))
                self.assertIn(f"===== {section} (", content)


class MailTest(SupportCase):
    def test_subject_starts_the_same_in_every_language(self):
        """É o que separa, na caixa de entrada, os e-mails deste programa."""
        for translated in (lambda text, *_: text, lambda text, *_: f"XX {text}"):
            with patch.object(support, "tr", translated):
                for kind in support.KINDS:
                    self.assertTrue(support.subject(kind).startswith("[FORNAX Forge] "))
                    self.assertIn(f"({APP_VERSION})", support.subject(kind))
        self.assertEqual(len({support.subject(kind) for kind in support.KINDS}), 4)

    def test_both_addresses_carry_the_same_text(self):
        for kind in support.KINDS:
            with self.subTest(kind):
                mail = urlsplit(support.mail_url(kind, "tela 1366 × 768, 100%"))
                self.assertEqual((mail.scheme, mail.path), ("mailto", support.SUPPORT_EMAIL))
                fields = parse_qs(mail.query)
                gmail = parse_qs(urlsplit(support.gmail_url(kind, "tela 1366 × 768, 100%")).query)
                self.assertEqual(gmail["to"], [support.SUPPORT_EMAIL])
                self.assertEqual(gmail["su"], fields["subject"])
                self.assertEqual(gmail["body"], fields["body"])
                body = fields["body"][0].replace("\r\n", "\n")
                self.assertEqual(body, support.body(kind, "tela 1366 × 768, 100%"))
                self.assertTrue(body.endswith("tela 1366 × 768, 100%"))

    def test_the_address_reaches_the_system_unchanged_and_fits(self):
        for kind in support.KINDS:
            for address in (support.mail_url(kind), support.gmail_url(kind)):
                url = QUrl(address, QUrl.ParsingMode.StrictMode)
                self.assertTrue(url.isValid(), address)
                self.assertEqual(url.toString(QUrl.ComponentFormattingOption.FullyEncoded).count("%0D%0A"),
                                 address.count("%0D%0A"))
                self.assertLess(len(address), support.MAX_URL)


class ReportTest(SupportCase):
    def test_report_joins_the_logs_without_what_was_typed(self):
        self.crash()
        append_diagnostic_log("sessoes.log", "Início: versão 1.4.2", sanitize=False)
        native = self.root / "home" / "FORNAX" / "main.py"
        append_diagnostic_log("queda_nativa.log", f'File "{native}", line 3 in run', sanitize=False)
        append_diagnostic_log("app.log", "[1/2] Salvo: Maria.png")
        with patch.object(support.Path, "home", return_value=self.root / "home"):
            path = support.save_error_report()
        content = path.read_text(encoding="utf-8")
        self.assertEqual(path.parent, self.desktop)
        for expected in ("RuntimeError", "test_support.py", "Início: versão", APP_VERSION, "line 3 in run"):
            self.assertIn(expected, content)
        self.assertNotIn("Maria", content)
        self.assertNotIn(str(self.root / "home"), content)  # a pasta traz o nome da pessoa

    def test_report_never_overwrites_a_file(self):
        first, second = support.save_error_report(), support.save_error_report()
        self.assertNotEqual(first, second)
        self.assertEqual(len(list(self.desktop.iterdir())), 2)

    def test_report_goes_elsewhere_without_a_desktop(self):
        documents = self.root / "Documents"
        documents.mkdir()
        with patch.object(support, "desktop_dir", return_value=self.root / "nao-existe"), \
                patch.object(support.QStandardPaths, "writableLocation", lambda _place: str(documents)):
            self.assertEqual(support.save_error_report().parent, documents)
        # No Flatpak, o programa só alcança a pasta de saída, dentro de Documentos.
        with patch.object(support, "_in_flatpak", return_value=True), \
                patch.object(support.QStandardPaths, "writableLocation", lambda _place: str(documents)):
            self.assertEqual(support.save_error_report().parent, documents / "FORNAX_Forge_Saida")


class DialogTest(SupportCase):
    def open(self, **options):
        dialog = SupportDialog(**options)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        return dialog

    def test_each_subject_has_its_own_short_steps(self):
        dialog = self.open()
        self.assertEqual(tuple(dialog.cards), support.KINDS)
        for kind in support.KINDS:
            with self.subTest(kind):
                dialog.cards[kind].click()
                steps = dialog._steps(kind)
                self.assertLessEqual(len(steps), 3)
                for _title, text, _controls in steps:
                    self.assertLessEqual(text.count(". "), 1, text)  # no máximo duas frases
                self.assertEqual(dialog.pages.count(), 2)
                dialog.back_button.click()
                self.assertIs(dialog.pages.currentWidget(), dialog.choice_page)

    def test_error_shows_where_the_report_is(self):
        self.crash()
        dialog = self.open(kind=support.ERROR)
        self.assertFalse(dialog.back_button.isVisible())
        dialog.save_button.click()
        self.assertTrue(dialog.report_path.is_file())
        self.assertIn(dialog.report_path.name, dialog.report_result.text())
        self.assertTrue(dialog.show_button.isVisible())
        with patch.object(support_dialog, "reveal_file") as reveal:
            dialog.show_button.click()
            reveal.assert_called_once_with(dialog.report_path)
            # Apagado pela pessoa: volta a oferecer o botão de salvar.
            dialog.report_path.unlink()
            dialog.show_button.click()
            reveal.assert_called_once()
        self.assertTrue(dialog.save_button.isVisible())

    def test_failure_to_save_is_told_and_can_be_retried(self):
        dialog = self.open(kind=support.ERROR)
        with patch.object(support, "save_error_report", side_effect=PermissionError(13, "sem permissão")):
            dialog.save_button.click()
        self.assertIn("sem permissão", dialog.report_result.text())
        self.assertTrue(dialog.save_button.isVisible())

    def test_defect_and_idea_teach_the_screenshot(self):
        keys = {"win32": ("Windows", "Shift", "S"), "darwin": ("⌘", "4")}.get(sys.platform, ("Print Screen",))
        for kind in (support.DEFECT, support.IDEA):
            dialog = self.open(kind=kind)
            shown = [label.text() for label in dialog.findChildren(QLabel, "key")]
            for key in keys:
                self.assertIn(key, shown)
            self.assertIn("nomes, notas ou fotos", texts(dialog))

    def test_mail_opens_ready_and_the_way_out_stays_in_sight(self):
        dialog = self.open(kind=support.DEFECT)
        dialog.mail_button.click()
        self.assertEqual(self.opened[-1].scheme(), "mailto")
        self.assertTrue(dialog.mail_hint.isVisible())
        self.assertFalse(dialog.mail_fields.isVisible())
        dialog.gmail_button.click()
        self.assertEqual(self.opened[-1].host(), "mail.google.com")
        # Sem programa de e-mail: os campos para copiar aparecem sozinhos.
        self.mail_works = False
        dialog.mail_button.click()
        self.assertTrue(dialog.mail_fields.isVisible())
        dialog.other_button.click()
        self.assertFalse(dialog.mail_fields.isVisible())

    def test_copy_each_field(self):
        dialog = self.open(kind=support.IDEA)
        dialog.other_button.click()
        for name, expected in (("address", support.SUPPORT_EMAIL), ("subject", support.subject(support.IDEA).strip()),
                               ("body", support.body(support.IDEA))):
            def copied():
                # O histórico do Windows às vezes recusa uma cópia; clicar de novo resolve.
                if self.app.clipboard().text().replace("\r\n", "\n") == expected:
                    return True
                dialog.copy_buttons[name].click()
                return False
            self.assertTrue(wait_until(copied, 5000), name)
        self.app.clipboard().clear()

    def test_everything_fits_in_a_small_window(self):
        for kind in support.KINDS:
            dialog = self.open(kind=kind)
            dialog.resize(dialog.minimumSize())
            if kind != support.CONTACT:
                dialog._show_fields()
            self.app.processEvents()
            page = dialog.area.widget()
            self.assertLessEqual(page.minimumSizeHint().width(), dialog.area.viewport().width(), kind)


class FatalErrorTest(SupportCase):
    def test_fatal_error_leads_to_the_steps(self):
        import features.workspace.main as app_main
        seen, failures = [], []

        def answer():
            modal = QApplication.activeModalWidget()
            try:
                if isinstance(modal, QMessageBox):
                    next(button for button in modal.buttons()
                         if modal.buttonRole(button) == QMessageBox.ButtonRole.ActionRole
                         and "Relatar" in button.text()).click()
                elif isinstance(modal, SupportDialog):
                    seen.append(modal.kind)
                    # Outro erro nessa hora não abre um aviso por cima.
                    app_main._show_fatal_error("outro", "outro")
                    seen.append(QApplication.activeModalWidget() is modal)
                    modal.reject()
                    return
            except BaseException as error:
                failures.append(error)
                modal.reject()
                return
            QTimer.singleShot(20, answer)

        QTimer.singleShot(0, answer)
        app_main._show_fatal_error("onde foi salvo", "detalhes")
        self.assertEqual(failures, [])
        self.assertEqual(seen, [support.ERROR, True])
        self.assertFalse(app_main._fatal_dialog_open)


class MenuTest(PhaseCase):
    def test_help_menu_keeps_one_window_and_does_not_block_the_program(self):
        self.window._support_action.trigger()
        dialog = self.window._support_dialog
        self.assertTrue(dialog.isVisible())
        self.assertFalse(dialog.isModal())  # a pessoa precisa voltar às telas para o print
        dialog.cards[support.DEFECT].click()
        self.assertIs(show_support(self.window), dialog)
        self.assertEqual(dialog.pages.currentIndex(), 1)  # os passos continuam onde estavam
        dialog.reject()
        self.window._support_action.trigger()
        self.assertIs(dialog.pages.currentWidget(), dialog.choice_page)


if __name__ == "__main__":
    unittest.main()
