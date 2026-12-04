# Frota por células

## O que muda

Cada célula representa uma conta e seu pool de limites. Cada worker tem uma home
OAuth própria e aceita um CLI por vez. A fila escolhe a conta antes de iniciar o
agente, numa transação atômica em SQLite. O serviço, os runners e o
painel são processos separados. Fechar o painel ou o cliente de espera preserva
as tarefas. Parar o serviço interrompe novos despachos; runners vivos concluem.

Esta é a interface principal. Sessões abertas no VS Code e comandos antigos
continuam fora da frota. Para distribuir trabalho, despache pelo `ccx-fleet.py`.
Nenhum wrapper no PATH, hook global ou tarefa automática de logon foi instalado.

## Começar no Windows

Abra `ccx-panel.cmd` com dois cliques. Cadastre a conta, selecione a linha, faça
login e inicie o serviço. O CLI oferece o mesmo fluxo:

O cadastro pede apenas **nome, provedor e plano**. O nome é um label; o ID interno
é único e gerado automaticamente. Em **Editar conta**, altere o nome e/ou plano
sem trocar o ID, login, perfis ou vínculos de tarefas. Nos comandos abaixo,
substitua `ID_DA_CONTA` pelo ID impresso no cadastro ou no status. Peso por sessão vem do plano
e a margem começa em 10%. Esses parâmetros são internos
no painel. Alterar o plano recalcula o peso por sessão; editar só o nome preserva
o peso atual. Não há teto numérico de
agentes, global ou por conta; cota, perfis autenticados disponíveis e exclusão de
escrita na mesma pasta continuam governando o despacho.

No Windows, o ícone CCX fica na bandeja (pode aparecer no grupo de ícones ocultos).
Clique para mostrar/ocultar o painel. Botão direito oferece **Abrir painel**,
**Ocultar painel** e **Sair da bandeja (agentes continuam)**. O X da janela apenas
oculta o painel. Abrir o launcher novamente traz a mesma janela, sem duplicar o
ícone. Sair da bandeja encerra só a interface; serviço e tarefas continuam vivos.
Após reiniciar o Windows, abra o launcher novamente. Não foi instalado autostart.
Se o Explorer não disponibilizar a bandeja, o painel mantém fechamento normal.

```powershell
python ccx-fleet.py cell add pessoal claude --plan pro
python ccx-fleet.py cell add equipe claude --plan max5
python ccx-fleet.py cell add principal claude --plan max20
python ccx-fleet.py cell login ID_DA_CONTA
python ccx-fleet.py cell login ID_DA_CONTA
python ccx-fleet.py cell login ID_DA_CONTA
python ccx-fleet.py service start
python ccx-fleet.py status
```

Cada cadastro cria **um** worker. Para usar dois agentes simultâneos na mesma conta,
adicione e autentique outro worker. Não há campo para limitar agentes: cada perfil
continua exclusivo de uma execução por vez.

```powershell
python ccx-fleet.py worker add ID_DA_CONTA
python ccx-fleet.py cell login ID_DA_CONTA --worker ID_DO_WORKER
python ccx-fleet.py cell configure ID_DA_CONTA --plan max20
python ccx-fleet.py cell pause ID_DA_CONTA
python ccx-fleet.py cell resume ID_DA_CONTA
```

O login usa o CLI oficial com home dedicada. Não copie tokens dos arquivos globais.
Login adicional na mesma conta depende da coexistência de grants permitida pelo
provedor. Antes de ampliar workers, valide que os demais perfis e a sessão global
continuam autenticados. Esse canário exige login humano e não foi substituído por
testes sintéticos. Conta Codex: `cell add "Nome visível" codex --plan custom --weight 1`;
o comando imprime o ID para o login e o despacho. Os presets do Codex são
`--plan plus` (x1, padrão) e `--plan pro` (x5). Pro x20 fica fora do catálogo desta
versão. O CLI permite custom com peso explícito, sem inferir assinatura de uso zero.
Conta ChatGPT no plano free (`chatgpt_plan_type` do id_token) não roda Codex, mas o
endpoint de uso responde 0,0%, o que a faria parecer a mais livre da frota. O perfil fica
bloqueado como login pendente, com o motivo `plan_sem_codex` na conta, e nunca entra no
despacho; o login com essa conta também falha com o mesmo motivo. Entre com uma conta paga.

