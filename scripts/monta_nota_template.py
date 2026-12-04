#!/usr/bin/env python3
"""Regrava a parte fixa do modelo da nota técnica de MP (bot/assets/nota_template.docx).

O modelo é a "casca" do .docx: estilos, fontes, o logo, cabeçalho e rodapé de
página. O corpo de cada nota é montado em `bot/services/nota_docx.py` e posto no
lugar por `build_docx` (bot/services/dou_monitor.py). Este script escreve a casca
no formato visual da Nota Técnica Analítica da Liderança (dez/2026): cabeçalho de
página vazio (o título vai no corpo, só na 1ª página), rodapé com o número da
página e o logo da NTA no pacote. Estilos e demais partes ficam como estão.

Uso:
    python3 scripts/monta_nota_template.py [modelo.docx] [logo.png]

Sem argumentos, regrava bot/assets/nota_template.docx no lugar. O logo só é preciso
quando o modelo ainda não traz word/media/logo.png. Rodar de novo dá o mesmo arquivo.
"""
import io
import os
import re
import sys
import zipfile

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, RAIZ)
from bot.services import nota_docx  # noqa: E402  (módulo puro: não carrega as configurações do bot)

MODELO = sys.argv[1] if len(sys.argv) > 1 else os.path.join(RAIZ, "bot", "assets", "nota_template.docx")
LOGO = sys.argv[2] if len(sys.argv) > 2 else None

with zipfile.ZipFile(MODELO) as z:
    nomes = z.namelist()
    partes = {n: z.read(n) for n in nomes}


def ler(nome):
    return partes[nome].decode("utf-8")


def gravar(nome, texto):
    if nome not in partes:
        nomes.append(nome)
    partes[nome] = texto.encode("utf-8")


def raiz_de(nome, tag):
    return re.match(r"(?s)(<\?xml[^>]*\?>\s*<w:%s[^>]*>)" % tag, ler(nome)).group(1)


# corpo: um parágrafo vazio — `build_docx` troca por inteiro a cada nota
gravar("word/document.xml",
       nota_docx.trocar_corpo(ler("word/document.xml"), nota_docx.p(depois=0) + nota_docx.SECT))
gravar("word/header1.xml", raiz_de("word/header1.xml", "hdr") + nota_docx.cabecalho_de_pagina() + "</w:hdr>")
gravar("word/footer1.xml", raiz_de("word/footer1.xml", "ftr") + nota_docx.rodape_de_pagina() + "</w:ftr>")

# logo: sai o do cabeçalho antigo, entra o da NTA (usado no corpo)
for antigo in ("word/media/image1.png", "word/_rels/header1.xml.rels"):
    if antigo in partes:
        del partes[antigo]
        nomes.remove(antigo)
if LOGO:
    if "word/media/logo.png" not in partes:
        nomes.append("word/media/logo.png")
    partes["word/media/logo.png"] = open(LOGO, "rb").read()
if "word/media/logo.png" not in partes:
    sys.exit("o modelo ainda não tem word/media/logo.png: informe o arquivo do logo no segundo argumento")
rels = ler("word/_rels/document.xml.rels")
if "rIdLogo" not in rels:
    rels = rels.replace(
        "</Relationships>",
        '<Relationship Id="rIdLogo" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
        'relationships/image" Target="media/logo.png"/></Relationships>')
    gravar("word/_rels/document.xml.rels", rels)

buf = io.BytesIO()
with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zout:
    # [Content_Types].xml primeiro, como o Word grava; data fixa: mesmo conteúdo, mesmo arquivo
    for n in ["[Content_Types].xml"] + [x for x in nomes if x != "[Content_Types].xml"]:
        info = zipfile.ZipInfo(n, date_time=(2026, 12, 4, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o644 << 16
        zout.writestr(info, partes[n])
open(MODELO, "wb").write(buf.getvalue())
print("ok", os.path.relpath(MODELO), len(buf.getvalue()), "bytes")
