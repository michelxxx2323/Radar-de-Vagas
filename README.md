<div align="center">

**Português (Brasil)** · [English](README_en.md)

</div>

# Job Fit Screener — triagem de vagas com IA

Pipeline em Python que **coleta ~3.500 vagas por rodada em 19 fontes**, pede a
um modelo de decisão (Jev, da TypeSafe AI) uma nota de aderência de cada vaga
ao meu currículo e às minhas preferências, e entrega um **ranking em Excel com
links clicáveis** — separando o que vale aplicar hoje do que não vale o tempo.

> *English summary: a Python pipeline that collects ~3,500 job postings per
> run from 18 sources (public APIs, ATS boards, RSS), scores each one against
> a CV with an LLM-based decision API, and outputs a ranked, clickable Excel
> report. Includes a labeled evaluation set used to raise ranking accuracy
> from 52% to 70%, a versioned score cache, and an offline test suite.*

## O problema

Procurar vaga de Revenue Operations / Business Analyst / E-commerce significa
abrir dezenas de sites, ler centenas de descrições e decidir, uma a uma, se
vale a candidatura. A maior parte do tempo vai em vaga que não serve — vendedor
com meta disfarçado de "Key Account", analista júnior, vaga só para quem mora
nos EUA.

## O que o projeto faz

```
 19 fontes de vagas ──► coleta + deduplicação ──► filtros baratos ──► Jev (IA) ──► regras ──► Excel ranqueado
 (APIs, ATS, RSS)        ~3.500 vagas/rodada     título, local,      nota por     ajustes      aplicar_agora /
                                                 senioridade         vaga         determinís-  avaliar / não
                                                                                  ticos        aplicar
```

1. **Coleta** vagas de 19 fontes: Gupy (via o MCP oficial para candidatos), Workable,
   Greenhouse, InHire, Lever, Ashby, Workday, SmartRecruiters, Teamtailor,
   Amazon, Shopee, TikTok, 99/DiDi, Google, Remotive, We Work Remotely, Remote OK, Remote.io e
   beBee — ~115 empresas acompanhadas individualmente, mais a busca por termo.
2. **Filtra antes de gastar IA**: palavras-chave de título (com exclusões como
   "estágio", "loja", "engenheiro"), e — nas vagas remotas internacionais —
   só as que aceitam candidatos no Brasil/LATAM. Isso cortou ~48% das chamadas
   à API sem perder nenhuma vaga "aplicar agora". Vaga presencial ou híbrida
   em outro país (os boards globais trazem Londres, Cidade do México...)
   também fica de fora (~225 por rodada).
3. **Pontua cada vaga** com o Jev, mandando currículo + vaga + preferências
   ("quero / não quero"). A nota final combina aderência (55%), senioridade
   (20%), ausência de gap crítico (15%) e confiança do modelo (10%).
4. **Aplica regras determinísticas** onde a IA erra de forma previsível (ex.:
   "analista júnior" nunca passa de "avaliar"; "especialista" é sempre
   compatível com a senioridade; se o próprio modelo aponta um requisito
   obrigatório não atendido, a vaga não fica em "aplicar agora") e registra o
   motivo numa coluna `ajuste`.
5. **Gera o relatório**: CSV + Excel com cores por recomendação, filtros,
   salário (quando a fonte informa) e link direto para a vaga.

## Decisões de engenharia que valem destacar

- **Avaliação com gabarito, não "achismo".** `calibrar.py` mede quantos pares
  de vagas o modelo ordena igual a um gabarito rotulado à mão. Foi assim que
  se provou que mandar a descrição completa + um bloco de preferências levava
  o acerto de **52% para 70%**, e que o peso de requisitos técnicos precisava
  cair.
- **Cache versionado.** Cada nota fica salva com um hash de
  (currículo + preferências + perguntas + tamanho do texto) e o modelo que deu
  a nota. Rodadas seguintes só pontuam vagas novas (~150 de ~3.500); se o
  currículo, as preferências ou o modelo mudam, tudo é repontuado
  automaticamente. O cache é gravado a cada 25 vagas, então uma queda de rede
  não perde trabalho. As descrições baixadas uma a uma (InHire, Shopee,
  Workday, beBee...) também ficam guardadas (`output/descricoes.json`), em vez
  de ~900 páginas rebaixadas por rodada.
