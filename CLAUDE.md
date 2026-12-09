# tech-report

Resumo diário de tecnologia, IA, dados e carreira, enviado por e-mail às 7h (Brasília; Telegram pausado),
com uma "habilidade do dia" de estudo. Uso pessoal, um único leitor. Responda em português.

Plano completo: https://claude.ai/artifact/MdzphVB9fCByYsG7KdP6dS

## Decisões que não mudam sem combinar

- Canal: e-mail hoje (Telegram pausado, código pronto). Resumo curto no canal e página completa no GitHub Pages (`docs/`).
- Execução: GitHub Actions (dois crons: 09:47 e 10:37 UTC, o segundo só roda se o primeiro não enviou) + API de LLM + bot. Sem servidor.
- Leitura de 10 a 15 min, em PT-BR com links originais. Eixos: `ia`, `dados`, `dev`, `design`, `carreira` (design com 2 a 4 itens, em `ranking.axis_limits`).
- Habilidade do dia: vem de `skills.yaml` + `history.json`, sem repetir. Não vem das notícias.
- Modelos: Haiku 5.5 no teste e no ranking, Sonnet 5.5 só na escrita final. Trocáveis em `config.yaml`.
- Teto de custo: R$ 30/mês (estimado ~R$ 20 em produção). Log de custo diário, alerta acima de R$ 1/dia.
- MVP sem busca web paga: a seção de mercado usa só RSS.
- **Repositório público.** Nunca commitar tokens, chaves ou chat_id. Tudo sensível vai em secrets.
  Progresso pessoal de estudos, quando existir, vai para um repositório privado separado.
- O modelo só pode citar URLs que vieram do coletor, e cada link é validado antes do envio.

## Estado

**Canais (06/12/2026):** o Telegram congelou dois bots seguidos após os primeiros envios (foto +
mensagens com links, via Actions); `@SpamBot` confirmou que a conta do usuário está livre. Por isso a
entrega é por e-mail (`delivery.channels: [email]` no `config.yaml`) e o cron está ativo. O código do
Telegram continua pronto: para enviar pelos dois, use `channels: [email, telegram]` quando houver bot
funcionando. Um canal com falha não impede o outro. Não criar novos bots sem combinar.

E-mail: SMTP com a biblioteca padrão (`mailer.py`), template em `email_template.py` (HTML com estilos
inline, mascote inline por CID, texto simples junto). Secrets: `SMTP_HOST`, `SMTP_USER`,
`SMTP_PASSWORD`, `EMAIL_TO` (aceita vários, separados por vírgula); opcionais `SMTP_PORT` (padrão 465,
SSL; outras portas usam STARTTLS) e `EMAIL_FROM` (padrão = `SMTP_USER`).

| Passo | Situação |
| --- | --- |
| 1. Esqueleto (bot, secrets, cron) | feito |
| 2. Coletor RSS (`sources.yaml`, dedup, janela de 48h) | feito |
| 3. Ranking por LLM, 5 a 8 itens por eixo, saída JSON | feito e testado no Actions (~R$ 0,007 por execução); falta avaliar a qualidade da seleção |
| 4. Resumo em PT-BR com "por que importa" e link | código e testes prontos (Sonnet lê o texto do artigo; link 404/410 é removido); escrita testada no Actions (~R$ 0,53 por execução); envio por e-mail testado no Actions, com mascote inline funcionando; falta o usuário avaliar qualidade e tamanho dos textos |
| 5. Habilidade do dia (`skills.yaml`, `history.json`) | código e testes prontos (115 testes); falta o teste real no Actions e o usuário avaliar a lição |
| 6. GitHub Pages + e-mail curto com link | feito: Pages ativo (branch `main`, `/docs`), teste real no Actions ok (e-mail curto + página); falta o usuário avaliar a página no celular; resumo curto no Telegram fica para quando houver bot |
| 7. Robustez: retry, alerta, heartbeat, log de custo | código e testes prontos (153 testes); heartbeat testado no Actions em modo teste (aviso por e-mail ok); falta ver `costs.json` ser gravado e a trava dos dois crons numa execução agendada real (07/12 já foi manual) |
| 8. Duas semanas de uso real e ajuste | em andamento desde 07/12/2026; critérios de sucesso em `BENCHMARK.md` |

Janela subiu de 24h para 48h (`collect.window_hours` em `config.yaml`), porque 24h rendeu só ~16
candidatos num domingo. Com 48h o mesmo item pode reaparecer em dois dias seguidos até o passo 5
criar o histórico para filtrar repetidos.

Mensagens do Telegram: imagem do bot com legenda de bom dia (`telegram.greeting_image`),
depois uma ou mais mensagens HTML por eixo (quebra entre itens acima de 4000 caracteres), em
`src/tech_report/messages.py`. Textos escritos em `writer.py`; texto dos artigos em `article.py`;
metas em `writing:` do `config.yaml`. O passo 6 deve mover o texto completo para o Pages.

Habilidade do dia: `skills.yaml` (38 habilidades, ordem = ordem de estudo; links opcionais, só
fontes conhecidas) + `history.json`. `skills.pick` gira entre as áreas, pega a primeira ainda não
vista e, esgotadas, repete a mais antiga; nova execução no mesmo dia repete a mesma habilidade. O
Sonnet escreve a lição (`lesson.py`, sem criar links); links do `skills.yaml` que dão 404 são
descartados. Falha na lição vira aviso, o resumo sai mesmo assim. `write --notify` grava em
`history.json` (habilidade + links enviados, 30 dias) só depois de algum canal entregar; o
`collect` remove candidatos enviados nos últimos 14 dias (os de hoje não contam). O workflow
`daily` commita o `history.json` (permissão `contents: write`), o que também mantém o cron vivo.

