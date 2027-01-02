"""Folhas de etiquetas: as medidas prontas, a conta da grade e o encaixe da arte.

As medidas vêm do arquivo que a própria Pimaco fez para o LibreOffice (2009). Os
tamanhos e as quantidades por folha conferem com o site dela. As bordas foram
comparadas com os modelos equivalentes da Avery: nos códigos 3081 a 6284 de duas
colunas, o arquivo deixava a borda direita 0,5 mm menor que a esquerda; aqui vale o
passo de 106,4 mm, igual ao da Avery. Ficaram de fora o 6095, que contradiz a Avery, e
a linha A5, que mistura folha em pé e deitada.

Nas redondas, o arquivo traz só um retângulo que cabe dentro do círculo. Aqui vale o
diâmetro, com a grade no centro da folha; ver docs/ETIQUETAS.md.

O formato da etiqueta (cantos retos, arredondados ou redonda) serve para mostrar o que a
pessoa escolheu. A arte é impressa no retângulo inteiro em volta dela: cortada na curva,
qualquer desvio da impressora deixaria uma linha branca (decisão do usuário, 2027-01-01).

Todas as medidas são em milímetros, sempre largura e depois altura.
"""
from dataclasses import asdict, dataclass
import math

from core.i18n import decimal_text, tr

FITS = ("contain", "cover", "stretch")
ROTATIONS = ("auto", "none", "quarter")
SHAPES = ("rounded", "square", "round")
MAX_PER_SIDE = 100
MAX_SHIFT_MM = 20.0
TOLERANCE_MM = 0.05

PAPERS = {"A4": (210.0, 297.0), "Carta": (215.9, 279.4)}

# códigos | papel | etiqueta (L, A) | colunas, linhas | esquerda, topo | passo (horizontal, vertical) | formato
# Sem a esquerda e o topo, a grade fica no centro da folha. Sem o formato, cantos arredondados.
_CATALOG = (
    ("A4248 A4348", "A4", (31, 17), (6, 16), (7, 12.5), (33, 17)),
    ("A4249 A4349", "A4", (26, 15), (7, 18), (8, 13.5), (28, 15)),
    ("A4250 A4350", "A4", (99, 55.8), (2, 5), (4.7, 9), (101.6, 55.8)),
    ("A4251 A4351", "A4", (38.2, 21.2), (5, 13), (4.5, 10.7), (40.7, 21.2)),
    ("A4254 A4354", "A4", (99, 25.4), (2, 11), (4.7, 8.8), (101.6, 25.4)),
    ("A4255 A4355", "A4", (63.5, 31), (3, 9), (7.2, 9), (66.1, 31)),
    ("A4256 A4356", "A4", (63.5, 25.4), (3, 11), (7.2, 8.8), (66.1, 25.4)),
    ("A4260 A4360", "A4", (63.5, 38.1), (3, 7), (7.2, 15.2), (66.1, 38.1)),
    ("A4261 A4361", "A4", (63.5, 46.5), (3, 6), (7.2, 9.1), (66.1, 46.5)),
    ("A4262 A4362 SLA1062", "A4", (99, 33.9), (2, 8), (4.7, 12.9), (101.6, 33.9)),
    ("A4263 A4363", "A4", (99, 38.1), (2, 7), (4.7, 15.2), (101.6, 38.1)),
    ("A4264 A4364", "A4", (63.5, 71.9), (3, 4), (7.2, 4.7), (66.1, 71.9)),
    ("A4265 A4365", "A4", (99, 67.8), (2, 4), (4.7, 13), (101.6, 67.8)),
    ("A4266 A4366", "A4", (99, 93), (2, 3), (4.7, 9), (101.6, 93)),
    ("A4267 A4367", "A4", (200, 288.5), (1, 1), (5, 4.3), (200, 288.5)),
    ("A4268 A4368", "A4", (199.9, 143.4), (1, 2), (5.1, 5.1), (199.9, 143.4)),
    ("A4291F", "A4", (76.2, 46.4), (2, 6), (27.5, 9.3), (78.7, 46.4)),
    ("A4291L", "A4", (145, 17), (1, 16), (32.5, 12.5), (145, 17)),
    ("A4292", "A4", (70, 52), (2, 5), (23.3, 18.5), (93.3, 52)),
    ("A4293", "A4", (42, 42), (4, 6), None, (46, 44), "round"),
    ("3080 3180 5580A 5580M 5580V 6080 6180 6280 62580", "Carta",
     (66.7, 25.4), (3, 10), (4.8, 12.7), (69.8, 25.4)),
    ("3081 3181 6081 6181 6281 62581", "Carta", (101.6, 25.4), (2, 10), (4, 12.7), (106.4, 25.4)),
    ("3082 3182 6082 6182 6282 62582", "Carta", (101.6, 33.9), (2, 7), (4, 21.2), (106.4, 33.9)),
    ("6083 6183 6283", "Carta", (101.6, 50.8), (2, 5), (4, 12.7), (106.4, 50.8)),
    ("6084 6184 6284", "Carta", (101.6, 84.7), (2, 3), (4, 12.7), (106.4, 84.7)),
    ("6085 6185 6285", "Carta", (215.9, 279.4), (1, 1), (0, 0), (215.9, 279.4), "square"),
    ("6086 6286", "Carta", (212.7, 138.1), (1, 2), (1.6, 1.6), (212.7, 138.1)),
    ("6087 6187 6287", "Carta", (44.4, 12.7), (4, 20), (14.5, 12.7), (47.5, 12.7)),
    ("6088 6288", "Carta", (106.4, 138.1), (2, 2), (1.6, 1.6), (106.4, 138.1)),
    ("6089", "Carta", (44.4, 16.9), (4, 15), (14.5, 12.7), (47.5, 16.9)),
    ("6092", "Carta", (25.4, 25.4), (7, 9), None, (29.1, 28.575), "round"),
    ("6093 6293", "Carta", (42.33, 42.33), (4, 6), None, (52, 44.1), "round"),
    ("6094", "Carta", (63.5, 63.5), (3, 4), None, (67.5, 66), "round"),
    ("7087 7088 7089 7187 7188", "Carta", (88.9, 50.8), (2, 5), (19, 12.7), (88.9, 50.8), "square"),
    ("8096 8196 8296", "Carta", (69.8, 69.8), (3, 3), (3.2, 12.7), (69.8, 76.2)),
    ("8098", "Carta", (88.9, 42.3), (2, 6), (12.7, 12.7), (101.6, 42.3)),
    ("8099F", "Carta", (77.8, 46.6), (2, 5), (27.2, 23.3), (83.8, 46.6)),
    ("8099L", "Carta", (147.6, 16.9), (1, 15), (34.1, 12.7), (147.6, 16.9)),
)


