# Exportação: 300 DPI e memória

## Decisão (2026-12-17)

O item **Configurações → Limite de exportação** saiu, a pedido do usuário.
Ele não era intuitivo e não resolvia o problema real. O teto em megapixels
(40 a 600 MP) que a pessoa escolhia não existe mais. Preferências antigas
(`performance/profile`, `performance/megapixels`, `performance/dpi`) ficam
no arquivo de configurações e são ignoradas.

Regras que continuam valendo:

- **A saída é sempre a 300 DPI.** É uma regra de segurança do usuário, não uma
  regra universal: a medida pedida tem de sair exata. Exemplo real: um círculo
  de 12 cm impresso para ficar sobre um CD. Mudar a resolução já fez o programa
  errar as dimensões finais, então **nunca se oferece resolução menor** como
  saída para falta de memória.
- **O foco são computadores de 10 a 15 anos** fazendo cartões e documentos até
  A4. Formatos enormes (carômetros de organograma com centenas de pessoas) são
  raros.
- Quando uma imagem não cabe, a saída é **Ladrilhos** (Arquivo → Configurar
  saída): a imagem é dividida em folhas e as medidas continuam exatas.

## O que decide se a imagem pode ser gerada

`ExportPerformance` (`core/performance.py`) verifica antes de alocar:

1. **Limite técnico de 32.760 pixels por lado** (cerca de 2,77 m a 300 DPI).
   Acima disso, a mensagem orienta a usar Ladrilhos.
2. **Memória livre de verdade.** A geração pode usar até **70%** da memória
   disponível naquele momento (`MEMORY_SHARE`). Se o sistema não informar a
   memória livre, o orçamento é de **2 GiB** (`FALLBACK_MEMORY_BUDGET`). Se os
   buffers não couberem, a mensagem diz quanto falta e orienta a fechar outros
   programas ou usar Ladrilhos.

O planejador de concorrência (`_bounded_worker_count` em
`features/generator/manager.py`) usa o mesmo orçamento e considera bases
compartilhadas, folhas, cartões e a composição branca do JPEG. Os 70% não são
uma reserva de RAM e não impedem outros programas de usar memória durante a
geração; falhas de alocação recebem a mesma orientação. Erros de geração
aparecem uma vez por trabalho numa janela de aviso e ficam no log.

Uma página PDF isolada aceita até **5 metros por lado**. Para uma página comum
maior, use Ladrilhos. Organogramas mantêm seus limites de composição e o teto
de 2500 posições.

Referências de tamanho a 300 DPI: um A4 tem cerca de 8,7 MP (35 MB por buffer);
um documento de **1 × 1 m**, cerca de 139,5 MP (558 MB por buffer); um de
**3 × 3 m** passa do limite por lado e só sai em Ladrilhos.

## Documento, prévia e saída são independentes

- Páginas comuns aceitam até **10.000 mm por lado**. A cena lógica mantém
  **300 unidades por polegada**, incluindo texto, tabelas, guias e coordenadas.
- `canvas_size` descreve a geometria lógica, não uma imagem que precisa ser
  alocada. A validação lógica está separada da validação de buffers.
- A prévia de documento grande usa até 1600 pixels no maior lado; a prévia de
  folhas usa até 1800. São desenhadas diretamente em buffers pequenos.
- A base estática é dispensada acima de 32 MP. O cache opcional de fundo não
  aloca o canvas lógico de documentos grandes.
- Frente/verso, imposição, links, máscaras e tabelas usam a mesma geometria
  lógica; a escala de saída não é persistida nos objetos.

## Medidas físicas e fidelidade

Milímetros continuam sendo a referência física. PNG e JPEG recebem metadados
de densidade calculados a partir dos pixels efetivos e das medidas solicitadas,
após a pintura, mantendo os dispositivos lógicos de texto inalterados.

PNG armazena densidade inteira em pixels por metro; o JPEG gravado pelo Qt usa
densidade inteira em pixels por polegada. Há pequenas tolerâncias de
arredondamento. Leitores externos podem ignorar ou remover esses metadados;
imprima em tamanho real/100%, sem ajustar automaticamente à folha.

PDFs comuns individuais e agrupados continuam raster. A correção da página
PDF ajusta o MediaBox e a escala da arte para remover o arredondamento do Qt
para pontos inteiros. Links, rótulos e marcadores são preservados. O PDF do
organograma e dos ladrilhos mantém sua pintura direta existente, sem bitmap
da página inteira. A saída raster destes caminhos também fica em 300 DPI.