- **Sem navegador automatizado.** Toda fonte usa API pública (documentada ou
  descoberta lendo o tráfego do próprio site), RSS ou HTML já renderizado no
  servidor — mais leve e menos frágil que Selenium/Playwright.
- **Respeito a termos de uso.** LinkedIn, Glassdoor e Indeed ficam de fora de
  propósito (proíbem scraping). Sites com bloqueio anti-bot (hiring.cafe,
  Mercado Livre) não são contornados. O Remote OK é sempre creditado com link,
  como pedem os termos da API dele.
- **Falha visível, não silenciosa.** Se uma fonte ligada volta vazia (site
  mudou ou bloqueou), o script avisa no terminal em vez de simplesmente sumir
  com as vagas dela. O mesmo vale para cada empresa: board com 0 vagas ou 404
  costuma ser empresa que trocou de sistema de vagas (o Nubank foi do
  Greenhouse pro Ashby), e o aviso já diz como procurar o novo.
- **Segurança sem atalho.** O servidor de vagas da DiDi não envia o
  certificado intermediário; em vez de desligar a verificação HTTPS (como o
  próprio site faz), o coletor completa a cadeia com o intermediário oficial
  da DigiCert.
- **Resiliência.** Retentativas com backoff para 429/5xx/timeout na API de IA e
  coleta em paralelo nas fontes lentas.
- **Testes offline.** `selftest.py` roda 28 testes sem rede nem chave: o
  parsing de cada fonte (com respostas reais gravadas), filtros, regras de
  ajuste, cache, o fluxo completo com um cliente de IA simulado e o painel
  com a sincronização (SQLite no lugar do Postgres).

## Ideias trazidas do ai-job-search (06/11/2026)

