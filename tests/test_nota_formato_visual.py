"""O .docx da nota técnica de MP no formato da Nota Técnica Analítica (dez/2026).

Pedido do dono: a nota sai com as caixas azuis ("Prazos", "O que a MP faz",
"Pontos de atenção", "Regulamentação", "Vigência") e o corpo em seções com
quadro por instrumento, como no PDF de referência da MP 1.404/2026.

O modelo (`bot/assets/nota_template.docx`) é só a casca — estilos, logo,
rodapé; o corpo é montado por `bot/services/nota_docx.py` a cada nota.

O que estes testes travam:
  1. a casca traz o logo e não tem marcador nem logo no cabeçalho de página;
  2. nota ESTRUTURADA: cada parte no lugar e na ordem do PDF de referência;
  3. nota CLÁSSICA (ementa + P1..P5) e nota nenhuma: mesmo visual, texto corrido;
  4. número, ano, data e prazos vêm da MP / de `compute_prazos`;
  5. resposta malformada do modelo não derruba o documento;
  6. o XML continua bem formado com texto que tem &, < e aspas.
"""
import io
import re
import zipfile
from datetime import date
from xml.dom import minidom

from bot.services import dou_monitor, nota_docx
from bot.services.dou_monitor import _br, build_docx, compute_prazos

MP = {
    "numero": "1404", "ano": 2026, "data_publicacao": "2026-12-04", "edicao": "Normal",
    "ementa": "Autoriza a União a destinar recursos para linhas de financiamento.",
}
CLASSICA = {
    "ementa": MP["ementa"],
    "p1_contexto": "Primeiro parágrafo: contexto.",
    "p2_dispositivos": "Segundo parágrafo: dispositivos.",
    "p3_continuacao": "Terceiro parágrafo: continuação.",
    "p4_sintese": "Quarto parágrafo: síntese.",
    "p5_fechamento": "Quinto parágrafo: fechamento.",
}
NOTA = {
    "ementa": MP["ementa"],
    "sintese": "Frase-síntese da MP.",
    "eixos": [
        {"eixo": "Crédito", "dispositivo": "art. 2º", "conteudo": "Teto de três bilhões."},
        {"eixo": "Renúncia de receita", "dispositivo": "arts. 4º e 5º", "conteudo": "IRRF a 3%."},
    ],
    "eixos_obs": "Nenhum dos eixos configura crédito extraordinário.",
    "pontos_atencao": [
        {"titulo": "Risco fiscal", "texto": "A União assume o risco integral."},
        {"titulo": "Regulamentação.", "texto": "Depende de atos infralegais."},
    ],
    "p1_contexto": "Objetivos, primeiro parágrafo.\n\nObjetivos, segundo parágrafo.",
    "contexto": "A MP integra a série de atos de 2026:",
    "contexto_atos": [{"ato": "MP nº 1.349", "data": "7 de abril de 2026",
                       "objeto": "Regime Emergencial de Combustíveis."}],
    "contexto_fecho": "A conexão com a MP nº 1.349/2026 é expressa.",
    "secoes": [
        {"titulo": "Financiamento para capital de giro", "dispositivos": "art. 2º",
         "abertura": "O art. 2º autoriza a União a conceder financiamentos.",
         "quadro": [{"aspecto": "Risco", "onde": "§ 1º", "regra": "Risco soberano."},
                    {"aspecto": "Garantias", "onde": "§ 3º", "regra": "Vedadas."}],
         "fecho": ""},
        {"titulo": "Redução do IRRF", "dispositivos": "arts. 4º e 5º",
         "abertura": "O art. 4º dá nova redação ao art. 16 da Lei nº 11.371.",
         "quadro": [{"aspecto": "Condição", "onde": "§ 1º", "regra": "Termo de compromisso."}],
         "fecho": "Efeito prático: alivia o custo das arrendatárias."},
    ],
    "leitura": "Leitura de conjunto: amplia a lógica de socorro condicionado.",
    "regulamentacao": ["resolução do Conselho Monetário Nacional;", "ato da Receita Federal."],
    "vigencia": "Entra em vigor na data da publicação; os arts. 4º e 5º, em 1º de janeiro de 2027.",
}
ASSINATURA = ("Documento produzido pela Assessoria Técnica da Liderança do Podemos "
              "na Câmara dos Deputados")


def _partes(docx: bytes) -> dict:
    with zipfile.ZipFile(io.BytesIO(docx)) as z:
        return {n: z.read(n) for n in z.namelist()}


def _doc(mp, nota) -> str:
    xml = _partes(build_docx(mp, nota))["word/document.xml"]
    minidom.parseString(xml)                      # XML bem formado
    return xml.decode("utf-8")


def _texto(xml) -> str:
    if isinstance(xml, bytes):
        xml = xml.decode("utf-8")
    return "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", xml))


