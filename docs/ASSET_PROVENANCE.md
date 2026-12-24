# Procedência dos recursos do FORNAX Forge

Data do inventário: 22/09/2026.

Este documento controla a origem e a autorização de redistribuição dos recursos incorporados ao aplicativo. Um arquivo só pode ser considerado liberado para publicação quando possuir autor ou fornecedor, origem verificável e licença ou declaração de criação própria.

## Situação conhecida

| Grupo | Arquivos | Situação | Evidência |
|---|---|---|---|
| Fonte Inter | `assets/fonts/ui/*.ttf` | Verificada | SIL Open Font License 1.1 em `assets/fonts/ui/OFL.txt`; origem indicada em `assets/fonts/ui/README.txt` |
| Traduções | `assets/translations/*.ts` e `*.qm` | Produzidas no projeto | Catálogos mantidos junto ao código; os `.qm` são compilados dos `.ts` |
| Temas | `assets/themes/*.json` | Produzidos no projeto | Configurações próprias do FORNAX; cobertas pela GPL-3.0-only |
| Integração Linux | `assets/linux/com.leobelisario.FornaxForge.xml` | Produzida no projeto | Metadado técnico próprio do formato `.fornax` |
| Marca e ícone do aplicativo | `assets/icons/fornax-forge.ico` e `assets/icons/fornax-forge_*.png` | Origem documentada por declaração do autor | Imagem gerada com ChatGPT; Leonardo Joordan Belisário Lima da Silva ajustou o arredondamento das bordas e acrescentou a constelação ao céu de fundo no Photoshop. Geração informada: 13 de setembro, às 01:33; PSD não preservado, PNGs exportados em diversos tamanhos disponíveis no projeto |
| Ícones funcionais SVG | `assets/icons/ui/**/*.svg` | Produzidos no projeto | Desde 07/12/2026, todos são gerados por `tools/generate_icons.py`, desenhados no projeto com auxílio do Claude (Anthropic) e cobertos pela GPL-3.0-only. Ver “Conjunto próprio de ícones — 07/12/2026”. O inventário de 22/09/2026 abaixo é histórico. |
| Arte da fase 1 do tutorial, em três idiomas | `assets/templates/tutorial/convite-aniversario.jpg`, `convite-aniversario-en.jpg` e `convite-aniversario-es.jpg` | Origem documentada por declaração do autor | Imagens geradas pelo autor com o Gemini (Google) e enviadas em 22 e 23/12/2026, recortadas e reduzidas para 148 × 105 mm a 300 DPI |
| Artes das fases 2 a 9 do tutorial | `assets/templates/tutorial/*/` | Produzidas no projeto | Desenhadas por `tools/generate_tutorial_art.py`, com auxílio do Claude (Anthropic), sem material de terceiros. As pessoas das fotos não existem. Os fundos saem 15% maiores que a folha, a 300 DPI, para a pessoa diminuir a imagem, e não esticar |
| Documentação de ícones | `assets/icons/ui/README.md` e `README.pdf` | Não é recurso da interface | README atualizado na Etapa 6; PDF preservado como histórico. Ambos excluídos da seleção de release |

Metadados `sodipodi:docname` encontrados em alguns SVGs apenas registram nomes de edição. Eles não demonstram autoria nem autorização de redistribuição.

## Conjunto próprio de ícones — 07/12/2026

Por decisão do autor, os ícones funcionais da interface foram redesenhados em
um conjunto único, para dar ao programa uma identidade visual consistente. As
coleções usadas antes (Lucide, Google Material e Bootstrap Icons) não cobriam
tudo o que o programa precisa e misturavam estilos diferentes.

- Os 96 arquivos em `assets/icons/ui/` são gerados por
  `tools/generate_icons.py`, que descreve cada desenho em coordenadas e define
  o estilo comum (grade 24×24, traço 1,75 px arredondado, cantos de raio 2,5 e
  preenchimento leve de 18 %).
