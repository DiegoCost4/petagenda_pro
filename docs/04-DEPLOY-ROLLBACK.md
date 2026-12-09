# PetAgenda Pro — Publicação e reversão do redesign

Branch: `redesign/saas-dashboard`. **Nada foi publicado.** Um push em `main` dispara `.github/workflows/deploy.yml`, que executa `/usr/local/bin/deploy-petagenda` na VPS. Portanto, **merge em `main` = produção**: faça-o somente com autorização.

## O que muda na publicação

| Item | Situação |
|---|---|
| Esquema do banco | **Sem alteração.** Nenhuma tabela, coluna ou índice novo. `app/models.py` não foi modificado. `flask upgrade-safe` continua idempotente e não tem nada novo a aplicar |
| Dados | Nenhuma escrita automática. O Dashboard é somente leitura |
| Dependências Python | Nenhuma nova (`requirements.txt` inalterado) |
| Recursos externos | Os mesmos CDNs de antes (Bootstrap 5.3.3, Bootstrap Icons, Google Fonts). A fonte mudou de DM Sans/Nunito Sans para Plus Jakarta Sans |
| Arquivos estáticos | `style.css?v=4`, `app.js?v=2`, `charts.js?v=2`: o parâmetro de versão força o navegador e o PWA a baixar os novos arquivos |
| Rotas novas | `/dashboard/` (Dashboard gerencial, apenas administradores). Todas as rotas existentes foram mantidas com os mesmos nomes e parâmetros |
| Base demo | `scripts/seed_demo.py` só cria um **arquivo SQLite novo** e recusa arquivos existentes e URLs não SQLite. Não deve ser executado em produção |

## Antes de publicar

1. Revisar e aprovar o pull request de `redesign/saas-dashboard` para `main`. Commits por fase: `b8fc987`, `49fda2d`, `ab8027e`, `325573d`, `80c31ce` + documentação.
2. Rodar os testes localmente: `python -m unittest discover -s tests` (esperado: 52 testes OK).
3. Anotar o commit atual de `main` para a reversão: `git rev-parse main`.
4. Fazer um backup do banco de produção, por precaução, mesmo sem migração:
   - SQLite: `python -m flask --app run.py backup-db backups/antes-redesign.db`
   - PostgreSQL: `pg_dump --format=custom --file=antes-redesign.dump "$DATABASE_URL"`
5. Confirmar que o banco de destino já tem as colunas do commit `902b1b1` (exclusão de agendamento: `agendamentos.excluido_em`), que já está no `main`. Bancos copiados antes dele dão `no such column: agendamentos.excluido_em` em qualquer tela. A correção é a de `UPGRADE.md`: backup, `python -m scripts.validate_migration <banco>` e `flask upgrade-safe`, que só acrescenta colunas e pode ser repetido.
6. Escolher um horário de baixo movimento (fora do expediente). O deploy reinicia a aplicação.

## Publicação

```bash
git checkout main
git pull
git merge --no-ff redesign/saas-dashboard
git push origin main        # dispara o deploy automático
```

Acompanhe o job "Deploy produção" na aba Actions do GitHub.

## Verificação pós-publicação (5 minutos)

1. Login funciona e a tela **Hoje** abre.
2. **Agenda**: navegar entre dias, abrir um atendimento, avançar o status com um toque.
3. **Novo agendamento**: escolher tutor, pet, serviço e horário. Não é preciso salvar.
4. **Financeiro**: os totais do mês batem com os de antes do deploy (o cálculo não mudou).
5. **Pacotes** e **Renovações**: listas e contador do menu.
6. **Dashboard**: as cinco abas abrem; o "Faturamento" do mês confere com o "Previsto" do Financeiro.
7. No tablet: menu lateral em trilho, sem rolagem horizontal. No celular: barra inferior.
8. Se o navegador ou o PWA mostrar o visual antigo, recarregue sem cache (os arquivos têm versão nova).

## Reversão (rollback)

Como não há mudança de banco, a reversão é apenas de código e não exige restaurar dados.

**Opção A, recomendada (mantém o histórico):**

```bash
git checkout main
git revert -m 1 <hash-do-merge>
git push origin main        # novo deploy com o código anterior
```

**Opção B, emergencial:** na VPS, voltar o diretório da aplicação para o commit anotado no passo 3 e reiniciar o serviço, conforme o roteiro de `/usr/local/bin/deploy-petagenda`. Depois alinhe o `main` com a opção A para o próximo deploy não reaplicar o redesign.

Dados criados ou alterados depois do deploy (agendamentos, pagamentos, pacotes) continuam válidos após a reversão, porque o esquema é o mesmo.

## Riscos conhecidos

| Risco | Mitigação |
|---|---|
| Cache do PWA mostrando CSS antigo com HTML novo | Parâmetros de versão nos arquivos; recarregar sem cache |
| Usuário não administrador perder o Dashboard | Hoje todos os usuários são administradores (I4). Se um papel diferente for criado, o Dashboard responde 403 por padrão |
| Lista de clientes abrir filtrada em "Ativos" | Mudança de padrão intencional; "Todos" fica a um toque (ver resumo da entrega) |