def _ordem(texto: str, trechos: list[str]) -> None:
    """Cada trecho aparece DEPOIS do anterior (rótulo curto, como "Risco",
    pode repetir no documento: vale a ocorrência a partir do ponto atual)."""
    pos = 0
    for t in trechos:
        achou = texto.find(t, pos)
        assert achou >= 0, f"não saiu, ou saiu fora de ordem: {t!r}"
        pos = achou + len(t)


def test_modelo_e_a_casca_com_o_logo():
    with zipfile.ZipFile(dou_monitor._TEMPLATE_PATH) as z:
        nomes = set(z.namelist())
        doc = z.read("word/document.xml").decode("utf-8")
        cabecalho = z.read("word/header1.xml").decode("utf-8")
        rels = z.read("word/_rels/document.xml.rels").decode("utf-8")
    minidom.parseString(doc.encode("utf-8"))
    # o corpo é montado a cada nota: no modelo não há texto nem marcador
    assert _texto(doc) == "" and "{{" not in doc and "{{" not in cabecalho
    # o logo vai no corpo (só na 1ª página), não no cabeçalho de toda página
    assert "word/media/logo.png" in nomes and 'Id="rIdLogo"' in rels
    assert "<w:drawing>" not in cabecalho
    # o corpo que `nota_docx` monta aponta para o cabeçalho e o rodapé da casca
    assert 'Id="rId8"' in rels and 'Id="rId9"' in rels


def test_nota_estruturada_tem_as_caixas_e_o_corpo_na_ordem_do_pdf():
    doc = _doc(MP, NOTA)
    texto = _texto(doc)
    prazos = compute_prazos(date(2026, 12, 4))
    _ordem(texto, [
        "Nota Técnica — Medida Provisória",
        "Liderança do Podemos na Câmara dos Deputados",
        "MPV nº 1.404/2026 · publicada no Diário Oficial da União de 04/12/2026",
        MP["ementa"],
        "Frase-síntese da MP.",
        "Prazos", "Eficácia", f"04/12/2026 a {_br(prazos['eficacia_fim'])}",
        "prorrogável por mais 60 dias",
        "Sobrestamento", _br(prazos["sobrestamento"]),
        "Emendas", f"04/12/2026 a {_br(prazos['emendas_fim'])}",
        "Infoleg-Autenticador", f"23h59min do dia {_br(prazos['emendas_fim'])}",
        "O que a MP faz", "Eixo", "Dispositivo", "Conteúdo",
        "Crédito", "Teto de três bilhões.", "Renúncia de receita", "IRRF a 3%.",
        "Nenhum dos eixos configura crédito extraordinário.",
        "Pontos de atenção", "Risco fiscal. ", "A União assume o risco integral.",
        "Regulamentação. ", "Depende de atos infralegais.",
        "Objetivos da Medida Provisória", "Objetivos, primeiro parágrafo.",
        "Objetivos, segundo parágrafo.",
        "Contexto", "A MP integra a série de atos de 2026:",
        "Ato", "Data", "Objeto", "MP nº 1.349", "7 de abril de 2026",
        "A conexão com a MP nº 1.349/2026 é expressa.",
        "1. Financiamento para capital de giro", "  art. 2º",
        "O art. 2º autoriza a União a conceder financiamentos.",
        "Aspecto", "Onde", "Regra", "Risco", "§ 1º", "Risco soberano.", "Garantias", "Vedadas.",
        "2. Redução do IRRF", "  arts. 4º e 5º", "Termo de compromisso.",
        "Efeito prático: alivia o custo das arrendatárias.",
        "Leitura de conjunto e impacto fiscal",
        "Leitura de conjunto: amplia a lógica de socorro condicionado.",
        "Regulamentação de que a MP depende", "resolução do Conselho Monetário Nacional;",
        "ato da Receita Federal.",
        "Vigência", NOTA["vigencia"], ASSINATURA,
    ])
    assert texto.rstrip().endswith(ASSINATURA)
    assert "Regulamentação.. " not in texto          # título que já veio com ponto não duplica
    assert "Objetivos, primeiro parágrafo.Objetivos" in texto   # dois parágrafos, não um só colado no XML
    assert doc.count("<w:tblHeader/>") == 3          # cabeçalho repetido: atos e um quadro por seção
    assert 'r:embed="rIdLogo"' in doc and doc.count("<w:sectPr>") == 1
    assert doc.rstrip().endswith("</w:sectPr></w:body></w:document>")


def _tabelas_do_corpo(doc: str) -> list:
    corpo = minidom.parseString(doc.encode("utf-8")).getElementsByTagName("w:body")[0]
    return [e for e in corpo.childNodes if e.nodeName == "w:tbl"]


def _linhas(tbl) -> list:
    return [e for e in tbl.childNodes if e.nodeName == "w:tr"]