@dataclass(frozen=True)
class LabelSheet:
    page_w: float
    page_h: float
    label_w: float
    label_h: float
    columns: int
    rows: int
    left: float
    top: float
    gap_x: float = 0.0
    gap_y: float = 0.0
    shape: str = "rounded"

    @property
    def capacity(self):
        return self.columns * self.rows

    @property
    def grid_w(self):
        return grid_length(self.label_w, self.columns, self.gap_x)

    @property
    def grid_h(self):
        return grid_length(self.label_h, self.rows, self.gap_y)

    @property
    def right(self):
        return self.page_w - self.left - self.grid_w

    @property
    def bottom(self):
        return self.page_h - self.top - self.grid_h

    def position(self, column, row):
        return (self.left + column * (self.label_w + self.gap_x),
                self.top + row * (self.label_h + self.gap_y))

    def as_dict(self):
        return asdict(self)


@dataclass(frozen=True)
class Catalogued:
    """Um código à venda e a folha dele. Nas que a pessoa salvou, o nome fica no lugar do código."""
    code: str
    paper: str
    sheet: LabelSheet
    saved: bool = False


@dataclass(frozen=True)
class ArtPlacement:
    """A arte na etiqueta. ``width`` e ``height`` são os da arte antes de girar."""
    rotated: bool
    width: float
    height: float
    box_w: float
    box_h: float

    @property
    def printed_size(self):
        """O que aparece na etiqueta, já girado e sem o que foi cortado."""
        width, height = (self.height, self.width) if self.rotated else (self.width, self.height)
        return min(width, self.box_w), min(height, self.box_h)


def measure_text(value):
    """Medida sem zeros sobrando: 99, 25,4 ou 63,55."""
    number, point = f"{value:.2f}".rstrip("0").rstrip("."), decimal_text(0.5)[1:-1]
    return number.replace(".", point)


def grid_length(label, count, gap):
    return label * count + gap * (count - 1)


def _build_catalog():
    entries = []
    for codes, paper, label, grid, border, step, *shape in _CATALOG:
        gaps = [round(length - size, 3) for length, size in zip(step, label)]
        border = border or [round((side - grid_length(size, count, gap)) / 2, 3)
                            for side, size, count, gap in zip(PAPERS[paper], label, grid, gaps)]
        sheet = LabelSheet(*PAPERS[paper], *map(float, label), *grid, *map(float, border), *gaps, *shape)
        entries.extend(Catalogued(code, paper, sheet) for code in codes.split())
    return tuple(entries)


CATALOG = _build_catalog()
_BY_CODE = {entry.code.casefold(): entry for entry in CATALOG}


def clean_code(text):
    """O código escrito de qualquer jeito: ``a4350``, ``Pimaco 6180``, ``A4 350``."""
    return "".join(part for part in str(text or "").casefold().replace("pimaco", "") if part.isalnum())


def find_code(text):
    return _BY_CODE.get(clean_code(text))


