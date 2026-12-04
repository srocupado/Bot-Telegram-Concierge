from __future__ import annotations

import re
import unicodedata

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from bot.config import settings
from bot.db.models import User

router = Router(name=__name__)


HELP_TEXT = (
    "🤖 <b>Concierge</b>\n\n"
    "<b>Trânsito casa↔trabalho</b>:\n"
    "• <code>/transito_agora casa</code> | <code>/transito_agora trabalho</code> — força consulta agora\n"
    "• <code>/transito_on</code> / <code>/transito_off</code> — liga/desliga o vigia de trânsito (seg-sex); a linha diária de trânsito já vem no briefing da manhã\n"
    "• <code>/transito_at HH:MM</code> — informa seu horário de saída; o vigia observa de 2h antes até 30min depois (sem arg volta ao default)\n"
    "• <code>/transito_alerta_on</code> / <code>/transito_alerta_off</code> — alerta proativo se rota estiver ≥30% acima do habitual\n"
    "• <i>\"que horas é melhor sair pro trabalho?\"</i> — testa várias janelas de saída e diz a melhor pra pegar menos trânsito.\n\n"
    "<b>Medidas Provisórias — pauta do Congresso</b>:\n"
    "• <code>/congresso_agora</code> — força resumo da semana agora\n"
    "• <code>/congresso_on</code> / <code>/congresso_off</code> — assina/desassina digest semanal (segunda)\n"
    "• <code>/congresso_at HH:MM</code> — muda horário do digest\n"
    "• <code>/congresso_reset</code> — zera marca de envio da semana\n\n"
    "<b>Câmara — comissões e pautas</b>:\n"
    "• <i>\"quais comissões têm reunião deliberativa hoje?\"</i> → nomes e horários das reuniões.\n"
    "• <i>\"pauta da CCJ hoje\"</i> / <i>\"o que a comissão de Saúde vota amanhã?\"</i> → pauta oficial da comissão (dado da Câmara).\n"
    "• <i>\"quais comissões com reunião hoje têm projeto do Podemos?\"</i> → varre as comissões e cruza autoria/relatoria de um partido/deputado (leva alguns segundos).\n\n"
    "<b>Medidas Provisórias — publicação no Diário Oficial</b>:\n"
    "• <code>/mp_dou_on</code> / <code>/mp_dou_off</code> — assina/desassina o digest diário de MPs novas no DOU\n"
    "• <code>/mp_dou_agora [AAAA-MM-DD]</code> — busca agora; cada MP encontrada vem com o card completo (ementa, prazos, Planalto) e um <b>botão próprio de gerar a nota técnica</b> — você escolhe qual MP merece nota, uma a uma (a geração roda em segundo plano e leva alguns minutos). Checagem conclusiva (dia fechado, fonte completa) também dá baixa na fila de re-checagem\n"
    "• <code>/mp_em_fila</code> (ou <code>/mp_fila</code>) — mostra o que está na fila: notas técnicas aguardando geração e dias ainda não verificados, re-tentados sozinhos pelo portal oficial e pela rede do Planalto. Só consulta; havendo nota na fila, aparece o botão <b>\"✅ Já recebi as notas de DD/MM\"</b> pra dar baixa quando a nota já chegou (ou quando você não a quer mais) — o bot não gera de novo\n"
    "• <code>/dou_provider</code> — escolhe o motor da nota técnica (ex.: <code>/dou_provider 3.5</code>, <code>/dou_provider gemini 3.1-lite</code>, <code>/dou_provider anthropic sonnet</code>, <code>/dou_provider opus</code>, <code>/dou_provider padrao</code>). Ajusta latência/qualidade sem mexer no .env. Pra usar o Opus 5.5: <code>/dou_provider anthropic claude-opus-5-5</code>\n"
    "• <code>/dou_provider esforco high</code> — esforço do Claude na nota (<code>low</code>, <code>medium</code>, <code>high</code>, <code>xhigh</code>, <code>max</code>; <code>padrao</code> deixa o do modelo — no Opus 5.5 é <code>medium</code>). Mais esforço = nota mais caprichada, mais lenta e mais cara. Só vale com o Claude\n"
    "• <b>Formato da nota</b> (DOCX): frase-síntese, caixas <b>Prazos</b>, <b>O que a MP faz</b> e <b>Pontos de atenção</b>, objetivos, contexto, uma seção com quadro para cada instrumento da MP, leitura de conjunto e as caixas <b>Regulamentação</b> e <b>Vigência</b>. Se a IA não conseguir montar os quadros, a nota vem em texto corrido e a legenda do arquivo avisa\n"
    "• <b>Mensagem pro grupo</b>: logo depois de cada nota técnica, o bot manda o aviso da Liderança pronto pra copiar e colar no WhatsApp (\"Senhoras Deputadas e Senhores Deputados…\"), com o número e a ementa oficial da MP e o prazo de emendas — o mesmo do DOCX\n"
    "• Por voz/texto: <i>\"saiu MP nova hoje?\"</i> → lista número + ementa\n"
    "• Cobre edição normal E extra — inclusive a edição extra de sábado/feriado que o DOU publica SÓ em PDF (sem o XML). O bot lê a pasta do dia, extrai o texto do PDF e entrega a MP normalmente\n"
    "• <b>Conferência automática</b> (1x/dia, no briefing): o bot compara o que te entregou com a lista oficial de MPs da Câmara. Se alguma escapou (fonte fora do ar, dia em que o bot ficou desligado), ele avisa QUAL escapou e busca sozinho no DOU pra te mandar com a nota. Dia que ele não conseguiu checar vira pendência e é re-tentado por 14 dias — e se desistir, ele DIZ; nunca vira silêncio\n"
    "• <b>Portal público como verificador PRIMÁRIO</b>: toda checagem (janelas, retroativa e <code>/mp_dou_agora</code>) consulta primeiro o portal oficial (in.gov.br) — MP achada é avisada (card + botão de nota; a nota usa o texto do próprio portal), e dia fechado com evidência positiva (\"houve DOU sem MP\" ou \"não houve edição\") recebe baixa na hora. Cobre inclusive edição extra retroativa (foi assim que a MP 1.382, da extra de 01/08 que o Inlabs só materializou 9 dias depois, foi detectada)\n"
    "• <b>Rede do Planalto</b>: a cada janela o bot pergunta <i>\"existe MP com número acima da última que entreguei?\"</i> direto no planalto.gov.br. Como a numeração é sequencial e a URL é fixa, isso não depende do índice do DOU — pega MP de <b>edição extra</b> que o portal não indexa, e pega até de dia que já recebeu baixa. Foi o buraco por onde a MP 1.391 (extra de 11/09/2026) passou: o portal tinha o despacho que a encaminhava ao Congresso, mas não a MP, e respondeu \"houve DOU e NENHUMA MP\". Com o DOU fora do ar (portal e Inlabs sem resposta), o aviso diz o que a rede apurou e ela <b>dá baixa no dia já encerrado</b> quando não há MP nova no Planalto — a linha diz que a baixa veio do Planalto, não do DOU; dia ainda aberto segue na fila\n"
    "• <b>Despacho como pista</b>: o bot também lê o <i>\"Encaminhamento ao Congresso Nacional do texto da Medida Provisória nº X\"</i> no índice — quando ele aparece, a MP existe, mesmo que o índice não a traga. E dia que teve edição EXTRA sem MP encontrada <b>não recebe baixa</b>: o bot diz que não dá pra afirmar, em vez de dizer que não houve MP\n"
    "• <b>Última checagem do dia (~21h30)</b>: além das janelas (7h05, 13h05, 19h05), o fechamento do dia roda a mesma checagem completa (portal, Inlabs, Planalto) e traz uma linha de MP no resumo da noite — MP nova (com botão da nota), \"nenhuma nova\", ou \"não consegui checar\". Pega a edição extra publicada depois das 19h05 sem esperar o briefing de amanhã\n\n"
    "<b>Agente proativo</b> (opt-in):\n"
    "• <code>/proativo_on</code> / <code>/proativo_off</code> — liga/desliga avisos automáticos (vencimentos chegando, briefing matinal, MP nova, lembretes de hábito)\n"
    "• <code>/proativo</code> — status e janelas\n"
    "• <code>/proativo_agora</code> — força a checagem agora (teste)\n"
    "• <b>Resumo de fim de semana</b>: toda sexta, na última janela, o bot "
    "manda o clima de sábado e domingo, os lembretes que caem no fds e os "
    "filmes em cartaz no seu Cinemark (padrão: Iguatemi Brasília). "
    "<code>/fds_cinema &lt;nome&gt;</code> troca o cinema pelo próprio bot "
    "(ex.: <code>/fds_cinema Pier 21</code>), <code>/fds_cinema off</code> "
    "tira a parte de cinema, <code>/fds_cinema padrao</code> volta ao padrão. "
    "Em viagem, clima e lembretes seguem o destino e o cinema fica de fora "
    "sozinho. O <code>/proativo_agora</code> mostra o bloco do próximo fds em "
    "qualquer dia, pra testar\n"
    "• <b>Rotina noturna</b> (~21h30): o bot fecha o dia sozinho — o que você "
    "lançou hoje no financeiro (com total), os lembretes e a previsão de "
    "amanhã; sem lançamento no dia, ele pergunta se ficou gasto de fora. "
    "Com o monitor de MP ligado, traz também a última checagem de MP do dia. "
    "Horário em <code>NIGHT_SUMMARY_HOUR</code>/<code>NIGHT_SUMMARY_MINUTE</code>; "
    "<code>NIGHT_SUMMARY_ENABLED=false</code> desliga\n\n"
    "<b>Rota com sua localização</b>:\n"
    "• <code>/rota casa</code> | <code>/rota trabalho</code> — atalhos sem geocode\n"
    "• <code>/rota &lt;endereço&gt;</code> — bot pede sua localização e "
    "calcula a rota até o destino\n\n"
    "<b>Busca web</b>:\n"
    "• <code>/buscar &lt;termo&gt;</code> — pesquisa na web. Usa Anthropic se o "
    "provider ativo for Anthropic, senão cai pro Gemini. Cita fontes.\n"
    "• Preço de produto: <i>\"quanto custa uma GoPro Hero 13?\"</i>, "
    "<i>\"preço do iPhone 16\"</i>, <i>\"onde compro um monitor 4k?\"</i> → "
    "acha o preço e onde comprar (não precisa de comando). O bot ainda <b>abre "
    "a página da melhor oferta pra confirmar o preço na fonte</b> — se a loja "
    "bloquear a leitura, ele avisa que o valor é só referência.\n"
    "• Lugar/estabelecimento: <i>\"telefone da farmácia X\"</i>, <i>\"que horas "
    "abre o shopping Y\"</i>, <i>\"endereço da clínica Z\"</i> → dados oficiais "
    "do Google.\n"
    "• <b>Indicação de lugar</b>: <i>\"sugere uma pizzaria delivery\"</i>, "
    "<i>\"me indica um japonês na Asa Sul\"</i>, <i>\"onde jantar hoje?\"</i> "
    "→ até 5 lugares do Google Maps, ordenados pela nota e pelo número de "
    "avaliações, com endereço, telefone, site e se está aberto agora. Só "
    "aparece lugar que o Google achou — o bot não indica nada de cabeça.\n"
    "• Preço <b>numa loja específica</b>: <i>\"quanto custa o compressor X no "
    "site da Pires Martins?\"</i> — lê a página da própria loja (atravessa "
    "proteção anti-bot). Pra comparar: <i>\"compara o preço dessa loja com o "
    "mercado\"</i> → preço da loja + Google Shopping lado a lado, com a fonte "
    "de cada um.\n"
    "• <b>Link colado</b>: <i>\"vê o preço nesse link: …\"</i>, <i>\"resume "
    "essa matéria: …\"</i> → o bot lê a página inteira e responde.\n\n"
    "<b>Cinema</b> (rede Cinemark):\n"
    "• <i>\"que horas passa o filme X no Iguatemi Brasília?\"</i> / "
    "<i>\"programação do Pier 21 amanhã\"</i> → sessões oficiais (2D/3D, "
    "dublado/legendado), qualquer data.\n\n"
    "<b>Clima</b> (Google Weather, com Open-Meteo de reserva):\n"
    "• <i>\"qual a previsão pra hoje?\"</i> / <i>\"vai chover essa semana?\"</i> "
    "→ previsão do tempo (hoje ou próximos 7 dias, dia a dia).\n"
    "• <b>Alerta de chuva</b> automático: quando a chance de chuva na PRÓXIMA "
    "hora cruza 60%, o bot avisa sozinho (6h–23h; um aviso por chuva, sem "
    "repetição enquanto ela dura).\n"
    "• No <b>briefing da manhã</b>: previsão dos 7 dias + a tendência da "
    "semana, sempre (<i>\"Esquentando\"</i>, <i>\"Esfriando\"</i>, sobe-e-"
    "desce ou estável).\n\n"
    "<b>Cotações</b> (ao vivo):\n"
    "• <i>\"quanto está o dólar?\"</i>, <i>\"cotação da PETR4\"</i>, "
    "<i>\"quanto tá o HGLG11 / bitcoin?\"</i> → preço atual de moeda, ação, "
    "FII, ETF ou cripto (B3 e mercados).\n\n"
    "<b>Tarefas e lembretes</b>:\n"
    "• <code>/nova &lt;texto&gt;</code> — cria tarefa\n"
    "• <code>/tarefas</code> — lista tarefas abertas\n"
    "• <code>/feito &lt;id&gt;</code> — marca tarefa como concluída\n"
    "• <code>/lembrar &lt;texto&gt; em 2h | amanhã 09:00 | sexta 18h | às 22h</code> — cria lembrete (\"18h\" é a hora do dia; \"em 2h\" é daqui a 2 horas)\n"
    "• <code>/lembretes</code> — lista lembretes pendentes\n"
    "• <code>/apagar_lembrete &lt;id&gt;</code> — apaga um lembrete pendente\n"
    "• <code>/agendar_comando &lt;tipo&gt; [args] &lt;quando&gt;</code> — agenda uma ação (transito/congresso/clima/chat) pra rodar no horário\n"
    "• Agendar um <b>comando literal</b>: <i>\"agenda o /mp_dou_agora pra hoje às 10h\"</i> — texto agendado que começa com <code>/</code> executa o comando de verdade no horário (sem passar pela IA)\n"
    "• Recorrência por chat: <i>\"todo dia útil 7h…\"</i>, <i>\"a cada 2 horas…\"</i> (aceita padrão cron)\n\n"
    "<b>LLM</b>:\n"
    "• <code>/ping</code> — testa o LLM atual (mostra provider e modelo)\n"
    "• <code>/provider anthropic|openai|gemini</code> — troca de LLM. Dá pra fixar o modelo por id: <code>/provider gemini gemini-3.5-flash</code> | <code>/provider anthropic claude-sonnet-5</code> | <code>/provider openai gpt-5.1</code> (sem id = volta ao .env; no Gemini ainda valem aliases <code>pro</code>|<code>flash</code>)\n"
    "• <code>/provider modelos [provider]</code> — lista dinâmica dos modelos (vem da API; modelo novo aparece sozinho)\n"
    "• <code>/provider thinking [auto|minimal|low|medium|high|padrao]</code> — quanto o Gemini pode \"pensar\" antes de responder (ex.: <code>/provider thinking low</code>). <code>auto</code> deixa o modelo decidir; os níveis fixam o esforço — nem todo modelo aceita todos (o 3.8-flash não tem <code>minimal</code>), e aí o bot desce sozinho pro próximo que funcionar; <code>padrao</code> volta ao .env. Sem argumento, mostra o valor atual. O número de tokens antigo foi descontinuado pelo Google — valor salvo antes vira o nível mais próximo\n"
    "• <code>/provider_visao anthropic|openai|gemini|auto</code> — provider só pra fotos (auto = segue /provider). <code>/provider_visao modelos</code> lista só modelos com entrada de imagem\n"
    "• <code>/voice gemini|openai</code> — provider da transcrição de voz. Gemini converte voz→/comando; OpenAI (Whisper) é literal mas mais estável. <code>/voice modelos</code> lista só modelos com entrada de áudio\n"
    "• <code>/reset</code> — limpa o contexto da conversa livre\n"
    "• <code>/reset_memoria [tudo]</code> — zera a memória de longo prazo "
    "(resumo automático; com <code>tudo</code>, também o histórico pesquisável)\n"
    "• Memória: o bot lembra da conversa entre restarts, resume o que sai do "
    "contexto e busca em conversas antigas (<i>\"o que eu te falei sobre…?\"</i>)\n\n"
    "<b>Tradutor</b> (modo intérprete por voz):\n"
    "• <code>/tradutor &lt;idioma&gt;</code> — modo tradutor de VIA DUPLA: manda áudio, recebe a tradução em texto e voz; áudio já no idioma-alvo (a resposta do atendente) volta em português (ex.: <code>/tradutor japonês</code>). <code>/tradutor off</code> desliga — ou fale no próprio áudio \"desliga o tradutor\", que ele sai do modo em vez de traduzir a frase\n"
    "• <code>/tradutor_provider openai|gemini [id]</code> — motor do tradutor (openai não treina; gemini grátis pode). Fixa o modelo por id (ex.: <code>gemini gemini-3.1-flash-lite</code>); <code>/tradutor_provider modelos</code> lista os de áudio\n\n"
    "<b>Academia</b>:\n"
    "• Mande voz/texto descrevendo o treino: <i>\"hoje malhei peito e fiz 10min de cardio\"</i>, "
    "<i>\"ontem treinei costas\"</i> — bot registra.\n"
    "• Categorias: <code>peito</code>, <code>costas</code>, <code>pernas</code>, <code>cardio</code>. "
    "Subdivisões (supino/panturrilha/esteira) são normalizadas; ombros/braço/abdomen não entram.\n"
    "• <i>\"como tá minha semana de academia?\"</i> → resumo dom → sab, já com a "
    "comparação: <i>\"Até qui: 3 treinos (semana passada até qui: 2) ↑ +1\"</i>.\n"
    "• <i>\"treinei mais que semana passada?\"</i> → a comparação é sempre ATÉ O MESMO "
    "DIA (quinta contra quinta), pra semana pela metade não parecer pior que semana cheia.\n"
    "• <i>\"como foi minha semana passada na academia?\"</i> → resumo da semana anterior inteira.\n"
    "• <i>\"apaga o treino de hoje\"</i> / <i>\"errei, não treinei isso ontem\"</i> "
    "→ limpa os registros do dia pra você regravar.\n"
    "• O banco guarda a semana corrente e a anterior; o mais velho que isso é "
    "descartado no domingo.\n\n"
    "<b>Gerenciador financeiro</b> (Firestore):\n"
    "• <code>/financeiro_setup</code> — configura service account (envie JSON) e UID do Firebase.\n"
    "• <i>\"lança 250 no cartão de crédito, mercado, hoje\"</i> → cria compra no cartão.\n"
    "• <i>\"paguei conta de luz 180\"</i> / <i>\"recebi 5 mil de salário\"</i> → lançamento no banco.\n"
    "• <i>\"aportei 1000 no Tesouro IPCA+ 2035\"</i> → contribuição em título existente.\n"
    "• <i>\"como tá meu cartão esse mês?\"</i> → consulta os últimos lançamentos.\n"
    "• <i>\"qual meu saldo?\"</i> / <i>\"quanto tá a fatura em aberto?\"</i> → saldo bancário atual e total da fatura do ciclo.\n"
    "• <i>\"eu não tinha comprado um drone parcelado?\"</i> / <i>\"quando comprei a geladeira?\"</i> / "
    "<i>\"já paguei o sofá?\"</i> → <b>procura pela descrição em TODO o histórico</b>, não só na fatura "
    "aberta, e diz em que parcela está, quantas faltam e se já foi concluída. Parcelada que terminou "
    "sumiu da fatura, mas continua aqui. A busca é por texto: se não achar, tente o nome como você "
    "lançou (ex.: <i>\"procura avata no cartão\"</i>).\n"
    "• <code>/financeiro_backup</code> — copia o Firestore agora e manda o JSON aqui. "
    "Um automático roda todo dia de madrugada, em paralelo com o backup do GitHub "
    "(os dois falham por motivos diferentes; ter os dois é de propósito).\n"
    # Lê do config: número cravado no texto vira mentira no dia em que a
    # retenção muda — e esta linha já nasceu dizendo 30 quando virou 5.
    f"• <code>/financeiro_backups</code> — lista as cópias locais (retenção de "
    f"{settings.finance_backup_retention_days} dias; o backup do GitHub guarda "
    "30, e cada .tgz do disco externo leva a pasta junto).\n"
    "• <code>/financeiro_restaurar</code> — restaura o financeiro de uma cópia. "
    "Sem argumento ele abre uma janela de 10 min pra você <b>enviar o JSON</b> "
    "(serve o artifact do GitHub ou o \"Exportar JSON\" do app); com o nome do "
    "arquivo, usa um backup local. Mostra o que vai escrever e pede confirmação; "
    "antes de sobrescrever guarda uma foto do estado atual pra dar pra voltar atrás.\n\n"
    "<b>Desfazer</b>:\n"
    "• <i>\"desfaz\"</i> / <i>\"errei, cancela isso\"</i> → desfaz o último lançamento/tarefa/lembrete/item criado pelo bot nos últimos 30 minutos, e mostra exatamente o que desfez. Encadeia (chama de novo desfaz o anterior). Ação mais antiga não é desfeita por aqui — peça pra apagar dizendo qual é.\n\n"
    "<b>Agendamento recorrente</b>:\n"
    "• <i>\"todo domingo 20h me manda o resumo da semana\"</i> → dispara sozinho no horário, repetindo.\n\n"
    "<b>Lista de compras</b> (persistente):\n"
    "• <i>\"acabou o sal\"</i> / <i>\"preciso comprar arroz\"</i> → adiciona item.\n"
    "• <i>\"compra detergente, papel higiênico e 2kg de açúcar\"</i> → vários itens de uma vez.\n"
    "• <i>\"to indo no mercado\"</i> / <i>\"o que tem na lista?\"</i> → mostra pendentes.\n"
    "• <i>\"comprei o sal\"</i> → marca como comprado (vira ☑️).\n"
    "• <i>\"voltei, limpa o que comprei\"</i> → remove só os marcados.\n"
    "• <i>\"tira o X da lista\"</i> → apaga item permanente.\n\n"
    "<b>Viagens — passagens e hotéis</b> (via SerpAPI):\n"
    "• <i>\"acha voo BSB→GRU saindo 15/07 voltando 22/07\"</i> / "
    "<i>\"tem passagem pra São Paulo amanhã?\"</i> → busca agora e mostra a melhor oferta.\n"
    "• <i>\"hotel em Paris 10–14/09 pra 2 pessoas\"</i> / "
    "<i>\"hospedagem barata em Salvador semana que vem\"</i> → busca diárias.\n"
    "• <i>\"monitora esse trecho até R$1500\"</i> / <i>\"me avisa quando esse hotel cair\"</i> → "
    "cria watch que roda 1x/dia e alerta na queda.\n"
    "• <i>\"minhas viagens monitoradas\"</i> → lista watches ativos. "
    "<i>\"cancela o watch #3\"</i> → encerra.\n"
    "• Cidades viram IATA automaticamente (Brasília=BSB, NY=JFK, etc.); datas relativas (\"sexta\", \"15/07\") também.\n"
    "• <code>/viagem &lt;destino&gt; DD/MM a DD/MM [moeda &lt;nome&gt;]</code> — modo viagem: clima do destino no briefing, lembretes e avisos no fuso local, cotação da moeda local (ex.: <code>/viagem Tóquio 01/11 a 15/11 moeda iene</code>). <code>/viagem off</code> desliga; no fim do período desliga sozinho.\n\n"
    "<b>Retirada automática de ingresso (Sympla)</b>:\n"
    "• <code>/sympla_setup</code> — configura sua conta Sympla (e-mail, senha, "
    "nome completo, CPF) em passos separados; cada resposta sua é apagada do "
    "chat depois de lida. Só o dono do bot configura (é login pessoal).\n"
    "• Toda quarta o bot loga sozinho ~17h55, espera o evento da semana ser "
    "publicado (às 17h59) e faz a retirada assim que abrir (18h00) — sem "
    "precisar pedir nada. Se a de quarta não der certo, tenta de novo na "
    "quinta às 12h (lote \"Ingresso Antecipado 12h\"), esperando o lote "
    "abrir. Avisa o resultado de cada tentativa (sucesso ou onde travou), "
    "com print da tela.\n"
    "• <code>/sympla_testar</code> — roda o fluxo agora, fora da janela de "
    "quarta (serve pra confirmar login/busca sem esperar a próxima liberação). "
    "Também retira um lote que abre em outro horário — ex.: o \"Ingresso "
    "Antecipado 12h (Quinta-feira)\": mande <code>/sympla_testar</code> às 12h. "
    "O bot escolhe o primeiro lote com retirada aberta (pula esgotado e \"Não "
    "iniciado\") e diz qual pegou.\n"
    "• <code>/sympla_testar login</code> — testa SÓ o login, sem reservar "
    "nada, e manda o print da conta logada (menu da conta e Meus ingressos).\n"
    "• <b>Código por e-mail</b>: quando a Sympla pede o código de 6 dígitos "
    "que manda pro seu e-mail, o bot te pergunta aqui — responda só com os "
    "números (ex.: <i>123456</i>). Depois disso a sessão fica salva e, em "
    "princípio, não pede de novo. ~30 min antes de cada janela (quarta 17h30, "
    "quinta 11h30) o bot confere se o login ainda vale e, se precisar, pede o "
    "código com folga.\n"
    "• Só diz \"retirado\" quando vê a confirmação do pedido na tela; se não "
    "vir, avisa pra conferir em Meus ingressos. Campo do checkout que o bot "
    "não tem (ex.: data de nascimento, CEP) é listado na mensagem.\n\n"
    "<b>Imagens</b>:\n"
    "• Mande uma foto (com ou sem caption) — o bot analisa via LLM agente. "
    "Casos típicos: OCR de recibo/boleto, leitura de placa de rua, resumo "
    "de screenshot, identificação de objetos. O LLM pode acionar tools "
    "(criar lembrete a partir de boleto, agendar trânsito a partir de endereço, etc).\n\n"
    "<b>Voz</b>:\n"
    "• Mande um áudio — o bot transcreve via Gemini e executa o comando "
    "(se começar com /) ou responde no chat livre.\n"
    "• <b>Slash literal</b>: <i>\"barra trânsito agora casa\"</i> → "
    "<code>/transito_agora casa</code>. Vale pra <b>qualquer</b> comando desta "
    "ajuda — inclusive <code>/viagem</code>, <code>/mp_dou_agora</code>, "
    "<code>/proativo</code>, <code>/reset_memoria</code> e "
    "<code>/apagar_lembrete</code>.\n"
    "• <b>Trânsito natural</b>: <i>\"trânsito para casa\"</i>, "
    "<i>\"trânsito para o trabalho\"</i> (e variantes) → "
    "<code>/transito_agora …</code>.\n"
    "• <b>Congresso natural</b>: <i>\"pauta de MP do congresso agora\"</i> → "
    "<code>/congresso_agora</code>.\n"
    "• <b>Rota natural</b>: <i>\"rota para casa\"</i>, "
    "<i>\"como chegar em Avenida Paulista 1000\"</i> → "
    "<code>/rota …</code> (bot pede sua localização).\n"
    "• <b>Busca natural</b>: <i>\"busca X\"</i>, <i>\"pesquisa X\"</i>, "
    "<i>\"procura X\"</i>, <i>\"google X\"</i> → <code>/buscar …</code>.\n"
    "• Em conversa casual sobre trânsito ou MPs, transcrição literal "
    "(cai no chat livre, não dispara comando).\n\n"
    "Mensagens de texto livre são enviadas ao LLM com contexto curto."
)