Cron (07/12/2026): o cron único de 10:00 UTC não disparou no dia 07 (o GitHub atrasa e descarta crons de hora cheia). Agora são dois
crons fora de hora cheia; o passo `Já enviado hoje?` (`tech_report already-sent`, lê `history.json`) pula o segundo se a edição
do dia já saiu. Disparo manual (`workflow_dispatch`) sempre envia. 

Site (passo 6): `site.py` gera `docs/index.html` (edição mais recente), `docs/edicoes/AAAA-MM-DD.html`,
`docs/arquivo.html` e `docs/data/AAAA-MM-DD.json` (só título, link, fonte, data, texto escrito e habilidade; nunca
texto de artigo, custo ou avisos; 30 dias, `site.keep_days`). Cada execução reconstrói todas as páginas. `write --site`
gera o site antes de enviar e põe o link no e-mail, que vira curto (título + 1 frase por item, botão, habilidade inteira
no e-mail); sem `--site` ou se a geração falhar, o e-mail leva a edição completa. `python -m tech_report site
[--written out/written.json]` reconstrói sem LLM. URL em `site.base_url`. Design: Bricolage Grotesque + Literata
(self-hosted em `docs/assets/fonts/`), tema claro/escuro seguindo o aparelho (botão alterna), robô acenando e piscando
(`mascot/wave-sprite.webp`, 49 quadros, gerado do vídeo do usuário), índice fixo, marcar lido e copiar link só em `localStorage`. Página com `noindex`.
O workflow `daily` commita `history.json` e o site.

Robustez (passo 7): retry no SDK da Anthropic (`max_retries=4`) e no SMTP (3 tentativas, só falha passageira; login recusado
não repete). `write --costs costs.json` soma o custo da execução por dia (120 dias, arquivo commitado pelo `daily`) e manda alerta
por e-mail se o dia passar de `costs.daily_alert_brl` (R$ 1) ou se o mês (real ou projetado) passar de `costs.monthly_cap_brl`
(R$ 30). O alerta de falha do `daily` diz a etapa que quebrou. `heartbeat.yml` (cron 11:23 UTC, 8h23 em Brasília): se o histórico
não tem a edição de hoje e nenhuma `daily` está rodando, avisa por e-mail e dispara a `daily`; manual (`workflow_dispatch`)
roda em modo teste (aviso marcado como teste, sem disparar). Falha da coleta de feeds individuais continua só em aviso.

Disparador externo (09/12/2026): os crons do GitHub atrasaram até 12h (08/12) ou não rodaram (09/12). O horário confiável vem de
um cron externo (cron-job.org, 06:45 em Brasília) que chama `POST /repos/joaovictorbelo/tech-report/actions/workflows/daily.yml/dispatches`
com `{"ref":"main","inputs":{"skip_if_sent":"true"}}`, usando token fine-grained só com Actions (leitura e escrita) neste repositório,
guardado só no serviço externo. `skip_if_sent` aplica a trava `Já enviado hoje?`, então os crons do GitHub ficam de reserva sem duplicar.

Para ler depois (07/12/2026): botão "Tenho interesse" em cada item e página `docs/salvos.html` (lista com filtro por eixo, lidos
escondidos por padrão, remover com desfazer, exportar/importar JSON). Guarda uma cópia do item em `localStorage` (`tr-saved`, até
500), só no navegador: não sincroniza entre aparelhos. Sincronização real exigiria serviço externo (quebra "sem servidor"):
fica para depois, combinar antes.

Hipóteses a avaliar no passo 8 (não implementar antes; decisão com os números do `BENCHMARK.md`): (1) afinidade com o que
o usuário salva ("Tenho interesse"): candidatos parecidos com os salvos sobem no ranking; exige tirar os salvos do
navegador, ou seja, sincronização, que quebra "sem servidor" (combinar antes); (2) busca semântica no arquivo (edições
em `docs/data`, só dados públicos), com embeddings multilíngues (Anthropic não tem API de embeddings) e índice em arquivo
no repositório; uma busca por texto simples no navegador pode bastar. Dedupe semântico só se aparecerem repetições.

Teste de SMTP e layout sem custo de LLM: *Actions → test-email* (`python -m tech_report test-email`).

## Comandos

```bash
pip install -r requirements.txt
PYTHONPATH=src python -m unittest discover -s tests
PYTHONPATH=src python -m tech_report collect          # grava out/candidates.json
PYTHONPATH=src python -m tech_report rank             # lê out/candidates.json, grava out/ranked.json
PYTHONPATH=src python -m tech_report write [--notify] # lê out/ranked.json, grava out/written.json
PYTHONPATH=src python -m tech_report write --history history.json --skills skills.yaml  # opções de histórico e habilidades
PYTHONPATH=src python -m tech_report preview          # out/written.json -> out/email.html (sem enviar)
PYTHONPATH=src python -m tech_report site --docs docs # reconstrói o site a partir de docs/data (--written inclui out/written.json)
PYTHONPATH=src python -m tech_report check-sources    # testa cada feed
```

Secrets do repositório: `ANTHROPIC_API_KEY`; e-mail (acima); Telegram: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`.
Localmente, use um `.env` (já no `.gitignore`).

## Convenções

- Python 3.12, só biblioteca padrão quando possível. Dependências em `requirements.txt`.
- Código novo com testes unitários sem rede (use fetchers falsos, como em `tests/test_collector.py`).
- Erros de rede nunca devem citar a URL completa nem o token.
- Cada passo fecha com testes passando e um teste real no Actions (`gh workflow run` ou REST).
- Mascote em `docs/assets/` (folha, pfp e recortes em `docs/assets/mascot/`): navy `#1B2A41`,
  âmbar `#FFB703`, off-white `#F5F5F0`.