## Remover uma conta

Selecione a conta e use **Remover conta**. A confirmação explica que cadastro e
perfis locais, incluindo seus logins, serão apagados. O histórico e os resultados
das tarefas ficam preservados com a indicação de conta removida. Equivalente no CLI:
`python ccx-fleet.py cell remove ID_DA_CONTA --yes`.

Login, perfil bloqueado/ocupado, execução ainda viva ou tarefa na fila com afinidade
explícita impedem a remoção. Finalize ou cancele essas tarefas antes. A operação não
cancela assinatura nem revoga tokens remotamente. Se o Windows impedir a limpeza
de um arquivo, o CCX informa remoção parcial e registra `cell_profile_cleanup_failed`;
o campo `entity` do evento identifica cada diretório residual relativo à pasta
privada da frota. Todos os perfis são tentados. Perfil já ausente não bloqueia a
remoção; marcador de posse ausente/corrompido preserva os arquivos e registra a
limpeza pendente. Perfil redirecionado para outro caminho é recusado.

## Enviar e acompanhar

```powershell
python ccx-fleet.py submit claude --prompt-file .\tarefa.md --cwd C:\projetos\app --title "Revisar testes"
python ccx-fleet.py run claude --prompt-file .\tarefa.md --cwd C:\projetos\app --permission write --model claude-opus-5-5 --effort high
python ccx-fleet.py wait ID_DA_TAREFA --timeout 600
python ccx-fleet.py cancel ID_DA_TAREFA
python ccx-fleet.py status --json
python ccx-fleet.py service status
python ccx-fleet.py service stop
```

Sem `--prompt-file`, lê stdin. `submit` apenas enfileira; `run` inicia o serviço e
espera. `wait --timeout` retorna 124 e deixa a tarefa viva. `cancel` solicita o
encerramento, que só é confirmado após a morte do runner. Estado ambíguo recebe
`needs_attention`, sem repetir prompt automaticamente. Resultados privados em
`~/.ccx/fleet/jobs/<id>/result.json`, com `diagnostics` (motivo, regras de falha e
os últimos 20 eventos sem conteúdo). `--request-id` deduplica submissões iguais;
reutilizar a chave com outro conteúdo é recusado.

Permissão padrão `read-only`: Claude só recebe Read/Glob/Grep em plan mode; Codex
usa sandbox read-only. `write` usa acceptEdits no Claude e workspace-write no Codex.
Não concede bypass. Uma ferramenta que exija aprovação não disponível pode falhar.
Home de autenticação isolada não é isolamento de filesystem. Diretórios iguais,
pais e filhos não recebem trabalhos concorrentes se um deles for exclusivo; por
padrão, toda tarefa `write` é exclusiva. Leitores podem coexistir. Use worktrees
previamente criadas para branches paralelas.

Padrões da instalação: `defaults.json` na raiz do estado (`~/.ccx/fleet/`) troca o
que vale quando o chamador omite a opção. Valor explícito sempre vence.

| Chave | Efeito |
|---|---|
| `permission` | `read-only` ou `write` para quem não passa `--permission` |
| `cli_mode` | por provedor, o modo das tarefas `write` sem `--cli-mode` (ex.: Claude `bypassPermissions`, Codex `danger-full-access`) |
| `exclusive_writes` | `false`: tarefa `write` não trava a pasta; `--exclusive` pede a trava por tarefa |
| `link_skills` | liga cada pasta de `~/.claude/skills` (ou `skills_source`) no `skills/` do perfil Claude antes de cada tarefa; o CLI do Claude só lê skills de `CLAUDE_CONFIG_DIR` |
| `profile_note` | texto anexado ao CLAUDE.md/AGENTS.md do perfil, regravado a cada tarefa |

Chaves iniciadas por `_` são comentário. Sem o arquivo vale o padrão público acima;
chave desconhecida ou valor inválido recusa o envio (`invalid_defaults`), para um
erro de digitação não virar o comportamento oposto em silêncio.

Integração executável para orquestradores:

```powershell
python examples\dispatch-agent.py --provider claude --work-id revisao-123 --cwd C:\projetos\app --prompt-file .\tarefa.md --model claude-opus-5-5 --permission read-only --timeout 1800
```

