# Contrato interno e limites

Estado SQLite em `~/.ccx/fleet/fleet.sqlite3`; perfis em
`profiles/<provider>/<worker>`. O cadastro cria um worker vazio. Login é feito
pelo CLI oficial na home exclusiva. Acrescentar workers exige logins independentes
e validação de coexistência; nunca clonar o grant de um perfil já autenticado.

O scheduler, sob uma transação, verifica:

1. Serviço admitindo, célula não pausada, identidade vinculada e provedor/modelo compatível.
2. Perfil autenticado, ocioso, sem login/renovação concorrente e fora de backoff.
3. Medição conhecida, idade entre 0 e 600s e nenhum reset aplicável expirado.
4. Todas as janelas aplicáveis abaixo do limite de admissão (100 - margem).
5. Ausência de escrita concorrente na mesma pasta ou em ancestral/descendente.

Não há custo por tarefa nem reserva por job. Folga da conta = (100 - margem) - uso
na janela aplicável mais apertada, em pontos percentuais da própria conta; o peso
do plano não entra. Conta com folga acima de zero e perfil livre é admitida. Entre
candidatas vence a mais folgada; as que ficam a até 5 pontos dela empatam, e vence
o reset mais próximo da janela que limita (nulo conta como o mais distante), depois
o despacho mais antigo. A margem padrão de 10% absorve o trabalho que passa.

Todas no limite: a tarefa fica `queued` com o motivo `limit_reached`, e a fila
continua medindo as contas compatíveis até uma leitura mostrar folga. `--cost` e
`cost=` são aceitos, ignorados e avisados. O schema 6 guarda `jobs.cost` como
histórico e esvazia a tabela de reservas, mantida só por compatibilidade.

Coleta: a cada 180s em conta ativa, 240s em conta ociosa com fila compatível/erro.
Sem fila ou tarefas ativas, mede contas autenticadas e não pausadas a cada 900s,
para refletir consumo externo à frota. O serviço deve estar ligado; painel fechado
não interrompe a coleta. Backoff e falhas do provedor podem atrasar a atualização.
A tela pode mostrar medição vencida; isso não significa conta vazia nem autorização para
admitir. Login faz a medição inicial. Reset nulo com uso conhecido permanece
desconhecido e sujeito ao TTL. HTTP 429 não vira uso 0%.

Refresh só em worker ocioso com lock exclusivo. Durante execução, o CLI é dono
do perfil e o CCX não concorre por seu refresh. Revogação/auth inválida bloqueiam
o perfil; erro transitório aplica backoff de 240s. Não há retry automático do prompt.

Runner reivindica o ticket uma vez. Só há sucesso com terminal válido, exit 0,
resultado não vazio e nenhum erro informado. Processo perdido ou efeito ambíguo
fica `needs_attention`. Cancelamento encerra somente a árvore daquele runner.

No Claude, o status vem do último `result`: com tarefa em segundo plano o CLI emite
um `result` prematuro e outro final, e o último vence (texto inclusive). Erro de
stream (linha inválida, evento `error`, autenticação, saída grande) falha sempre.
`task_started` sem `task_notification` no fim vira `cli_background_pending`.
`result.json` traz `diagnostics`: motivo, regras que falharam e os últimos 20
eventos só com `type`, `subtype` e `is_error`.

Sem teto numérico de agentes: quantidade depende de perfis livres, cota e recursos
da máquina. Schema 3 preserva colunas antigas max_active=0, sem usá-las como teto.
Não existe resume automático entre contas, nem migração de chats já abertos.

Windows é a plataforma exercitada para serviço, Job Object, bootstrap e bandeja.
Fechar UI/terminal não encerra jobs; reboot ou logout não têm continuidade garantida.
MCP/settings/hooks pessoais não são copiados. Ambiente herdado é restrito, e guardas
de recursão pertencem à tarefa. Configure integrações do perfil enquanto ocioso.
