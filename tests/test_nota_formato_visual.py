"""Formato visual da nota técnica de MP (dez/2026): o da Nota Técnica Analítica.

O dono pediu que o .docx saísse com a aparência nova — título com o logo,
linha de identificação, ementa, caixa "Prazos" com o alerta das emendas, texto
e caixa "Vigência" — SEM mudar o conteúdo (ementa + P1..P5) nem o resto do bot.

O que estes testes travam:
  1. o modelo traz as partes do formato novo e todos os marcadores que
     `build_docx` preenche (nenhum sobra no documento gerado);
  2. o conteúdo é o de antes: ementa, intro, P1..P5 e os prazos de
     `compute_prazos`;
  3. número, ano e data vêm da MP (o modelo antigo trazia "de 2026" escrito à
     mão no cabeçalho);
  4. MP curta não deixa parágrafo em branco antes da caixa "Vigência";
  5. o XML continua bem formado com texto que tem &, < e aspas.
"""
import io
import re
import zipfile
from datetime import date
from xml.dom import minidom

from bot.services import dou_monitor
from bot.services.dou_monitor import _br, build_docx, compute_prazos

MP = {
    "numero": "1404", "ano": 2026, "data_publicacao": "2026-12-04", "edicao": "Normal",
    "ementa": "Autoriza a União a destinar recursos para linhas de financiamento.",
}
NOTA = {
    "ementa": MP["ementa"],
    "p1_contexto": "Primeiro parágrafo: contexto.",
    "p2_dispositivos": "Segundo parágrafo: dispositivos.",
    "p3_continuacao": "Terceiro parágrafo: continuação.",
    "p4_sintese": "Quarto parágrafo: síntese.",
    "p5_fechamento": "Quinto parágrafo: fechamento.",
}


def _partes(docx: bytes) -> dict:
    with zipfile.ZipFile(io.BytesIO(docx)) as z:
        return {n: z.read(n) for n in z.namelist()}


def _texto(xml: bytes) -> str:
    return "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", xml.decode("utf-8")))


def test_modelo_tem_o_formato_novo_e_os_marcadores():
    with zipfile.ZipFile(dou_monitor._TEMPLATE_PATH) as z:
        nomes = set(z.namelist())
        doc = z.read("word/document.xml").decode("utf-8")
        cabecalho = z.read("word/header1.xml").decode("utf-8")
    texto = _texto(doc.encode("utf-8"))
    assert "Nota Técnica — Medida Provisória" in texto
    assert "Liderança do Podemos na Câmara dos Deputados" in texto
    for rotulo in ("Prazos", "Eficácia", "Sobrestamento", "Emendas", "Vigência",
                   "Objetivos da Medida Provisória", "Infoleg-Autenticador"):
        assert rotulo in texto, rotulo
    # o logo vai no corpo (só na primeira página), não mais no cabeçalho de toda página
    assert "word/media/logo.png" in nomes and 'r:embed="rIdLogo"' in doc
    assert "{{" not in cabecalho and "<w:drawing>" not in cabecalho
    # todo marcador do modelo é preenchido por build_docx
    marcadores = set(re.findall(r"\{\{[A-Z0-9_]+\}\}", doc))
    assert marcadores == {
        "{{NUM_FULL}}", "{{ANO}}", "{{DATA_PUB}}", "{{EMENTA}}", "{{EFICACIA_RANGE}}",
        "{{SOBRESTAMENTO}}", "{{EMENDAS_RANGE}}", "{{EMENDAS_FIM}}", "{{INTRO}}",
        "{{P1}}", "{{P2}}", "{{P3}}", "{{P4}}", "{{P5}}",
    }


def test_nota_completa_mesmo_conteudo_no_formato_novo():
    partes = _partes(build_docx(MP, NOTA))
    doc = partes["word/document.xml"]
    minidom.parseString(doc)                      # XML bem formado
    texto = _texto(doc)
    assert "{{" not in texto and b"{{" not in partes["word/header1.xml"]
    prazos = compute_prazos(date(2026, 12, 4))
    assert "MPV nº 1.404/2026 · publicada no Diário Oficial da União de 04/12/2026" in texto
    assert f"04/12/2026 a {_br(prazos['eficacia_fim'])}" in texto
    assert "prorrogável por mais 60 dias" in texto
    assert _br(prazos["sobrestamento"]) in texto
    assert f"04/12/2026 a {_br(prazos['emendas_fim'])}" in texto
    assert f"23h59min do dia {_br(prazos['emendas_fim'])}" in texto
    assert ("A Edição do Diário Oficial da União de 4 de dezembro de 2026 publicou a "
            "Medida Provisória nº 1.404/2026, que “" + MP["ementa"] + "”.") in texto
    # os cinco parágrafos, na ordem, depois do título da seção e antes da vigência
    pos = [texto.index(NOTA[c]) for c in ("p1_contexto", "p2_dispositivos", "p3_continuacao",
                                           "p4_sintese", "p5_fechamento")]
    assert pos == sorted(pos)
    assert texto.index("Objetivos da Medida Provisória") < pos[0]
    assert pos[-1] < texto.index("A Medida Provisória entra em vigor na data de sua publicação.")
    assert texto.rstrip().endswith(
        "Documento produzido pela Assessoria Técnica da Liderança do Podemos na Câmara dos Deputados")


def test_numero_ano_e_data_vem_da_mp():
    mp = dict(MP, numero="1412", ano=2027, data_publicacao="2027-01-04", edicao="Extra")
    texto = _texto(_partes(build_docx(mp, NOTA))["word/document.xml"])
    assert "MPV nº 1.412/2027 · publicada no Diário Oficial da União de 04/01/2027" in texto
    assert "A Edição Extra do Diário Oficial da União de 4 de janeiro de 2027" in texto
    assert "2026" not in texto.replace(NOTA["ementa"], "")


def test_mp_curta_nao_deixa_paragrafo_em_branco():
    curta = {k: NOTA[k] for k in ("ementa", "p1_contexto", "p2_dispositivos")}
    cheia = _partes(build_docx(MP, NOTA))["word/document.xml"].decode("utf-8")
    doc = _partes(build_docx(MP, curta))["word/document.xml"].decode("utf-8")
    minidom.parseString(doc.encode("utf-8"))
    assert "{{" not in doc
    assert cheia.count("<w:p>") - doc.count("<w:p>") == 3      # P3, P4 e P5 saíram
    texto = _texto(doc.encode("utf-8"))
    assert NOTA["p2_dispositivos"] in texto and "Vigência" in texto
    # sem nota nenhuma: P1 cai na ementa e os demais saem — o documento continua válido
    sem = _partes(build_docx(MP, None))["word/document.xml"].decode("utf-8")
    minidom.parseString(sem.encode("utf-8"))
    assert "{{" not in sem and cheia.count("<w:p>") - sem.count("<w:p>") == 4


def test_texto_com_caracteres_de_xml_nao_quebra_o_documento():
    nota = dict(NOTA, p2_dispositivos='Alíquota < 3% & "termo de compromisso" > mínimo.')
    doc = _partes(build_docx(MP, nota))["word/document.xml"]
    minidom.parseString(doc)
    assert 'Alíquota &lt; 3% &amp; &quot;termo de compromisso&quot; &gt; mínimo.' in doc.decode("utf-8")