def _txt(no) -> str:
    return "".join(t.firstChild.data for t in no.getElementsByTagName("w:t") if t.firstChild)


def test_caixas_de_tamanho_variavel_continuam_na_pagina_seguinte():
    """Nota real da MP 1.404/2026 (04/12/2026): a 1ª e a 2ª páginas saíram com
    uma caixa cada e meia página em branco. Cada caixa era UMA célula
    indivisível; a que não cabia no resto da página pulava inteira. Agora a
    caixa é uma tabela com uma linha por item e quebra entre itens."""
    doc = _doc(MP, NOTA)
    caixas = {_txt(_linhas(t)[0]).split("  ")[0][:14]: t for t in _tabelas_do_corpo(doc)}
    eixos = next(t for k, t in caixas.items() if k.startswith("O que a MP faz"))
    pontos = next(t for k, t in caixas.items() if k.startswith("Pontos de aten"))
    regul = next(t for k, t in caixas.items() if k.startswith("Regulamentação"))

    # pontos de atenção e regulamentação: uma linha por item; o título vai na
    # linha do 1º item (não fica sozinho no pé da página)
    for tbl, itens in ((pontos, NOTA["pontos_atencao"]), (regul, NOTA["regulamentacao"])):
        linhas = _linhas(tbl)
        assert len(linhas) == len(itens)
        assert not tbl.getElementsByTagName("w:tbl")           # nada aninhado
    assert _txt(_linhas(pontos)[0]) == "Pontos de atenção•Risco fiscal. A União assume o risco integral."
    assert _txt(_linhas(pontos)[1]) == "•Regulamentação. Depende de atos infralegais."
    assert _txt(_linhas(regul)[0]).endswith("infralegal:•resolução do Conselho Monetário Nacional;")

    # "O que a MP faz": caixa e quadro são uma tabela só — título, cabeçalho,
    # uma linha por eixo e o fecho
    linhas = _linhas(eixos)
    assert not eixos.getElementsByTagName("w:tbl")
    assert [_txt(l) for l in linhas] == [
        "O que a MP faz", "EixoDispositivoConteúdo",
        "Créditoart. 2ºTeto de três bilhões.", "Renúncia de receitaarts. 4º e 5ºIRRF a 3%.",
        "Nenhum dos eixos configura crédito extraordinário."]
    # título → cabeçalho → 1ª linha e última linha → fecho não se separam
    presas = [bool(l.getElementsByTagName("w:keepNext")) for l in linhas]
    assert presas == [True, True, False, True, False]

    # toda linha de toda tabela é indivisível (a quebra é sempre ENTRE linhas)
    assert doc.count("<w:tr>") == doc.count("<w:cantSplit/>")
    # e nenhuma caixa leva "manter com o próximo" solto: na célula única, a
    # marca prendia a caixa inteira
    for tbl in (pontos, regul):
        assert not tbl.getElementsByTagName("w:keepNext")


def test_caixa_de_eixos_sem_fecho_e_com_um_item_so():
    nota = dict(NOTA, eixos_obs="", pontos_atencao=NOTA["pontos_atencao"][:1],
                regulamentacao=NOTA["regulamentacao"][:1])
    doc = _doc(MP, nota)
    eixos = next(t for t in _tabelas_do_corpo(doc) if _txt(_linhas(t)[0]) == "O que a MP faz")
    assert [_txt(l) for l in _linhas(eixos)][-1] == ""        # linha de respiro no lugar do fecho
    assert not _linhas(eixos)[-2].getElementsByTagName("w:keepNext")
    assert "Pontos de atenção•Risco fiscal. " in _texto(doc)


def test_nota_estruturada_parcial_so_traz_os_blocos_que_vieram():
    nota = {"ementa": MP["ementa"], "sintese": "Só a síntese e uma seção.",
            "secoes": [{"titulo": "Crédito extraordinário", "dispositivos": "art. 1º",
                        "abertura": "Abre crédito.", "quadro": [], "fecho": ""}]}
    texto = _texto(_doc(MP, nota))
    assert "1. Crédito extraordinário" in texto and "Abre crédito." in texto
    for ausente in ("O que a MP faz", "Pontos de atenção", "Objetivos da Medida Provisória",
                    "Contexto", "Aspecto", "Leitura de conjunto", "Regulamentação de que"):
        assert ausente not in texto, ausente
    # sem texto de vigência da IA, vale a frase padrão
    assert nota_docx.VIGENCIA_PADRAO in texto and texto.rstrip().endswith(ASSINATURA)


