"""Os arquivos que a pessoa escolhe durante uma fase.

Eles são copiados para a pasta de dados do programa: no AppImage e no Flatpak,
a janela de arquivos do sistema não enxerga a pasta de instalação.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from core.paths import get_app_data_dir
from core.starter_templates import TEMPLATES_DIR

SOURCE = TEMPLATES_DIR / "tutorial"


def tutorial_folder(phase, files) -> Path:
    """Pasta da fase com os arquivos dela, prontos para escolher."""
    source, target = SOURCE / phase, get_app_data_dir() / "tutorial" / phase
    try:
        for name in files:
            original, copy = source / name, target / name
            if not copy.is_file() or copy.stat().st_size != original.stat().st_size:
                copy.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(original, copy)
    except OSError:
        return source  # sem espaço ou sem permissão: valem os originais
    return target