- Os desenhos foram feitos no projeto com auxílio do Claude (Anthropic) e
  aprovados pelo autor em 07/12/2026. Não foram copiados de coleções externas;
  formas básicas comuns a qualquer conjunto de ícones (setas, xis, mais,
  retângulos) foram traçadas com coordenadas próprias.
- Licença: GPL-3.0-only, como o restante do projeto.
- Removidos por não serem usados: `align/left-align_2.svg`,
  `align/center-align_2.svg`, `align/right-align_2.svg`,
  `align/justify_2.svg`, `state/l.guide.svg` e `state/settings.svg`.
- `tests/test_ui_icons.py` confere se os arquivos correspondem ao gerador e se
  todo ícone citado no código existe.

Nenhum SVG atual vem de Lucide, Material ou Bootstrap. Os textos de licença
dessas coleções continuam em `docs/licenses/` como registro histórico; podem
ser retirados na próxima revisão de distribuição.

## Coleções declaradas e avisos preservados (histórico)

| Coleção / autoria | Origem oficial | Licença preservada |
|---|---|---|
| Lucide Icons and Contributors; Cole Bemis nos ícones derivados de Feather | https://lucide.dev/ e https://github.com/lucide-icons/lucide | [ISC e avisos MIT/Feather completos](licenses/LUCIDE-LICENSE.txt) |
| Google Material Icons / Material Symbols | https://fonts.google.com/icons e https://github.com/google/material-design-icons | [Apache-2.0](licenses/MATERIAL-ICONS-LICENSE.txt) |
| The Bootstrap Authors | https://icons.getbootstrap.com/ e https://github.com/twbs/icons | [MIT](licenses/BOOTSTRAP-ICONS-LICENSE.txt) |

Textos obtidos dos repositórios oficiais em 22/09/2026. O registro em
[licenses/SOURCES.md](licenses/SOURCES.md) inclui URLs e hashes dos textos.
As licenças dos recursos externos são preservadas; a GPL-3.0-only do código
próprio não apaga os créditos ou as condições desses recursos.

Adaptações locais incluem renomeação de arquivos, cores para o tema, rotação de
símbolos de cantos e ajuste do viewBox das setas de dropdown. Antes da
publicação, conferir os avisos de modificação nos arquivos derivados sob
Apache-2.0 e a presença destes textos no pacote instalado (Etapa 5).

## Inventário dos SVGs em 22/09/2026 (histórico, substituído)

A declaração do autor identifica as três coleções usadas. Classes SVG permitem
identificar diretamente Lucide e Bootstrap. A atribuição aos símbolos Google
abaixo combina a declaração com sua geometria característica; não é uma
comparação byte a byte com uma versão upstream. Os 11 arquivos sem identificação de coleção foram confirmados por Leonardo
Joordan Belisário Lima da Silva como criações próprias feitas no Inkscape,
em declaração de 22/09/2026. Essa declaração foi registrada sem presumir
origem externa por semelhança visual. Este inventário inclui
arquivos auxiliares e variantes, mesmo quando não utilizados na interface.