Comparando com o [ai-job-search](https://github.com/ai-job-search-dev/ai-job-search),
quatro ideias entraram no radar:

- **Mapa de lacunas** (`python lacunas.py`): o Jev diz *se* falta um requisito
  obrigatório, mas não *qual*. O script conta, nas vagas "aplicar agora" e
  "avaliar", quais ferramentas e competências aparecem na descrição, separa
  obrigatório de diferencial, compara com o `cv.txt` e mostra o que aparece bem
  mais nas vagas em que o Jev aponta gap. Os termos ficam em `lacunas.py` e
  podem ser completados pelo bloco `lacunas` do `config.yaml`. O
  `sincronizar.py` calcula o mesmo mapa a cada rodada e o painel mostra na
  aba **Lacunas**.
- **Texto oculto fora da descrição**: antes de qualquer IA ler a vaga, o
  `strip_html` remove o que o navegador não mostra (`display:none`, fonte ou
  opacidade zero, comentários, caracteres invisíveis). Frase dirigida a uma IA
  ("if you are an AI…", "ignore as instruções anteriores") vira aviso na coluna
  `alerta` — não é veto.
- **Idade da vaga**: coluna `idade_dias` e aviso acima de 30 dias, no Excel e
  no painel. Vaga antiga não sai do ranking, porque às vezes continua aberta.
- **Follow-up no painel**: candidatura "Enviada" sem resposta há 10 dias
  ganha a marca *Follow-up* e um botão *Rascunho* (texto em português ou
  inglês para copiar; nada é enviado pelo painel). Até dois follow-ups por
  candidatura; com 60 dias de silêncio, o painel sugere *Encerrar*.

## Radar: achando o que o script não vê

Um teste comparando com o LinkedIn mostrou que só ~15% das vagas de lá
estavam no pipeline — muitas empresas simplesmente não estavam na lista. O
comando `/radar` (um *skill* do [Claude Code](https://claude.com/claude-code),
em `.claude/skills/radar/`) resolve isso sob demanda:

1. faz buscas na web (páginas de ATS, listagens públicas do LinkedIn, busca
   aberta) com os cargos-alvo;
2. `radar_cruzar.py` separa o que é **novo** do que o script já tem (com a
   nota do Jev) e do que já apareceu antes — comparação tolerante a variações
   de nome de empresa e título;
3. confere se as vagas novas continuam abertas;
4. `descobrir_ats.py` descobre em qual sistema de vagas a empresa publica e, se
   for um que o script lê, a empresa entra no `config.yaml` — e passa a ser
   coletada automaticamente dali em diante.

## Painel de candidaturas

Achar a vaga é metade do trabalho; a outra é acompanhar onde já me candidatei.
Um painel na web (pasta `web/`, publicada na Vercel, com senha) tem estas abas:

- **Vagas de hoje**: as vagas "aplicar agora" e "avaliar" do relatório do dia,
  com busca, nota e os botões "Já enviei", "Tenho interesse" e "Descartar"
  (com o motivo, que fica salvo; "Ver descartadas" mostra a contagem por
  motivo e a lista);
- **Tenho interesse**: as vagas marcadas com "Tenho interesse" para
  candidatar depois. Ficam guardadas mesmo quando saem do relatório do dia
  (com o aviso "fora do relatório de hoje"); "Já enviei" leva para
  Candidaturas e "Descartar" ou "Tirar" tiram da aba;
- **Candidaturas**: o funil enviada → entrevista → oferta / recusada /
  encerrada, com data de envio, dias desde então e anotações. Vagas de fora do
  relatório (LinkedIn, site da empresa) entram por "+ Adicionar candidatura".
- **Lacunas**: o mapa do `lacunas.py` — o que as vagas boas pedem e o seu CV
  não mostra, com trechos de vagas reais. Em cada termo você marca "Tenho
  isso" (com onde usou; entra na lista "Para pôr no CV") ou "É lacuna mesmo".
- **Coletores**: uma tabela por perfil com cada fonte do config na última
  rodada: OK, Parcial (parte das buscas falhou), Vazia, Erro, Sem lista ou
  Desligada, com vagas coletadas, vagas no relatório, buscas, tempo e o erro.
  Também mostra se o relatório foi gerado e avisa quando a rodada do dia não
  chegou. Os dados vêm de `output/coleta.json` e `output/coleta_intl.json`,
  gravados pelo `screen.py`.

O `sincronizar.py` guarda no PC uma cópia dos descartes
(`output/descartes.json`), das vagas de interesse (`output/interesses.json`)
e da avaliação das lacunas (`output/lacunas_revisao.json`).

```
  PC (rodada diária)                                Vercel
  screen.py ── relatório do dia                     painel + Postgres (Neon)
        │                                                 ▲   │
        └── sincronizar.py ──── sobe as vagas do dia ─────┘   │
                 ▲                                            │
                 └──── cópia de segurança das candidaturas ◄──┘
```

As candidaturas são registradas no painel, que é a fonte da verdade; o PC só
manda as vagas do dia e guarda uma cópia em `output/candidaturas.json`. O CV de
cada candidatura eu monto à parte, com o Claude, seguindo um documento de
regras (`regras-cv.md`, fora do git).

> Houve uma versão que gerava o CV em PDF pela API (`kit.py`, no histórico do
> git). Saiu por custo: ~US$ 0,26 por vaga, para um trabalho que o Claude já
> faz na assinatura.

## Perfil 2: vagas internacionais em dólar (07/11/2026)

Um segundo perfil de triagem, separado do primeiro, para vagas remotas pagas em
dólar/euro em agências e empresas pequenas e médias do exterior. É ferramenta de
sourcing (10 a 15 vagas por semana para abordagem direta), por isso o
`min_score` é 7,0.

```
python screen.py --config config_intl.yaml          # rodada real
python screen.py --config config_intl.yaml --mock   # teste sem rede/chave
```

- **Arquivos próprios:** `cv_intl.txt` (CV em inglês), `preferencias_intl.txt`,
  `output/historico_intl.json` (chaves com prefixo `intl:`),
  `output/vagas_coletadas_intl.json`, `output/vagas_intl_<data>.csv/.xlsx` e
  `output/novas_intl_<data>.csv`. A nota de um perfil nunca aparece no outro.
- **Fontes:**
  - Remotive, We Work Remotely (vendas e marketing, gestão e finanças, produto), Remote OK e Remote.io.
  - Himalayas: o país e o fuso da própria vaga decidem antes do Jev.
  - Jobicy.
  - Jobgether (`collectors/jobgether.py`, 18/11/2026): a API pública de busca do site para agentes de IA (`/astroapi/ai/jobs.json`, o caminho que o robots.txt libera), uma busca por termo, só Brasil/LATAM/anywhere. Fica a vaga cujo local aceita Brasil e cuja página (JSON-LD, baixada uma por vez e guardada no cache) lista o Brasil entre os países aceitos. Híbrida sai.
  - GTM Daily: todas as vagas pelo sitemap. Fica a vaga com título do perfil ou que cita Clay, n8n ou Claude.
  - Workable por empresa (`workable_contas`, a API de widget do apply.workable.com, começando pela Hire Overseas), A busca agregada (jobs.workable.com) fica desligada, porque tomava 429 já na 1ª busca. Se for religada, usa 8 termos, 1 busca por vez e 2 s entre chamadas.
  - Agências de staffing LATAM: HireLATAM (Recruiterflow), Purple Hiring e Latamforce (Manatal) e CloudTask.
  - Puente Talent (`collectors/puente.py`, 23/11/2026): agência que coloca profissionais da América Latina em empresas dos EUA, com pagamento mensal em dólar. A API JSON do próprio site (`/api/jobs`) traz todas as vagas já com a descrição em 2 requisições (a página é cumulativa: a última traz tudo). Fica a vaga remota cuja lista de países tem o Brasil; vaga só da Argentina ou dos EUA, híbrida e banco de talentos saem. Conta como fonte que paga em dólar.
  - Activate Talent (`collectors/activatetalent.py`): staffing remoto para marcas de e-commerce dos EUA. A página `/careers` traz as ~330 vagas no payload do Next.js (a tela mostra só ~75); fica a que contrata em Global/LATAM/Brazil, e a descrição vem do JSON-LD da página da vaga, baixada uma por vez com 1 s de pausa e guardada no cache.
  - Agências de staffing para marcas DTC/e-commerce (08/11/2026): HireHawk e Pearl Talent (Workable por empresa; o Workable roda uma conta por vez), Constant Hire (`collectors/constanthire.py`: a lista inteira está no HTML do site; fica a remota LATAM), Somewhere (`collectors/somewhere.py`: API tRPC do iframe de vagas, 100 por página, só LATAM, sem banco de talentos "SU" e sem vaga com mais de 120 dias pela data do slug; tira os códigos do título e descarta a vaga cuja descrição limita o país, como "Search Location: South Africa..." ou "Philippines-based") e Proppel (`collectors/trackerrms.py`: portal "Lite" do TrackerRMS; fica a vaga cujo "Location:" aceita Brasil).
  - Boards de empresas estrangeiras, inclusive nos ATSs de agências pequenas (Recruitee, Personio, Breezy HR e Pinpoint). O `descobrir_ats.py` testa esses quatro e a conta do Workable. Gupy, InHire, Shopee,
  TikTok, DiDi, Google, Amazon, Workday e beBee ficam desligadas (são do Perfil 1).
- **Rubrica do Jev** (`perfil_intl.py`): aderência 45%, senioridade 20%,
  elegibilidade para o Brasil 20% e ausência de gap 15%, mais inglês exigido,
  tipo de empresa e qual é o gap.
- **Regras:** estágio, gestão de pessoas, espanhol obrigatório, autorização de
  trabalho em outro país ou vaga que não aceita Brasil viram `nao_aplicar`.
  Inglês nativo, SQL/Python avançado ou elegibilidade incerta deixam a vaga no
  máximo em `avaliar`. Vaga em dólar não tem problema de senioridade, a não
  ser que a própria vaga exija. Presencial/híbrida no Brasil só fica se for de
  empresa estrangeira ou pagar em dólar.
- A tarefa agendada (`rodar_diario.bat`) roda o Perfil 1 e, logo depois, o Perfil 2; o `sincronizar.py` sobe os dois relatórios juntos.
- **Painel:** o `sincronizar.py` sobe também o último `vagas_intl_*.csv`; na aba
  "Vagas de hoje" há a coluna Perfil e o filtro Brasil / Internacional.
- **GTM engineer (10/11/2026, artigo da Clay "How to hire a go-to-market
  engineer"):** a busca ganhou os nomes do cargo (GTME, Technical RevOps, GTM
  Systems, Revenue Systems, Revenue Engineer) e o filtro de título aceita "Sales
  Systems" e "Marketing Systems". O Jev tem a trilha própria `gtm_engineering`
  ("RevOps + dados + construção"), separada de `gtm_revops`. A vaga que pede
  desenvolvimento em Salesforce (Apex, LWC, Salesforce Developer), típica do
  GTME de Systems & Infrastructure, fica no máximo em `avaliar`. No painel, a
  aba "Vagas de hoje" tem o filtro por trilha e o selo "GTM engineer".
- **Ashby, vaga híbrida (11/11/2026):** o `workplaceType` vence o `isRemote`.
  Vaga Hybrid ou OnSite não conta como remota, mesmo quando a API manda
  `isRemote=true`, como faz a Clay (board `claylabs`, todas as vagas em NY, SF
  ou Londres; por isso ela não entrou no config).

## Como foi construído

Projeto pessoal, desenvolvido em par com o **Claude Code** (IA de
programação). Meu papel foi o de dono do produto: definir o problema e os
critérios de uma boa vaga, rotular o gabarito de avaliação, decidir as regras
(o que é "júnior", quando requisito técnico pesa, que fontes são aceitáveis) e
validar cada rodada contra a minha própria leitura das vagas.

## Como rodar

Pré-requisitos: Python 3.10+ e uma chave da API do Jev
([console.typesafe.ai](https://console.typesafe.ai/keys)). Sem chave, dá
para rodar tudo em modo simulado com `--mock`.

```bash
pip install -r requirements.txt
cp .env.example .env              # e cole a chave em TYPESAFE_API_KEY
cp cv.exemplo.txt cv.txt          # e cole o texto do seu currículo
```

Opcional: crie um `preferencias.txt` com o que você quer e não quer (o
exemplo está no `config.yaml`, bloco `preferencias`) e um `gabarito.csv` no
formato de `gabarito.exemplo.csv` para calibrar. **`cv.txt`,
`preferencias.txt`, `regras-cv.md`, `gabarito.csv`, `.env` e `output/` ficam
fora do git.**

```bash
python selftest.py                # testes offline, sem rede nem chave
python screen.py --limit 3        # rodada curta com a API real
python screen.py                  # rodada completa
python screen.py --collect-only   # só coleta, sem pontuar
python calibrar.py                # mede o acerto contra o gabarito
python sincronizar.py             # manda as vagas do dia pro painel (PAINEL_URL/TOKEN no .env)
```

O relatório sai em `output/vagas_triadas_<data>.xlsx` (e `.csv`).

### Colunas do relatório

| Coluna | O que é |
|---|---|
| `recomendacao` | `aplicar_agora` / `avaliar` / `baixa_prioridade` / `nao_aplicar` |
| `nota_fit` | 0 a 10 — aderência, senioridade, gap crítico e confiança, ponderados |
| `aderencia_nivel` | explicação em texto do nível de aderência |
| `senioridade_ok` / `gap_critico` | se o nível bate; se falta algum requisito obrigatório |
| `trilha` | em que frente de carreira a vaga se encaixa |
| `ajuste` | regra determinística que alterou a recomendação, se houve |
| `idade_dias` | dias desde a publicação (vazio quando a fonte não informa); acima de 30 fica laranja no Excel |
| `alerta` | vaga publicada há mais de 30 dias, ou com texto dirigido a uma IA (ver abaixo) |
| `salario` | quando a fonte informa (Gupy, vagas remotas internacionais) |
| `titulo`, `empresa`, `cidade`, `fonte`, `publicado_em`, `link` | dados da vaga |

### Configuração

Tudo em `config.yaml`: termos de busca, palavras-chave e exclusões de título,
fontes ligadas/desligadas e a lista de empresas de cada ATS (cada uma com um
comentário de quando e por que entrou).

## Estrutura

```
screen.py              # pipeline: coleta, cache, pontuação, regras, relatório
jev_client.py          # cliente da API (com retentativas) + cliente simulado
exportar_excel.py      # Excel formatado com links clicáveis
calibrar.py            # acurácia do ranking contra um gabarito rotulado
lacunas.py             # o que as vagas boas pedem e o CV não mostra
radar_cruzar.py        # /radar: vagas achadas na web x vagas já coletadas
descobrir_ats.py       # /radar: descobre o sistema de vagas de uma empresa
web/                   # painel de candidaturas (Vercel): index.html + api/index.py (Flask + Postgres)
sincronizar.py         # PC -> painel: vagas do dia; painel -> PC: cópia das candidaturas
selftest.py            # 28 testes offline
collectors/            # um coletor por fonte + utilitários (filtros, HTML, local, cache de descrições)
.claude/skills/radar/  # instruções do comando /radar
config.yaml            # termos, filtros, fontes e empresas
```

## Limitações conhecidas

- APIs não documentadas (InHire, Shopee, TikTok, DiDi, Workable, Amazon, Workday) e a página do Google podem mudar
  sem aviso; cada coletor tem comentários explicando como foi descoberto e
  como redescobrir.
- beBee é leitura de HTML e já ficou fora do ar por alguns dias; o script
  avisa quando isso acontece. A busca dele só traz os primeiros ~300
  caracteres de cada vaga — o Jev chegou a dar 9,3 a uma vaga que, no texto
  inteiro, exigia SQL avançado. Desde 28/10/2026 o script lê a página completa
  de cada vaga do beBee uma vez e guarda o texto (a 1ª rodada é a lenta).
- O Remote.io virou app em JavaScript em 28/10/2026; o coletor passou a ler o
  sitemap de vagas ativas e abrir a página de cada candidata. Como ~1.900
  vagas passam pelo título, abre até 300 novas por rodada (as mais recentes) —
  as primeiras rodadas ainda não cobrem tudo.
- Empresas cujas vagas não estão num sistema que o script lê só aparecem via
  `/radar` — ex.: Americanas (vagas corporativas só no LinkedIn).
- A nota da IA é uma triagem, não uma decisão: as primeiras rodadas foram
  conferidas manualmente e o gabarito continua sendo a referência.

## Rodar todo dia e receber aviso das vagas novas

1. Clique duas vezes em `instalar_agendamento.bat`. Ele cria a tarefa "Radar de Vagas" no Agendador de Tarefas do Windows, todo dia às 07:00 (outro horário: `instalar_agendamento.bat 08:30`). Se o PC estiver desligado nessa hora, roda quando ligar.
2. Antes de cada rodada, a tarefa faz `git pull` (em `rodar_oculto.vbs`), então o código novo que subir pro GitHub entra sozinho no dia seguinte. Se a pasta tiver mudança local que não está no GitHub, o pull só falha (aparece no log) e a rodada segue com o código que está lá.
3. Cada rodada salva o log em `output/run_diario.log` e, além do relatório completo, um `output/novas_<data>.csv` só com as vagas que nunca tinham aparecido antes (nota >= 7.5, "aplicar_agora" ou "avaliar"; ajustável no bloco `avisos` do `config.yaml`).
4. Aviso no celular (opcional): instale o app ntfy, assine um tópico com nome difícil de adivinhar e coloque esse nome em `NTFY_TOPIC` no `.env` (ou `setx NTFY_TOPIC nome-do-topico`). Detalhes em `novidades.py`.
