"""As pessoas fictícias que aparecem nas tabelas dos tutoriais."""

from __future__ import annotations

from core.i18n import tr

NAMES = ("Ana Silva", "Bruno Costa", "Carla Souza", "Diego Martins", "Elisa Rocha",
         "Felipe Lima", "Gabriela Alves", "Heitor Nunes", "Isabela Ramos", "João Pereira")
PHOTOS = ("ana.jpg", "bruno.jpg", "carla.jpg", "diego.jpg", "elisa.jpg",
          "felipe.jpg", "gabriela.jpg", "heitor.jpg", "isabela.jpg", "joao.jpg")


def jobs():
    """Um cargo para cada nome; todos servem para qualquer pessoa."""
    return (tr("Gerente"), tr("Motorista"), tr("Recepcionista"), tr("Eletricista"), tr("Analista"),
            tr("Almoxarife"), tr("Jornalista"), tr("Assistente"), tr("Contabilista"), tr("Docente"))


def staff():
    """Linhas com foto, nome e cargo."""
    return [{"foto": photo, "nome": name, "cargo": job} for photo, name, job in zip(PHOTOS, NAMES, jobs())]