Esse exemplo preserva as guardas de recursão e cancela explicitamente ao exceder o
prazo, aguardando confirmação. Integrações podem usar `fleet.client.execute` para preservar schema, permissões,
ferramentas e guardas do seu protocolo. A skill fornece um transporte opcional;
runners precisam integrá-lo explicitamente. Não há interceptação automática da IDE.

## Como a conta é escolhida

Não existe custo por tarefa nem reserva por job. Cada conta tem um **limite de
admissão** de 100% menos a margem (padrão 10%, ou seja, 90%). Os últimos 10%
existem para absorver o trabalho que passa: a frota não estima quanto uma tarefa
vai gastar.

1. **Admissão.** A conta recebe tarefa enquanto todas as janelas que valem para o
   job (sessão de 5 h, semanal e, quando houver, a do modelo) estão abaixo do
   limite. Conta abaixo do limite, com perfil livre, é usada. Continuam valendo:
   medição desconhecida, com mais de 600 s ou com reset vencido pede nova leitura;
   conta pausada ou sem login fica fora; valem a afinidade `--cell`, o provedor e
   a exclusão por pasta.
2. **Folga.** `folga = (100 - margem) - uso` na janela mais apertada que vale para
   o job, em pontos percentuais da própria conta. O peso do plano não entra.
3. **Escolha.** Vence a conta mais folgada. Contas a até **5 pontos** da mais
   folgada contam como empate, e vence a que reseta primeiro (reset da janela que
   limita; reset não informado conta como o mais distante). Persistindo o empate,
   vence a que recebeu tarefa há mais tempo.
4. **Todas no limite.** A tarefa fica na fila com o motivo `limit_reached`. O
   serviço continua medindo as contas compatíveis a cada 240 s e despacha assim
   que uma leitura mostrar folga.

Exemplo com margem 10%: uma Pro com 10% na sessão e 20% na semana tem folga 70; uma
Max 20 com 50% na sessão tem folga 40; a Pro vence. Uma conta com 46% (folga 44,
reset em 3 h) e outra com 50% (folga 40, reset em 50 min) empatam; vence a segunda.

`--cost` (CLI) e `cost=` (API) foram removidos. Chamadores antigos continuam
funcionando: o valor é aceito, ignorado e gera um aviso curto. O schema 6 mantém a
coluna `jobs.cost` com o histórico (0 nas tarefas novas) e esvazia a tabela de
reservas, que fica só para runners ainda em código anterior. Um `--request-id`
aceito antes continua reconhecido, com ou sem o custo antigo.

Não há limite de agentes: o serviço despacha enquanto existirem perfis livres e
contas abaixo do limite. Os antigos tetos de 8 globais e por conta foram removidos;
o schema 3 mantém as colunas legadas `max_active` com valor 0, sem usá-las.

O coletor usa GET de limites: 180 segundos em célula ativa, 240 em ociosa com fila
compatível ou em erro. Sem fila nem tarefa ativa, contas autenticadas e não
pausadas são medidas a cada 15 minutos para acompanhar consumo externo à frota,
inclusive pela IDE. A coleta depende do serviço ligado, mesmo com painel fechado,
e respeita backoff de erro; falha de rede/provedor pode atrasar a atualização.
Snapshot pode admitir por até 600 segundos. Reset vencido exige nova leitura.
Reset nulo com uso conhecido é janela sem reset anunciado, sujeito ao mesmo TTL;
não vira zero. Uso nulo é ignorado, e vários limites da mesma família de modelo
são agregados pelo maior consumo e reset mais tarde.
401/403 bloqueiam o perfil para novo login. 429 preserva medição conhecida até seu
TTL, nunca vira uso zero. Estado desconhecido segura a fila. O CCX só renova OAuth
de worker ocioso sob o mesmo lock de SO usado durante CLI/login. Renovação preserva
os demais campos do arquivo, incluindo MCP. Nenhum grant global é renovado aqui.
Revogação encontrada no preflight ou erro tipado 401/403 do CLI bloqueia o worker;
as próximas tarefas podem usar os demais. Falha transitória impõe 240 segundos
de backoff. Não há nova tentativa automática da tarefa que falhou.

## Status e painel

