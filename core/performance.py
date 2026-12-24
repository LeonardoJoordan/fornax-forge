"""Limites de saída independentes da geometria lógica dos documentos."""
from dataclasses import dataclass
import math
import sys
from core.i18n import tr


def available_memory_bytes():
    """Consulta somente memória disponível; ausência da API mantém o orçamento."""
    try:
        if sys.platform.startswith('linux'):
            with open('/proc/meminfo', encoding='ascii') as source:
                for line in source:
                    if line.startswith('MemAvailable:'):
                        return int(line.split()[1]) * 1024
        elif sys.platform == 'win32':
            import ctypes
            from ctypes import wintypes
            class MemoryStatus(ctypes.Structure):
                _fields_ = [('length', wintypes.DWORD), ('load', wintypes.DWORD),
                            *[(name, ctypes.c_ulonglong) for name in
                              ('total', 'available', 'total_page', 'available_page',
                               'total_virtual', 'available_virtual', 'extended')]]
            status = MemoryStatus()
            status.length = ctypes.sizeof(status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return int(status.available)
        elif sys.platform == 'darwin':
            return _macos_available_memory()
    except (OSError, ValueError, AttributeError, IndexError):
        pass
    return None


def _macos_available_memory():
    """Memória livre + inativa (critério do psutil), pela API Mach do sistema."""
    import ctypes
    import ctypes.util
    natural, u64 = ctypes.c_uint32, ctypes.c_uint64

    class VMStatistics64(ctypes.Structure):
        # struct vm_statistics64 de <mach/vm_statistics.h>
        _fields_ = [('free_count', natural), ('active_count', natural),
                    ('inactive_count', natural), ('wire_count', natural),
                    *[(name, u64) for name in ('zero_fill_count', 'reactivations', 'pageins',
                                               'pageouts', 'faults', 'cow_faults', 'lookups',
                                               'hits', 'purges')],
                    ('purgeable_count', natural), ('speculative_count', natural),
                    *[(name, u64) for name in ('decompressions', 'compressions',
                                               'swapins', 'swapouts')],
                    *[(name, natural) for name in ('compressor_page_count', 'throttled_count',
                                                   'external_page_count', 'internal_page_count')],
                    ('total_uncompressed_pages_in_compressor', u64)]

    libc = ctypes.CDLL(ctypes.util.find_library('c'))
    libc.mach_host_self.restype = natural
    host = libc.mach_host_self()
    page_size = ctypes.c_size_t()
    if libc.host_page_size(host, ctypes.byref(page_size)) != 0:
        return None
    stats = VMStatistics64()
    count = natural(ctypes.sizeof(stats) // ctypes.sizeof(natural))
    host_vm_info64 = 4
    if libc.host_statistics64(host, host_vm_info64, ctypes.byref(stats), ctypes.byref(count)) != 0:
        return None
    free_pages = max(0, stats.free_count - stats.speculative_count)
    return int((free_pages + stats.inactive_count) * page_size.value)

EXPORT_DPI = 300
MAX_RASTER_SIDE = 32760
# Parte da memória livre que a geração pode usar; o resto fica para o sistema.
MEMORY_SHARE = .7
# Usado só quando o sistema não informa a memória livre.
FALLBACK_MEMORY_BUDGET = 2 * 1024**3


@dataclass(frozen=True)
class ExportPerformance:
    """Saída sempre a 300 DPI: a medida pedida sai exata (regra do usuário).

    Não há teto escolhido pela pessoa: vale a memória livre de verdade e o
    limite técnico por lado. O que não couber vai para Ladrilhos, que dividem
    a imagem sem mudar as medidas. Nunca baixar a resolução para caber.
    """
    dpi: int = EXPORT_DPI

    def __post_init__(self):
        if type(self.dpi) is not int or self.dpi != EXPORT_DPI:
            raise ValueError(tr('Resolução de saída inválida.'))

    def dimensions(self, width_mm, height_mm):
        if any(isinstance(v, bool) or not isinstance(v, (int, float))
               or not math.isfinite(v) or v <= 0 for v in (width_mm, height_mm)):
            raise ValueError(tr('As dimensões físicas devem ser positivas.'))
        return tuple(max(1, round(v * self.dpi / 25.4)) for v in (width_mm, height_mm))

    def buffer_budget(self):
        available = available_memory_bytes()
        return int(available * MEMORY_SHARE) if available is not None else FALLBACK_MEMORY_BUDGET

    def validate(self, width, height, *, buffers=2):
        if any(type(v) is not int or v <= 0 for v in (width, height)):
            raise ValueError(tr('As dimensões da imagem devem ser inteiras e positivas.'))
        if max(width, height) > MAX_RASTER_SIDE:
            raise ValueError(tr('A imagem prevista tem {w} × {h} pixels a {dpi} DPI e passa do limite técnico de {side} pixels por lado.').format(
                w=width, h=height, dpi=self.dpi, side=MAX_RASTER_SIDE) + '\n\n' + tiling_guidance())
        required, budget = width * height * 4 * buffers, self.buffer_budget()
        if required > budget:
            raise MemoryError(generation_memory_message(required, budget))
        return width, height


def tiling_guidance():
    return tr('Escolha Ladrilhos em Arquivo → Configurar saída: a imagem é dividida em folhas e as medidas continuam exatas.')


def performance_guidance():
    return tr('Feche outros programas para liberar memória e tente de novo.') + ' ' + tiling_guidance()


def generation_memory_message(required, budget):
    return tr('Falta memória livre para gerar esta imagem a {dpi} DPI: ela precisa de cerca de {required:.0f} MB, e o computador tem {budget:.0f} MB disponíveis agora.').format(
        dpi=EXPORT_DPI, required=required / 1_000_000, budget=budget / 1_000_000) + '\n\n' + performance_guidance()


def allocation_failure_message():
    return tr('Não foi possível reservar memória para a geração. A memória livre pode ter mudado durante o processo.') + '\n\n' + performance_guidance()


def set_physical_density(image, width_mm, height_mm):
    """Densidade após a pintura: não altera as métricas lógicas do texto."""
    image.setDotsPerMeterX(max(1, round(image.width() * 1000 / width_mm)))
    image.setDotsPerMeterY(max(1, round(image.height() * 1000 / height_mm)))
