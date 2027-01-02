"""Gera os ícones da interface do FORNAX Forge em assets/icons/ui.

Todos os ícones seguem um estilo único: grade 24x24, margem de 3 px, traço
de 1,75 px com pontas arredondadas, cantos de raio 2,5 e áreas com
preenchimento leve (duotom, 18 %). O programa pinta cada ícone com a cor do
tema usando a transparência do desenho; por isso tudo usa currentColor.

Para mudar o estilo de todos de uma vez, ajuste STROKE, TINT e FADE e rode:
    python tools/generate_icons.py
O teste tests/test_ui_icons.py confere se os arquivos estão em dia.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / 'assets' / 'icons' / 'ui'

STROKE = 1.75
TINT = 0.18
FADE = 0.45


def P(d, **kw):
    extra = ''.join(f' {k.replace("_", "-")}="{v}"' for k, v in kw.items())
    return f'<path d="{d}"{extra}/>'


def T(d, **kw):
    """Área com preenchimento leve e contorno."""
    return P(d, fill='currentColor', fill_opacity=TINT, stroke='none') + P(d, **kw)


def R(x, y, w, h, r=2.5, tint=False, **kw):
    extra = ''.join(f' {k.replace("_", "-")}="{v}"' for k, v in kw.items())
    rect = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}"'
    out = ''
    if tint:
        out += rect + f' fill="currentColor" fill-opacity="{TINT}" stroke="none"/>'
    return out + rect + extra + '/>'


def C(cx, cy, r, tint=False, **kw):
    extra = ''.join(f' {k.replace("_", "-")}="{v}"' for k, v in kw.items())
    out = ''
    if tint:
        out += f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="currentColor" fill-opacity="{TINT}" stroke="none"/>'
    return out + f'<circle cx="{cx}" cy="{cy}" r="{r}"{extra}/>'


def DOT(cx, cy, r=1.35):
    return f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="currentColor" stroke="none"/>'


def SOLID(d):
    return P(d, fill='currentColor', stroke='currentColor', stroke_width='1.5')


DIAMOND_TOP = 'M12 3.5l8.5 4.25L12 12 3.5 7.75z'
DIAMOND_LOW = 'M12 9.5l8.5 4.25L12 18 3.5 13.75z'
SHIELD = 'M12 3l7 2.8v5.7c0 4.4-2.9 7.9-7 9.5-4.1-1.6-7-5.1-7-9.5V5.8z'
EYE = 'M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z'


def corner(rounded):
    """Retângulo com um canto arredondado em destaque; o resto esmaecido."""
    shapes = {
        'tl': ('M4 20V10a6 6 0 0 1 6-6h10v16z', 'M4 11v-1a6 6 0 0 1 6-6h1'),
        'tr': ('M4 4h10a6 6 0 0 1 6 6v10H4z', 'M13 4h1a6 6 0 0 1 6 6v1'),
        'bl': ('M4 4h16v16H10a6 6 0 0 1-6-6z', 'M4 13v1a6 6 0 0 0 6 6h1'),
        'br': ('M4 4h16v10a6 6 0 0 1-6 6H4z', 'M20 13v1a6 6 0 0 1-6 6h-1'),
    }
    body, arc = shapes[rounded]
    return (P(body, fill='currentColor', fill_opacity=TINT, stroke='none')
            + P(body, stroke_opacity=FADE) + P(arc, stroke_width='2.25'))


ICONS = {
    # --- ações ---------------------------------------------------------
    'actions/library': T('M3 7V5.5A2.5 2.5 0 0 1 5.5 3h4L12 6h6.5A2.5 2.5 0 0 1 21 8.5V10H3z')
        + T('M3 10h18v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z'),
    'actions/import': P('M12 3v12m-5-5 5 5 5-5M3 15v3a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-3'),
    'actions/export': P('M12 15V3M7 8l5-5 5 5M3 15v3a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-3'),
    'actions/adjust': P('M3 7h4m5 0h9M3 17h9m5 0h4') + C(9.5, 7, 2.5, True) + C(14.5, 17, 2.5, True),
    'actions/exit': P('M10 4H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h5M9 12h12m-4-4 4 4-4 4'),
    'actions/pin': T('M9 3h10v3l-2 1v5l3 3v1H6v-1l3-3V7L7 6V3z', transform='rotate(38 12 12)')
        + P('M13 16v6', transform='rotate(38 12 12)'),
    'actions/info': C(12, 12, 9, True) + DOT(12, 8, 1) + P('M11 12h1v4h1'),
    'actions/help': C(12, 12, 9, True) + P('M9.2 9a2.8 2.8 0 1 1 4.3 2.4c-1.3.8-1.5 1.1-1.5 2.3') + DOT(12, 17, 1),
    'actions/tutorial': R(3, 4, 18, 16, tint=True) + T('M10 8.5l5 3.5-5 3.5z'),
    'actions/support': T('M5.5 4h13A2.5 2.5 0 0 1 21 6.5v8a2.5 2.5 0 0 1-2.5 2.5H12l-4.5 4v-4h-2A2.5 2.5 0 0 1 3 14.5v-8A2.5 2.5 0 0 1 5.5 4z')
        + DOT(8, 10.5, 1.2) + DOT(12, 10.5, 1.2) + DOT(16, 10.5, 1.2),
    'actions/alert': T('M10.3 4.5a2 2 0 0 1 3.4 0l7 12.5a2 2 0 0 1-1.7 3H5a2 2 0 0 1-1.7-3z')
        + P('M12 9.5v4') + DOT(12, 16.75, 1.1),
    'actions/screenshot': P('M3 8V5.5A2.5 2.5 0 0 1 5.5 3H8m8 0h2.5A2.5 2.5 0 0 1 21 5.5V8m0 8v2.5a2.5 2.5 0 0 1-2.5 2.5H16m-8 0H5.5A2.5 2.5 0 0 1 3 18.5V16')
        + C(12, 12, 4, True),
    'actions/idea': T('M9 16.5c0-1.6-.8-2.4-1.6-3.4a6 6 0 1 1 9.2 0c-.8 1-1.6 1.8-1.6 3.4z') + P('M9.5 19h5m-4 2.25h3'),
    'actions/mail': R(3, 5, 18, 14, tint=True) + P('M3.75 7l8.25 6 8.25-6'),
    'actions/language': C(12, 12, 9, True) + P('M3 12h18M12 3a14 14 0 0 1 0 18 14 14 0 0 1 0-18z'),
    'actions/license': T('M5 3h9l5 5v13H5z') + P('M14 3v5h5M9 12h6m-6 4h4'),
    'actions/sort': P('M6 4v16m-3-3 3 3 3-3M11 5h10m-10 6h7m-7 6h4'),
    'actions/select-all': P('M3 8V3h5m8 0h5v5m0 8v5h-5m-8 0H3v-5') + R(7, 7, 10, 10, 1.5, True),
    'actions/erase': T('M3 14 14 3l7 7-10 10H9z') + P('M8 9l7 7m-5 4h11'),
    'actions/cancel': P('M6 6l12 12M18 6L6 18'),
    'actions/confirm': P('M4.5 12.5l4.75 4.75L19.5 7'),
    'actions/connect': R(3, 3, 7, 6, 1.75, True) + R(14, 15, 7, 6, 1.75, True)
        + P('M6.5 9v5a3 3 0 0 0 3 3H14'),
    'actions/delete': T('M6 7.5l.9 11.1A2 2 0 0 0 8.9 20.5h6.2a2 2 0 0 0 2-1.9L18 7.5')
        + P('M4 7.5h16M9.5 7.5V5a1 1 0 0 1 1-1h3a1 1 0 0 1 1 1v2.5M10 11v5.5M14 11v5.5'),
    'actions/duplicate': P('M15.5 6V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v8.5a2 2 0 0 0 2 2h1')
        + R(8.5, 8.5, 12.5, 12.5, 2.5, True) + P('M14.75 12v5.5M12 14.75h5.5'),
    'actions/edit': T('M4 20v-3.5L15.5 5a2.1 2.1 0 0 1 3 0l.5.5a2.1 2.1 0 0 1 0 3L7.5 20z')
        + P('M13.5 7l3.5 3.5M13 20h7'),
    'actions/pdf-edit': P('M10.5 21H6.5A1.5 1.5 0 0 1 5 19.5v-15A1.5 1.5 0 0 1 6.5 3H14l5 5v2M14 3v5h5M8.5 12h5M8.5 15.5H11')
        + T('M13.5 21v-2.6l5-5a1.6 1.6 0 0 1 2.3 0l.3.3a1.6 1.6 0 0 1 0 2.3l-5 5z'),
    'actions/expand-content': P('M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5')
        + P('M4 4l5.5 5.5M20 4l-5.5 5.5M4 20l5.5-5.5M20 20l-5.5-5.5'),
    'actions/group': P('M10 7.5H7.5a4.5 4.5 0 0 0 0 9H10M14 7.5h2.5a4.5 4.5 0 0 1 0 9H14M8.5 12h7'),
    'actions/lock ratio': P('M10 7.5H7.5a4.5 4.5 0 0 0 0 9H10M14 7.5h2.5a4.5 4.5 0 0 1 0 9H14M8.5 12h7'),
    'actions/unlock ratio': P('M10 7.5H7.5a4.5 4.5 0 0 0 0 9H10M14 7.5h2.5a4.5 4.5 0 0 1 0 9H14')
        + P('M12 3.5v2.5M12 18v2.5', stroke_opacity=FADE),
    'actions/merge-cells': R(3, 5, 18, 14, 2.5, True) + P('M5.5 12h4m-2-2l2 2-2 2M18.5 12h-4m2-2l-2 2 2 2'),
    'actions/split-cells': R(3, 5, 18, 14, 2.5, True) + P('M12 5v14', stroke_opacity=FADE)
        + P('M9.5 12h-4m2-2l-2 2 2 2M14.5 12h4m-2-2l2 2-2 2'),
    'actions/more': DOT(5.5, 12, 1.6) + DOT(12, 12, 1.6) + DOT(18.5, 12, 1.6),
    'actions/more-vertical': DOT(12, 5.5, 1.6) + DOT(12, 12, 1.6) + DOT(12, 18.5, 1.6),
    'actions/outline': P('M7 3.5h10A3.5 3.5 0 0 1 20.5 7v10a3.5 3.5 0 0 1-3.5 3.5H7A3.5 3.5 0 0 1 3.5 17V7A3.5 3.5 0 0 1 7 3.5zM8.5 7h7A1.5 1.5 0 0 1 17 8.5v7a1.5 1.5 0 0 1-1.5 1.5h-7A1.5 1.5 0 0 1 7 15.5v-7A1.5 1.5 0 0 1 8.5 7z', fill='currentColor', fill_opacity='0.35', fill_rule='evenodd'),
    'actions/plus': P('M12 5v14M5 12h14'),
    'actions/undo': P('M9 13.5L4.5 9 9 4.5M4.5 9H15a5 5 0 0 1 0 10h-3.5'),
    'actions/redo': P('M15 13.5L19.5 9 15 4.5M19.5 9H9a5 5 0 0 0 0 10h3.5'),
    'actions/rotate-left': R(10, 10, 10, 10, 2, True) + P('M14 4.5a9 9 0 0 0-9.5 9') + P('M2 11.5l2.5 2.5 2.5-2.5'),
    'actions/rotate-right': R(4, 10, 10, 10, 2, True) + P('M10 4.5a9 9 0 0 1 9.5 9') + P('M17 11.5l2.5 2.5 2.5-2.5'),
    # novos
    'actions/zoom-in': C(10.5, 10.5, 6.5, True) + P('M15.25 15.25L20.5 20.5M8 10.5h5M10.5 8v5'),
    'actions/zoom-out': C(10.5, 10.5, 6.5, True) + P('M15.25 15.25L20.5 20.5M8 10.5h5'),
    'actions/zoom-fit': P('M4 9V6a2 2 0 0 1 2-2h3M15 4h3a2 2 0 0 1 2 2v3M20 15v3a2 2 0 0 1-2 2h-3M9 20H6a2 2 0 0 1-2-2v-3')
        + R(8.5, 8.5, 7, 7, 1.5, True),
    'actions/bring-front': P('M3.5 12.5L12 16.75l8.5-4.25M3.5 16.75L12 21l8.5-4.25', stroke_opacity='0.6')
        + T(DIAMOND_TOP),
    'actions/send-back': P('M3.5 7.75L12 3.5l8.5 4.25M3.5 12L12 7.75 20.5 12', stroke_opacity='0.6')
        + T('M12 12.25l8.5 4.25L12 20.75 3.5 16.5z'),
    'actions/paste': T('M8 5H6.5A1.5 1.5 0 0 0 5 6.5v13A1.5 1.5 0 0 0 6.5 21h11a1.5 1.5 0 0 0 1.5-1.5v-13A1.5 1.5 0 0 0 17.5 5H16')
        + R(8, 3, 8, 4, 1.25) + P('M9 12h6M9 16h4'),

    # --- texto e alinhamento ----------------------------------------------
    'align/bold': P('M7 5h5.75a3.5 3.5 0 0 1 0 7H7zM7 12h6.75a3.5 3.5 0 0 1 0 7H7z', stroke_width='2.5'),
    'align/italic': P('M10 5h8M6 19h8M14.5 5l-5 14'),
    'align/underline': P('M7 4.5V11a5 5 0 0 0 10 0V4.5M5 20h14'),
    'align/type': P('M5 7.5V5h14v2.5M12 5v14M9 19h6'),
    'align/paragraph': P('M3 5h5m-2-2l2 2-2 2') + P('M11 5h10M3 10h18M3 15h18M3 20h12'),
    'align/line-space': P('M5.5 5v14M3.5 7l2-2 2 2M3.5 17l2 2 2-2') + P('M10.5 6h10M10.5 12h10M10.5 18h10'),
    'align/paragraph-space': P('M4 4.5h16M4 8h10') + P('M4 16h16M4 19.5h10')
        + P('M18.5 9.5v4.5M17 11l1.5-1.5 1.5 1.5M17 12.5l1.5 1.5 1.5-1.5'),
    'align/margin-top': R(5, 3, 14, 18, 2.5) + P('M5 8.5h14', stroke_dasharray='2 1.6')
        + P('M9 12.5h6M9 15.5h6M9 18.5h3.5'),
    'align/margin-bottom': R(5, 3, 14, 18, 2.5) + P('M5 15.5h14', stroke_dasharray='2 1.6')
        + P('M9 6.5h6M9 9.5h6M9 12.5h3.5'),
    'align/left-align': P('M4 6h16M4 10h10M4 14h16M4 18h10'),
    'align/center-align': P('M4 6h16M7 10h10M4 14h16M7 18h10'),
    'align/right-align': P('M4 6h16M10 10h10M4 14h16M10 18h10'),
    'align/justify': P('M4 6h16M4 10h16M4 14h16M4 18h16'),
    'align/mixed-align': P('M4 6h12M8 10h12M4 14h16M6 18h10', stroke_opacity='0.6', stroke_dasharray='3 2'),
    'align/top-alignment': P('M4 4h16') + P('M12 20V8.5M8 12.5l4-4 4 4'),
    'align/mid-alignment': P('M4 12h16') + P('M12 3v5.5M9 5.5l3 3 3-3M12 21v-5.5M9 18.5l3-3 3 3'),
    'align/bot-alignment': P('M4 20h16') + P('M12 4v11.5M8 11.5l4 4 4-4'),
    'align/curved_edge': R(4, 4, 16, 16, 6, True),
    'align/straight_edge': R(4, 4, 16, 16, 0.5, True),
    'align/sup_esq': corner('tl'),
    'align/sup_dir': corner('tr'),
    'align/inf_esq': corner('bl'),
    'align/inf_dir': corner('br'),
    # novos: alinhar objetos à página ou entre si
    'align/obj-align-left': P('M4 3v18') + R(7, 6, 13, 4, 1.25, True) + R(7, 14, 8, 4, 1.25, True),
    'align/obj-align-hcenter': P('M12 3v18') + R(4.5, 6, 15, 4, 1.25, True) + R(7.5, 14, 9, 4, 1.25, True),
    'align/obj-align-right': P('M20 3v18') + R(4, 6, 13, 4, 1.25, True) + R(9, 14, 8, 4, 1.25, True),
    'align/obj-align-top': P('M3 4h18') + R(6, 7, 4, 13, 1.25, True) + R(14, 7, 4, 8, 1.25, True),
    'align/obj-align-vcenter': P('M3 12h18') + R(6, 4.5, 4, 15, 1.25, True) + R(14, 7.5, 4, 9, 1.25, True),
    'align/obj-align-bottom': P('M3 20h18') + R(6, 4, 4, 13, 1.25, True) + R(14, 9, 4, 8, 1.25, True),
    'align/obj-distribute-h': (P('M3.5 3v18M20.5 3v18', stroke_opacity=FADE)
                               + R(7, 6, 3.5, 12, 1.25, True) + R(13.5, 8, 3.5, 8, 1.25, True)),
    'align/obj-distribute-v': (P('M3 3.5h18M3 20.5h18', stroke_opacity=FADE)
                               + R(6, 7, 12, 3.5, 1.25, True) + R(8, 13.5, 8, 3.5, 1.25, True)),
    'align/letter-space': (P('M5 15l3.5-10 3.5 10M6.2 11.5h4.6') + P('M14 5l2.75 10L19.5 5')
                           + P('M3.5 19.5h17M6 17.5l-2.5 2 2.5 2M18 17.5l2.5 2-2.5 2')),

    # --- navegação -------------------------------------------------------
    'navigation/arrow_drop_down': SOLID('M7.5 10h9L12 15.5z'),
    'navigation/arrow_drop_up': SOLID('M7.5 14h9L12 8.5z'),
    'navigation/chevron-back': P('M15 5l-7 7 7 7'),
    'navigation/chevron-right': P('M9 5l7 7-7 7'),
    'navigation/chevron-down': P('M5 9l7 7 7-7'),
    'navigation/chevron-up': P('M5 15l7-7 7 7'),
    'navigation/collapse': P('M5 12h14'),
    'navigation/expand': P('M12 5v14M5 12h14'),
    'navigation/double-chevron-left': R(3, 4, 18, 16, 2.5) + T('M15 4h3.5A2.5 2.5 0 0 1 21 6.5v11a2.5 2.5 0 0 1-2.5 2.5H15z')
        + P('M10.5 9l-3 3 3 3'),
    'navigation/double-chevron-right': R(3, 4, 18, 16, 2.5) + T('M15 4h3.5A2.5 2.5 0 0 1 21 6.5v11a2.5 2.5 0 0 1-2.5 2.5H15z')
        + P('M7.5 9l3 3-3 3'),
    'navigation/layer-child': P('M6 4v8a3 3 0 0 0 3 3h10.5M15.5 11l4 4-4 4'),
    'navigation/left-arrow': P('M19 12H5M11 6l-6 6 6 6'),
    'navigation/right-arrow': P('M5 12h14M13 6l6 6-6 6'),
    'navigation/plus': P('M12 5v14M5 12h14'),

    # --- objetos ---------------------------------------------------------
    'objects/1.1': R(3, 4, 18, 16, 2.5, True) + P('M7.5 9.5L9.25 8.5v7M14.75 9.5l1.75-1v7')
        + DOT(12, 10.25, 1) + DOT(12, 13.75, 1),
    'objects/arrow-down-right': P('M7 7l10 10M17 9v8H9'),
    'objects/arrow-down': P('M12 5v14M6 13l6 6 6-6'),
    'objects/arrow-right': P('M5 12h14M13 6l6 6-6 6'),
    'objects/circle': C(12, 12, 8.5, True),
    'objects/image': R(3, 4, 18, 16, 2.5, True) + C(8.5, 9.5, 1.75)
        + P('M3.5 17l5-5 4 4 2.5-2.5 5.5 5.5'),
    'objects/landscape': R(3, 6, 18, 12, 2.5, True),
    'objects/portrait': R(6, 3, 12, 18, 2.5, True),
    'objects/line': P('M5 19L19 5'),
    'objects/organogram': R(9, 3, 6, 5, 1.5, True) + R(3, 16, 6, 5, 1.5, True) + R(15, 16, 6, 5, 1.5, True)
        + P('M12 8v4M6 16v-2a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v2'),
    'objects/shapes': R(10, 10, 11, 11, 2.5, True) + C(8.5, 8.5, 5.5),
    'objects/signature': P('M3 19.5h18', stroke_opacity=FADE, stroke_dasharray='2 2.5')
        + P('M4 12l3.5 3.5M7.5 12L4 15.5')
        + P('M10 16c1.2-3.5 2.6-9 4.6-9 1.6 0-.3 6.2-1.4 8.6 1.1-1.7 2.2-3 3.1-3 .9 0 .5 2.4 1.7 2.4.6 0 1.2-.5 1.8-1'),
    'objects/square': R(4, 4, 16, 16, 2.5, True),
    'objects/square-user-round': R(3, 3, 18, 18, 3, True) + C(12, 10, 3.25)
        + P('M6.75 20.5a5.5 5.5 0 0 1 10.5 0'),
    'objects/table-rows': R(3, 3, 18, 18, tint=True) + P('M3 9h18M3 15h18'),
    'objects/table-columns': R(3, 3, 18, 18, tint=True) + P('M9 3v18M15 3v18'),
    'objects/table': T('M5.5 4h13A2.5 2.5 0 0 1 21 6.5V9H3V6.5A2.5 2.5 0 0 1 5.5 4z', stroke='none')
        + R(3, 4, 18, 16, 2.5) + P('M3 9h18M3 14.5h18M9 9v11M15 9v11'),
    'objects/label-sheet': R(4, 2.5, 16, 19, 2.5) + ''.join(
        R(x, y, 4.5, 3.75, 1, True) for y in (5, 10.1, 15.2) for x in (6.75, 12.75)),
    'objects/label-rounded': R(2.5, 6, 19, 12, 3.5, True),
    'objects/label-square': R(2.5, 6, 19, 12, 0, True),
    'objects/label-round': C(12, 12, 8.5, True),
    'objects/text': P('M7 4h10M7 20h10M4 7v10M20 7v10', stroke_opacity=FADE)
        + R(2.5, 2.5, 3.5, 3.5, 0.75, True) + R(18, 2.5, 3.5, 3.5, 0.75, True)
        + R(2.5, 18, 3.5, 3.5, 0.75, True) + R(18, 18, 3.5, 3.5, 0.75, True)
        + P('M8.5 8.5h7M12 8.5v7.5'),

    # --- estado ----------------------------------------------------------
    'state/eye': T(EYE) + C(12, 12, 3),
    'state/eye-off': P(EYE, stroke_opacity=FADE) + C(12, 12, 3, False, stroke_opacity=FADE) + P('M4 4l16 16'),
    'state/guide': P('M12 3v18M3 12h18', stroke_dasharray='2.5 2.5'),
    'state/h.guide': R(5, 3, 14, 18, 2.5, True, stroke_opacity=FADE) + P('M2 12h20', stroke_dasharray='3 2.5'),
    'state/v.guide': R(3, 5, 18, 14, 2.5, True, stroke_opacity=FADE) + P('M12 2v20', stroke_dasharray='3 2.5'),
    'state/lock': R(5, 10.5, 14, 10.5, 2.5, True) + P('M8 10.5V7.5a4 4 0 0 1 8 0v3') + DOT(12, 15.75, 1.3),
    'state/unlock': R(5, 10.5, 14, 10.5, 2.5, True) + P('M8 10.5V7.5a4 4 0 0 1 7.6-1.75') + DOT(12, 15.75, 1.3),
    'state/magnet': (T('M4.5 4h5v8.5a2.5 2.5 0 0 0 5 0V4h5v8.5a7.5 7.5 0 0 1-15 0z')
                     + P('M4.5 8.5h5M14.5 8.5h5')),
    'state/mask': R(3, 3, 18, 18, 3) + C(12, 12, 5.5, True),
    'state/opacity': P('M12 3.5a8.5 8.5 0 0 0 0 17z', fill='currentColor', stroke='none')
        + P('M12 3.5a8.5 8.5 0 0 1 0 17z', fill='currentColor', fill_opacity=TINT, stroke='none')
        + C(12, 12, 8.5),
    'state/palette': T('M12 3a9 9 0 0 0 0 18c1.3 0 2-.8 2-1.8 0-.5-.2-.9-.5-1.3-.3-.4-.5-.8-.5-1.3 0-1.1.9-1.9 2-1.9H17a4 4 0 0 0 4-4C21 6.6 17 3 12 3z')
        + DOT(7.5, 11.5) + DOT(9, 7.5) + DOT(13.5, 6.75) + DOT(17, 9.5),
    'state/rotate': P('M19.5 13a7.5 7.5 0 1 1-2.2-5.8') + P('M19.5 3.5v4.25h-4.25') + DOT(12, 13, 1.4),
    'state/shield': T(SHIELD),
    'state/shield-ass': P(SHIELD) + P('M12 3L5 5.8v5.7c0 4.4 2.9 7.9 7 9.5z', fill='currentColor', stroke='none'),
    'state/shield-full': P(SHIELD, fill='currentColor'),
}

HEADER = ('<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
          f'fill="none" stroke="currentColor" stroke-width="{STROKE}" '
          'stroke-linecap="round" stroke-linejoin="round">')


def render(body):
    return HEADER + '\n  ' + body.replace('/><', '/>\n  <') + '\n</svg>\n'


def main(out=DEFAULT_OUTPUT):
    out = Path(out)
    for name, body in ICONS.items():
        target = out / f'{name}.svg'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(render(body), encoding='utf-8', newline='\n')
    print(len(ICONS), 'ícones em', out)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_OUTPUT)
