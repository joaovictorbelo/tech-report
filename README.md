# tech-report

Resumo diário de tecnologia, IA, dados e carreira, enviado no Telegram às 7h (Brasília).

Estado atual: **passo 1 do plano** (esqueleto). O cron diário envia uma mensagem de teste.
Os próximos passos (coletor RSS, ranking, escrita, habilidade do dia) vêm depois.

## Configuração

1. Crie o bot com o `@BotFather` (`/newbot`) e guarde o token.
2. Em *Settings → Secrets and variables → Actions*, crie o secret `TELEGRAM_BOT_TOKEN`.
3. Mande qualquer mensagem ao bot no Telegram.
4. Em *Actions → discover-chat-id → Run workflow*. O bot responde com o seu `chat_id`.
5. Crie o secret `TELEGRAM_CHAT_ID` com esse valor.
6. Em *Actions → daily → Run workflow* para testar. A mensagem de teste deve chegar no Telegram.

O repositório é público: nunca coloque tokens ou chaves em arquivos, só em secrets.

## Agendamento

O cron roda às 10:00 UTC (7h BRT) e pode atrasar alguns minutos.
O GitHub desativa workflows agendados de repositórios públicos após 60 dias sem atividade.
A partir do passo 5, o histórico diário commitado mantém o repositório ativo.

## Desenvolvimento

```bash
PYTHONPATH=src python -m unittest discover -s tests
```