# Seção exibida só pro dono do bot (OWNER_TELEGRAM_ID) — os demais usuários
# não ficam sabendo que o recurso existe.
AGENT_HELP_TEXT = (
    "<b>Agente de execução de código</b> (só você):\n"
    "• <code>/agente &lt;tarefa&gt;</code> — escreve, EXECUTA e itera código "
    "num workspace isolado; pesquisa docs na web; entrega os arquivos prontos. "
    "Ex.: <i>/agente cria um script que baixa cotações e plota um gráfico</i>\n"
    "• Em linguagem natural também: <i>\"constrói um app que…\"</i> "
    "(texto ou voz). Por voz com slash: <i>\"barra agente …\"</i>.\n"
    "• Após terminar, RESPONDER (reply) à mensagem de entrega CONTINUA a "
    "mesma tarefa (janela configurável). Texto solto segue como chat normal; "
    "<code>/agente_fim</code> encerra a janela antes da hora.\n"
    "• SSH/rede local (ex.: backup de pasta de outra máquina): chave em "
    "<code>./workspace/.ssh</code> — passo a passo em <code>/agente</code> "
    "(sem argumentos)\n"
    "• Anexos: mande um documento e ele é salvo em "
    "<code>workspace/uploads/</code> (caption <i>\"guarda como nome.ext\"</i> "
    "renomeia; PDF sem caption vai pra análise). <code>/arquivos</code> "
    "lista, <code>/arquivos baixar &lt;nome&gt;</code> manda o arquivo de "
    "volta no chat, <code>/arquivos apagar &lt;nome&gt;</code> remove — ou "
    "pergunte <i>\"que arquivos você tem salvos?\"</i>. No agente: "
    "<i>/agente pega o uploads/X e…</i>\n"
    "• <code>/agente_status</code> · <code>/agente_parar</code>\n"
    "• <code>/agente_config</code> — modelo/timeout/turnos/custo/ttl em "
    "runtime, sem reiniciar (ex.: <code>/agente_config modelo opus</code>)\n"
    "• GitHub: com AGENT_GITHUB_TOKEN no .env, o agente clona, commita, "
    "faz push e abre PRs.\n"
    "• Agendado (cron): <i>\"todo dia útil 7h, roda o agente pra…\"</i> — "
    "execução recorrente. Comando shell fixo sem LLM: <i>\"todo dia 3h roda "
    "&lt;comando&gt;\"</i> (tipo shell). Veja em /lembretes; apaga com "
    "/apagar_lembrete.\n"
    "• Guardrails: confinado a ./workspace, env limpo, 1 tarefa por vez, "
    "teto de custo por tarefa (+ teto diário pro agendado).\n\n"
    "<b>Cognição — demandas fora do catálogo</b> (só você):\n"
    "• Pedido que nenhuma ferramenta cobre? O bot NÃO responde 'não consigo': "
    "ele <b>oferece o agente</b> com um botão (mostra o custo estimado; nada "
    "roda sem o seu clique). Resolvido com sucesso, ele pergunta se quer "
    "<b>tornar aquilo uma habilidade permanente</b> — um clique e o agente "
    "transforma a solução numa tool do chat (aprovação do código continua "
    "com você).\n"
    "• Cálculo/conversão/parsing na hora: o bot escreve e executa Python em "
    "sandbox local, em segundos — ex.: <i>\"quanto rende 1000 a 1,1% ao mês "
    "por 5 anos?\"</i>, <i>\"extrai as datas desse texto\"</i>. Resultado vem "
    "verbatim.\n"
    "• <code>/tool_nova &lt;o que ela faz&gt;</code> — o bot DESENVOLVE uma "
    "ferramenta nova (o agente escreve e testa; ex.: <i>/tool_nova consultar "
    "a tabela FIPE pelo modelo do carro</i>). Ativação SEMPRE passa por você: "
    "<code>/tool_ativar &lt;nome&gt;</code> valida, mostra o código e espera "
    "o botão ✅. Aprovada, entra no chat na próxima mensagem e sobrevive a "
    "deploys.\n"
    "• <code>/tools_dinamicas</code> lista as ativas · <code>/tool_rm "
    "&lt;nome&gt;</code> remove (com backup do código no chat).\n"
)


