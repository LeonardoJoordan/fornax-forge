## O que é

Ao abrir o FORNAX, assistentes e automações executados na sua conta de
usuário já podem operar o programa por um canal local. Você escolhe se
quer usar um assistente. O FORNAX não inicia um assistente por conta própria.

## Para que serve

Você pode pedir a um assistente que escolha um modelo, preencha a tabela,
configure a saída e gere o material. Também pode acompanhar o resultado na
própria janela. A linha de comando e o servidor MCP permitem criar e alterar
modelos e gerar materiais a partir de arquivos mesmo com a janela fechada.

## Como usar

1. Abra o FORNAX. O registro de processamento indica se o canal está ativo.
2. Peça a tarefa ao assistente configurado neste computador.
3. Acompanhe as mudanças na tela. Fechar o FORNAX encerra o canal local.

## Exemplo de uso

Com um modelo de certificado aberto, peça ao assistente: "coloque na tabela
os alunos desta lista e gere os certificados em PDF agrupado na pasta
Documentos". Ele preenche a tabela, escolhe o formato e a pasta e inicia a
geração. O progresso aparece na barra e no registro, como numa geração
feita por você.

## Dica de uso

Programas executados na sua conta podem consultar a tabela e capturar a
janela sem uma autorização por aplicativo. Antes de usar um assistente com
dados pessoais, confira se ele envia informações a um serviço externo.

Para que a IA ajude sem ver os dados, marque **Configurações → Esconder a
tabela dos assistentes de IA**. Ela passa a ver só os nomes das colunas, a
quantidade de linhas e o tamanho dos textos, e as prévias dela saem com letras
trocadas e sem fotos. O material gerado sai normal.

## Particularidades e limites

- A comunicação é local: nada passa pela internet nem pela rede. Só os
  programas da sua própria conta de usuário conseguem se conectar.
- Os dados da tabela continuam **só na memória**, como sempre. O assistente
  pode ler e preencher a tabela aberta, mas o FORNAX não grava esses dados
  em disco.
- Esconder a tabela vale para o que a IA pede ao FORNAX. Se ela tiver acesso
  aos arquivos do computador, ainda pode abrir a planilha original ou os
  arquivos gerados.
- Avisos que normalmente pedem confirmação, como gerar mais de 2.000 itens
  ou exportar imagens de um modelo com links, só seguem quando o assistente
  confirma de forma explícita.
- Um modelo protegido continua exigindo a senha para ser desbloqueado.
- Só uma janela do FORNAX por vez pode atender ao controle por IA.

## Veja também

- [Conferir antes de gerar](help:UI-21).
- [Barra superior do editor](help:UI-02).
- [Campos numéricos: digitar, arrastar e Shift](help:UI-19).
