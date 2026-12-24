"""As fases do tutorial, na ordem, e quais já foram concluídas."""

from __future__ import annotations

from dataclasses import dataclass
from importlib import import_module
from pathlib import Path

from core.i18n import localized_file, tr
from core.starter_templates import TEMPLATES_DIR

DONE_KEY = "tutorial/phases_done"
_ART = TEMPLATES_DIR / "tutorial"


@dataclass(frozen=True)
class PhaseEntry:
    id: str
    title: str
    teaches: str
    art: Path
    module: str
    class_name: str

    def load(self):
        """A classe da fase. Só é lida do disco quando a pessoa a escolhe."""
        return getattr(import_module(f"features.tutorial.{self.module}"), self.class_name)


def phases():
    return (
        PhaseEntry("convite", tr("Convite de aniversário"),
                   tr("O caminho inteiro: arte de fundo, texto com o nome, lista e geração."),
                   localized_file(_ART / "convite-aniversario.jpg"), "first_steps", "FirstStepsTutorial"),
        PhaseEntry("natal", tr("Cartão de Natal"),
                   tr("Tamanho do documento, formas, transparência, alinhamento e sombra."),
                   _ART / "natal" / "fundo-natal.jpg", "christmas", "ChristmasCard"),
        PhaseEntry("digital", tr("Convite digital"),
                   tr("Foto recortada em um círculo e imagem que abre um link."),
                   _ART / "digital" / "fundo-formatura.jpg", "digital_invitation", "DigitalInvitation"),
        PhaseEntry("cracha", tr("Crachá com foto"),
                   tr("Uma foto diferente para cada pessoa, sem recortar uma por uma."),
                   _ART / "cracha" / "fundo-cracha.jpg", "badge", "PhotoBadge"),
        PhaseEntry("impressao", tr("Impressão dos crachás"),
                   tr("Verso, vários por folha, marcas de corte e predefinição."),
                   _ART / "impressao" / "verso-cracha.jpg", "printing", "BadgePrinting"),
        PhaseEntry("certificado", tr("Certificado"),
                   tr("Assinatura com senha, trecho opcional e nome dos arquivos."),
                   _ART / "certificado" / "fundo-certificado.jpg", "certificate", "Certificate"),
        PhaseEntry("boletim", tr("Boletim escolar"),
                   tr("Tabela dentro do documento e as notas da turma coladas de uma vez."),
                   _ART / "boletim" / "fundo-boletim.jpg", "report_card", "ReportCard"),
        PhaseEntry("texto-longo", tr("Documento longo"),
                   tr("Texto que continua em outras folhas, com papel timbrado e assinatura."),
                   _ART / "texto-longo" / "papel-timbrado.jpg", "long_document", "LongDocument"),
        PhaseEntry("organograma", tr("Organograma"),
                   tr("Quadro de pessoal em blocos, ligados e divididos em folhas."),
                   _ART / "organograma" / "fundo-cartao.jpg", "board", "StaffBoard"),
    )


def _settings():
    from core import settings
    return settings.get_app_settings()


def done_phases():
    """Só os códigos das fases: nada do que a pessoa digitou é guardado."""
    value = _settings().value(DONE_KEY, []) or []
    return {value} if isinstance(value, str) else set(value)


def mark_done(phase):
    done = done_phases()
    if phase and phase not in done:
        settings = _settings()
        settings.setValue(DONE_KEY, sorted(done | {phase}))
        settings.sync()
