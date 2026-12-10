"""Textos da planilha que não cabem na caixa do modelo.

Usa a mesma montagem e medição do texto da geração (build_document e
text_geometry). Nada é guardado além de um cache em memória por modelo, que
some com ele.
"""
from core.model_document import adapt_model_page, normalize_model_document
from core.text_layout import build_document, resolve_rich_text, text_geometry, variables_in_html

TOLERANCE = 0.5  # px na escala do modelo


class TextOverflowChecker:
    """Diz quais campos de uma linha fazem alguma caixa de texto transbordar."""

    def __init__(self, document):
        normalized = normalize_model_document(document)
        self.boxes = []
        for page in normalized['pages']:
            if page['page_id'] == 'organogram':
                continue
            template = adapt_model_page(normalized, page['page_id'])
            for box in template.get('boxes', []):
                if not box.get('visible', True) or box.get('flow'):
                    # A caixa adaptativa continua em novas folhas; não transborda.
                    continue
                fields = tuple(dict.fromkeys(variables_in_html(box.get('html', ''))))
                if fields:
                    self.boxes.append((box, fields, self._limits(box, fields)))
        self._cache = {}

    @property
    def fields(self):
        return {field for _box, fields, _limits in self.boxes for field in fields}

    @staticmethod
    def _measure(box, values):
        resolved = resolve_rich_text(box, values)
        if resolved is None:
            return None
        document = build_document(box, resolved)
        _offset, _top, height = text_geometry(document, box)
        return height, document.idealWidth()

    def _limits(self, box, fields):
        # Se o próprio modelo, com os marcadores, já passa da caixa, isso foi
        # aceito por quem desenhou: só avisa quando os dados pioram a medida.
        height, width = float(box.get('h', 100)), float(box.get('w', 300))
        sample = self._measure(box, {field: '{' + field + '}' for field in fields})
        if sample is not None:
            height, width = max(height, sample[0]), max(width, sample[1])
        return height + TOLERANCE, width + TOLERANCE

    def overflowing_fields(self, row):
        """Campos preenchidos das caixas que transbordam com os valores da linha."""
        result = set()
        for index, (box, fields, (max_height, max_width)) in enumerate(self.boxes):
            values = tuple(str(row.get(field, '') or '') for field in fields)
            if not any(value.strip() for value in values):
                continue
            key = index, values
            overflow = self._cache.get(key)
            if overflow is None:
                measured = self._measure(box, dict(zip(fields, values)))
                overflow = bool(measured) and (measured[0] > max_height or measured[1] > max_width)
                if len(self._cache) > 20000:
                    self._cache.clear()
                self._cache[key] = overflow
            if overflow:
                result.update(field for field, value in zip(fields, values) if value.strip())
        return result
