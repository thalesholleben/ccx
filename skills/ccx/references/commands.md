# Comandos do CCX

Execute na pasta informada por `installation.json`, ou use o caminho absoluto do
CLI. `--root` é opção da frota e vem antes do subcomando. Estado padrão: `~/.ccx/fleet`.

```powershell
python ccx-fleet.py status --json
python ccx-fleet.py status --no-color
python ccx-fleet.py service start
python ccx-fleet.py service status
python ccx-fleet.py service stop

python ccx-fleet.py cell add conta-x claude --plan max20
python ccx-fleet.py cell login ID_DA_CONTA
python ccx-fleet.py worker add ID_DA_CONTA
python ccx-fleet.py cell login ID_DA_CONTA --worker ID_DO_WORKER
python ccx-fleet.py cell configure ID_DA_CONTA --plan max5
python ccx-fleet.py cell pause ID_DA_CONTA
python ccx-fleet.py cell resume ID_DA_CONTA
```

Cadastro no painel: label, provedor e plano. `cell add` gera e imprime um ID
interno único. Substitua `ID_DA_CONTA` nos exemplos pelo ID retornado.
Use `cell configure ID_DA_CONTA --name "Novo nome"` para editar o label.
Nome visível e ID são distintos; `--cell` sempre recebe o ID estável. Claude: pro/max5/max20/custom; Codex:
plus (x1), pro (x5) ou custom no CLI. Cadastro sem --plan: Claude pro, Codex plus.
Codex Pro x20 não é oferecido nesta versão. Não inferir plano a partir de usage 0%. Os nomes de plano do CCX são
perfis de capacidade, não uma consulta automática à assinatura. O CLI conserva
ajuste avançado de peso, peso semanal e margem; não alterar sem necessidade e
evidência. Não existe mais `--max-active`.

```powershell
python ccx-fleet.py submit claude --cell ID_DA_CONTA --prompt-file tarefa.md --cwd C:\work\app --title "Revisar implementação" --request-id revisao-123
python ccx-fleet.py run codex --prompt-file tarefa.md --cwd C:\work\app --permission write --effort high --request-id implementacao-123 --timeout 900
python ccx-fleet.py wait ID_DA_TAREFA --timeout 900
python ccx-fleet.py cancel ID_DA_TAREFA
```

- `--model`: identificador compatível com o CLI instalado; preserve escolha explícita.
- `--effort`: Claude low/medium/high/xhigh/max; Codex low/medium/high/xhigh.
- `--cost`: removido. Se vier de um chamador antigo, é aceito, ignorado e avisado.
- `--priority`: 0 a 10; maior primeiro, sem furar regras de cota/perfil/pasta.
- `--cell`: somente aquela conta, sem fallback silencioso.
- `--request-id`: deduplicação; reapresentação com conteúdo diferente é recusada.
- `--permission`: `read-only` ou `write`. Omitido, vale o `defaults.json` da
  instalação; sem o arquivo, `read-only`.
- `--exclusive`: a tarefa não divide pasta (nem pai/filho) com outra. Por padrão,
  toda tarefa `write` é exclusiva, salvo `exclusive_writes: false` no `defaults.json`.
- Sem `--prompt-file`, lê stdin. Não passe prompt privado na linha de comando.

`defaults.json` (raiz do estado, opcional): `permission`, `cli_mode` por provedor
(modo das tarefas `write` sem `--cli-mode`), `exclusive_writes`, `link_skills`
(liga as skills do usuário no perfil Claude antes de cada tarefa), `skills_source`
e `profile_note` (texto anexado ao CLAUDE.md/AGENTS.md do perfil). Chave com `_` é
comentário; chave desconhecida ou valor inválido recusa o envio (`invalid_defaults`).

Saída de `submit` identifica o job. `run` imprime o ID em stderr e espera o resultado.
`wait`: 0 concluída, 1 falha/cancelada/atenção, 3 serviço morto com tarefa na fila,
124 tempo de espera encerrado com tarefa preservada. Erros de comando/validação
retornam código não zero e mensagem sanitizada. `cancel` é solicitação; confirme
estado final e liberação do worker antes de reexecutar o trabalho.

Resultados privados: `~/.ccx/fleet/jobs/<id>/result.json`. O JSON de status não
contém prompt ou token. A UI acompanha tarefas enviadas por integrações; não tem
formulário para criá-las. Abrir painel: `ccx-panel.cmd` (Windows).

Remoção explícita: `cell remove ID_DA_CONTA --yes`. Remove cadastro e perfis locais,
preservando histórico e resultados de tarefas. Requer conta ociosa e sem tarefas
na fila vinculadas por `--cell`; bloqueio de perfil também impede a remoção.
Não revoga tokens no provedor nem cancela assinatura. Só remover quando pedido.

## Consulta rápida e protocolos

`ccx.py stats` é um alias do status compacto da frota: três contas por linha,
agrupadas por provedor. `status --details` mostra perfis, folga e tarefas.
`status --refresh` atualiza perfis ociosos sob o mesmo lock de login/execução.
No painel, **Capacidade → ↻ Atualizar** faz a mesma consulta em segundo plano,
respeitando contas pausadas, perfis ocupados e o intervalo de espera entre consultas.
Respeita o próximo horário de coleta e o backoff de erro; não força uma chamada
por conta a cada comando nem consulta contas pausadas/em uso nesse modo.
Ao lado do uso, `reset 2.5h` informa as horas restantes. `reset n/d` é horário
não informado; `reset pend.`, horário passado aguardando nova leitura.
`--details` mostra a idade da medição; leitura vencida nunca é cota zero.
Comandos globais `auto`, `switch` e `hook` foram aposentados; não escolha conta por eles.

Runners podem usar `fleet.client.execute` e o transporte opcional da skill.
Preserve `cli_mode`, `output_schema`, `allowed_tools`, persistência e guardas.
Modos amplos só quando o protocolo já os autoriza. No CLI, `--cli-mode`,
`--output-schema ARQUIVO`, `--strict-mcp`, `--restricted`, `--ignore-user-config`
e `--ephemeral` preservam contratos de integrações. `--cancel-on-timeout`
pede cancelamento e aguarda a liberação do worker; sem essa opção, `run --timeout`
continua preservando a tarefa. Perfil da IDE e conversas abertas não são migrados.

Esforços listados aqui são os aceitos pelo CCX. Se o pedido usar outro nível,
informe que ainda não é suportado pela frota; não reduza o esforço silenciosamente.
