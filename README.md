# tech-report

Resumo diário de tecnologia, IA, dados e carreira, enviado no Telegram às 7h (Brasília).

Estado atual: **passo 2 do plano** (coletor RSS). O cron diário coleta os feeds de `sources.yaml`
(janela de 24h, sem duplicatas, no máximo 5 itens por fonte) e manda no Telegram a contagem de
candidatos por eixo. Os próximos passos (ranking, escrita, habilidade do dia) vêm depois.

## Configuração

1. Crie o bot com o `@BotFather` (`/newbot`) e guarde o token.
2. Em *Settings → Secrets and variables → Actions*, crie o secret `TELEGRAM_BOT_TOKEN`.
3. Mande qualquer mensagem ao bot no Telegram.
4. Em *Actions → discover-chat-id → Run workflow*. O bot responde com o seu `chat_id`.
5. Crie o secret `TELEGRAM_CHAT_ID` com esse valor.
6. Em *Actions → daily → Run workflow* para testar. A mensagem de teste deve chegar no Telegram.

O repositório é público: nunca coloque tokens ou chaves em arquivos, só em secrets.

## Fontes

As fontes ficam em `sources.yaml`, com `name`, `url`, `axis` (`ia`, `dados`, `dev` ou `carreira`),
`weight` (1 a 5) e `active`. Para adicionar uma fonte, inclua um bloco e faça commit.
Depois rode *Actions → check-sources → Run workflow* para ver quais feeds respondem.

## Agendamento

O cron roda às 10:00 UTC (7h BRT) e pode atrasar alguns minutos.
O GitHub desativa workflows agendados de repositórios públicos após 60 dias sem atividade.
A partir do passo 5, o histórico diário commitado mantém o repositório ativo.

## Desenvolvimento

```bash
pip install -r requirements.txt
PYTHONPATH=src python -m unittest discover -s tests
PYTHONPATH=src python -m tech_report collect   # grava out/candidates.json
```