def closest_sheet(width, height):
    """A folha mais parecida com a arte, em pé ou deitada. Uma redonda, só a pessoa escolhe."""
    def distance(entry):
        label = entry.sheet.label_w, entry.sheet.label_h
        return min(abs(label[0] - a) + abs(label[1] - b) for a, b in ((width, height), (height, width)))
    return min((entry for entry in CATALOG if entry.sheet.shape != "round"), key=distance)


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def validated_sheet(values):
    """A folha com as medidas conferidas; ``ValueError`` explica o que não cabe."""
    try:
        sheet = LabelSheet(**{name: values[name] for name in LabelSheet.__dataclass_fields__ if name in values})
    except (TypeError, KeyError) as error:
        raise ValueError(tr("Informe todas as medidas da folha de etiquetas.")) from error
    sizes = (sheet.page_w, sheet.page_h, sheet.label_w, sheet.label_h)
    spaces = (sheet.left, sheet.top, sheet.gap_x, sheet.gap_y)
    if (not all(_is_number(value) for value in (*sizes, *spaces))
            or not all(0 < value <= 5000 for value in sizes) or min(spaces) < 0):
        raise ValueError(tr("As medidas da folha de etiquetas devem ser números positivos."))
    if any(type(value) is not int or not 1 <= value <= MAX_PER_SIDE for value in (sheet.columns, sheet.rows)):
        raise ValueError(tr("Informe de 1 a {limite} colunas e linhas de etiquetas.").format(limite=MAX_PER_SIDE))
    if sheet.shape not in SHAPES:
        raise ValueError(tr("O formato da etiqueta não é válido."))
    if sheet.shape == "round" and abs(sheet.label_w - sheet.label_h) > TOLERANCE_MM:
        raise ValueError(tr("Na etiqueta redonda, a largura e a altura são o mesmo diâmetro."))
    for spare, message in ((sheet.right, tr("As etiquetas não cabem na folha: passam {medida} mm na largura.")),
                           (sheet.bottom, tr("As etiquetas não cabem na folha: passam {medida} mm na altura."))):
        if spare < -TOLERANCE_MM:
            raise ValueError(message.format(medida=measure_text(-spare)))
    return sheet


def sheet_from_settings(labels):
    """A folha escolhida no modelo.

    Num código conhecido, valem as medidas do programa: se uma for corrigida, o
    modelo já salvo também sai certo.
    """
    entry = find_code(labels.get("code"))
    return entry.sheet if entry else validated_sheet(labels.get("sheet") or {})


def default_settings(width, height):
    entry = closest_sheet(width, height)
    return dict(code=entry.code, sheet=entry.sheet.as_dict(), fit="contain", rotation="auto",
                border_mm=0.0, start=1, shift_mm=[0.0, 0.0])


def place_art(sheet, art, *, fit="contain", rotation="auto", border_mm=0.0):
    """Gira e ajusta a arte à etiqueta.

    ``contain`` mostra a arte inteira, ``cover`` preenche e corta o que passa, e
    ``stretch`` muda a proporção. Em ``auto``, a arte gira quando fica maior assim.
    """
    if fit not in FITS or rotation not in ROTATIONS:
        raise ValueError(tr("O encaixe da arte na etiqueta não é válido."))
    if not _is_number(border_mm) or border_mm < 0:
        raise ValueError(tr("A borda em volta da arte deve ser um número positivo ou zero."))
    box_w, box_h = sheet.label_w - 2 * border_mm, sheet.label_h - 2 * border_mm
    if min(box_w, box_h) <= 0:
        raise ValueError(tr("A borda em volta da arte ocupa a etiqueta inteira. Diminua a borda."))
    width, height = art
    straight, turned = min(box_w / width, box_h / height), min(box_w / height, box_h / width)
    rotated = rotation == "quarter" or (rotation == "auto" and turned > straight * 1.001)
    if fit == "stretch":
        size = (box_h, box_w) if rotated else (box_w, box_h)
    else:
        sides = (box_w / height, box_h / width) if rotated else (box_w / width, box_h / height)
        scale = min(sides) if fit == "contain" else max(sides)
        size = width * scale, height * scale
    return ArtPlacement(rotated, *size, box_w, box_h)


def first_label(labels, sheet):
    """Número da primeira etiqueta usada, para aproveitar uma folha já começada."""
    start = labels.get("start", 1)
    if type(start) is not int or not 1 <= start <= sheet.capacity:
        raise ValueError(tr("Esta folha tem {quantidade} etiquetas. Comece em um número de 1 a {quantidade}.").format(
            quantidade=sheet.capacity))
    return start


def printer_shift(labels):
    shift = labels.get("shift_mm") or (0, 0)
    if len(shift) != 2 or any(not _is_number(value) or abs(value) > MAX_SHIFT_MM for value in shift):
        raise ValueError(tr("O ajuste fino aceita de -{limite} a {limite} mm.").format(
            limite=measure_text(MAX_SHIFT_MM)))
    return tuple(shift)


def without_start(configuration):
    """A mesma configuração, a partir da primeira etiqueta.

    A predefinição guarda a folha. Por onde começar é só do trabalho atual: na
    próxima vez, a folha costuma ser nova.
    """
    result = dict(configuration)
    if isinstance(result.get("labels"), dict):
        result["labels"] = dict(result["labels"], start=1)
    modes = result.get("mode_settings")
    if isinstance(modes, dict):
        result["mode_settings"] = {mode: without_start(settings) for mode, settings in modes.items()}
    return result
