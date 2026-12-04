"""Nota técnica de MP ESTRUTURADA (dez/2026): o que a IA entrega e a rede.

A nota deixa de ser cinco parágrafos e passa a ter as partes do documento
(frase-síntese, eixos, pontos de atenção, seções com quadro…). Como o formato
é novo e mais exigente para o modelo, a redação tem REDE: se a estruturada não
sai, a nota é refeita no formato clássico — a MP não fica sem análise.

O caminho da Anthropic está em test_nota_opus55.py (SDK real contra servidor
local). Aqui: Gemini, o filtro de meta-processo nos campos aninhados e o aviso
na legenda quando a nota sai em texto corrido.
"""
import asyncio
import json
import types as pytypes

from bot.services import dou_monitor, nota_docx

_MP = {"numero": "1404", "ano": 2026, "data_publicacao": "2026-12-04",
       "ementa": "Linhas de financiamento ao setor aéreo.", "texto": "Art. 1º ..."}
_CLASSICA = {"ementa": "e", "p1_contexto": "c", "p2_dispositivos": "d"}
_ESTRUTURADA = {
    "ementa": "e", "sintese": "s", "p1_contexto": "c",
    "eixos": [{"eixo": "Crédito", "dispositivo": "art. 2º", "conteudo": "x"}],
    "pontos_atencao": [{"titulo": "Risco", "texto": "y"}],
    "secoes": [{"titulo": "Linha", "dispositivos": "art. 2º", "abertura": "a",
                "quadro": [{"aspecto": "Teto", "onde": "§ 1º", "regra": "r"}], "fecho": ""}],
}


def _gemini(monkeypatch, respostas: list):
    """Roda _gen_nota_gemini com o `gerar` dublado. `respostas`: o que cada
    pedido de redação devolve, na ordem (texto, ou exceção a levantar)."""
    pedidos: list[dict] = []

    def gerar(client, model, contents, onde, nivel=None, **kw):
        pedidos.append({"model": model, "onde": onde, "contents": contents, **kw})
        if onde == "dou:pesquisa":
            return pytypes.SimpleNamespace(text="dossiê")
        r = respostas.pop(0)
        if isinstance(r, Exception):
            raise r
        return pytypes.SimpleNamespace(text=r)

    monkeypatch.setattr(dou_monitor, "gerar", gerar)
    monkeypatch.setattr(dou_monitor.settings, "gemini_api_key", "k")
    monkeypatch.setattr(dou_monitor.settings, "dou_mp_web_research", True)
    monkeypatch.setattr(dou_monitor.settings, "dou_mp_gemini_model", "gemini-a")
    monkeypatch.setattr(dou_monitor.settings, "dou_mp_gemini_model_fallback", "")
    nota = asyncio.run(dou_monitor._gen_nota_gemini(_MP))
    return nota, pedidos


def _campos(schema) -> dict:
    return schema.properties


def test_gemini_pede_a_nota_estruturada_com_o_esquema_aninhado(monkeypatch) -> None:
    nota, pedidos = _gemini(monkeypatch, [json.dumps(_ESTRUTURADA)])
    assert nota == _ESTRUTURADA
    pesquisa, redacao = pedidos
    assert pesquisa["onde"] == "dou:pesquisa" and redacao["onde"] == "dou:nota"
    assert "ESTRUTURA DA NOTA" in redacao["system_instruction"]
    schema = redacao["response_schema"]
    props = dou_monitor._NOTA_TOOL["input_schema"]["properties"]
    assert list(_campos(schema)) == list(props)
    # sem property_ordering o Gemini devolve os campos em ordem alfabética
    assert schema.property_ordering == list(props)
    secao = _campos(schema)["secoes"].items
    assert list(_campos(secao)) == ["titulo", "dispositivos", "abertura", "quadro", "fecho"]
    linha = _campos(secao)["quadro"].items
    assert list(_campos(linha)) == ["aspecto", "onde", "regra"]
    assert _campos(schema)["regulamentacao"].items.type.name == "STRING"
    assert "p2_dispositivos" not in _campos(schema)


def test_gemini_estruturada_falha_e_a_nota_e_refeita_no_formato_classico(monkeypatch) -> None:
    """Erro que não é passageiro (ex.: o modelo recusa o esquema aninhado) na
    estruturada → redação clássica, com o esquema de sempre; pesquisa uma vez só."""
    nota, pedidos = _gemini(monkeypatch, [
        RuntimeError("400 INVALID_ARGUMENT: schema too complex"),
        json.dumps(_CLASSICA),
    ])
    assert nota == _CLASSICA
    assert [p["onde"] for p in pedidos] == ["dou:pesquisa", "dou:nota", "dou:nota"]
    classica = pedidos[2]
    assert "ESTRUTURA (5 parágrafos)" in classica["system_instruction"]
    assert "estrutura de 5 parágrafos" in classica["contents"]
    assert set(_campos(classica["response_schema"])) == set(dou_monitor._GEMINI_SCHEMA_PROPS)


def test_gemini_json_cortado_na_estruturada_tambem_aciona_a_rede(monkeypatch) -> None:
    nota, pedidos = _gemini(monkeypatch, ['{"ementa": "e", "sintese": "cortou aq',
                                          json.dumps(_CLASSICA)])
    assert nota == _CLASSICA and len(pedidos) == 3