@router.message(Command("start"))
async def cmd_start(message: Message, user: User) -> None:
    if user.is_authorized:
        await message.answer("Olá de novo! Digite /help para ver os comandos.")
        return
    await message.answer(
        "Olá! 👋 Este bot é de uso restrito.\n\nDigite a senha de acesso para continuar."
    )


def _chunk_text(text: str, limit: int = 4000) -> list[str]:
    """Quebra o help em blocos abaixo do teto do Telegram.

    Delega pro chunker compartilhado (bot/utils/text.py), que fecha e reabre
    as tags entre blocos — a cópia local daqui devolvia um parágrafo maior que
    o limite INTEIRO, e nesse caso o envio falhava."""
    from bot.utils import chunk_text

    return chunk_text(text, limit, mode="html")


# ─────────────── Ajuda natural (tool `ajuda`) ───────────────
# O HELP_TEXT é a FONTE ÚNICA: fatiamos ele em seções (cada bloco começa com
# <b>Título</b>) pra que a tool `ajuda` devolva o trecho EXATO — verbatim, sem
# o LLM improvisar a sintaxe dos comandos (flash-lite erraria /lembrar etc.).


def _strip_accents(s: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn"
    ).lower()


def _parse_help_sections(help_text: str) -> list[tuple[str, str]]:
    """[(título_sem_tags, bloco_html)] das seções do HELP_TEXT (blocos separados
    por linha em branco, começando com <b>Título</b>). Ignora o cabeçalho."""
    out: list[tuple[str, str]] = []
    for bloco in help_text.split("\n\n"):
        bloco = bloco.strip()
        m = re.match(r"<b>(.+?)</b>", bloco)
        if not m or "•" not in bloco and "<i>" not in bloco:
            continue  # cabeçalho "🤖 Concierge" ou bloco sem itens
        titulo = re.sub(r"<[^>]+>", "", m.group(1)).strip()
        out.append((titulo, bloco))
    return out