| Arquivo relativo a `assets/icons/ui/` | Origem | Evidência / limite |
|---|---|---|
| `actions/delete.svg` | Lucide | Classe SVG: lucide-trash |
| `actions/duplicate.svg` | Lucide | Classe SVG: lucide-layers-2 |
| `actions/edit.svg` | Lucide | Classe SVG: lucide-pen-line |
| `actions/expand-content.svg` | Lucide | Classe SVG: lucide-expand |
| `actions/group.svg` | Lucide | Classe SVG: lucide-link |
| `actions/lock ratio.svg` | Lucide | Classe SVG: lucide-link-2 |
| `actions/more-vertical.svg` | Lucide | Classe SVG: lucide-ellipsis-vertical |
| `actions/more.svg` | Lucide | Classe SVG: lucide-ellipsis |
| `actions/redo.svg` | Lucide | Classe SVG: lucide-arrow-right |
| `actions/rotate-left.svg` | Leonardo Joordan Belisário Lima da Silva — GPL-3.0-only | Criação no Inkscape declarada pelo autor em 22/09/2026 |
| `actions/rotate-right.svg` | Leonardo Joordan Belisário Lima da Silva — GPL-3.0-only | Criação no Inkscape declarada pelo autor em 22/09/2026 |
| `actions/undo.svg` | Lucide | Classe SVG: lucide-arrow-left |
| `actions/unlock ratio.svg` | Lucide | Classe SVG: lucide-unlink-2 |
| `align/bold.svg` | Leonardo Joordan Belisário Lima da Silva — GPL-3.0-only | Criação no Inkscape declarada pelo autor em 22/09/2026 |
| `align/bot-alignment.svg` | Lucide | Classe SVG: lucide-arrow-down-to-line |
| `align/center-align.svg` | Bootstrap Icons | Classe SVG: bi-text-center |
| `align/center-align_2.svg` | Lucide | Classe SVG: lucide-text-align-center |
| `align/curved_edge.svg` | Lucide | Classe SVG: lucide-square-round-corner |
| `align/inf_dir.svg` | Lucide | Classe SVG: lucide-square-round-corner |
| `align/inf_esq.svg` | Lucide | Classe SVG: lucide-square-round-corner |
| `align/italic.svg` | Leonardo Joordan Belisário Lima da Silva — GPL-3.0-only | Criação no Inkscape declarada pelo autor em 22/09/2026 |
| `align/justify.svg` | Bootstrap Icons | Classe SVG: bi-justify-left |
| `align/justify_2.svg` | Lucide | Classe SVG: lucide-text-align-justify |
| `align/left-align.svg` | Bootstrap Icons | Classe SVG: bi-text-left |
| `align/left-align_2.svg` | Lucide | Classe SVG: lucide-text-align-start |
| `align/line-space.svg` | Leonardo Joordan Belisário Lima da Silva — GPL-3.0-only | Criação no Inkscape declarada pelo autor em 22/09/2026 |
| `align/mid-alignment.svg` | Leonardo Joordan Belisário Lima da Silva — GPL-3.0-only | Criação no Inkscape declarada pelo autor em 22/09/2026 |
| `align/paragraph.svg` | Lucide | Classe SVG: lucide-pilcrow-right |
| `align/right-align.svg` | Bootstrap Icons | Classe SVG: bi-text-right |
| `align/right-align_2.svg` | Lucide | Classe SVG: lucide-text-align-end |
| `align/straight_edge.svg` | Leonardo Joordan Belisário Lima da Silva — GPL-3.0-only | Criação no Inkscape declarada pelo autor em 22/09/2026 |
| `align/sup_dir.svg` | Lucide | Classe SVG: lucide-square-round-corner |
| `align/sup_esq.svg` | Lucide | Classe SVG: lucide-square-round-corner |
| `align/top-alignment.svg` | Lucide | Classe SVG: lucide-arrow-up-to-line |
| `align/underline.svg` | Leonardo Joordan Belisário Lima da Silva — GPL-3.0-only | Criação no Inkscape declarada pelo autor em 22/09/2026 |
| `navigation/arrow_drop_down.svg` | Google Material (identificação técnica) | Declaração do autor + geometria/viewBox Material; nome original não registrado |
| `navigation/arrow_drop_up.svg` | Google Material (identificação técnica) | Declaração do autor + geometria/viewBox Material; nome original não registrado |
| `navigation/chevron-back.svg` | Lucide | Classe SVG: lucide-chevron-left |
| `navigation/chevron-down.svg` | Lucide | Classe SVG: lucide-chevron-down |
| `navigation/chevron-right.svg` | Lucide | Classe SVG: lucide-chevron-right |
| `navigation/chevron-up.svg` | Lucide | Classe SVG: lucide-chevron-up |
| `navigation/double-chevron-left.svg` | Lucide | Classe SVG: lucide-panel-right-open |
| `navigation/double-chevron-right.svg` | Lucide | Classe SVG: lucide-panel-left-open |
| `navigation/layer-child.svg` | Lucide | Classe SVG: lucide-corner-down-right |
| `navigation/left-arrow.svg` | Lucide | Classe SVG: lucide-arrow-left |
| `navigation/right-arrow.svg` | Lucide | Classe SVG: lucide-arrow-right |
| `objects/circle.svg` | Google Material (identificação técnica) | Declaração do autor + geometria/viewBox Material; nome original não registrado |
| `objects/image.svg` | Google Material (identificação técnica) | Declaração do autor + geometria/viewBox Material; nome original não registrado |
| `objects/line.svg` | Google Material (identificação técnica) | Declaração do autor + geometria/viewBox Material; nome original não registrado |
| `objects/shapes.svg` | Google Material (identificação técnica) | Declaração do autor + geometria/viewBox Material; nome original não registrado |
| `objects/signature.svg` | Google Material (identificação técnica) | Declaração do autor + geometria/viewBox Material; nome original não registrado |
| `objects/square.svg` | Google Material (identificação técnica) | Declaração do autor + geometria/viewBox Material; nome original não registrado |
| `objects/text.svg` | Google Material (identificação técnica) | Declaração do autor + geometria/viewBox Material; nome original não registrado |
| `state/eye-off.svg` | Lucide | Classe SVG: lucide-eye-off |
| `state/eye.svg` | Lucide | Classe SVG: lucide-eye |
| `state/guide.svg` | Leonardo Joordan Belisário Lima da Silva — GPL-3.0-only | Criação no Inkscape declarada pelo autor em 22/09/2026 |
| `state/h.guide.svg` | Leonardo Joordan Belisário Lima da Silva — GPL-3.0-only | Criação no Inkscape declarada pelo autor em 22/09/2026 |
| `state/l.guide.svg` | Google Material (identificação técnica) | Declaração do autor + geometria/viewBox Material; nome original não registrado |
| `state/lock.svg` | Google Material (identificação técnica) | Declaração do autor + geometria/viewBox Material; nome original não registrado |
| `state/opacity.svg` | Bootstrap Icons | Classe SVG: bi-transparency |
| `state/rotate.svg` | Google Material (identificação técnica) | Declaração do autor + geometria/viewBox Material; nome original não registrado |
| `state/settings.svg` | Lucide | Classe SVG: lucide-settings |
| `state/shield-ass.svg` | Bootstrap Icons | Classe SVG: bi-shield-shaded |
| `state/shield-full.svg` | Bootstrap Icons | Classe SVG: bi-shield-fill |
| `state/shield.svg` | Bootstrap Icons | Classe SVG: bi-shield |
| `state/unlock.svg` | Google Material (identificação técnica) | Declaração do autor + geometria/viewBox Material; nome original não registrado |
| `state/v.guide.svg` | Leonardo Joordan Belisário Lima da Silva — GPL-3.0-only | Criação no Inkscape declarada pelo autor em 22/09/2026 |

