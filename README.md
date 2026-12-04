# Bot Telegram Concierge

Assistente pessoal de atividades diárias no Telegram. Combina **agente
proativo opt-in** (avisa por conta própria), digests de **trânsito + clima**
(rota casa↔trabalho), **Medidas Provisórias** (pauta do Congresso + publicação
no Diário Oficial com nota técnica gerada por IA), **gerenciador financeiro**
(Firestore), **academia**, **cinema** (sessões Cinemark via API), **lista de
compras**, **tarefas/lembretes**, **viagens** (voos/hotéis com watches, modo
viagem com fuso/clima do destino), **modo tradutor** por voz (bidirecional,
com resposta falada) e
**chat livre com LLM** multi-provider (Anthropic/OpenAI/Gemini) com troca de
provider/modelo em runtime, além de **voz** (STT) e **imagens** (visão).

## Funcionalidades

- **Agente proativo (opt-in)**: roda em janelas do dia (default 7/13/19h BRT)
  e avisa por conta própria — vencimentos chegando (lembretes não recorrentes
  + fatura do cartão), **briefing matinal** (previsão do tempo do dia,
  lembretes do dia, **tarefas abertas**, trânsito casa→trabalho **com as duas
  rotas comparadas** (igual ao `/transito_agora`) e MPs do dia
  anterior), **tarefas abertas** também no **resumo do fim do dia** (última
  janela), **nudges** por inatividade
  (treino/finanças/lista parados) e **revisão da carteira** na última janela do
  dia (cotação de mercado dos ativos B3 via brapi.dev: investido vs mercado +
  P&L, atualizando o `currentPrice` no Firestore). Gatilhos 100% determinísticos; baixo ruído
  (1 mensagem por janela, dedup, cooldown, silêncio quando não há nada).
  Liga com `/proativo_on`.
- **Trânsito diário** (seg–sex): rota casa↔trabalho com tempo real (Google
  Directions API) + previsão do tempo (Open-Meteo). Suporta rota preferida via
  URL do Google Maps com waypoints. **Alerta proativo** quando o tempo está
  ≥30% acima do habitual.
