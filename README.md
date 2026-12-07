# tech-report

Resumo diário de tecnologia, IA, dados e carreira, enviado por e-mail às 7h (Brasília), com a edição completa em uma página no GitHub Pages.

Estado atual: **passo 6 do plano** (página web). O cron diário coleta os feeds de `sources.yaml`
(janela de 48h, sem duplicatas, no máximo 5 itens por fonte), um LLM escolhe os melhores itens de
cada eixo, outro lê o texto dos artigos e escreve "o que aconteceu" e "por que importa" em PT-BR,
uma habilidade do dia de `skills.yaml` entra no fim (sem repetir, pelo `history.json`),
o resultado vira uma página em `docs/` (edição do dia, arquivo por data, tema claro/escuro) e um e-mail curto
com link (e, quando houver bot, o Telegram). Para ver a página: ative Settings → Pages → branch `main`, pasta `/docs`.

Modelos, perfil do leitor e limites ficam em `config.yaml`.

## Configuração

Canais de entrega em `config.yaml` (`delivery.channels`): `email`, `telegram` ou os dois.
Em *Settings → Secrets and variables → Actions*, crie os secrets:

- Sempre: `ANTHROPIC_API_KEY`.
- E-mail: `SMTP_HOST` (ex.: `smtp.gmail.com`), `SMTP_USER`, `SMTP_PASSWORD` (no Gmail, uma senha de
  app, não a senha da conta), `EMAIL_TO` (um ou mais endereços separados por vírgula). Opcionais:
  `SMTP_PORT` (padrão 465, SSL; outras portas usam STARTTLS) e `EMAIL_FROM`.
- Telegram: `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID`. Crie o bot no `@BotFather` (`/newbot`), mande uma
  mensagem a ele e rode *Actions → discover-chat-id* para receber o `chat_id` no próprio bot.

Depois, *Actions → daily → Run workflow* para testar.

O repositório é público: nunca coloque tokens ou chaves em arquivos, só em secrets.

## Fontes

As fontes ficam em `sources.yaml`, com `name`, `url`, `axis` (`ia`, `dados`, `dev`, `design` ou `carreira`),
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
