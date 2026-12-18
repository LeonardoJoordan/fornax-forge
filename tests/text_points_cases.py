"""Casos da comparação entre o desenho de antes do formato 7 e o atual.

Usado por ``test_text_points``. Rodado como programa, desenha os casos do jeito
antigo (96 por polegada, tamanhos sem conversão) e grava PNGs numa pasta.

O desenho antigo roda num processo à parte: o Qt guarda as fontes em cache
pelo tamanho em pixels, e os dois caminhos no mesmo processo reaproveitariam
a fonte um do outro, mudando a suavização das bordas das letras. No programa
só existe o caminho novo.
"""
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
import sys
from unittest.mock import patch

from PySide6.QtGui import QImage

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import core.text_layout as text_layout  # noqa: E402
from core.fornax_container import open_public_fornax  # noqa: E402
from core.model_document import CURRENT_SCHEMA_VERSION, normalize_model_document  # noqa: E402
from core.text_effects import normalize_shadow  # noqa: E402
from core.text_units import LEGACY_POINT_SCALE, scale_html_points  # noqa: E402

MODELS = ROOT / "assets" / "templates" / "models"
SENTENCE = ("Registro com satisfação o excelente desempenho demonstrado ao longo dos anos "
            "em que serviu nesta organização, com dedicação e zelo exemplares. ")
LONG_TEXT = ("Parágrafo de exemplo com bastante texto para ocupar várias linhas. " * 30).strip()
STARTERS = ("praise-reference", "birthday-personnel", "corporate-organogram")
# O editor grava as margens de parágrafo por extenso, em 0.
P = '<p style="margin-top:0px; margin-bottom:0px; margin-left:0px; margin-right:0px;">'


@contextmanager
def legacy_pipeline():
    """O desenho de antes do formato 7: 96 por polegada e tamanhos sem conversão."""
    device = QImage(1, 1, QImage.Format.Format_ARGB32)
    device.setDotsPerMeterX(3780)
    device.setDotsPerMeterY(3780)
    saved = dict(text_layout._local.__dict__)
    text_layout._local.__dict__.clear()
    text_layout._local.device = device

    def only_version(document):
        document["schema_version"] = CURRENT_SCHEMA_VERSION

    try:
        with patch("core.model_document.upgrade_text_points", side_effect=only_version):
            yield
    finally:
        text_layout._local.__dict__.clear()
        text_layout._local.__dict__.update(saved)


def box(object_id, y, html, **extra):
    data = {"object_id": object_id, "layer_id": int(object_id.split(":")[1]), "custom_name": "",
            "id": "", "x": 80.0, "y": float(y), "w": 1040.0, "h": 260.0, "rotation": 0.0,
            "html": html, "rich_text_version": 1, "font_family": "Inter 18pt", "font_size": 38,
            "font_color": "#1f2d3d", "align": "left", "vertical_align": "top", "line_height": 1.15,
            "indent_px": 0.0, "visible": True, "opacity": 1.0, "locked": False, "has_link": False,
            "link_key": "", "group_id": None, "keep_proportion": False, "z_value": 0.0}
    data.update(extra)
    return data


def legacy_document():
    """Modelo do formato 4 com os recursos de texto que dependem do tamanho."""
    zero = "margin-top:0px; margin-bottom:0px; margin-left:0px; margin-right:0px;"
    boxes = [
        box("text:1", 40,
            P + '<b>Título</b> com <span style="font-size:52pt">trecho grande</span> e <i>itálico</i></p>'
            + P + '<u>Sublinhado</u> e {nome}</p>',
            align="justify", indent_px=40.0, line_height=1.4, paragraph_spacing=0.5,
            letter_spacing=5.0),
        box("text:2", 330, P + SENTENCE + "</p>" + P + SENTENCE + "</p>",
            font_size=30, align="center", vertical_align="center", rotation=7.0,
            outline_enabled=True, outline_color="#aa2200", outline_width=2.0,
            shadow=normalize_shadow(dict(enabled=True, color="#003366", blur=6., distance=12.))),
        box("text:3", 620, f'<p style="{zero} -qt-block-indent:1;">Recuado</p>'
            f'<ul style="{zero}"><li style="{zero}">Item</li><li style="{zero}">{{nome}}</li></ul>',
            font_size=17, vertical_align="bottom", h=200.0),
    ]
    return {
        "schema_version": 4, "name": "Texto antigo", "canvas_size": {"w": 1200, "h": 900},
        "target_w_mm": 101.6, "target_h_mm": 76.2, "placeholders": ["nome"],
        "guidelines_visible": True, "guidelines_locked": False,
        "pages": [{"page_id": "front", "field_ids": ["nome"], "boxes": boxes, "images": [],
                   "signatures": [], "shapes": [], "tables": [], "background_path": None,
                   "guidelines": [], "layer_order": [b["object_id"] for b in boxes]}],
    }


def downgrade(document):
    """O mesmo modelo como ele estaria gravado antes do formato 7."""
    old = deepcopy(document)
    pages = list(old["pages"]) + ([old["organogram"]] if old.get("organogram") else [])
    for page in pages:
        for item in page.get("boxes", []):
            item["font_size"] = item["font_size"] / LEGACY_POINT_SCALE
            item["html"] = scale_html_points(item["html"], 1 / LEGACY_POINT_SCALE)
    old["schema_version"] = 6 if old.get("organogram") else 4
    return old


def render_pages(document, values, provider=None):
    from features.generator.renderer import renderers_for_document, row_page_renderers
    renderers = renderers_for_document(document, asset_provider=provider)
    return [renderer.render_to_qimage(values, values)
            for renderer in row_page_renderers(renderers, values, values)]


def cases():
    """(nome, documento antigo, documento novo, dados, assets) de cada caso."""
    old = legacy_document()
    for label, values in (("vazio", {}), ("dados", {"nome": "Maria Helena Lima"})):
        yield f"sintetico-{label}", old, normalize_model_document(old), values, None
    for name in STARTERS:
        opened = open_public_fornax(MODELS / f"{name}.fornax")
        document = opened.document()
        fields = document.get("placeholders", [])
        values = {field: (LONG_TEXT + "\n" + LONG_TEXT if index == 0 else f"Valor {field}")
                  for index, field in enumerate(fields)}
        yield name, downgrade(document), document, values, opened.asset


def editor_box_pair():
    """A caixa com contorno, sombra e giro, antes e depois da conversão."""
    return (legacy_document()["pages"][0]["boxes"][1],
            normalize_model_document(legacy_document())["pages"][0]["boxes"][1])


def main(out_dir):
    from PySide6.QtWidgets import QApplication
    from core.ui_font import install_ui_font
    from test_text_fidelity import editor_text_image
    app = QApplication.instance() or QApplication([])
    install_ui_font(app)
    out = Path(out_dir)
    with legacy_pipeline():
        for name, old, _new, values, provider in cases():
            for index, image in enumerate(render_pages(old, values, provider)):
                image.save(str(out / f"{name}-{index}.png"))
        editor_text_image(editor_box_pair()[0], 1200, 900).save(str(out / "editor.png"))


if __name__ == "__main__":
    main(sys.argv[1])