_HELP_SECTIONS: list[tuple[str, str]] = _parse_help_sections(HELP_TEXT)
# Seções do DONO (agente + cognição): fora do help público, mas o `ajuda`
# precisa achá-las quando é o próprio dono perguntando — "como crio uma
# ferramenta?" respondido com "não sei" pro dono era lacuna (o /agente já
# sofria disso desde sempre; a cognição herdaria).
_HELP_SECTIONS_OWNER: list[tuple[str, str]] = _parse_help_sections(AGENT_HELP_TEXT)

# palavra-chave (sem acento) → fragmento do TÍTULO da seção a casar.
_HELP_KEYWORDS: dict[str, str] = {
    "lembrete": "lembrete", "lembrar": "lembrete", "lembretes": "lembrete",
    "agendar": "lembrete", "agendo": "lembrete", "agenda": "lembrete",
    "agendado": "lembrete", "agendamento": "lembrete",
    "tarefa": "lembrete", "tarefas": "lembrete", "reminder": "lembrete", "afazer": "lembrete",
    "compra": "compras", "compras": "compras", "lista": "compras",
    "mercado": "compras", "comprar": "compras", "supermercado": "compras",
    # Verbos que a própria seção documenta como exemplo e não casavam:
    # "acabou o sal", "comprei o sal", "voltei, limpa o que comprei"
    # (dono, 13/09/2026). "comprei" também aparece em "comprei um drone
    # parcelado" — ali o "parcelado" traz o financeiro junto, e mostrar as
    # duas seções é melhor que não mostrar nenhuma.
    "acabou": "compras", "comprei": "compras", "comprou": "compras",
    # Órfãos medidos em 13/09/2026: exemplos que o PRÓPRIO help documenta e
    # que não achavam seção nenhuma (o bot respondia "não sei" pra frase que
    # ele mesmo ensina). Dois eram meus, escritos hoje.
    "paguei": "gerenciador financeiro", "aportei": "gerenciador financeiro",
    "malhei": "academia", "malhar": "academia", "cardio": "academia",
    "errei": "desfazer", "cancela": "desfazer", "desfaz": "desfazer",
    "desfaco": "desfazer", "desfazer": "desfazer", "desfiz": "desfazer",
    "monitora": "viagens", "watch": "viagens",
    "transito": "transito", "trafego": "transito", "engarrafamento": "transito",
    "rota": "rota", "chegar": "rota", "caminho": "rota", "trajeto": "rota",
    "voo": "viagens", "voos": "viagens", "passagem": "viagens", "passagens": "viagens",
    "hotel": "viagens", "hospedagem": "viagens", "viagem": "viagens", "viagens": "viagens",
    "fuso": "viagens", "modo viagem": "viagens",
    "viajar": "viagens", "viajo": "viagens", "viajando": "viagens",
    "mp": "diario oficial", "dou": "diario oficial", "medida provisoria": "diario oficial",
    "esforco": "diario oficial", "effort": "diario oficial",
    "grupo": "diario oficial", "whatsapp": "diario oficial",
    "deputados": "diario oficial", "lideranca": "diario oficial",
    "nota tecnica": "diario oficial", "nota": "diario oficial",
    "demora": "diario oficial", "demorando": "diario oficial",
    "travando": "diario oficial", "travou": "diario oficial",
    "conferencia": "diario oficial", "conferir": "diario oficial",
    "conferindo": "diario oficial", "confere": "diario oficial",
    "perdi": "diario oficial", "perdeu": "diario oficial",
    "perder": "diario oficial", "perdida": "diario oficial",
    "escapou": "diario oficial", "faltou": "diario oficial",
    "inlabs": "diario oficial", "pendencia": "diario oficial",
    "portal": "diario oficial",
    "extra": "diario oficial", "sabado": "diario oficial",
    # Rede do Planalto (12/09/2026): o dono pergunta pela FONTE quando
    # desconfia da captura ("de onde ele tira a MP?", "olha o planalto?").
    "planalto": "diario oficial", "despacho": "diario oficial",
    "encaminhamento": "diario oficial", "perdeu": "diario oficial",
    "feriado": "diario oficial", "pdf": "diario oficial",
    "fila": "diario oficial", "aguardando": "diario oficial",
    "represada": "diario oficial", "gerando": "diario oficial",
    # baixa explícita da fila de notas ("já recebi", "tira da fila")
    "recebi": "diario oficial", "receber": "diario oficial",
    "limpar fila": "diario oficial", "tirar da fila": "diario oficial",
    "baixa": "diario oficial",
    "congresso": "pauta do congresso", "pauta": "pauta do congresso",
    "financeiro": "gerenciador financeiro", "cartao": "gerenciador financeiro",
    "despesa": "gerenciador financeiro", "fatura": "gerenciador financeiro",
    "banco": "gerenciador financeiro", "salario": "gerenciador financeiro",
    "aporte": "gerenciador financeiro", "investimento": "gerenciador financeiro",
    # "análise de gastos" foi removida (dono, 10/08/2026: nunca usou) — as
    # perguntas de gasto (verbos incluídos: "quanto gastei…") caem no
    # gerenciador financeiro.
    "gasto": "gerenciador financeiro", "gastos": "gerenciador financeiro",
    "gastei": "gerenciador financeiro", "gastar": "gerenciador financeiro",
    "gastando": "gerenciador financeiro",
    "saldo": "gerenciador financeiro", "extrato": "gerenciador financeiro",
    # Busca por descrição (13/09/2026). "comprei"/"comprar" NÃO entram: são da
    # lista de compras ("comprei o sal" marca item). A família "parcela" é
    # inequívoca — ninguém parcela item de supermercado no bot.
    "parcela": "gerenciador financeiro", "parcelas": "gerenciador financeiro",
    "parcelado": "gerenciador financeiro", "parcelada": "gerenciador financeiro",
    "parcelamento": "gerenciador financeiro",
    # backup/restore do financeiro. VERBOS junto dos substantivos: "como faço
    # backup?" e "quero restaurar" são as duas formas reais de perguntar.
    "backup": "gerenciador financeiro", "backups": "gerenciador financeiro",
    "restaurar": "gerenciador financeiro", "restaura": "gerenciador financeiro",
    "restore": "gerenciador financeiro", "restaurado": "gerenciador financeiro",
    "copia": "gerenciador financeiro", "recuperar": "gerenciador financeiro",
    "perdi": "gerenciador financeiro",
    # câmara — comissões/pautas (consultar_pauta_camara / varrer_comissoes_partido)
    "comissao": "camara", "comissoes": "camara", "camara": "camara",
    "deliberativa": "camara", "relatoria": "camara", "autoria": "camara",
    "ccj": "camara",
    # cinema (consultar_sessoes_cinema)
    "cinema": "cinema", "filme": "cinema", "filmes": "cinema",
    "sessao": "cinema", "sessoes": "cinema", "programacao": "cinema",
    # clima (consultar_clima)
    "chuva": "clima", "chover": "clima", "previsao": "clima",
    "guarda-chuva": "clima", "calor": "clima", "esquentando": "clima",
    "esquentar": "clima", "temperatura": "clima", "esfriando": "clima",
    "esfriar": "clima", "frio": "clima", "tendencia": "clima",
    # cotações (consultar_cotacao)
    "cotacao": "cotacoes", "cotacoes": "cotacoes", "dolar": "cotacoes",
    "euro": "cotacoes", "bitcoin": "cotacoes", "cripto": "cotacoes",
    "acoes": "cotacoes", "fii": "cotacoes", "bolsa": "cotacoes",
    # melhor horário de sair (melhor_horario_sair) — é trânsito
    "melhor horario": "transito", "melhor hora": "transito", "sair": "transito",
    # /transito_at vira "horário de saída" (16/08/2026, fim do digest 07h20):
    # a pergunta natural usa o substantivo "saída", que "sair" não casa.
    "saida": "transito", "vigia": "transito",
    # cognição (27/08/2026): demandas fora do catálogo + tools dinâmicas.
    # VERBOS além de substantivos (regra do help): "criar ferramenta",
    # "desenvolver", "automatizar".
    "ferramenta": "cognicao", "ferramentas": "cognicao",
    "tool": "cognicao", "tools": "cognicao", "cognicao": "cognicao",
    "desenvolver": "cognicao", "automatizar": "cognicao",
    "automatiza": "cognicao", "automacao": "cognicao",
    "python": "cognicao", "sandbox": "cognicao",
    "calcular": "cognicao", "calcula": "cognicao", "calculo": "cognicao",
    "academia": "academia", "treino": "academia", "malhar": "academia", "malho": "academia",
    "treinei": "academia", "treinar": "academia", "treinos": "academia",
    # Tradutor tem seção PRÓPRIA (10/08/2026): a pergunta "como uso o
    # tradutor?" devolvia a seção LLM inteira (provider/thinking/reset…) —
    # informação demais pra pergunta de menos.
    "tradutor": "tradutor", "traduzir": "tradutor", "traducao": "tradutor",
    "traduz": "tradutor", "interprete": "tradutor", "idioma": "tradutor",
    "lingua": "tradutor",
    "provider": "llm", "modelo": "llm", "llm": "llm", "voz": "voz", "audio": "voz",
    "thinking": "llm", "raciocinio": "llm", "pensar": "llm", "pensando": "llm",
    "budget": "llm", "gemini": "llm", "token": "llm", "tokens": "llm",
    "memoria": "llm", "lembra": "llm",
    "foto": "imagens", "imagem": "imagens", "recibo": "imagens", "boleto": "imagens",
    "sympla": "sympla", "ingresso": "sympla", "ingressos": "sympla",
    "orquestra": "sympla", "concerto": "sympla", "sinfonica": "sympla",
    "lote": "sympla", "retirar": "sympla",
    "proativo": "proativo", "briefing": "proativo", "aviso": "proativo",
    # resumo de fim de semana + rotina noturna (seção do agente proativo)
    "fim de semana": "proativo", "fds": "proativo", "sexta": "proativo",
    "noturno": "proativo", "noturna": "proativo", "noite": "proativo",
    "resumo": "proativo", "fechando o dia": "proativo",
    "fechamento do dia": "proativo", "fecha o dia": "proativo",
    "fecha o dia": "proativo", "fechar o dia": "proativo",
    # estreias/em cartaz → seção Cinema (a consulta manual continua lá)
    "estreia": "cinema", "estreias": "cinema", "em cartaz": "cinema",
    "cartaz": "cinema",
    # "esqueci de lançar" → financeiro
    "lancar": "gerenciador financeiro", "lancei": "gerenciador financeiro",
    "lancamento": "gerenciador financeiro",
    "busca": "busca web", "pesquisa": "busca web", "pesquisar": "busca web",
    "buscar": "busca web", "google": "busca web", "internet": "busca web",
    # preço/produto e lugar caem na seção de Busca (buscar_preco / buscar_local)
    "preco": "busca web", "precos": "busca web", "produto": "busca web",
    "produtos": "busca web", "custa": "busca web", "custo": "busca web",
    "onde comprar": "busca web", "onde compro": "busca web",
    "link": "busca web", "pagina": "busca web", "site": "busca web",
    "telefone": "busca web", "endereco": "busca web", "horario": "busca web",
    "shopping": "busca web",  # pt-BR: shopping = o lugar (não a lista)
    # indicação de lugar (indicar_lugares) — verbos além dos substantivos
    "indicacao": "busca web", "indicacoes": "busca web", "indica": "busca web",
    "indicar": "busca web", "sugestao": "busca web", "sugestoes": "busca web",
    "sugere": "busca web", "sugerir": "busca web", "recomenda": "busca web",
    "recomendar": "busca web", "recomendacao": "busca web",
    "restaurante": "busca web", "restaurantes": "busca web",
    "pizzaria": "busca web", "delivery": "busca web", "jantar": "busca web",
    "clima": "clima", "tempo": "clima",  # seção Clima dedicada (consultar_clima)
    # inglês (a esposa fala PT, mas o LLM às vezes passa o assunto em EN)
    "reminder": "lembrete", "task": "lembrete", "shopping list": "compras",
    "grocery": "compras", "traffic": "transito", "flight": "viagens",
    "translate": "tradutor", "workout": "academia",
}