- **Melhor horário pra sair**: por chat/voz — *"que horas é melhor sair pro
  trabalho?"* varre a próxima 1h prevendo o trânsito de cada horário (Directions
  com `departure_time` futuro) e recomenda a saída de menor tempo; com horário
  de chegada (*"preciso chegar no aeroporto às 9h, quando saio?"*) devolve a
  última partida que ainda chega no prazo. A origem pode ser dita (*"saindo do
  trabalho"*, um endereço); se você não disser, o bot **pede sua localização**
  (GPS, igual ao `/rota`) e calcula a partir de onde você está.
- **Medidas Provisórias — pauta do Congresso** (digest semanal): agenda do
  Congresso Nacional via web scraping, filtrando MPs/CMMPV. Também por chat:
  *"como está a pauta do congresso?"* → mesma saída do `/congresso_agora`.
- **Pauta de comissão da Câmara** (API Dados Abertos, por chat/voz): consulta a
  reunião deliberativa de **qualquer comissão** numa data e diz se há projetos
  de **autoria ou relatoria** de um partido/deputado — *"na reunião de minas e
  energia e saúde do dia 1º de julho tem projeto de deputado do Podemos?"*.
  Aceita **várias comissões** numa tacada, traz o **teor do voto** do relator
  (pela aprovação/rejeição), com o número da proposição em negrito. Também
  responde à pergunta ABERTA *"quais comissões têm reunião deliberativa hoje?"*
  (varre todas as comissões permanentes e lista as que têm reunião, com
  horário), e cruza os dois: *"quais comissões com reunião hoje têm projeto de
  autoria/relatoria do Podemos?"* — varre todas as reuniões deliberativas do dia
  e reporta quais têm o partido/deputado (com os projetos). Saída verbatim (não
  passa por paráfrase do LLM).
- **Medidas Provisórias — publicação no Diário Oficial (DOU)**: autentica no
  **Inlabs**, baixa os ZIPs do DOU (DO1E + DO1), extrai as MPs do dia e entrega
  um aviso (número, ementa, prazos, link) + **nota técnica em DOCX** no padrão
  institucional (desde dez/2026, o formato da Nota Técnica Analítica da
  Liderança: título com o logo, frase-síntese, caixas **Prazos** — com o alerta
  das emendas —, **O que a MP faz** (quadro de eixos) e **Pontos de atenção**,
  seções *Objetivos* e *Contexto* (com o quadro dos atos correlatos), uma seção
  numerada com quadro *Aspecto / Onde / Regra* para cada instrumento da MP,
  *Leitura de conjunto e impacto fiscal* e as caixas **Regulamentação** e
  **Vigência**), gerada por IA em duas fases (pesquisa de contexto com busca
  web + redação estruturada). A IA entrega as partes da nota e o corpo do DOCX
  é montado a partir delas (`bot/services/nota_docx.py`). Se a nota estruturada
  não sair (erro, resposta vazia ou cortada), a redação é refeita no formato
  de cinco parágrafos e a nota sai em texto corrido, no mesmo visual, com
  aviso na legenda do arquivo — a MP não fica sem análise. Os prazos de **eficácia** e **sobrestamento**
  descontam o **recesso parlamentar** (CF art. 62 §4º; recesso 18–31/jul e
  23/dez–1º/fev), como o Congresso adota — não são dias corridos. A detecção de
  MP nova está integrada ao **agente proativo** (avisa nas janelas do dia e
  cobre a véspera no briefing); a nota completa vem sob demanda (`/mp_dou_agora`
  — aceita `DD/MM/AAAA`, `DD-MM-AA`, `DD/MM` e ISO — ou botão "gerar nota"),
  e roda em **segundo plano**: o bot confirma na hora e segue respondendo
  normalmente enquanto gera (o pipeline leva minutos e antes ficava dentro do
  handler, segurando a sessão de banco do update).
  Se o Inlabs estiver fora, o bot **avisa** que não
  conseguiu checar (nunca um falso "sem MP"), registra o dia como pendente e
  faz **checagem retroativa automática** quando o Inlabs volta (incl. edições
  extras dos dias perdidos), anunciando o resultado — máx. 2 dias por janela,
  pendência expira em 14 dias. Se a **nota técnica** for pedida com o Inlabs
  fora, o pedido entra numa **fila** (aviso "deixei na fila"): o proativo
  mostra o status em toda janela e **re-tenta sozinho** até gerar e entregar
  (1 nota/janela, expira em 14 dias) — dá baixa na entrega.
- **Gerenciador financeiro** (Firestore, integra com o app externo
  *gerenciador-financeiro*): lança compras no cartão, movimentos no banco,
  aportes em Tesouro Direto e **operações de compra/venda em ações, FIIs,
  ETFs, Renda Fixa, fundos e cripto** (`state.investments.assets`); consulta
  lançamentos; **saldo bancário + entradas/saídas do mês + total em
  investimentos** num só lugar.
  Por voz/texto: *"qual meu saldo?"*, *"lança 250 no cartão, mercado, hoje"*,
  *"comprei 10 HGLG11 a 168,50"*, *"como tá meu cartão esse mês?"*,
  *"lista meus investimentos"*. A **fatura em aberto** replica o cálculo do
  app (parcelas projetadas por `currentInstallment`), lista **tudo** com
  parcelados/recorrentes agrupados no início — sem corte silencioso: se passar
  do teto, avisa "N itens antigos omitidos, incluídos no total". Cada
  lançamento confirma com **saldo atual / fatura aberta** de brinde.
- **Academia**: registra treino por voz/texto (*"hoje malhei peito e fiz
  cardio"*), resumo semanal (dom→sáb), correção/apagamento do dia. Categorias
  peito/costas/pernas/cardio normalizadas.
- **Lista de compras** persistente: *"acabou o sal"*, *"compra arroz e
  detergente"*, *"o que tem na lista?"*, *"comprei o sal"* (☑️), *"limpa o que
  comprei"*. Zerar a lista pede confirmação por botão.
- **Tarefas e lembretes**: `/nova`, `/tarefas`, `/feito`; lembretes em
  linguagem natural (`/lembrar tomar remédio em 30min`), **recorrentes**
  (*"todo domingo 20h..."*), e **ações agendadas** (trânsito/congresso/clima/
  prompt livre disparam no horário).
- **Viagens** (SerpAPI): busca de **passagens** (Google Flights) e **hotéis**
  (Google Hotels) por texto/voz — *"voo BSB→GRU dia 20/07"*, *"hotel em
  Florianópolis de 10 a 14/01"*. Supports voos ida e volta, classe de viagem
  (econômica/executiva/etc.) e múltiplos passageiros. **Watches diários**: o
  bot verifica o preço 1x/dia (8h BRT por padrão) e avisa quando cair abaixo do
  mínimo histórico ou de um teto que você definir — *"monitora esse voo e me
  avisa se ficar abaixo de 800"*. Gestão por texto: *"lista meus watches"*,
  *"cancela o watch 3"*. Hotel nomeado (*"verifica o hotel Gran Marquise em
  Fortaleza"*) usa query de entidade e filtra ofertas às **fontes confiáveis**
  (Booking.com / Hoteis.com). Requer `SERPAPI_KEY`.
- **Modo viagem** (`/viagem <destino> DD/MM a DD/MM [moeda <nome>]`): geocoda o
  destino e resolve o **fuso** (Google Time Zone API). Durante o período, o
  clima do briefing vira o do **destino** ("✈️ em Tóquio: …"), lembretes e
  janelas do proativo passam a valer no **horário local** (no Japão o briefing
  sai às 7h de Tóquio, não 19h de Brasília) e, com `moeda iene`, a cotação da
  moeda local entra no briefing. Por usuário; desliga sozinho no fim do
  período (`/viagem off` encerra antes).
- **Modo tradutor** (`/tradutor <idioma>`): mande um áudio e receba a tradução
  em **texto + nota de voz** (TTS→OGG/Opus via ffmpeg). **Via dupla**: áudio já
  no idioma-alvo (a resposta do atendente japonês) volta traduzido pro
  português. Motor selecionável por `/tradutor_provider openai|gemini [id]` —
  openai (Whisper+GPT+TTS, não treina com o dado) é o default; o modelo de
  entendimento é escolhível por id com lista dinâmica (`/tradutor_provider
  modelos` mostra só modelos com entrada de áudio). `/tradutor off` desliga.
- **Ajuda natural** (tool `ajuda`): *"como crio um lembrete?"*, *"como coloco
  algo na lista de compras?"* → o bot responde com o **trecho exato do guia**
  (verbatim do `/help`, sem o LLM improvisar sintaxe de comando), com exemplos
  prontos pra usar. Sem match, lista os tópicos disponíveis.
- **Memória persistente de fatos**: o LLM salva automaticamente — ou você pede
  explicitamente — qualquer informação pessoal que queira que o bot lembre entre
  sessões: preferências, nomes de família, alergias, hábitos, configurações
  favoritas etc. Sobrevive a restart do container (gravado no SQLite). Exemplos:
  *"lembra que minha esposa se chama Dani"*, *"meu editor preferido é nvim"*,
  *"tenho alergia a amendoim"*. Para consultar: *"o que você sabe sobre mim?"*.
  Para esquecer: *"esquece meu editor preferido"*.
- **Desfazer**: *"desfaz"* / *"errei, cancela"* desfaz o último item criado
  pelo bot (lançamento/tarefa/lembrete/compra). Encadeia.
- **Chat livre com LLM agente**: texto, voz e imagem viram conversa com
  contexto curto (TTL 30 min, em RAM) e **tool use** — o LLM aciona ferramentas
  sem você precisar lembrar slash commands.
- **Busca web nativa** no Anthropic (`web_search`) e Gemini (`google_search`),
  citando fontes. (OpenAI não tem busca nativa nessa versão.)
- **Busca web com leitura de página** (tool `buscar_web` + `/buscar`): busca
  **e lê o corpo renderizado** da página — funciona pra dados que só existem
  dentro da página e mudam com o tempo (horário de funcionamento de loja,
  preços, cardápios). Backend **SearXNG+Jina**
  (self-hosted, custo zero) como primário e **Firecrawl** como fallback.
  Ver [Busca web](#busca-web-buscar_web--buscar).
- **Preço de produto** (tool `buscar_preco`, híbrido): o **Google Shopping**
  (SerpAPI) descobre quem vende e o link do anúncio, e o bot **abre a página da
  primeira oferta** (Jina Reader, atravessa boa parte do anti-bot) pra
  **confirmar o preço na fonte** — o feed do Shopping costuma estar defasado.
  As duas coisas vêm rotuladas, com precedência explícita da página; se a loja
  bloquear a leitura, o bot diz que o valor é só referência. *"quanto custa uma
  GoPro Hero 13?"*, *"preço do iPhone 16"*. Numa **loja específica**
  (*"quanto custa o compressor X no site da Pires Martins?"*) lê a página da
  própria loja, e dá pra comparar loja × mercado lado a lado. Guarda contra
  troca de modelo: se os resultados forem de outra versão da que você pediu
  (*"Avata 360"* → *"Avata 2"*), o bot **avisa a divergência** em vez de
  responder pelo produto errado.
- **Leitura de página por link** (tool `ler_pagina`): cole uma URL —
  *"vê o preço nesse link: …"*, *"resume essa matéria: …"* — e o bot lê a
  página inteira (até 50k chars, com o menu/navegação filtrado) e responde em
  cima do conteúdo real, não do snippet do buscador.
- **Clima e cotações por chat**: *"vai chover essa semana?"* → previsão dia a
  dia (Open-Meteo, saída verbatim); *"quanto está o dólar?"*, *"cotação da
  PETR4/HGLG11/bitcoin"* → moeda (ExchangeRate), ação/FII/ETF (brapi.dev) e
  cripto (CoinGecko). Falha de fonte é reportada como falha — nunca vira
  "não existe".
- **Cinema (Cinemark)**: horários de sessão e **programação completa** da rede
  Cinemark via **API da Cinemark** (não web scraping — o site é SPA e só mostra
  a aba de hoje). Cobre **toda a rede** (resolução on-demand: estado→cidade→
  cinema, cacheada) e **qualquer data** (hoje/amanhã/dia da semana/DD-MM),
  agrupando por 2D/3D e dublado/legendado. Por voz/texto (tool
  `consultar_sessoes_cinema`) e `/buscar`: *"que horas passa Mestres do Universo
  no Iguatemi?"*, *"programação do Cinemark Pier 21 amanhã"* (sem filme = todos
  os filmes em cartaz). Sem cidade no pedido, assume **Brasília** — valor
  **hardcoded** (`_CIDADE_PADRAO` em `bot/services/cinema.py`), de propósito não
  configurável via `.env`, porque o bot é de Brasília; pra mudar, edite a
  constante. Nomeando outra cidade (*"Eldorado São Paulo"*) resolve lá. Cinema
  de outra rede (Kinoplex, Cinépolis…) cai automaticamente na busca web. Sem
  chave de API.
- **Voz (STT)**: áudio transcrito via **Gemini multimodal** (default
  `gemini-3.5-flash`) ou **OpenAI Whisper/gpt-4o-transcribe** — selecionável por
  usuário com `/voice gemini|openai`. Aceita OGG/Opus nativo sem ffmpeg. Quando
  a cadeia Gemini inteira falha (503/timeout/etc), o bot **cai automaticamente
  no Whisper** se `OPENAI_API_KEY` estiver configurada — o áudio sempre vira
  texto.
- **Imagens (visão)**: mande uma foto (com/sem caption) — o bot analisa via LLM
  agente (OCR de recibo/boleto, leitura de placa, resumo de screenshot…), e
  pode acionar tools. Provider de visão configurável (`/provider_visao`).
- **Multi-provider LLM**: Anthropic, OpenAI, Gemini (com modelos 2.5 e 3.x).
  Troca em runtime via `/provider`; preferência persistida por usuário. O
  **modelo** de cada provider também é escolhível por id — `/provider modelos
  [provider]` **lista dinamicamente** o que a Models API oferece (modelo novo
  aparece sozinho, ex.: Sonnet 5) e `/provider anthropic <id>` | `/provider
  openai <id>` | `/provider gemini <id>` fixa o modelo (por usuário; sem id
  volta ao `.env`). `/voice modelos` e `/provider_visao modelos` filtram por
  modalidade (áudio / imagem).
  Prompt caching no Anthropic pra reduzir custo; no Gemini o caching implícito
  (2.5/3.x) aproveita o mesmo prefixo estável. Para isso o prefixo `system +
  tools` é mantido fixo — data/hora e o resumo de memória entram na mensagem do
  usuário (via `inject_context`), não no system prompt, pra não furar o cache a
  cada minuto. O uso de tokens (incl. `cached`) é logado nos dois providers.
- **Acesso restrito por senha** (`ACCESS_PASSWORD`): só `/start` responde a
  quem não autenticou (o `/help` exige senha — ele expõe o guia inteiro de
  features), e a senha tem freio de força-bruta (5 tentativas → 15 min de
  espera, contagem em memória). Isolamento por `telegram_user_id`.
  **Multi-usuário** simultâneo (família, casal): SQLite
  configurado em modo WAL + `busy_timeout`, cada user tem seu próprio
  provider/modelo/STT/`firebase_uid`/lembretes/lista/financeiro.

## Comandos

### Agente de execução de código (owner-only)

Estilo Claude Code dentro do bot: escreve, **executa** e itera código num
workspace isolado (`./workspace`), pesquisa documentação na web
(WebSearch/WebFetch nativos) e entrega os arquivos prontos pelo Telegram.
Só o usuário com `OWNER_TELEGRAM_ID` vê/usa — pros demais o recurso não existe.

| Comando | Descrição |
|---|---|
| `/agente <tarefa>` | Inicia a tarefa em background; progresso numa mensagem editada |
| texto/voz livre | `"constrói um app que..."` aciona via tool `executar_agente`; por voz com slash: `"barra agente ..."` |
| reply em TTL | **Responder (reply)** à mensagem de entrega (resumo ou arquivos) **continua a mesma sessão** (resume); texto solto segue como chat normal |
| `/agente_fim` | Encerra a janela de continuação antes do TTL |
| `/agente_parar` | Interrompe a tarefa em andamento |
| `/agente_status` | Rodando há quanto tempo / sessão ativa |
| `/agente_config` | Ajustes finos em runtime, sem restart: `modelos` (lista dinâmica da API), `modelo opus\|sonnet\|haiku` (ou id `claude-*`, validado contra a lista viva), `timeout 1800`, `turnos 20`, `custo 5`, `ttl 60`, `padrao` (volta ao `.env`) |
| agendado (cron) | *"todo dia útil 7h, roda o agente pra..."* — execução recorrente via scheduler; ver [Tarefas e lembretes](#tarefas-e-lembretes) |

### Cognição — demandas fora do catálogo (owner-only)
| Comando | Descrição |
|---|---|
| (automático) | Pedido de ação que nenhuma tool cobre → o bot **oferece o agente** com botão e custo estimado (nada roda sem clique) |
| (automático) | Cálculo/conversão/parsing na hora → o bot escreve e executa Python em sandbox local (env limpo, rlimits, timeout); resultado verbatim |
| `/tool_nova <o que faz>` | O agente **desenvolve uma tool nova** (código + teste offline) no workspace |
| `/tool_ativar <nome>` | Valida em subprocesso, roda o teste, mostra o código e espera o botão ✅ do dono; ativa sem restart e sobrevive a deploys (`/app/data/tools_dinamicas`) |
| `/tools_dinamicas` | Lista as tools dinâmicas ativas |
| `/tool_rm <nome>` | Remove (manda o `.py` de backup no chat antes) |

Guardrails: 1 tarefa por vez; env do agente com **whitelist** (nunca vê
`BOT_TOKEN`/senhas); deny rules de leitura/escrita fora do workspace
(`/app/data`, `/app/bot`) + hook que bloqueia `Bash` nesses paths;
`max_turns`, timeout e **teto de custo por tarefa** (`max_budget_usd`) —
e, pra execuções agendadas, teto **diário** opcional
(`AGENT_CRON_DAILY_BUDGET_USD`); `mem_limit: 2g` no compose protege o host.
Com `AGENT_GITHUB_TOKEN` (fine-grained PAT restrito aos repos permitidos) o
agente também clona privados, commita, faz push e abre PRs via `git`/`gh`.

#### Arquivos anexados (uploads)

Owner-only: anexe um documento no chat e ele é salvo em
`./workspace/uploads/` (persiste no host; máx 20 MB — limite de download da
Bot API). Caption `guarda como <nome.ext>` renomeia; **PDF sem caption**
continua indo pra análise multimodal (caption `guarda` força salvar).
`/arquivos` lista, `/arquivos baixar <nome>` manda o arquivo de volta no
chat (≤ 50 MB), `/arquivos apagar <nome>` remove — em linguagem natural
também: *"que arquivos você tem salvos?"* (tool `listar_arquivos`). Como a
pasta fica no workspace do agente, o fluxo natural é anexar a planilha hoje
e amanhã pedir */agente pega o uploads/planilha.xlsx e cruza com…*

#### SSH / rede local (ex.: backup de pasta de outra máquina)

O container está na rede bridge do Docker com saída pra LAN, e a imagem traz
`openssh-client` e `rsync`. Autenticação **somente por chave** (nunca mande
senhas no chat: o prompt vai pro histórico do Telegram e pra API da
Anthropic, e os comandos executados aparecem na mensagem de progresso).
Setup único, no host do bot:

```bash
mkdir -p workspace/.ssh
ssh-keygen -t ed25519 -f workspace/.ssh/id_ed25519 -N ""
cat workspace/.ssh/id_ed25519.pub  # → authorized_keys do user remoto
```

Na máquina remota, use um user **dedicado e sem sudo**; ideal: prefixe a
chave no `authorized_keys` com `command="rrsync -ro /pasta"` pra travá-la em
rsync somente-leitura daquela pasta — via SSH o confinamento do workspace
não se aplica, a chave define o alcance do agente lá. A chave fica em
`./workspace/.ssh` (montada no container, visível pro agente, **não** é
entregue no Telegram por já existir antes da tarefa). Aí é só pedir:

> /agente backup via rsync da pasta /home/fulano/docs da máquina
> 192.168.1.50, user backup, chave .ssh/id_ed25519, pra backups/\<data\>

Backups ficam em `./workspace` no host; pro Telegram só vão arquivos
≤ 50 MB. Recorrente sem custo de API: peça ao agente um `backup.sh` testado
uma vez e agende como shell (*"todo dia 3h roda @silencioso bash
/app/workspace/backup.sh"*).

### Agente proativo
| Comando | Descrição |
|---|---|
| `/proativo_on` / `/proativo_off` | Liga/desliga os avisos automáticos |
| `/proativo` | Status e janelas |
| `/proativo_agora [briefing]` | Força a checagem agora (ignora dedup; `briefing` testa o resumo matinal) |

### Trânsito casa↔trabalho
| Comando | Descrição |
|---|---|
| `/transito_agora casa` \| `/transito_agora trabalho` | Força consulta agora (rota preferida + alternativa) |
| `/transito_on` / `/transito_off` | Liga/desliga o vigia de trânsito (seg-sex); a linha diária já vem no briefing |
| `/transito_at HH:MM` | Informa o horário de saída (âncora da janela do alerta, −2h/+30min) |
| `/transito_alerta_on` / `/transito_alerta_off` | Liga/desliga alerta proativo |

### Medidas Provisórias — pauta do Congresso
| Comando | Descrição |
|---|---|
| `/congresso_agora` | Força resumo da semana agora |
| `/congresso_on` / `/congresso_off` | Assina/desassina o digest semanal (segunda) |
| `/congresso_at HH:MM` | Muda o horário do digest |
| `/congresso_reset` | Zera marca de envio da semana |

### Medidas Provisórias — publicação no Diário Oficial (DOU)
| Comando | Descrição |
|---|---|
| `/mp_dou_on` / `/mp_dou_off` | Assina/desassina o acompanhamento de MPs novas no DOU (alimenta o agente proativo) |
| `/mp_dou_agora [AAAA-MM-DD]` | Busca agora (data opcional); entrega a nota técnica + DOCX |

> Por voz/texto: *"saiu MP nova hoje?"* lista número + ementa. A nota completa
> + DOCX vêm por `/mp_dou_agora` ou pelo botão "gerar nota" do aviso proativo.

### Gerenciador financeiro
| Comando | Descrição |
|---|---|
| `/financeiro_setup` | Configura a service account (envie o JSON) e o UID do Firebase |
| `/financeiro_backup` | Copia o Firestore agora, grava local e manda o JSON no chat |
| `/financeiro_backups` | Lista as cópias locais |
| `/financeiro_restaurar [nome]` | Restaura de um backup local; sem argumento, abre 10 min pra você enviar o JSON |

> **Backup/restore** — ver [Backup do gerenciador financeiro](#backup-do-gerenciador-financeiro).

> O resto é por voz/texto. Saldo: *"qual meu saldo?"*, *"quanto sobrou esse
> mês?"* → devolve o cabeçalho **Visão Geral** do app (saldo bancário atual,
> entradas/saídas do mês, total em investimentos). Lançamentos: *"paguei conta
> de luz 180"*, *"recebi 5 mil de salário"*, *"aportei 1000 no Tesouro IPCA+
> 2035"*. **Investimentos** (ações/FIIs/ETFs/RF/fundos/cripto): *"comprei 10
> HGLG11 a 168,50"*, *"vendi 50 ITUB4 a 32,10"*, *"lista meus investimentos"*
> (mostra Tesouro + carteira agrupados por classe, com posição, PM, P&L,
> proventos — réplica do painel Visão geral). Análise: *"como tá meu cartão?"*,
> *"quanto gastei com alimentação em maio?"*, *"compara maio e junho"*.

### Rota com sua localização
| Comando | Descrição |
|---|---|
| `/rota casa` \| `/rota trabalho` | Atalho — usa `HOME_COORDS` / `WORK_COORDS` |
| `/rota <endereço>` | Geocoda o endereço e calcula a rota a partir da sua localização |

O bot envia um botão **📍 Enviar localização** (não persiste a localização).

### Viagens (voos e hotéis)

> Tudo por texto/voz livre — não há slash commands dedicados.

**Busca pontual:**
- *"voo de BSB pra GRU no dia 20/07"* → melhor oferta (companhia, horários, preço, link)
- *"voo ida e volta BSB→GRU, saindo 20/07 voltando 27/07"*
- *"hotel em Florianópolis de 10 a 14/01 para 2 pessoas"*
- *"passagem executiva GRU→JFK para 2 adultos em 15/08"*

**Watches diários (monitor de preço):**

| Intenção | Exemplo |
|---|---|
| Criar watch de voo | *"monitora passagem BSB→GRU 20/07 e me avisa se cair"* |
| Watch com teto | *"cria alerta se o voo ficar abaixo de R$ 800"* |
| Criar watch de hotel | *"monitora hotel em SP de 10 a 12/07, teto R$ 300/noite"* |
| Listar watches | *"lista meus watches de viagem"* |
| Cancelar watch | *"cancela o watch 3"* |

O bot verifica 1x/dia (padrão 8h BRT). Sem teto definido, avisa sempre que bater um novo mínimo histórico. Requer `SERPAPI_KEY`.

### Memória persistente de fatos

> Tudo por texto/voz — sem slash commands.

O LLM salva fatos automaticamente quando você conta algo sobre si, ou você pede explicitamente. Os fatos sobrevivem a restart do container e ficam disponíveis em qualquer sessão futura.

| Intenção | Exemplo |
|---|---|
| Salvar fato | *"lembra que minha esposa se chama Dani"* |
| Salvar preferência | *"meu editor preferido é nvim"* |
| Salvar dado de saúde | *"tenho alergia a amendoim"* |
| Consultar tudo | *"o que você sabe sobre mim?"* |
| Consultar um fato | *"como eu disse que prefiro café?"* |
| Esquecer um fato | *"esquece meu editor preferido"* |

Chaves são snake_case curto (ex: `esposa_nome`, `alergia`, `editor_preferido`). Um fato com a mesma chave sobrescreve o anterior.

### Memória de conversa (contexto persistente)

Três camadas, com defaults fixos no código (uma config opcional no `.env`):

1. **Contexto que sobrevive a restart** — toda mensagem do chat livre é
   gravada em `chat_log` (write-through). No boot o bot re-hidrata o que
   ainda está no TTL de 30 min: deploy/restart deixa de "apagar" a conversa.
2. **Resumo rolante (longo prazo)** — quando turnos saem do contexto
   (estouro de 10 turnos ou TTL), o **mesmo provider/modelo do seu
   `/provider`** compacta o que é duradouro num resumo ≤ ~1.500 chars por
   usuário, injetado no system prompt (nenhum modelo hardcoded). *"Aquele
   plano que montamos ontem"* passa a funcionar dias depois.
   Como compactar é tarefa mecânica, dá pra apontar essa etapa (e só ela) pra
   um modelo barato com `MEMORY_SUMMARY_MODEL=provider:modelo` no `.env`
   (ex.: `gemini:gemini-3.1-flash-lite`); vazio = segue o `/provider`.
3. **Busca no histórico** — tool `buscar_historico` com FTS5 do SQLite
   (fallback `LIKE`): *"o que eu te falei sobre o orçamento da reforma?"*
   responde com trechos datados de conversas antigas.

| Comando | Descrição |
|---|---|
| `/reset` | Limpa o contexto atual (RAM + janela re-hidratável) |
| `/reset_memoria` | Apaga o resumo de longo prazo (se reconstrói depois) |
| `/reset_memoria tudo` | Apaga resumo **e** todo o histórico pesquisável |

Retenção do histórico: 90 dias (purge diário às 3h). Privacidade: as
conversas ficam em texto puro no `concierge.db` local — o backup do banco
passa a conter conversas.

### Tarefas e lembretes
| Comando | Descrição |
|---|---|
| `/nova <texto>` | Cria tarefa |
| `/tarefas` | Lista tarefas abertas |
| `/feito <id>` | Marca tarefa como concluída |
| `/lembrar <texto> em 2h \| amanhã 09:00` | Cria lembrete com horário |
| `/lembretes` | Lista lembretes pendentes |
| `/apagar_lembrete <id>` | Apaga um lembrete pendente |
| `/agendar_comando <tipo> [args] <quando>` | Agenda uma ação automática (`transito_casa`/`transito_trabalho`/`congresso`/`clima`/`chat`; owner também: `agente`/`shell`) |

> Também por texto/voz livre: *"me lembre de pagar o boleto amanhã 10h"*,
> *"todo domingo 20h me manda o resumo da semana"*, *"apaga o lembrete 5"*.

**Recorrência cron** — além dos presets (`daily`, `weekday`, `weekend`,
`weekly:<dias>`, `monthly`), qualquer agendamento aceita `cron:<expressão de
5 campos>` (avaliada no fuso do usuário, intervalo mínimo de 10 min). Pedidos
como *"a cada 2 horas"* ou *"dia 1 e 15 às 9h"* viram cron automaticamente
via chat. Tipos owner-only:

- **`agente`** — roda o [agente de execução](#agente-de-execução-de-código-owner-only)
  com a tarefa dada (sessão sempre nova, progresso e artefatos como no
  `/agente`). Se o agente estiver ocupado no disparo, o scheduler re-tenta a
  cada tick até despachar.
- **`shell`** — executa um comando **fixo** no shell do container, sem LLM
  (custo zero, determinístico): backups, healthchecks, limpeza. Timeout de
  300s, saída (cap 3000 chars) + exit code no chat; prefixo `@silencioso`
  só notifica em falha. Roda com env mínimo (sem tokens do bot), `cwd` no
  workspace.

### LLM e utilitários
| Comando | Descrição |
|---|---|
| `/ping` | Testa o LLM atual (provider e modelo) |
| `/provider anthropic\|openai\|gemini` | Troca o LLM. Fixa o modelo por id: `/provider anthropic claude-sonnet-5` \| `/provider openai gpt-5.1` \| `/provider gemini <id>` (ou aliases `3.5`\|`3.1-pro`\|`pro`\|`flash`). Sem id volta ao `.env` |
| `/provider modelos [provider]` | Lista dinâmica dos modelos disponíveis na API (metadata, não gasta token) |
| `/provider_visao anthropic\|openai\|gemini\|auto` | Provider só para imagens (auto = segue o `/provider`). `/provider_visao modelos` lista os que aceitam imagem |
| `/voice gemini\|openai` | Provider da transcrição de voz (Gemini multimodal vs Whisper). `/voice modelos` lista os que aceitam áudio |
| `/dou_provider [provider] [id]` | Motor da **nota técnica** do DOU, separado do chat (ex.: `/dou_provider gemini 3.1-lite`, `/dou_provider opus`, `/dou_provider padrao`). Ajusta latência/qualidade sem mexer no `.env` |
| `/reset` | Limpa o contexto da conversa livre |
| `/start` | Início + fluxo de senha |
| `/help` | Lista todos os comandos |

Mensagens de texto sem `/` são chat livre com o LLM atual.

### Mensagens de voz

Mande um áudio. O bot transcreve e roteia:

- Transcrição começa com `/` → executa o comando.
- Caso contrário → chat livre, com o mesmo contexto de 30 min em RAM.

**Provider de STT** (`/voice` ou `VOICE_STT_PROVIDER`):

- `gemini` (default, `gemini-3.5-flash`): multimodal; além de transcrever, faz
  a **conversão voz→/comando** (atalhos abaixo). Em 503/sobrecarga, tenta
  fallback de modelo automaticamente (`3.1-flash-lite` → `3.1-pro`). Se TODA a
  cadeia falhar e `OPENAI_API_KEY` estiver configurada, **cai automaticamente
  no Whisper** como último recurso.
- `openai` (Whisper / `gpt-4o-transcribe`): transcrição **literal** e estável;
  **não** dispara os atalhos de slash por voz (cai sempre no chat livre).

Atalhos de comando por voz (provider `gemini`):

1. **Slash literal**: *"barra trânsito agora casa"* → `/transito_agora casa`.
   Vale pra **qualquer** comando do bot — a tabela de voz é gerada a partir dos
   handlers e um teste (`tests/test_voice_dispatch.py`) falha se algum comando
   novo ficar de fora.
2. **Trânsito**: *"trânsito para casa"*, *"trânsito pro trabalho"* → `/transito_agora …`.
3. **Congresso**: *"pauta de MP do congresso agora"* → `/congresso_agora`.
4. **Rota**: *"rota para casa"*, *"como chegar em Avenida Paulista 1000"* → `/rota …`.
5. **Busca**: *"busca X"*, *"pesquisa X"*, *"google X"* → `/buscar …`.

> Pedidos de trânsito casa↔trabalho no chat livre (voz `openai` ou texto)
> devolvem a **mesma mensagem** do `/transito_agora` (2 rotas, tempo atual vs
> típico, link do mapa) — sem paráfrase do LLM. Idem congresso, consulta de MP,
> pauta de comissão da Câmara, sessões de cinema (Cinemark) e a lista de
> lembretes: saída **verbatim**, o modelo não reformata nem inventa dado.

O bot ecoa a transcrição antes da resposta. Áudios acima de `VOICE_MAX_SECONDS`
(default 120s) são rejeitados. Para desativar: `VOICE_ENABLED=false`.

### Modo tradutor (voz ↔ voz)

| Comando | Ação |
|---|---|
| `/tradutor <idioma>` | liga o modo (ex.: `/tradutor japonês`, `/tradutor en`) |
| `/tradutor off` | desliga (ou fale *"desliga o tradutor"* no próprio áudio) |
| `/tradutor` | status |
| `/tradutor_provider` | mostra motor + modelo atual |
| `/tradutor_provider openai\|gemini [id]` | escolhe o motor (e opcionalmente o modelo de entendimento por id; aliases do Gemini valem: `3.1-lite`) |
| `/tradutor_provider modelos [provider]` | lista dinâmica só de modelos com **entrada de áudio** |
| `/tradutor_provider padrao` | volta ao `.env` |

Com o modo ligado, **todo áudio** vira tradução (texto + nota de voz); a
transcrição normal/atalhos ficam suspensos até o `off`. Cada áudio é avaliado
sozinho: fala em português → sai no idioma-alvo; fala **já no idioma-alvo** →
volta em **português** (via dupla, sem regra de alternância). O motor governa
entendimento **e** voz juntos por coerência de privacidade: `openai`
(Whisper + GPT + `gpt-4o-mini-tts`; não treina com o dado — default) ou
`gemini` (multimodal + TTS; tier grátis pode treinar). A voz sai como bolha
de nota de voz do Telegram (OGG/Opus via ffmpeg, incluído na imagem Docker).

### Modo viagem

| Comando | Ação |
|---|---|
| `/viagem <destino> DD/MM a DD/MM [moeda <nome>]` | configura (ex.: `/viagem Tóquio 01/11 a 15/11 moeda iene`) |
| `/viagem` | status |
| `/viagem off` | desliga antes do fim |

Na configuração o bot geocoda o destino (Google) e resolve o **fuso** (Time
Zone API, mesma chave do Maps). Durante o período: clima do briefing = destino;
lembretes, `ToolContext` e **janelas do proativo** no horário local (cada
usuário é avaliado no seu fuso efetivo); cotação da moeda local no briefing
(se configurada). Período sem ano rola pro futuro (`28/12 a 03/01` cruza o
ano). No fim do período desliga sozinho. Sem chave do Maps, avisa e mantém
clima/fuso de casa. Por usuário (casal: cada um ativa o seu).

Validações na configuração (erram alto na hora, não semanas depois no
briefing): a **moeda** é consultada na hora e, se não for reconhecida, o bot
avisa que ela **não** vai aparecer no briefing; o **fuso** só é gravado se o
`zoneinfo` resolver; e período **maior que 180 dias** é recusado (datas
invertidas viravam uma viagem de ~1 ano já ativa). A moeda aceita nome
composto (*"moeda peso argentino"*).

## Stack

- Python 3.12, aiogram 3 (long polling)
- SQLAlchemy 2 async + aiosqlite (SQLite em volume; **modo WAL** +
  `busy_timeout=5000` + `synchronous=NORMAL` aplicados em `connect`)
- httpx async, BeautifulSoup4
- pydantic-settings, python-json-logger
- SDKs: `anthropic`, `openai`, `google-genai` (1.x — chat com tools, visão,
  STT de voz e Google Search grounding). O `google-genai` é HTTP (não usa o
  antigo `google-generativeai`/gRPC, que pendurava em ARM/docker).
- `firebase-admin` (gerenciador financeiro / Firestore)
- `python-docx` (nota técnica das MPs no template institucional)
- `dateparser` (lembretes em português)
- `ffmpeg` (na imagem Docker — converte o TTS do modo tradutor pra OGG/Opus,
  a bolha de nota de voz do Telegram)

## Configuração

```bash
cp .env.example .env
# preencher: BOT_TOKEN, ACCESS_PASSWORD, ANTHROPIC_API_KEY / OPENAI_API_KEY /
#            GEMINI_API_KEY, GOOGLE_MAPS_API_KEY, HOME_COORDS, WORK_COORDS,
#            ROUTE_GOOGLE_MAPS_URL (opcional), TIMEZONE
```

A previsão do tempo (Open-Meteo) usa `HOME_COORDS`, sem chave própria.

### Agente proativo

```bash
PROACTIVE_ENABLED=true          # gate global (o usuário ainda precisa de /proativo_on)
PROACTIVE_HOURS=7,13,19         # janelas BRT (CSV)
PROACTIVE_BRIEFING_HOUR=7       # hora do briefing matinal
PROACTIVE_LOOKAHEAD_HOURS=48    # antecedência de vencimentos (em toda janela até vencer)
PROACTIVE_USE_LLM=false         # false = texto determinístico (barato, sem alucinar)
```

### Viagens (SerpAPI)

```bash
SERPAPI_KEY=...          # cadastro em https://serpapi.com (plano free inclui 100 buscas/mês)
TRAVELS_ALERT_HOUR=8     # hora BRT em que os watches diários são verificados (padrão: 8)
```

Sem `SERPAPI_KEY` as tools de viagem ficam desabilitadas mas não causam erro.

A **mesma** `SERPAPI_KEY` alimenta a tool **`buscar_preco`** (preço de produto
via Google Shopping: preço + loja + link direto do anúncio — `buscar_web` não
serve aqui porque o marketplace bloqueia e o link sai genérico). A cota é
**compartilhada** com voo/hotel. Se o SerpAPI ficar sem cota ou fora do ar,
`buscar_preco` **cai automaticamente** pra busca web (`search_and_read`),
devolvendo preço aproximado — nunca erro duro.

### Busca web (`buscar_web` / `/buscar`)

Busca **e lê** o corpo das páginas (markdown renderizado, com JS) — permite
responder perguntas cujo dado só existe dentro da página e muda com o tempo:
horário de funcionamento de uma loja, preços, cardápios. A busca web **nativa**
(snippets) acha a página certa mas não traz esses dados; só lendo a página eles
aparecem.

> **Cinema é exceção:** sessão/programação da **Cinemark** vai pela API
> dedicada (ver [Cinema (Cinemark)](#funcionalidades)), não pelo `buscar_web` —
> o `/buscar` detecta a intenção e roteia pra lá; só cai pra web se for outra
> rede. A data local de Brasília é injetada no prompt de síntese, pra "hoje"/
> "amanhã" não saírem um dia adiantados (o LLM resolvia em UTC).

Dois caminhos usam isso:
- **Chat livre / voz** → o agente aciona a tool `buscar_web` quando faz sentido.
- **Comando `/buscar <termo>`** (e por voz: *"busca X"*, *"pesquisa X"*,
  *"procura X"*, *"google X"*) → lê página + síntese curta, e **cai pra busca
  nativa** (Anthropic `web_search` / Gemini `google_search`) só se nenhum
  backend de leitura estiver configurado ou todos falharem.

#### Backends (primário → fallback)

```bash
WEBSEARCH_BACKEND=searxng     # primário: "searxng" (padrão) ou "firecrawl"
WEBSEARCH_FALLBACK=true       # se o primário falhar, tenta o outro

# SearXNG (self-hosted, custo ZERO) — primário recomendado
SEARXNG_URL=http://192.168.1.50:8080
JINA_API_KEY=                 # opcional (Jina Reader lê os links); sobe o rate limit

# Firecrawl (turnkey, gasta créditos) — fallback por padrão
FIRECRAWL_API_KEY=...         # https://www.firecrawl.dev → Dashboard → API Keys (free tier)
```

Como funciona o `search_and_read` (`bot/services/websearch.py`):

1. Tenta o backend de `WEBSEARCH_BACKEND`. Um backend **sem credencial é
   pulado** (não conta como falha) — dá pra rodar só com um dos dois.
2. **SearXNG**: `GET {SEARXNG_URL}/search?q=...&format=json` pega os links →
   **Jina Reader** (`https://r.jina.ai/<url>`) lê cada um. Resultado vazio
   (ex.: engines em 429) conta como falha → aciona o fallback.
3. **Firecrawl**: `search + scrape` num call só.
4. Se o primário falhar e `WEBSEARCH_FALLBACK=true`, o outro é tentado.

O contrato é o mesmo pros dois backends, então a escolha é só de configuração —
o agente e a tool `buscar_web` não mudam.

> **Instalar o SearXNG:** passo a passo em
> [Setup de serviços externos → SearXNG](#searxng-backend-primário-de-busca-web).

### Voz (STT)

```bash
VOICE_ENABLED=true
VOICE_MAX_SECONDS=120
VOICE_STT_MODEL=gemini-3.5-flash         # geração nova, estável
VOICE_STT_PROVIDER=gemini                # gemini | openai
VOICE_STT_OPENAI_MODEL=gpt-4o-mini-transcribe
```

### Modo tradutor (TTS)

```bash
TRANSLATOR_TTS_PROVIDER=openai                     # openai | gemini (default por usuário via /tradutor_provider)
TRANSLATOR_TTS_OPENAI_MODEL=gpt-4o-mini-tts
TRANSLATOR_TTS_OPENAI_VOICE=alloy
TRANSLATOR_OPENAI_CHAT_MODEL=gpt-4o-mini           # tradução do texto no caminho openai
TRANSLATOR_TTS_GEMINI_MODEL=gemini-2.5-flash-preview-tts
TRANSLATOR_TTS_GEMINI_VOICE=Kore
TRANSLATOR_STT_GEMINI_MODEL=gemini-3.5-flash       # entendimento no caminho gemini
```

Todos overridáveis por `.env` (nomes de modelo de TTS mudam com frequência);
o provider/modelo por usuário se ajusta em runtime via `/tradutor_provider`.

### Aniversário do dono

```bash
OWNER_BIRTHDAY=24/08   # DD/MM; mensagem calorosa 1x/ano, entre a hora do
                       # briefing e o meio-dia — no FUSO EFETIVO do dono, então
                       # em viagem chega às 7h de onde ele está, não de Brasília.
                       # A janela é larga de propósito: o dedup é anual, e um
                       # deploy às 7h01 não pode custar a mensagem do ano.
                       # (independe do proativo; vazio desliga)
```

### Monitor de MPs no DOU

```bash
# credencial do Inlabs (cadastro gratuito em inlabs.in.gov.br/acessar.php)
INLABS_EMAIL=...
INLABS_PASSWORD=...
DOU_MP_HOUR=18                  # horário BRT mencionado nas mensagens
DOU_MP_PROVIDER=gemini          # gemini (mais barato) | anthropic
DOU_MP_GEMINI_MODEL=gemini-3.5-flash         # geração nova, estável
DOU_MP_GEMINI_MODEL_FALLBACK=gemini-3.1-flash-lite  # rede pra 503/JSON truncado
DOU_MP_WEB_RESEARCH=true        # pesquisa de contexto via busca web
DOU_PORTAL_FALLBACK=true        # portal in.gov.br como verificador primário
DOU_PLANALTO_ENABLED=true       # rede de captura sequencial no Planalto
```

#### Três redes, porque índice não é realidade

O portal do in.gov.br é o **verificador primário**, mas ele indexa por
`artType` — e MP publicada em **edição extra** pode não entrar como
`"Medida Provisória"`. Em 11/09/2026 a busca por MP em 11/09 devolveu **zero**
enquanto a MP 1.391 existia; o portal, fonte única desde a saída do Inlabs,
respondeu *"houve DOU e NENHUMA Medida Provisória"* e o dia recebeu baixa. MP
perdida em silêncio.

As redes que fecham isso, em ordem de confiabilidade:

| rede | pergunta que faz | pega o quê |
|---|---|---|
| **Planalto** (`DOU_PLANALTO_ENABLED`) | *existe MP com número acima da última entregue?* | tudo — não depende de data, edição ou fila de dias |
| **Despacho** no índice | *o índice tem "Encaminhamento ao Congresso Nacional do texto da MP nº X"?* | MP citada em ato oficial que o índice não traz |
| **Portal** por `artType` | *há MP indexada no dia D?* | o caso comum |

A rede do Planalto funciona porque a numeração de MP é sequencial e a URL é
determinística (`/ccivil_03/_ato<quadriênio>/<ano>/mpv/mpv<n>.htm`): existir é
`200`, não existir é `404`. Isso troca *inferir ausência de um índice
incompleto* por **evidência positiva de existência** — e recupera MP mesmo de
dia que já foi dado como checado.

Como consequência, **dia com edição extra e zero MP não recebe mais baixa**: o
bot diz que não dá pra afirmar, em vez de afirmar que não houve MP.

Reusa `GEMINI_API_KEY` / `ANTHROPIC_API_KEY` conforme o provider. A detecção
de MP nova roda dentro do **agente proativo** (assine com `/mp_dou_on`); a nota
técnica completa vem por `/mp_dou_agora` ou pelo botão do aviso. A geração é
feita com `thinking_budget=0` (o thinking automático consumia o orçamento de
tokens e truncava o JSON estruturado) e o fallback dispara também em
`JSONDecodeError`/timeout, não só em quota.

### Cotação de carteira (B3)

```bash
BRAPI_TOKEN=...     # cadastro gratuito em https://brapi.dev
```

Usado na **revisão de carteira** do agente proativo (última janela do dia,
ex.: 19h): busca o preço de mercado de ações/FIIs/ETFs via brapi.dev, grava o
`currentPrice` no Firestore (o app web passa a mostrar P&L real também) e
manda uma mensagem com **investido vs valor de mercado + P&L** por ativo.
Tesouro Direto fica de fora (valor projetado, sem ticker de bolsa); cripto não
é coberto. Sem `BRAPI_TOKEN`, a revisão é pulada sem afetar o resto.

### Gerenciador financeiro (Firestore)

Configure em runtime com `/financeiro_setup` (envie o JSON da service account
do Firebase e informe o UID). As credenciais ficam no SQLite (`kv_settings`),
não no `.env`. Integra com o app externo *gerenciador-financeiro* — usa as
mesmas chaves do `state` no Firestore (`bankTransactions`, `cardEntries`,
`treasuryHoldings`, `investments.assets`) e nunca altera o schema. Cálculos de
saldo, projeção do Tesouro pra hoje e métricas dos ativos (PM/posição/P&L)
replicam as fórmulas do `src/store.jsx`/`src/investimentos.jsx` do app.

### Agente de execução (Claude Code headless)

Passos manuais pra ligar (depois do rebuild):

1. **`OWNER_TELEGRAM_ID`** (obrigatório): seu ID numérico do Telegram (pegue
   com o @userinfobot). Vazio = agente desabilitado.
2. **`ANTHROPIC_API_KEY`**: o agente reusa a chave já configurada. Atenção a
   custo — cada tarefa consome mais tokens que um chat; `AGENT_MAX_COST_USD`
   (default US$ 1,50) limita o gasto **por tarefa**.
3. **`AGENT_GITHUB_TOKEN`** (opcional): fine-grained PAT em GitHub → Settings →
   Developer settings → Fine-grained tokens, selecionando **apenas os repos**
   que o agente pode tocar (Contents read/write + Pull requests read/write).
   Sem ele o agente só clona repositórios públicos.
4. **Rebuild**: `git pull && docker compose build && docker compose up -d`
   (a primeira build instala Node 22 + Claude Code CLI + git + gh — demora
   mais no Pi).
5. Ajustes finos (`AGENT_MODEL`, `AGENT_TIMEOUT_SECONDS`, `AGENT_MAX_TURNS`,
   `AGENT_MAX_COST_USD`, `AGENT_SESSION_TTL_MINUTES`) têm default no `.env.example`
   e podem ser mudados **em runtime** via `/agente_config`, sem restart — os
   overrides ficam em `data/agent_config.json` e sobrevivem a reinício.
6. **`AGENT_CRON_DAILY_BUDGET_USD`** (opcional, **default 5**; `0` = sem teto):
   limite diário somado das execuções **agendadas** (cron) do agente. Atingiu o
   teto, as ocorrências do dia são puladas (aviso 1×/dia). Contador em memória —
   zera no restart.

Limitações de desenho: a execução vive dentro da tarefa (processos longos,
tipo um servidor web, morrem no fim/timeout; o compose não expõe portas) e o
conteúdo web que o agente lê é não-confiável — por isso env limpo + workspace
confinado + revisão humana dos artefatos.

### Google Maps

A `GOOGLE_MAPS_API_KEY` é usada para **Directions API** (digest e
`/transito_agora`), **Geocoding API (New)** (`/rota <endereço>`, endpoint
v4beta) e **Places API (New)** (tool `buscar_local`: telefone/endereço/horário
de funcionamento oficial de estabelecimentos). Habilite as três no Google
Cloud. Sem Geocoding, os atalhos (`/rota casa`/`trabalho`) ainda funcionam;
sem a Places API (New), `buscar_local` retorna 403.

> **Por que `buscar_local` e não `buscar_web` pra contato de lugar?** Telefone/
> endereço/horário de estabelecimento mora no painel estruturado do Google; a
> busca web (SearXNG/Firecrawl) cai em agregadores com dado secundário/errado.
> O agente é instruído a usar `buscar_local` (Places API) pra essa categoria.

### Rota preferida (`ROUTE_GOOGLE_MAPS_URL`)

Trace a rota habitual no Google Maps **com paradas intermediárias** →
Compartilhar → Copiar link → cole em `ROUTE_GOOGLE_MAPS_URL`. O bot extrai os
waypoints e compara com a melhor alternativa do Google em tempo real.

## Setup de serviços externos

Tutoriais de instalação dos requisitos auto-hospedados. (APIs gerenciadas —
Anthropic, Gemini, SerpAPI, Firecrawl, Google Maps — são só uma chave no
`.env`; ver [Configuração](#configuração).)

### SearXNG (backend primário de busca web)

O `buscar_web` usa **SearXNG** (metabusca self-hosted, custo zero) como
primário e Firecrawl como fallback. O SearXNG roda em qualquer máquina da sua
rede (inclusive um Orange Pi/Raspberry antigo) — só precisa de Docker e ser
alcançável pelo bot na LAN. Aponte `SEARXNG_URL` pro IP:porta dele.

**1. Pré-checagem**
```bash
uname -m            # aarch64 (ok) | armv7l (32-bit, ver nota no fim)
docker --version    # sem docker:  curl -fsSL https://get.docker.com | sh
sudo systemctl enable --now docker
```

**2. Estrutura + `docker-compose.yml`**
```bash
sudo mkdir -p /opt/searxng/config && cd /opt/searxng
sudo tee docker-compose.yml >/dev/null <<'YAML'
services:
  searxng:
    image: searxng/searxng:latest
    container_name: searxng
    restart: unless-stopped
    ports:
      - "8080:8080"                 # exposto na LAN (ver firewall no passo 6)
    volumes:
      - ./config:/etc/searxng
    environment:
      - SEARXNG_BASE_URL=http://0.0.0.0:8080/
      - SEARXNG_PORT=8080
    cap_drop: [ALL]
    cap_add: [CHOWN, SETGID, SETUID, DAC_OVERRIDE]
    mem_limit: 512m
    logging:
      driver: json-file
      options: { max-size: "10m", max-file: "3" }
YAML
```
> Sem Valkey/Redis de propósito: instância **privada** consumida só pelo bot →
> o limiter (anti-abuso de instância pública) fica off (passo 4), então Redis
> não é necessário. Menos um container = mais leve em hardware fraco.

**3. Primeiro boot** (gera o `config/settings.yml`)
```bash
sudo docker compose up -d && sleep 10 && ls config/
```
> Imagens recentes usam **granian** (não uwsgi) — só `settings.yml` é gerado,
> sem `uwsgi.ini`. É o esperado.

**4. Endurecer o `settings.yml`**
```bash
# secret aleatório (troca o placeholder)
sudo sed -i "s|ultrasecretkey|$(openssl rand -hex 32)|g" config/settings.yml
sudo nano config/settings.yml
```
Garanta estes blocos (`server.limiter: false` p/ instância privada; e
`json` em `search.formats` é **essencial** pra API):
```yaml
server:
  limiter: false
  public_instance: false
search:
  formats:
    - html
    - json
```

**5. Reinicia e valida o JSON**
```bash
sudo docker compose restart && sleep 5
curl -s 'http://localhost:8080/search?q=teste&format=json' | python3 -m json.tool | head -20
```
Esperado: JSON com `results: [...]`. Se vier HTML/`403`, o `json` em
`search.formats` não pegou ou o limiter ainda está on.

**6. Firewall (LAN-only)** — não exponha à internet:
```bash
sudo ufw allow from 192.168.0.0/16 to any port 8080 proto tcp
```

**7. No bot** (`.env` na máquina do Concierge):
```bash
WEBSEARCH_BACKEND=searxng
SEARXNG_URL=http://IP_DA_INSTANCIA:8080
```

**Operação / troubleshooting**
- Saúde dos engines: `http://IP:8080/stats/errors`. Se um engine der 429 (ex.:
  Brave, comum), desligue só ele — em `engines:` do `settings.yml`:
  ```yaml
  engines:
    - name: brave
      disabled: true
  ```
- Logs/uso: `sudo docker compose logs -f` · `sudo docker stats searxng --no-stream`
- Atualizar: `sudo docker compose pull && sudo docker compose up -d`
- **ARM 32-bit (`armv7l`)**: a imagem publica `linux/arm/v7`; se o `up` reclamar
  de *"no matching manifest"*, é hardware sem imagem oficial — use outra máquina.

## Rodar localmente

```bash
git clone https://github.com/srocupado/Bot-Telegram-Concierge.git && cd Bot-Telegram-Concierge
cp .env.example .env && nano .env          # preencha BOT_TOKEN, ACCESS_PASSWORD e as chaves
pip install -r requirements.txt && python -m bot
```

Atualizar depois:
```bash
git pull origin main && pip install -r requirements.txt && python -m bot
```

### Testes

```bash
pip install -r requirements-dev.txt
pytest
```

Cobrem a lógica **determinística** (funções puras, sem rede nem API):
seleção do melhor horário pra sair, parsing de horários, sessões de cinema,
quebra de mensagem longa (tag/cerca de código atravessando blocos), matemática
da fatura do cartão (fechamento em todos os dias do mês, parcelamento com dado
torto), freio da senha, ticker da B3, parâmetro de teto de tokens por modelo da
OpenAI e a cobertura do dispatch de voz (um comando novo sem entrada lá **falha
o teste**). `tests/conftest.py` já injeta `BOT_TOKEN`/`ACCESS_PASSWORD` dummy,
então roda sem `.env`.

## Rodar com Docker

```bash
git clone https://github.com/srocupado/Bot-Telegram-Concierge.git && cd Bot-Telegram-Concierge
cp .env.example .env && nano .env          # preencha as chaves
docker compose up -d --build && docker compose logs -f --tail=40
```

Atualizar depois:
```bash
git pull origin main && docker compose up -d --build && docker compose logs -f --tail=40
```

O SQLite é persistido em `./data/concierge.db` (volume).

### Quando rebuildar vs recriar

| Mudou | Comando |
|---|---|
| Código (`bot/`, `requirements.txt`) | `docker compose up -d --build` |
| Só `.env` | `docker compose up -d --force-recreate` |
| Nada (só restart) | `docker compose restart` |

### Swap de memória

```bash
sudo ./scripts/setup-swap.sh           # 1 GB padrão
sudo ./scripts/setup-swap.sh 2         # 2 GB
```

Idempotente: persiste em `/etc/fstab`, ajusta `vm.swappiness=10`.

### Backup do SQLite

`./scripts/backup.sh` gera `concierge-YYYY-MM-DD-HHMM.tgz` no diretório
informado (default `/mnt/kodak/Bot-Concierge`; passe outro como `$1` se
preferir) e mantém 14 dias. Como o engine roda em modo WAL, o script usa a
**Online Backup API** do SQLite (`sqlite3.backup()` via `docker compose exec`)
em vez de copiar o arquivo `.db` direto — assim a cópia é transacionalmente
consistente sem precisar parar o container, e não fica refém de
`-wal`/`-shm` desatualizados.

Agendar via cron:

```bash
sudo crontab -e
0 3 * * * /home/USER/apps/Bot-Telegram-Concierge/scripts/backup.sh
```

Para restaurar: descompactar o `.tgz`, renomear o `.concierge-backup-tmp.db`
para `concierge.db` e colocar dentro de `./data/`.

O `.tgz` leva junto `data/backups/` quando existe — ou seja, os backups do
gerenciador financeiro (abaixo) também chegam ao disco externo.

### Backup do gerenciador financeiro

O bot copia a coleção `users` do Firestore todo dia às **04:00 BRT**
(`FINANCE_BACKUP_HOUR`) para `data/backups/financeiro/financeiro-AAAA-MM-DD.json`,
com retenção de **5 dias** (`FINANCE_BACKUP_RETENTION_DAYS`) — cópia quente,
não histórico: o artifact do Actions guarda 30 dias e cada `.tgz` do
`scripts/backup.sh` leva a pasta `data/backups/` como ela estava naquele dia.

Isso roda **em paralelo** com o workflow `nightly-backup` do repo
[srocupado/gerenciador-financeiro](https://github.com/srocupado/gerenciador-financeiro),
de propósito — os dois morrem por motivos diferentes:

| | morre quando |
|---|---|
| Actions | repo público sem commit há 60 dias, cota, secret revogado |
| Bot | disco cheio, container parado, Pi desligado |

Horários diferentes também (o Actions cai entre 07h e 10h BRT por causa da
fila de agendados do GitHub), o que dá **duas fotos por dia** em vez de duas
no mesmo instante. Se o backup do bot falhar, ele **avisa no Telegram** 1x por
dia — falha de backup em silêncio é indistinguível de backup em dia até a hora
de restaurar.

**Formato idêntico ao do `backup.mjs`** (`{exportedAt, project, count, users}`),
então um artifact baixado do GitHub restaura pelo bot e um arquivo do bot serve
pro "Importar JSON" do app.

**Restaurar** (`/financeiro_restaurar`): mostra a contagem por seção e pede
confirmação num botão; antes de escrever, grava uma foto do estado atual
(`-pre-restore-`) pra dar como desfazer. A escrita usa `update` e **não**
`set(merge=True)`: o merge do Firestore é profundo em mapas, então uma seção
que existe hoje e não existe no backup sobreviveria — você pediria a foto de
ontem e receberia um híbrido das duas.

Aceita as três formas de arquivo (envelope do backup, doc de um usuário, ou o
`state` cru do "Exportar JSON" do app) e **recusa** o que não reconhece. Isso
fecha o modo de falha do import do app, que faz `setState(JSON.parse(f))` sem
validar: entregar o envelope lá dá "Dados importados com sucesso" e tela
zerada.

## Modelo de dados

- **`users`**: `id` (telegram_id), `chat_id`, `username`, `first_name`,
  `is_authorized`, `timezone`; escolha de LLM por usuário (`provider`,
  `gemini_model`, `anthropic_model`, `openai_model`, `vision_provider`),
  de voz (`voice_stt_provider`, `voice_stt_model`) e da nota do DOU
  (`dou_mp_provider`, `dou_mp_model`); **modo tradutor** (`translator_lang`,
  `translator_tts_provider`, `translator_model`); **modo viagem**
  (`viagem_destino`, `viagem_inicio`, `viagem_fim`, `viagem_tz`,
  `viagem_coords`, `viagem_moeda`); subscriptions de `traffic_*`,
  `congress_*`, `dou_mp_subscribed`, `proactive_enabled`; e a integração
  financeira (`firebase_uid`, `awaiting_firebase_json_until`).
- **`tasks`**: `id`, `user_id`, `text`, `done`, `created_at`, `done_at`.
- **`reminders`**: `id`, `user_id`, `text`, `due_at` (UTC), `sent`, `sent_at`,
  `command_kind`/`command_args` (ações agendadas), `recurrence` (recorrência).
- **`traffic_samples`**: baseline rolling 7 dias (mediana por `weekday`/`hour`)
  pro alerta proativo. Purge >30 dias.
- **`dou_seen_mps`**: dedup do monitor de MPs no DOU.
- **`proactive_notices`**: dedup do agente proativo (`kind`, `key`, `sent_at`).
  Purge >90 dias.
- **`shopping_items`**: lista de compras (`text`, `quantity`, `checked`).
- **`workout_logs`**: registros de academia da semana corrente.
- **`user_facts`**: memória persistente entre sessões (`user_id`, `key`
  snake_case, `value` texto livre, `updated_at`). Chave única por usuário;
  upsert automático.
- **`chat_log`**: histórico do chat livre (`user_id`, `role`, `content`,
  `created_at`) — write-through do contexto em RAM; re-hidrata no boot,
  alimenta a busca FTS5 (`chat_log_fts` + triggers). Purge >90 dias.
- **`chat_summaries`**: resumo rolante de longo prazo por usuário
  (`user_id` PK, `summary`, `updated_at`), injetado no system prompt.
- **`travel_watches`**: monitors diários de preço (`kind` flight/hotel,
  `params` JSON com IATA/datas/classe, `max_price`, `min_price_seen`,
  `last_price`, `last_checked_at`, `last_alert_at`, `status`
  active/cancelled, `currency`, `snooze_until`).
- **`travel_price_snapshots`**: histórico de preços capturados a cada
  verificação (`watch_id`, `price`, `currency`, `raw` JSON). Purge >90 dias.
- **`travel_alerts`**: log de alertas enviados (`watch_id`, `snapshot_id`,
  `price`, `reason` below_max/new_min). Purge >90 dias.
- **`kv_settings`**: configuração que não cabe no `.env` — hoje a **service
  account do Firebase** (JSON), enviada por documento no `/financeiro_setup`
  e guardada no banco, nunca em arquivo do repo.
- **`action_log`**: o que o bot criou (lançamento, tarefa, lembrete, item de
  lista), com o id externo — é a base do **desfazer** (*"errei, cancela"*).

Idempotência dos digests é via timestamps `last_*_digest_at` no User. Migrações
de coluna são aplicadas inline em `init_db` (ALTER TABLE guardado por PRAGMA).

## Estrutura

```
bot/
├── __main__.py, runner.py        # entrypoint, dispatcher, scheduler
├── config.py, logging_setup.py
├── db/
│   └── base.py, models.py, session.py
├── middlewares/
│   └── auth.py, db.py            # senha + freio de tentativas, sessão do SQLAlchemy
├── utils/
│   └── text.py, datetime.py      # chunk de mensagem (tags/cercas), as_utc
├── handlers/
│   ├── start.py, ping.py, provider.py, reset.py, search.py
│   ├── traffic.py                # /transito_*
│   ├── congress.py               # /congresso_*
│   ├── dou_mp.py                 # /mp_dou_* + botão nota técnica
│   ├── proactive.py              # /proativo_*
│   ├── financeiro.py             # /financeiro_setup + captura do JSON
│   ├── shopping.py               # confirmação de limpeza da lista (botões)
│   ├── tasks.py, reminders.py, reminder_callbacks.py
│   ├── route.py                  # /rota + F.location
│   ├── voice.py                  # F.voice|F.audio → transcribe + dispatch
│   ├── translator.py             # /tradutor + /tradutor_provider (modo tradutor)
│   ├── viagem.py                 # /viagem (modo viagem)
│   ├── photo.py                  # F.photo → visão multimodal
│   ├── document.py               # F.document (PDF) → multimodal
│   ├── agent.py                  # /agente_* (execução de código, owner-only)
│   ├── upload.py                 # /arquivos + captura de anexos
│   └── chat.py                   # catch-all texto livre + entregador único
├── services/
│   ├── jobs.py                   # trabalhos longos em background (nota do DOU)
│   ├── loop_watchdog.py          # mede atraso do event loop (diagnóstico)
│   ├── llm/                      # base + factory + catalog (Models API)
│   │                             #   + anthropic/openai/gemini
│   ├── travels/                  # SerpAPI (voos/hotéis), tools e watches diários
│   ├── tools.py                  # registry de tools acionáveis pelo LLM (57)
│   ├── scheduled_actions.py      # dispatch de ações agendadas
│   ├── agent_runner.py, agent_config.py   # claude-agent-sdk + overrides runtime
│   ├── websearch.py              # SearXNG+Jina / Firecrawl + ler_pagina
│   ├── precos.py                 # buscar_preco (Shopping + confirmação na página)
│   ├── places.py                 # dados de estabelecimento (Google Places)
│   ├── cotacao.py, quotes.py     # moeda/cripto/B3 (brapi) + carteira
│   ├── traffic.py, weather.py, traffic_baseline.py, geocoding.py
│   ├── departure.py              # melhor horário pra sair
│   ├── camara.py                 # comissões e pautas (Dados Abertos)
│   ├── congress.py               # scraper pauta do Congresso
│   ├── cinema.py                 # sessões/programação Cinemark (API + cache)
│   ├── dou_monitor.py            # Inlabs/DOU + nota técnica + DOCX
│   ├── nota_docx.py              # corpo do DOCX da nota (caixas, quadros, seções)
│   ├── proactive.py              # agente proativo (coletores + orquestrador)
│   ├── financeiro.py             # gerenciador financeiro (Firestore)
│   ├── finance_guard.py          # blindagem anti-alucinação de lançamento
│   ├── workouts.py               # academia
│   ├── shopping.py               # lista de compras
│   ├── tasks.py, reminders.py
│   ├── chat_memory.py            # in-memory TTL 30min
│   ├── memoria.py                # persistência + resumo rolante + busca FTS5
│   ├── user_facts.py             # fatos do usuário (lembrar/esquecer)
│   ├── uploads.py                # arquivos guardados pelo dono
│   ├── route_pending.py
│   ├── voice.py                  # STT (Gemini multimodal / OpenAI Whisper)
│   ├── translator.py, tts.py     # tradutor bidirecional + síntese de voz (OGG/Opus)
│   ├── viagem.py                 # modo viagem (período, fuso efetivo, destino)
│   └── scheduler.py              # loop async (trânsito, proativo, watch, lembretes, purge)
└── assets/
    └── nota_template.docx        # casca da nota técnica: estilos, logo, rodapé (scripts/monta_nota_template.py); o corpo vem de services/nota_docx.py
scripts/
├── setup-swap.sh
└── backup.sh
```
