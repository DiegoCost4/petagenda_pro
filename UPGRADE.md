# Atualização do PetAgenda Pro

## Antes de atualizar

Pare o serviço e guarde uma cópia do código e dos uploads. Registre a versão anterior para poder voltar a ela. O banco de operação **não foi migrado durante o desenvolvimento**. A aplicação nova exige `flask upgrade-safe` antes do primeiro acesso a um banco existente; a inicialização não migra bancos existentes automaticamente.

### SQLite

Com a versão anterior ainda disponível e o serviço parado:

```powershell
python -m flask --app run.py backup-db backups/petagenda-antes-da-atualizacao.db
python -m scripts.validate_migration instance/petagenda.db
```

`backup-db` usa a API de backup do SQLite, recusa sobrescrita, executa `PRAGMA integrity_check` e imprime SHA256. Guarde o backup fora da pasta de implantação. O validador cria uma cópia temporária, executa o upgrade duas vezes e compara contagens e chaves estrangeiras das tabelas anteriores.

Depois de instalar o código novo e configurar as variáveis de ambiente:

```powershell
python -m flask --app run.py upgrade-safe
python -m flask --app run.py upgrade-safe
python -m unittest discover -s tests -q
```

O segundo upgrade confirma idempotência. Inicie o serviço somente após conferir os comandos. Abra tutores, pets, agendamentos antigos, pacotes e as novas telas de Renovações e Hotelzinho.

### PostgreSQL

Faça um dump consistente com a versão de `pg_dump` compatível com o servidor:

```text
pg_dump --format=custom --file=petagenda-antes-da-atualizacao.dump "$DATABASE_URL"
pg_restore --list petagenda-antes-da-atualizacao.dump
```

Guarde o dump fora do servidor e teste uma restauração em um banco isolado. Aponte `DATABASE_URL` para essa cópia e execute `flask upgrade-safe` e os testes de leitura antes de aplicá-lo ao banco de operação. Não use `flask db migrate` para gerar uma migração automática sobre dados legados.

## Mudanças de esquema

### Exclusão lógica de agendamentos e pagamento tardio de pacotes

Esta atualização adiciona `agendamentos.excluido_em` e `agendamentos.excluido_por_id`. Os registros antigos permanecem intactos. **Depois de publicar o código e antes de reiniciar o serviço**, pare as gravações, faça um backup novo e execute `python -m flask --app run.py upgrade-safe`. Execute o comando uma segunda vez para confirmar que a atualização é idempotente. Sem esse passo, as telas que consultam agendamentos falharão no banco antigo.

Para SQLite, use `python -m flask --app run.py backup-db <caminho-novo>.db`; para PostgreSQL, faça `pg_dump --format=custom` e valide com `pg_restore --list`. Guarde o backup fora do diretório da implantação. Depois do upgrade, rode `python -m unittest discover -s tests -q`, inicie o serviço e confira um cancelamento, uma exclusão e o pagamento de um pacote encerrado.

Cancelar mantém o agendamento na agenda. Excluir o oculta das listas operacionais, registra data e usuário, libera o horário e devolve o crédito do pacote quando ele havia sido consumido. O registro e qualquer pagamento recebido permanecem para auditoria; pagamentos de agendamentos excluídos continuam visíveis no financeiro, mas não entram no valor previsto de novos atendimentos. Registrar o pagamento de um pacote encerrado muda apenas seus campos financeiros e não reabre o ciclo.

O upgrade também cria a tabela aditiva `system_settings` para preferências globais. A opção `christmas_decoration_enabled` começa desativada quando não há registro e só pode ser alterada por um administrador em **Configurações > Aparência do Sistema**. Nenhum registro operacional existente é modificado.

