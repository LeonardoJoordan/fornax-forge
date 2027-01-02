# Privacidade e armazenamento local do FORNAX Forge

**O FORNAX Forge não coleta nem envia dados a ninguém, e não armazena os dados da tabela.**

- **Não armazena:** os dados da tabela ficam só na memória, enquanto você trabalha. Eles somem ao trocar de modelo ou fechar o programa.
- **Não coleta nem envia:** o programa funciona sem internet. Não tem conta de usuário, telemetria, nuvem nem atualização automática. Em Ajuda > Suporte e sugestões, ele só deixa o e-mail pronto; quem decide enviar é você.

No seu computador ficam os modelos, as configurações e os materiais que você gera. Esses arquivos podem conter dados pessoais ou institucionais. A tabela abaixo mostra onde está cada um.

Se você escolher usar um assistente de IA para ajudar no trabalho, leia também [Se você usa um assistente de IA](#se-você-usa-um-assistente-de-ia).

## O que fica no seu computador

| Conteúdo | Local | Permanência |
|---|---|---|
| Biblioteca de modelos `.fornax` | Pasta de dados do FORNAX, em `models/` | Até o usuário excluir o modelo |
| Configurações da interface | Armazenamento de configurações do sistema operacional | Até redefinição ou desinstalação com remoção de dados |
| Folhas de etiquetas salvas | Pasta de dados do FORNAX, em `label_sheets.json` | Até o usuário excluir a folha; só o nome e as medidas dela |
| Pasta de imagens variáveis | Configuração local do modelo/computador | O FORNAX guarda a referência à pasta, não incorpora essas imagens ao modelo |
| Backups e recuperação de edição | Ao lado do modelo correspondente | Substituídos ou removidos pelo fluxo de salvamento/recuperação |
| Miniaturas e proxies de modelos legados | `.render_cache` dentro da antiga pasta do modelo | Cache reconstruível; modelos `.fornax` protegidos não usam esse cache em disco |
| Logs operacionais | Pasta de dados do FORNAX, em `logs/` | Rotação automática: arquivo atual e até três versões de 1 MiB |
| Logs históricos do Projeto ComSoc | Pasta de dados do FORNAX, em `legacy_logs/ProjetoComSoc/` | Até o usuário excluir o histórico |
| Arquivos temporários do FORNAX | Pasta de dados do FORNAX, em `temporary/`; se ela não estiver disponível, pasta temporária do sistema com nome exclusivo do aplicativo e usuário | Removidos ao concluir a operação e novamente na próxima inicialização após falha |
| PNGs e PDFs gerados | Pasta escolhida pelo usuário, dentro da pasta de cada forja | Até o usuário removê-los |
| PDF editável | Arquivo escolhido pelo usuário | Até o usuário removê-lo |

Locais padrão da pasta de dados:

- Linux: `$XDG_DATA_HOME/com.leobelisario.FornaxForge` ou `~/.local/share/com.leobelisario.FornaxForge`.
- Windows: `%APPDATA%\FornaxForge`.
- macOS: `~/Library/Application Support/com.leobelisario.FornaxForge`.

## Modelos protegidos e assinaturas

Um modelo pode ser público, proteger apenas as assinaturas ou proteger todo o conteúdo. A senha não é salva nas configurações nem nos logs. Durante um desbloqueio autorizado, chaves e conteúdo descriptografado permanecem em memória pelo período da sessão. O aplicativo reduz e limpa essas referências quando a sessão é bloqueada ou encerrada, mas nenhum programa de usuário pode garantir apagamento físico imediato de RAM ou swap.

Backups e arquivos de recuperação seguem o modo de proteção do modelo. Exportações finais em PNG ou PDF são documentos de saída deliberadamente legíveis e não herdam a criptografia do modelo. O PDF editável nunca leva as assinaturas: nele, cada imagem é um objeto separado, fácil de copiar.

## Logs e falhas

O painel pode mostrar detalhes úteis durante a sessão. A versão persistida do log remove caminhos absolutos, nomes dos arquivos gerados e detalhes multilinha. O registro de falha guarda o tipo da exceção e as posições técnicas usando apenas o nome de cada arquivo de código; não grava valores da exceção nem linhas de conteúdo.

O relatório de falha é gravado e enviado ao disco antes de aparecer a caixa de erro. Se a pasta principal estiver indisponível, o FORNAX tenta um destino persistente alternativo, independente da migração: no Linux, `$XDG_STATE_HOME/com.leobelisario.FornaxForge/logs` ou `~/.local/state/com.leobelisario.FornaxForge/logs`; no Windows, `%LOCALAPPDATA%\FornaxForge\diagnostics` (com `%APPDATA%` como alternativa); no macOS, `~/Library/Logs/com.leobelisario.FornaxForge`. A caixa informa o caminho realmente utilizado. Se ambos os destinos falharem, ela informa que o relatório não foi salvo e mantém os detalhes disponíveis para cópia. O destino alternativo não participa da limpeza de arquivos temporários e também usa rotação de logs.

O `sessoes.log` guarda a data, a versão do FORNAX e do sistema, e se cada sessão foi fechada ou caiu. O `queda_nativa.log` guarda as pilhas de falhas do Qt ou do sistema: nomes de arquivos e funções do programa e a pasta de instalação. Nenhum dos dois guarda o que foi digitado, nomes de modelos ou de arquivos gerados.

Instalações nativas/AppImage e Flatpak podem ter pastas de dados distintas. No Flatpak Linux, a pasta padrão de logs é `~/.var/app/com.leobelisario.FornaxForge/data/com.leobelisario.FornaxForge/logs/`. Para localizar um relatório, use o caminho indicado na caixa de erro da instalação em execução.

Ao usar a ação de limpar o log, o FORNAX limpa o painel e também os arquivos rotacionados do log operacional. O log de falhas é independente para preservar diagnóstico de encerramentos inesperados.

A migração do Projeto ComSoc guarda os logs antigos em `legacy_logs/ProjetoComSoc/`, separados dos registros atuais em `logs/`. Instalações que já copiaram esse histórico para a pasta de logs ativos são corrigidas na próxima execução: a cópia antiga é arquivada e somente o conteúdo que corresponde exatamente a ela é retirado do início dos arquivos ativos. Registros novos do FORNAX e arquivos cuja origem não pode ser confirmada são preservados. Os arquivos na pasta original do Projeto ComSoc também permanecem intactos.

## Arquivos temporários e encerramento inesperado

Importação, exportação e geração intermediária usam uma pasta temporária exclusiva do FORNAX com acesso restrito ao usuário no Linux e macOS. Operações normais removem seu próprio espaço ao terminar. Se o processo for encerrado abruptamente, a próxima instância principal remove o conteúdo remanescente dessa pasta.

A limpeza se limita à área temporária pertencente ao FORNAX. Modelos, backups, recuperações, arquivos gerados e outras pastas do usuário não são removidos por essa rotina. O programa não afirma realizar apagamento seguro dos blocos físicos do disco.

## Se você usa um assistente de IA

**Este aviso vale só para quem escolhe trabalhar com um assistente de IA.** Sem
ele, nada muda: o FORNAX não inicia nem procura nenhum.

O assistente é outro programa, separado do FORNAX. Para ajudar, ele lê o que está
no projeto, inclusive os dados da tabela e imagens da tela, e pode enviar isso
ao serviço de IA que o opera. O uso desses dados depende do assistente
escolhido, e não do FORNAX, que continua sem armazenar a tabela e sem enviar
nada. Antes de trabalhar com dados pessoais, confira as regras desse serviço.
Numa instituição, cabe a ela decidir se usa um assistente e qual.

Como a ligação funciona: a linha de comando e o servidor MCP (`mcp`) só
executam o que um programa do próprio computador pede, e não abrem portas de
rede. Enquanto a janela principal está aberta, o FORNAX disponibiliza
automaticamente um canal local restrito à conta do usuário (soquete em
`$XDG_RUNTIME_DIR` no Linux, *named pipe* no Windows). Outros programas
executados nessa conta podem enviar comandos sem autorização individual,
mesmo que a opção de controle estivesse desmarcada em uma versão anterior.

Esse canal permite ler e preencher a tabela aberta, sempre em memória. Detalhes:
`docs/CONTROLE_POR_IA.md`.

## Responsabilidade do usuário e da instituição

O acesso aos dados segue as permissões da conta do sistema operacional. A instituição deve controlar acesso ao computador, às pastas de saída, aos backups e às senhas utilizadas. Ao compartilhar um modelo ou documento final, o usuário deve conferir quais assinaturas e dados foram incluídos.