def find_help_sections(query: str, *, incluir_owner: bool = False) -> list[str]:
    """Blocos HTML do HELP_TEXT que casam com o assunto perguntado. Casa por
    palavra-chave (LIMITE DE PALAVRA — senão 'mp' casaria dentro de 'co-mp-ras')
    e também direto contra o título da seção. Vazio se nada bate.

    `incluir_owner=True` (o `ajuda` passa quando quem pergunta é o DONO)
    inclui as seções privadas (agente + cognição) — pra qualquer outro
    usuário elas nem existem."""
    # `_` é caractere de palavra pro regex, então `\bmp\b` NÃO casa dentro de
    # "/mp_dou_agora" — perguntar pelo comando pelo nome não achava nada.
    # Vira espaço: nenhuma keyword tem underscore, então não quebra as outras.
    secoes = (_HELP_SECTIONS + _HELP_SECTIONS_OWNER if incluir_owner
              else _HELP_SECTIONS)
    q = _strip_accents(query or "").replace("_", " ")
    alvos: set[str] = set()
    for kw, alvo in _HELP_KEYWORDS.items():
        if re.search(rf"\b{re.escape(kw)}\b", q):
            alvos.add(alvo)
    if not alvos:  # tenta casar o texto direto contra os títulos
        for titulo, _bloco in secoes:
            if _strip_accents(titulo) in q or q in _strip_accents(titulo):
                alvos.add(_strip_accents(titulo))
    out: list[str] = []
    for titulo, bloco in secoes:
        nt = _strip_accents(titulo)
        if any(a in nt for a in alvos):
            out.append(bloco)
    return out


def help_topic_list() -> str:
    """Lista curta dos tópicos (títulos das seções) pro caso 'sem match'."""
    titulos = [t for t, _ in _HELP_SECTIONS]
    return "\n".join(f"• {t}" for t in titulos)


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    text = HELP_TEXT
    if (
        settings.owner_telegram_id
        and message.from_user
        and message.from_user.id == settings.owner_telegram_id
    ):
        text = AGENT_HELP_TEXT + "\n" + text
    for chunk in _chunk_text(text):
        await message.answer(chunk, parse_mode="HTML", disable_web_page_preview=True)