def test_nota_classica_sai_no_mesmo_visual_em_texto_corrido():
    texto = _texto(_doc(MP, CLASSICA))
    _ordem(texto, [
        "Nota Técnica — Medida Provisória", "Prazos", "Infoleg-Autenticador",
        ("A Edição do Diário Oficial da União de 4 de dezembro de 2026 publicou a "
         "Medida Provisória nº 1.404/2026, que “" + MP["ementa"] + "”."),
        "Objetivos da Medida Provisória",
        CLASSICA["p1_contexto"], CLASSICA["p2_dispositivos"], CLASSICA["p3_continuacao"],
        CLASSICA["p4_sintese"], CLASSICA["p5_fechamento"],
        "Vigência", nota_docx.VIGENCIA_PADRAO, ASSINATURA,
    ])
    assert "O que a MP faz" not in texto and "Pontos de atenção" not in texto


def test_mp_curta_e_sem_nota_nao_deixam_paragrafo_em_branco():
    cheia = _doc(MP, CLASSICA)
    curta = _doc(MP, {k: CLASSICA[k] for k in ("ementa", "p1_contexto", "p2_dispositivos")})
    assert cheia.count("<w:p>") - curta.count("<w:p>") == 3      # P3, P4 e P5 não saem
    # sem nota nenhuma: o parágrafo de objetivos cai na ementa e o documento continua válido
    sem = _doc(MP, None)
    assert cheia.count("<w:p>") - sem.count("<w:p>") == 4
    assert _texto(sem).count(MP["ementa"]) == 3      # cabeçalho, intro e parágrafo-base


def test_numero_ano_e_data_vem_da_mp():
    mp = dict(MP, numero="1412", ano=2027, data_publicacao="2027-01-04", edicao="Extra")
    texto = _texto(_doc(mp, CLASSICA))
    assert "MPV nº 1.412/2027 · publicada no Diário Oficial da União de 04/01/2027" in texto
    assert "A Edição Extra do Diário Oficial da União de 4 de janeiro de 2027" in texto
    assert "2026" not in texto.replace(CLASSICA["ementa"], "")
    assert "MPV nº 1.412/2027" in _texto(_doc(mp, NOTA))


def test_resposta_malformada_do_modelo_nao_derruba_o_documento():
    """Resposta de modelo é dado não confiável: tipo trocado, item solto,
    campo faltando. O que não serve some; o resto sai."""
    torta = {
        "ementa": None, "sintese": 42, "eixos": "Crédito: art. 2º",
        "pontos_atencao": [None, "solto", {"titulo": "Risco", "texto": None},
                           {"texto": "Sem título."}],
        "p1_contexto": ["lista", "no lugar de texto"], "contexto_atos": {"ato": "x"},
        "secoes": ["texto solto", {"titulo": "Seção válida", "quadro": "não é lista"},
                   {"quadro": [{"aspecto": "Só aspecto"}, 7, {}]}, {}],
        "regulamentacao": "ato da Receita\n\nato do CMN", "vigencia": {"x": 1},
    }
    texto = _texto(_doc(MP, torta))
    _ordem(texto, ["Pontos de atenção", "Risco. ", "Sem título.", "1. Seção válida",
                   "2. Dispositivos", "Só aspecto", "ato da Receita", "ato do CMN",
                   nota_docx.VIGENCIA_PADRAO, ASSINATURA])
    assert MP["ementa"] in texto                       # ementa inválida → a da MP
    for lixo in (None, "texto", 3, [], [1, 2], {"secoes": 5}, {"eixos": [[]]}):
        assert ASSINATURA in _texto(_doc(MP, lixo))


def test_erro_no_montador_sai_a_nota_base(monkeypatch, caplog):
    """Rede do build_docx (premissa: não perder MP): se o montador falhar com
    a nota, sai o documento-base com os prazos — e o erro fica no log."""
    import logging
    original = nota_docx.corpo

    def corpo(d, nota):
        if nota:
            raise RuntimeError("falha simulada")
        return original(d, nota)
    monkeypatch.setattr(nota_docx, "corpo", corpo)
    with caplog.at_level(logging.ERROR, logger="bot.services.dou_monitor"):
        texto = _texto(_doc(MP, NOTA))
    assert "Prazos" in texto and MP["ementa"] in texto and ASSINATURA in texto
    assert "Frase-síntese" not in texto
    assert any("falha ao montar o corpo" in r.message for r in caplog.records)


def test_texto_com_caracteres_de_xml_nao_quebra_o_documento():
    ruim = 'Alíquota < 3% & "termo de compromisso" > mínimo.'
    doc = _doc(MP, dict(CLASSICA, p2_dispositivos=ruim))
    assert "Alíquota &lt; 3% &amp; \"termo de compromisso\" &gt; mínimo." in doc
    nota = dict(NOTA, sintese=ruim, eixos=[{"eixo": "A & B", "dispositivo": "<art>", "conteudo": ruim}],
                regulamentacao=[ruim])
    doc = _doc(MP, nota)
    assert doc.count("Alíquota &lt; 3% &amp;") == 3 and "A &amp; B" in doc and "&lt;art&gt;" in doc