## Resultado da conferência dos SVGs

67 arquivos inventariados: 35 identificados como Lucide, 8 como Bootstrap,
13 como Google Material pela declaração e características técnicas, e
11 declarados como criação própria no Inkscape. Não resta origem individual
pendente para os SVGs atuais. A entrega dos avisos nos pacotes e a conferência
de modificações são checkpoints da Etapa 5.

## Ícones extraídos das barras flutuantes — 11/10/2026

Os nove recursos abaixo foram extraídos das geometrias SVG que já estavam
definidas no código próprio do editor. Os desenhos foram produzidos no projeto
com auxílio do Codex e permanecem sob GPL-3.0-only; não foram baixados de uma
coleção externa. Preservam viewBox, traçado e espessura de 1,7 das versões
anteriores. A cor é aplicada pelo renderizador de ícones conforme o tema.

- `actions/outline.svg`
- `actions/connect.svg`
- `actions/cancel.svg`
- `actions/confirm.svg`
- `actions/merge-cells.svg`
- `actions/split-cells.svg`
- `align/mixed-align.svg`
- `navigation/collapse.svg`
- `navigation/expand.svg`

Este registro complementa o inventário histórico de 22/09/2026 acima.

## Marca do aplicativo — registro de procedência

Declaração de Leonardo Joordan Belisário Lima da Silva, registrada em 22/09/2026:

- Imagem-base gerada com o ChatGPT.
- Edição posterior no Adobe Photoshop pelo autor: ajuste do arredondamento das
  bordas e inclusão da constelação no céu ao fundo.
- Arquivos abrangidos: `assets/icons/fornax-forge.ico` e
  `assets/icons/fornax-forge_*.png`.

- Data/hora de geração informada pelo autor: **13 de setembro, às 01:33**.
  O ano é entendido como 2026 pelo contexto do desenvolvimento; não foi
  explicitado nessa declaração. O fuso horário não foi informado.
- O PSD não foi salvo. O Photoshop foi utilizado para os ajustes descritos e
  a exportação dos PNGs em diversos tamanhos. Não se afirmou existir um
  arquivo editável, prompt ou imagem original separado dos arquivos registrados
  em 22/09/2026.
- A declaração e os arquivos finais disponíveis são as evidências deste
  inventário. Não equivalem a uma verificação independente da geração.

### Termos consultados

[Termos de Uso da OpenAI para fora do EEE, Suíça e Reino Unido](https://openai.com/policies/row-terms-of-use/),
com vigência indicada em 01/01/2026, consultados em 22/09/2026. Na seção
“Content”, os termos atribuem ao usuário, na relação com a OpenAI e na medida
permitida pela lei, os direitos da OpenAI sobre o conteúdo gerado. Também
ressalvam que resultados podem não ser exclusivos e que direitos de terceiros
continuam relevantes. Não há nessa condição uma exigência de preservar PSD.

O registro identifica a geração por IA e as intervenções humanas declaradas.
Não afirma exclusividade autoral sobre toda a imagem nem registro da marca.
A política de identificação do projeto está em `TRADEMARKS.md`.

### Arquivos finais preservados

Os hashes abaixo identificam os arquivos conferidos em 22/09/2026; não
comprovam por si só autoria ou data de geração.

| Arquivo | SHA-256 |
|---|---|
| `assets/icons/fornax-forge.ico` | `24f222a39ecc85816856114c6a994199c381dbd97d6c0e0532a847ac1878a92f` |
| `assets/icons/fornax-forge_1024.png` | `39cd360bfa5b5196006ffd22bfaf09a1d632f64bf7f57c3dc531ea4ba654e66a` |
| `assets/icons/fornax-forge_128.png` | `36cdd3c417794cc80fcb608f46db54df2722b02049bec153d3811a677fbfb6c6` |
| `assets/icons/fornax-forge_256.png` | `990174ed4ae7089fc42887e36d4b3b1b154d3ecdf83a5875aaceaad182393a60` |
| `assets/icons/fornax-forge_32.png` | `c8827fb2f62c97220663453f82a826c0a726b5b4b09eee1631c57f7867597435` |
| `assets/icons/fornax-forge_48.png` | `d919387fe802fe9d906b1dbb8399949238c23dac10e9dbf57faa3786f00938bf` |
| `assets/icons/fornax-forge_512.png` | `5d7f3a3e96f2af07c7ac19fcaefc6bbf2e05d47ed2d23fb9e7a97d03adbaf992` |
| `assets/icons/fornax-forge_64.png` | `c3e3fc385f21d9677991225aa4e209ea9396d9796f6ae94fee7b18880eb40324` |

## Revisão atual da marca — 11/10/2026

O autor informou a atualização visual do ícone e forneceu o SVG e o ICNS,
além de substituir o ICO e os PNGs nos mesmos caminhos. Os arquivos fornecidos
foram mantidos sem alteração. A declaração de origem de 22/09/2026 e seus
hashes acima são o histórico da versão anterior; este registro não presume
que as etapas de edição dessa declaração também descrevam a revisão nova.

Uso na distribuição: PNGs para a interface/AppImage e alternativas Linux,
ICO para Windows, ICNS para macOS e SVG para o ícone escalável Linux. Os
blocos PNG de 128, 256 e 512 px do ICNS foram conferidos contra as exportações
PNG correspondentes. O ICNS fornecido contém tamanhos até 512 px.

| Arquivo | SHA-256 da revisão atual |
|---|---|
| `assets/icons/fornax-forge.icns` | `c333c7f1fa0195f32019bb1a36705b0b0f9a6f3e0338e5fd55cb215d6b7a57dd` |
| `assets/icons/fornax-forge.ico` | `647166b866deb282512784187a232dc59280361ca4b7ba7dfacf9dca8fff7fd2` |
| `assets/icons/fornax-forge.svg` | `95a87d11ca5f15cc8af6f50debfe0429c29a2ce32dd32ef4a42fbcfc9374c342` |
| `assets/icons/fornax-forge_1024.png` | `5214c6c0ec934cd38ae3ddda9c4e5cdb163db781e969a59223a27e2a7b38dc4c` |
| `assets/icons/fornax-forge_128.png` | `4129ed948a68067132f2a4a6ed3fb570207cf74a1f12f55e7a3d4536b9a8ee56` |
| `assets/icons/fornax-forge_256.png` | `c2758d6aa4f48c4dc6b002168ce45a5f573626d4de8e3db1aa5bee00a1b17d56` |
| `assets/icons/fornax-forge_32.png` | `3b838bf90ccd4fb91226f4468351bb026a58fcae802335e833256f975c6e0a63` |
| `assets/icons/fornax-forge_48.png` | `30948ccbbc3b09d71b7ee4c149dd20818086b9f50493a94c30ed0d0ea1f0f598` |
| `assets/icons/fornax-forge_512.png` | `0acf03f035a283c943a8ff63e961fad92b1c63e9f272c79385bd7b3196401e1d` |
| `assets/icons/fornax-forge_64.png` | `d521a2aaa39c70310246b2d0844f9b013576729eaebb34daa70837869091f72f` |

O hash do ICNS acima é o do arquivo fornecido nesta revisão; ele foi
substituído em 08/12/2026 (seção seguinte).

## Ícone do macOS derivado do SVG — 08/12/2026

A pedido do autor, o ícone ficou com o tamanho dos outros ícones do Dock: o
fornecido ocupava a tela inteira, e no macOS o desenho deve caber na grade da
Apple (824 de 1024 px, cantos contínuos e sombra). `tools/generate_macos_icon.py`
rasteriza o SVG do autor sem alterar o desenho, recorta-o na superelipse, refaz
a borda do SVG no novo contorno e acrescenta a sombra. O ICNS fornecido foi
substituído pelo gerado, que tem todos os tamanhos de 16 a 1024 px, inclusive
os Retina. ICO, SVG e PNGs não mudaram. Detalhes em [MACOS.md](MACOS.md).

| Arquivo | SHA-256 |
|---|---|
| `assets/icons/fornax-forge.icns` | `fc21b70538bc70f522cebf22cf4fa120a6bd3296bc3d52f5e00ad25b3a9a152e` |
| `assets/icons/fornax-forge-macos_1024.png` | `4c427caa3516defc6fa17559daed76ba2424efa4f08ff4e3dae765b2c05debea` |

## Como encerrar uma pendência

Para recurso criado por Leonardo Joordan Belisário Lima da Silva, registrar uma declaração simples com data aproximada e confirmar que não contém partes copiadas de outro conjunto sem autorização.

Para recurso obtido ou adaptado de terceiros, registrar:

1. autor ou fornecedor;
2. URL da página original ou comprovante preservado;
3. nome e versão da licença vigente quando o recurso foi obtido;
4. alterações realizadas;
5. texto de licença e atribuição exigida no pacote.

O bloqueio anterior que tratava todos os SVGs como Flaticon foi substituído
por este inventário atualizado, com base na declaração do autor e nos arquivos
atuais. O histórico Git e pacotes antigos podem conter versões anteriores;
não devem ser apresentados como se já contivessem apenas estes recursos.

Se a origem não puder ser comprovada, substituir somente o arquivo pendente por um recurso próprio ou de licença conhecida antes da publicação. Sem uma dessas evidências, o recurso permanece fora do conjunto considerado pronto para distribuição.