`ccx-fleet.py status`, `ccx.py stats` e `ccx_codex.py status` mostram a frota
compacta, com três contas por linha agrupadas por provedor. `--details` inclui
perfis, folga e tarefas; `--refresh` mede perfis ociosos. `--no-color` ou
`NO_COLOR` removem cores, e `--json` fornece dados para integrações. Barras ficam
amarelas em 70% e vermelhas em 90%. Ao lado do percentual aparece o tempo até
o reset em horas: `reset 2.5h`. `reset n/d` indica horário não informado;
`reset pend.`, horário já passado aguardando nova leitura. A idade da medição
fica em `--details`.

O painel abre em **Capacidade**, com indicadores slim e todas as contas em cards
compactos, uso de sessão/semanal e folga até o limite. Estado sem leitura nunca aparece
como 0%. O botão **↻ Atualizar**, ao lado de **Adicionar conta**, consulta os limites
em segundo plano e informa quantas contas receberam nova leitura. Usa as mesmas
regras de `status --refresh`: preserva contas pausadas, perfis ocupados e o intervalo
de espera entre consultas. Não há hero nem criação manual de tarefas. A área Tarefas acompanha o que
os agentes e integrações enviam pelo CLI. Contas e Atividade mantêm os controles
detalhados. O visual usa grafite, verde menta, tipografia
local e tabelas com rolagem. Não usa navegador,
servidor HTTP nem dependências de frontend.

## Operação e limites

Estado em `~/.ccx/fleet/fleet.sqlite3`, perfis em `profiles/<provider>/<worker>`.
Não abra um perfil gerenciado diretamente em outro CLI: isso violaria a exclusão
de refresh. Os perfis recebem apenas um arquivo de instrução apontando às skills
globais. Hooks, settings, MCP privado, auth e histórico não são copiados. Configure
MCP necessário no perfil enquanto estiver ocioso; não instale hooks de troca global.
O ambiente do CLI herda somente caminhos e variáveis de runtime aprovadas, incluindo
CLAUDE_CODE_GIT_BASH_PATH. Guardas de recursão vêm exclusivamente da tarefa.
Tokens de GitHub, cloud e outros serviços do processo que iniciou o daemon não
são herdados. Ferramentas que precisam dessas integrações devem usar os arquivos
locais da integração ou a configuração explícita do perfil. O Codex npm nativo
tem preferência ao binário da extensão. Esforço: Claude low/medium/high/max;
Codex low/medium/high/xhigh. Família de limite desconhecida restringe todos os
modelos até haver mapeamento comprovado.

O diagnóstico distingue exit não zero, erro relatado, terminal ausente e resultado
vazio. Stderr bruto é descartado para não registrar segredos. `wait` com tarefa
na fila e serviço morto sai com código 3 e orienta iniciar o serviço. `run` inicia
o serviço antes de criar a tarefa, evitando execução tardia após bootstrap falho.
Exceção de ciclo registra evento classificado e tenta novamente; não mata runners.

Windows: filhos normalmente usam breakaway/detach. Dentro de um Job Object que
proíbe breakaway, usa tarefa do Agendador **somente sob demanda**, usuário atual,
Interactive/Limited, sem triggers. Confirma o heartbeat antes de anunciar serviço
iniciado. Falha de bootstrap orienta abrir o launcher pelo Explorer. Tarefas de
runner são removidas após confirmar morte; a tarefa do serviço é reutilizável.
Não promete continuidade após reiniciar Windows ou logout. macOS/Keychain não está
validado; esta implementação foi exercitada no Windows.

`stop` é rollback operacional: para a admissão, deixa runners concluir e permite
voltar aos comandos legados. Preserve o banco/perfis para consultar resultados.
Eventos operacionais contêm IDs, estados e erros classificados; prompt, e-mail,
tokens e saída de ferramentas não entram nesses eventos nem no snapshot do painel.
Arquivos privados do job podem conter informação sensível. Não os versione.

Validação: `python test-fleet.py` e as cinco suítes do AGENTS.md. Testes de UI:
`python tests/panel-smoke.py` (captura opcional de imagem exige Pillow somente no
teste) e `python tests/tray-smoke.py` (Windows, incluindo serviço independente).
Fixtures executam processos reais, sem provedores ou credenciais reais.

Esforços listados aqui são os aceitos pelo CCX. Se o pedido usar outro nível,
informe que ainda não é suportado pela frota; não reduza o esforço silenciosamente.
