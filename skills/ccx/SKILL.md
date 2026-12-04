---
name: ccx
description: >-
  CCX: contas Claude/Codex, limites, margens e despacho de agentes em perfis isolados.
  ALWAYS invoke ANTES de invocar outro agente, executor, raia ou revisor, e ao operar
  contas ou limites pelo CCX. Ler a skill não autoriza delegação não solicitada.
---

# CCX para agentes

Antes de invocar outro agente, leia esta skill e confira o estado necessário ao
despacho. Ela define **como executar uma delegação já autorizada**, não quando
inventar uma delegação. Proibições de recursão ou de ferramentas da sessão prevalecem.

## 1. Localizar e escolher o caminho

O instalador grava `installation.json` ao lado desta skill, com `repo` e `cli`.
Leia esse arquivo para localizar o CCX; não adivinhe caminhos pessoais. Sem ele,
use o clone explicitamente informado pelo usuário ou `CCX_REPO`. Se não localizar,
informe a ausência. Não instale nem cadastre contas para resolver isso por conta própria.

Se existir `references/local.md` nesta instalação, leia também: contém somente
as preferências do operador. Essa referência é opcional e não faz parte do pacote público.

Nos exemplos abaixo, execute a partir da pasta do CCX; `--cwd` é a pasta do trabalho.

```powershell
python ccx-fleet.py status --json
python ccx-fleet.py service status
```

- **Frota pronta:** selecione o provedor/modelo pedido e despache pela frota.
- **Frota sem contas/perfis autenticados:** não envie uma tarefa que ficará na fila
  indefinidamente. Informe o login pendente. Não reative a rotação global como fallback.
- **Executor nativo da plataforma:** ferramentas de subagente da IDE não passam
  automaticamente pelo CCX e não oferecem escolha de conta por esta skill. Não
  prometa isolamento de contas que o executor não implementa.
- **Cross-plan/review e outros protocolos próprios:** preserve o runner oficial,
  as guardas de recursão, modelo/esforço e teto de rodadas. Ler esta skill não
  permite substituí-los por um `fleet run` que perca seus contratos.

## 2. Despachar

Seleção automática é o padrão: não escolha conta só pelo percentual usado.

```powershell
python ccx-fleet.py run claude --prompt-file tarefa.md --cwd C:\work\app --request-id revisao-123 --timeout 900
```

Quando o usuário pedir **a conta X**, use o ID cadastrado e `--cell`:

```powershell
python ccx-fleet.py run claude --cell ID_DA_CONTA --prompt-file tarefa.md --cwd C:\work\app --request-id revisao-123 --timeout 900
```

O cadastro gera um ID interno e guarda o nome escolhido como label. Consulte
`status --json`: `id` é o identificador para comandos, `display_name` é editável.
Alterar o label preserva login, perfis, tarefas e o ID.

`--cell` restringe esta tarefa à conta indicada. Não muda o login global e não faz
fallback para outra conta se ela estiver indisponível. Confira antes se o ID existe,
o provedor é compatível, há perfil autenticado e a medição é recente. A mesma chave
`--request-id` só pode ser reutilizada para conteúdo e opções idênticos.

Permissão: sem `--permission`, vale o `defaults.json` da instalação (raiz do
estado, `~/.ccx/fleet/defaults.json`), que o operador pode ter definido como acesso
total; confira em `references/local.md`. Sem o arquivo, o padrão público é leitura:
Claude recebe Read/Glob/Grep, sem Bash; Codex usa sandbox read-only, e
`--permission write` libera alterações quando a tarefa as autorizar. Valor explícito
sempre vence o padrão. Não mude modelo, esforço, permissão ou provedor para
contornar uma recusa.

`run` inicia o serviço antes de enfileirar. `submit` só enfileira. Timeout do cliente
**não cancela** a execução: guarde o ID e consulte/espere/cancele explicitamente.
Se o orquestrador precisa cancelar ao atingir o prazo, use o exemplo executável
`examples/dispatch-agent.py` e confira o encerramento, sem disparar outro executor
enquanto houver dúvida sobre o primeiro.

Comandos completos e códigos de saída: [references/commands.md](references/commands.md).

## 3. Como funciona por dentro

Uma **célula** é uma conta/pool de limites. Um **worker** é um perfil OAuth
independente, com um agente por vez. Vários workers da mesma conta compartilham cota.
Ilimitado significa ausência de teto numérico global/por conta, não infinitas
credenciais, memória, cota ou processos no mesmo perfil.

Fila, escolha de conta e ticket são atômicos em SQLite. Cada runner é
independente do painel e do serviço. Fechar a UI preserva execução; parar o serviço
impede novos despachos e deixa runners vivos concluírem. Não há transferência
automática de uma tarefa em andamento para outra conta.

Não existe custo por tarefa. Uma conta recebe trabalho enquanto todas as janelas
que valem para o job (5 h, semanal e a do modelo) estão abaixo de 100% menos a
margem (padrão 10%); a margem absorve o trabalho que passa. Vence a mais folgada:
folga é o limite menos o uso na janela mais apertada, em pontos da própria conta.
Até 5 pontos de diferença é empate, e vence a que reseta primeiro. Todas no limite:
a tarefa espera na fila com `limit_reached` e sai na medição seguinte com folga.
Planos (Claude Pro, Max 5, Max 20; Codex Plus e Pro) não mudam a escolha.

Limites, frescor, folga e falhas: [references/internals.md](references/internals.md).

## 4. Estratégia de escolha

- Deixe o escalonador escolher: ele já usa a conta mais folgada, inclusive em
  trabalho longo. Não há estimativa de tarefa a informar.
- Não passe `--cost`: foi removido. Chamador antigo é aceito, ignorado e avisado.
- Restrinja com `--cell` para pedido explícito, canário ou configuração específica
  daquela conta. Não fixe um slot global para simular afinidade por tarefa.
- Escritas concorrentes exigem pastas/worktrees independentes. Na mesma pasta ou
  pastas sobrepostas, o CCX serializa quando houver tarefa exclusiva: todo escritor,
  salvo `exclusive_writes: false` no `defaults.json`. `--exclusive` pede a trava.
- Se a cota for desconhecida, vencida, bloqueada ou o login falhar, diagnostique;
  nunca interprete isso como 0% usado nem repita o prompt cegamente.

Exemplos de decisão e transição do legado: [references/strategies.md](references/strategies.md).

## Invariantes

Não copie tokens entre perfis, não renove grants globais por scripts improvisados,
não abra perfil gerenciado fora do CCX e não edite SQLite/arquivos de autenticação
manualmente. Use o CLI para mudanças. Nunca coloque token, e-mail real, prompt
privado ou dados de contas em logs públicos, issues, screenshots ou commits.

`ccx.py stats` e `ccx-fleet.py status` consultam a frota em formato compacto.
`--details` inclui diagnóstico; `--refresh` mede perfis ociosos; `--json` é para
integrações. Rotação global (`auto`, `switch`, `hook`) está aposentada.