def test_gemini_nenhuma_redacao_sai_e_cai_no_texto_base(monkeypatch) -> None:
    nota, pedidos = _gemini(monkeypatch, [RuntimeError("500"), RuntimeError("500")])
    assert nota is None and len(pedidos) == 3


def test_nota_serve() -> None:
    serve = dou_monitor._nota_serve
    assert serve(_ESTRUTURADA) and serve(_CLASSICA)
    assert serve({"secoes": [{"titulo": "x"}]})
    assert not serve(_ESTRUTURADA | {"secoes": [], "eixos": [], "pontos_atencao": [],
                                     "p1_contexto": ""})
    assert not serve({"ementa": "e", "p1_contexto": "só objetivos"})
    assert not serve(None) and not serve("texto") and not serve([])
    # na redação clássica, bloco estruturado não conta: valem os parágrafos
    assert not serve({"secoes": [{"titulo": "x"}]}, classico=True)


def test_filtro_de_meta_processo_alcanca_os_campos_aninhados() -> None:
    meta = "Não há cobertura jornalística sobre o tema até o momento."
    nota = {
        "ementa": "Ementa oficial que cita o dossiê do processo.",
        "sintese": "Abre crédito extraordinário.",
        "p1_contexto": "Primeiro parágrafo limpo.\n\nSegundo parágrafo limpo. " + meta,
        "eixos": [{"eixo": "Crédito", "dispositivo": "art. 1º",
                   "conteudo": "Abre crédito de R$ 10.000.000.000,00. " + meta}],
        "secoes": [{"titulo": "Crédito", "dispositivos": "art. 1º", "abertura": "Abre crédito.",
                    "quadro": [{"aspecto": "Fonte", "onde": "Anexo",
                                "regra": "Superávit financeiro. O dossiê não informa o órgão."}],
                    "fecho": ""}],
        "regulamentacao": ["portaria do MME;", "As fontes consultadas não indicam outro ato."],
    }
    out = dou_monitor._filtrar_meta_processo(nota)
    achatado = json.dumps({k: v for k, v in out.items() if k != "ementa"}, ensure_ascii=False)
    for marca in ("dossiê", "cobertura", "fontes consultadas"):
        assert marca not in achatado, marca
    # o que é conteúdo fica, e a quebra de parágrafo não se perde
    assert out["p1_contexto"] == "Primeiro parágrafo limpo.\n\nSegundo parágrafo limpo."
    assert out["eixos"][0]["conteudo"] == "Abre crédito de R$ 10.000.000.000,00."
    assert out["secoes"][0]["quadro"][0]["regra"] == "Superávit financeiro."
    assert out["regulamentacao"][0] == "portaria do MME;"
    # a ementa é texto oficial: não passa pelo filtro
    assert out["ementa"] == "Ementa oficial que cita o dossiê do processo."
    # a nota filtrada continua montável
    assert nota_docx.estruturada(nota_docx.normalizar_nota(out))


class _Bot:
    def __init__(self):
        self.legendas: list = []

    async def send_document(self, chat_id, documento, caption=None, **kw):
        self.legendas.append(caption)

    async def send_message(self, *a, **kw):
        pass


def _entregar(monkeypatch, nota):
    async def _gera(mp, **kw):
        return nota
    monkeypatch.setattr(dou_monitor, "generate_nota_tecnica", _gera)
    bot = _Bot()
    user = pytypes.SimpleNamespace(id=1)
    asyncio.run(dou_monitor.gerar_e_enviar_nota(bot, user, dict(_MP)))
    return bot.legendas[0]


def test_legenda_avisa_quando_a_nota_sai_em_texto_corrido(monkeypatch) -> None:
    """Falha avisada, nunca silenciosa: se a estruturada não saiu, o dono vê
    na legenda do arquivo por que a nota veio sem os quadros."""
    assert _entregar(monkeypatch, _ESTRUTURADA) is None
    assert "não saiu" in _entregar(monkeypatch, _CLASSICA)
    assert "sem análise da IA" in _entregar(monkeypatch, None)


def test_prompt_da_estruturada_cobra_coesao() -> None:
    """Dono, 04/12/2026, sobre as primeiras notas estruturadas: "o texto não
    está coeso, parece que a IA escreveu trechos individuais e sem se
    relacionar ao todo" — frases curtas empilhadas, sem sujeito e sem
    conectivo. A regra de coesão e os exemplos (inclusive o trecho que o dono
    apontou, como contraexemplo) ficam no prompt da nota estruturada; o
    clássico, que não tinha o problema, segue como estava."""
    novo, classico = dou_monitor._NOTA_SYSTEM, dou_monitor._NOTA_SYSTEM_CLASSICO
    for trecho in ("COESÃO", "não um formulário de campos soltos", "Sujeito sempre explícito",
                   "É PROIBIDO empilhar frases curtas", "Cada parte conversa com o todo",
                   "ASSIM NÃO", "ASSIM SIM",
                   "Os três instrumentos atuam sobre liquidez e custo de capital do setor."):
        assert trecho in novo, trecho
    assert "COESÃO" not in classico and "ASSIM NÃO" not in classico
    # as regras de sempre continuam nos dois
    for p in (novo, classico):
        assert "REGRA DE IMPACTO" in p and "SÉRIE DE MPs 2026" in p