`upgrade-safe` cria `renovacoes_pacote`, `hotel_config`, `hospedagens`, `hospedagem_pets` e `hospedagem_eventos`. Adiciona a `pacotes_clientes` as colunas `contrato_id`, `ciclo_anterior_id`, `tipo_renovacao`, `aprovado_em`, `aprovado_por_id`, `encerrado_em`, `creditos_expirados` e `dia_ancora`, além de um índice único sobre `ciclo_anterior_id`. A coluna antiga `pets.data_aniversario` continua coberta pelo upgrade. Nenhuma linha anterior é convertida, apagada ou renumerada. Cada vínculo legado é interpretado como seu primeiro ciclo; renovações passam a criar novas linhas vinculadas.

Para o financeiro do hotelzinho, o mesmo comando adiciona `pago`, `data_pagamento` e `forma_pagamento` à tabela `hospedagens`. Hospedagens existentes começam como pendentes; nenhum recebimento anterior é presumido.

O vencimento de cada ciclo é a data inicial mais 30 dias corridos, inclusive em fevereiro e na virada do ano. O vencimento operacional é calculado ao consultar o backend e não depende de um agendador em execução. A renovação continua exigindo decisão humana; não há rotina de renovação automática nesta versão. A renovação antecipada registra o próximo ciclo para começar no dia seguinte ao vencimento do atual, sem encerrar ou consumir seus créditos antes disso.

## Auditoria e correção de validade dos ciclos existentes

Depois de implantar o código e conferir o banco de destino, execute a simulação, sem escrita:

```powershell
python -m scripts.corrigir_validade
```

Cada linha de ciclo mostra identificador, cliente, pet, início, vencimento atual e corrigido, dias de validade, serviço, quantidade contratada, utilizada e disponível, status operacional e financeiro. A simulação também lista modelos cujo campo legado `validade_dias` difere de 30. Revise especialmente os ciclos com `impedimentos`: a correção simples criaria sobreposição entre ciclos ou deixaria agendamentos ativos fora do novo intervalo. Esses ciclos permanecem para correção individual.

Depois da validação da simulação, pare as gravações da aplicação e execute a correção com um caminho **novo** para o backup:

```powershell
python -m scripts.corrigir_validade --apply --backup backups/petagenda-validade-antes.db
```

Para PostgreSQL, use um arquivo `.dump` no `--backup`; o comando cria um dump customizado e confere o catálogo com `pg_restore --list`. Para SQLite, usa a API de backup e `PRAGMA integrity_check`. Guarde o arquivo e o SHA256 emitido em local seguro. O comando altera `pacotes_clientes.data_fim`, zera `creditos_expirados` de ciclos ainda ativos e sem encerramento, e atualiza `pacotes.validade_dias` para 30. Pagamentos, agendamentos, usos e histórico de renovação não são alterados. Ciclos cancelados, encerrados, sem saldo e com impedimentos não são reativados automaticamente. Após aplicar, execute a simulação de novo; os registros restantes precisam de revisão manual. Confirme também os indicadores e tente agendar um serviço de um ciclo recuperado antes de liberar as gravações.

## Recuperação

Pare o serviço antes de restaurar. Em SQLite, preserve o banco atual para análise, recoloque o arquivo validado no caminho `instance/petagenda.db` e volte ao código anterior. Em PostgreSQL, restaure o dump em um banco vazio com `pg_restore --clean --if-exists --dbname=<banco_de_recuperacao> ...`, valide esse banco e só então altere `DATABASE_URL` para apontar a ele. Não restaure sobre o banco em uso.

## Limites conhecidos

- A regra atual de agenda considera o crédito consumido quando um agendamento ativo é salvo, inclusive antes da conclusão do serviço. Cancelar ou marcar falta devolve o saldo apenas enquanto o ciclo permitir uso. O registro de uso permanece para auditoria.
- A aplicação não possuía proteção CSRF geral. As novas ações seguem o padrão atual de autenticação e formulários POST; a inclusão de CSRF em todos os módulos deve ser tratada em uma atualização de segurança coordenada.
- A verificação de sobreposição no hotel bloqueia os pets envolvidos no PostgreSQL durante a transação. Para operação SQLite com múltiplos processos gravando simultaneamente, recomenda-se migrar para PostgreSQL.
- Horários reais de check-in e check-out são armazenados e exibidos em UTC.
