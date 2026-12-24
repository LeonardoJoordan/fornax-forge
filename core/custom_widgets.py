# Arquivo: core/custom_widgets.py
import ast
import operator
from PySide6.QtWidgets import QDoubleSpinBox
from PySide6.QtGui import QValidator
from PySide6.QtCore import Qt

from core.i18n import tr

class MathDoubleSpinBox(QDoubleSpinBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        # Operadores permitidos para o cálculo seguro
        self.allowed_operators = {
            ast.Add: operator.add,
            ast.Sub: operator.sub,
            ast.Mult: operator.mul,
            ast.Div: operator.truediv,
            ast.USub: operator.neg,
            ast.UAdd: operator.pos
        }

    def textFromValue(self, value):
        # Substitui o ponto por vírgula para a exibição no padrão PT-BR se necessário, 
        # ou mantém o padrão dependendo do locale do sistema.
        return super().textFromValue(value)

    def valueFromText(self, text):
        # Remove espaços e substitui vírgulas por pontos para o cálculo
        clean_text = text.replace(" ", "").replace(",", ".")
        
        # Remove o sufixo (ex: " mm" ou " px") antes de calcular
        if self.suffix() and clean_text.endswith(self.suffix().strip()):
            clean_text = clean_text[:-len(self.suffix().strip())]
            
        try:
            # Tenta avaliar a expressão matemática de forma segura
            result = self._evaluate_math(clean_text)
            return float(result)
        except Exception:
            # Tenta avaliar removendo operadores ou pontos flutuantes do final
            try:
                transient_clean = clean_text.rstrip('.,+-*/')
                if transient_clean:
                    return float(self._evaluate_math(transient_clean))
            except:
                pass
            return self.value()

    def validate(self, input_text, pos):
        # Permitimos qualquer caractere temporariamente durante a digitação 
        # para que o usuário possa digitar operadores como +, -, *, /
        return QValidator.State.Acceptable, input_text, pos

    def _evaluate_math(self, expr_str):
        """Avalia uma expressão matemática simples de forma segura usando AST."""
        try:
            node = ast.parse(expr_str, mode='eval')
            return self._eval_node(node.body)
        except Exception:
            raise ValueError(tr("Expressão inválida: {expressao}").format(expressao=expr_str))

    def _eval_node(self, node):
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float)):
                return node.value
            raise ValueError(tr("Apenas números são permitidos"))
        elif isinstance(node, ast.BinOp):
            left = self._eval_node(node.left)
            right = self._eval_node(node.right)
            op_type = type(node.op)
            if op_type in self.allowed_operators:
                return self.allowed_operators[op_type](left, right)
            raise ValueError(tr("Operador não suportado: {operacao}").format(operacao=op_type))
        elif isinstance(node, ast.UnaryOp):
            operand = self._eval_node(node.operand)
            op_type = type(node.op)
            if op_type in self.allowed_operators:
                return self.allowed_operators[op_type](operand)
            raise ValueError(tr("Operador unário não suportado: {operacao}").format(operacao=op_type))
        else:
            raise ValueError(tr("Tipo de nó não suportado: {operacao}").format(operacao=type(node)))

class FontSizeSpinBox(MathDoubleSpinBox):
    """Tamanho da fonte das caixas de texto, em pt de verdade.

    Setas, rodinha e arraste andam de 0,5 em 0,5 (o arraste com Shift, de 0,05);
    digitar 12,16 guarda 12,16, sem arredondar. Mostra 12 em vez de 12,00.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        from core.text_units import FONT_SIZE_DECIMALS, FONT_SIZE_MAX, FONT_SIZE_MIN, FONT_SIZE_STEP
        self.setDecimals(FONT_SIZE_DECIMALS)
        self.setRange(FONT_SIZE_MIN, FONT_SIZE_MAX)
        self.setSingleStep(FONT_SIZE_STEP)
        self.setProperty('scrubStep', FONT_SIZE_STEP)

    def textFromValue(self, value):
        text = f"{value:.{self.decimals()}f}".rstrip("0").rstrip(".")
        return text.replace(".", self.locale().decimalPoint())