## Histórico do limite em megapixels — removido

**As seções abaixo descrevem versões anteriores**: primeiro os perfis com DPI
variável (descartados), depois o limite de 40 a 600 MP escolhido em
Configurações (removido em 2026-12-17). As medições continuam como registro.

### Validação da resolução fixa (com o limite em MP)

Os testes específicos verificam que todos os perfis mantêm os mesmos pixels
e medidas físicas em PNG, JPEG e PDF, ignoram preferências antigas de DPI,
preservam o limite personalizado e mantêm a prévia de 3 × 3 m reduzida. A saída
inteira acima do limite escolhido é recusada antes da alocação; a exportação em ladrilhos
A4 continua em 300 DPI sem gerar o bitmap inteiro do documento. Também são
verificadas concorrência, memória disponível, links e itens por folha.

Na revisão para 300 DPI fixos, **132 testes passaram em 10 módulos isolados**,
cobrindo perfis, documentos grandes, dimensões do editor, JPEG, ladrilhos,
distribuição por folha, traduções, ajuda e geração com tabelas. A compilação
dos módulos Python e a verificação de espaços do diff também passaram.

### Experiência com DPI variável — descartada

**Os resultados abaixo pertencem à implementação anterior. A opção de exportar
a 96 DPI foi removida por decisão do projeto; essas medições não descrevem uma
funcionalidade disponível na versão atual.**

A base anterior passou em 59 testes de documentos, presets, distribuição e
JPEG. Os testes específicos novos verificam persistência/cancelamento dos
perfis, limites antes da alocação, memória disponível, documento de 3 × 3 m,
previews reduzidos, links, imposição, propagação aos workers e medidas físicas
nos formatos PNG, JPEG e PDF às quatro resoluções.

Resultado final: **931 testes passaram em 80 módulos isolados**. Três módulos
que dependem dos auxiliares de `tests/performance` foram reexecutados com esse
diretório no `PYTHONPATH`. Também passaram 73 testes direcionados finais de
perfis, fidelidade de texto/tabelas, JPEG e documentos grandes. A inspeção visual
do diálogo foi feita com o tema da aplicação.

Exportação real de documento simples de **3 × 3 m a 96 DPI**, 128,6 MP:

| Formato | Dimensões | Pico do processo | Tempo observado |
|---|---|---:|---:|
| PNG | 11.339 × 11.339 px | 554,6 MiB | 7,34 s |
| JPEG (95%) | 11.339 × 11.339 px | 1021,0 MiB | 5,34 s |
| PDF raster | 3000 × 3000 mm | 664,1 MiB | 5,03 s |

Os formatos grandes foram verificações funcionais, não uma comparação de
velocidade entre formatos em condições isoladas. Conteúdo mais complexo pode
exigir mais tempo e memória. O preview deste documento ocupou um buffer de
1600 × 1600 pixels, cerca de 10,24 MB, sem bitmap lógico de 5 GB.

O PNG grande registrou aproximadamente 2999,735 mm nos metadados, uma diferença
de 0,265 mm em 3 metros. O PDF registrou 3000 mm em ambos os lados, dentro de
1 micrômetro. Em cartões de 120 × 80 mm, testes de releitura verificam tolerância
de 0,04 mm em PNG e 0,3 mm em JPEG em todas as resoluções. Isso valida o arquivo,
não a precisão mecânica de uma impressora.

Comparação com o mesmo documento simples de **300 × 300 mm em PNG**, três
execuções por resolução, mediana:

| Resolução | Buffer raster | Tempo de geração/gravação |
|---|---:|---:|
| 300 DPI | 50,21 MB | 0,880 s |
| 96 DPI | 5,14 MB | 0,093 s |

Neste cenário, a escolha de 96 DPI reduziu o buffer em aproximadamente 90% e o
tempo em aproximadamente 89%. É uma comparação entre resoluções com definição
diferente, não uma aceleração de 89% para a mesma qualidade de 300 DPI.

Evidências locais de testes, medições e captura visual ficam em
`build/performance-profiles-review/`, ignoradas pelo Git. Windows, macOS,
impressão física e novos pacotes Flatpak/AppImage não foram validados nesta
etapa.
