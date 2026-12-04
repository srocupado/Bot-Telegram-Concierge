#!/usr/bin/env python3
"""Regrava a aparência do modelo da nota técnica de MP (bot/assets/nota_template.docx).

O modelo é um .docx com marcadores {{...}} que `build_docx` (bot/services/dou_monitor.py)
preenche. Este script escreve o corpo, o cabeçalho e o rodapé do Word no formato visual da
Nota Técnica Analítica da Liderança (dez/2026): título com o logo, linha de identificação,
ementa, caixa "Prazos" com o alerta das emendas, texto e caixa "Vigência". Estilos, fontes
e demais partes do pacote ficam como estão.

Uso:
    python3 scripts/monta_nota_template.py [modelo.docx] [logo.png]

Sem argumentos, regrava bot/assets/nota_template.docx no lugar. O logo só é preciso
quando o modelo ainda não traz word/media/logo.png. Rodar de novo dá o mesmo resultado.
"""
import io, os, re, sys, zipfile

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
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


FONTE = 'Segoe UI'
VERDE_ESC, VERDE, AZUL, CINZA = '003C1F', '00A859', '0A4A7A', '6B7280'
LARG = 11906 - 2 * 850          # largura útil: A4 com margens laterais de 15 mm
PAD = 170                        # recuo interno das caixas
INT = LARG - 2 * PAD             # largura útil dentro de uma caixa


def r(texto, sz=22, b=False, i=False, cor='1A1A1A', caps=False, esp=None):
    pr = f'<w:rFonts w:ascii="{FONTE}" w:hAnsi="{FONTE}" w:cs="{FONTE}"/>'
    if b: pr += '<w:b/><w:bCs/>'
    if i: pr += '<w:i/><w:iCs/>'
    if caps: pr += '<w:caps/>'
    pr += f'<w:color w:val="{cor}"/>'
    if esp: pr += f'<w:spacing w:val="{esp}"/>'
    pr += f'<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/>'
    return f'<w:r><w:rPr>{pr}</w:rPr><w:t xml:space="preserve">{texto}</w:t></w:r>'


def p(runs='', jc='both', antes=0, depois=120, linha=None, borda=None, segue=False, sz_marca=None):
    pr = ''
    if segue: pr += '<w:keepNext/>'
    if borda:
        lado, tam, cor, esp = borda
        pr += f'<w:pBdr><w:{lado} w:val="single" w:sz="{tam}" w:space="{esp}" w:color="{cor}"/></w:pBdr>'
    pr += f'<w:spacing w:before="{antes}" w:after="{depois}"' + (f' w:line="{linha}" w:lineRule="auto"' if linha else '') + '/>'
    pr += f'<w:jc w:val="{jc}"/>'
    if sz_marca:   # parágrafo vazio: o tamanho da marca define a altura da linha
        pr += f'<w:rPr><w:rFonts w:ascii="{FONTE}" w:hAnsi="{FONTE}" w:cs="{FONTE}"/><w:sz w:val="{sz_marca}"/><w:szCs w:val="{sz_marca}"/></w:rPr>'
    return f'<w:p><w:pPr>{pr}</w:pPr>{runs}</w:p>'


def bordas(cor, tam, lados=('top', 'left', 'bottom', 'right')):
    return ''.join(f'<w:{l} w:val="single" w:sz="{tam}" w:space="0" w:color="{cor}"/>' for l in lados)


SEM_BORDA = ''.join(f'<w:{l} w:val="nil"/>' for l in ('top', 'left', 'bottom', 'right'))


def tabela(larguras, celulas, mar=(0, 0, 0, 0)):
    """Tabela de uma linha. `celulas`: (conteúdo, propriedades da célula)."""
    t, e, b, d = mar
    grid = ''.join(f'<w:gridCol w:w="{w}"/>' for w in larguras)
    tcs = ''.join(f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/>{props}</w:tcPr>{cont}</w:tc>' for w, (cont, props) in zip(larguras, celulas))
    return (f'<w:tbl><w:tblPr><w:tblW w:w="{sum(larguras)}" w:type="dxa"/><w:tblLayout w:type="fixed"/>'
            f'<w:tblCellMar><w:top w:w="{t}" w:type="dxa"/><w:left w:w="{e}" w:type="dxa"/><w:bottom w:w="{b}" w:type="dxa"/><w:right w:w="{d}" w:type="dxa"/></w:tblCellMar>'
            f'<w:tblLook w:val="0000" w:firstRow="0" w:lastRow="0" w:firstColumn="0" w:lastColumn="0" w:noHBand="1" w:noVBand="1"/></w:tblPr>'
            f'<w:tblGrid>{grid}</w:tblGrid><w:tr><w:trPr><w:cantSplit/></w:trPr>{tcs}</w:tr></w:tbl>')


def caixa(titulo, conteudo):
    """Caixa azul da NTA: borda de 1,5 pt, fundo azul-claro e título em maiúsculas."""
    cab = p(r(titulo, sz=22, b=True, cor=AZUL, caps=True, esp=6), jc='left', depois=60, segue=True)
    props = f'<w:tcBorders>{bordas(AZUL, 12)}</w:tcBorders><w:shd w:val="clear" w:color="auto" w:fill="F4F8FC"/>'
    return tabela([LARG], [(cab + conteudo, props)], mar=(110, PAD, 110, PAD))


FIM_DE_CELULA = p(depois=0, sz_marca=2)     # o Word exige um parágrafo depois de tabela dentro de célula
ESPACO = p(depois=0, sz_marca=12)           # respiro entre blocos (duas tabelas seguidas se fundiriam)

# ---------------------------------------------------------------- cabeçalho da nota (só na primeira página)
EMU_L, EMU_A = 104 * 9525, 47 * 9525
logo = (f'<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{EMU_L}" cy="{EMU_A}"/>'
        '<wp:docPr id="1" name="Logo Podemos" descr="Podemos"/><wp:cNvGraphicFramePr><a:graphicFrameLocks xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" noChangeAspect="1"/></wp:cNvGraphicFramePr>'
        '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr><pic:cNvPr id="1" name="podemos-logo.png"/><pic:cNvPicPr/></pic:nvPicPr>'
        '<pic:blipFill><a:blip r:embed="rIdLogo"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
        f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{EMU_L}" cy="{EMU_A}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic>'
        '</a:graphicData></a:graphic></wp:inline></w:drawing></w:r>')
centro = '<w:vAlign w:val="center"/>'
L_LADO = 1760
topo = tabela([L_LADO, LARG - 2 * L_LADO, L_LADO], [
    (p(depois=0), centro),
    (p(r('Nota Técnica — Medida Provisória', sz=32, b=True, cor=VERDE_ESC), jc='center', depois=20)
     + p(r('Liderança do Podemos na Câmara dos Deputados', sz=20, cor=VERDE_ESC), jc='center', depois=0), centro),
    (p(logo, jc='right', depois=0), centro),
])
regua = p(depois=100, borda=('bottom', 16, VERDE, 4), sz_marca=4)
meta = p(r('MPV nº {{NUM_FULL}}/{{ANO}} · publicada no Diário Oficial da União de {{DATA_PUB}}', sz=18, i=True, cor=CINZA), jc='center', depois=120)
ementa = p(r('{{EMENTA}}', sz=19, cor='444444'), jc='center', depois=160, linha=276)

# ---------------------------------------------------------------- caixa "Prazos"
def cartao(rotulo, valor, obs=''):
    c = p(r(rotulo, sz=17, b=True, cor=CINZA, caps=True, esp=6), jc='left', depois=10)
    c += p(r(valor, sz=22, b=True, cor=VERDE_ESC), jc='left', depois=10 if obs else 0)
    if obs:
        c += p(r(obs, sz=18, cor='555555'), jc='left', depois=0)
    return c, f'<w:tcBorders>{bordas("C8D0D8", 6)}</w:tcBorders><w:shd w:val="clear" w:color="auto" w:fill="FFFFFF"/>'


VAO = 120
L_CARTAO = (INT - 2 * VAO) // 3
vazio = (p(depois=0, sz_marca=2), f'<w:tcBorders>{SEM_BORDA}</w:tcBorders>')
cartoes = tabela([L_CARTAO, VAO, L_CARTAO, VAO, INT - 2 * L_CARTAO - 2 * VAO], [
    cartao('Eficácia', '{{EFICACIA_RANGE}}', 'prorrogável por mais 60 dias'), vazio,
    cartao('Sobrestamento', '{{SOBRESTAMENTO}}'), vazio,
    cartao('Emendas', '{{EMENDAS_RANGE}}'),
], mar=(70, 110, 70, 110))
alerta = tabela([INT], [(
    p(r('Atenção! ', sz=21, b=True, cor='5C120E') + r('As emendas deverão ser enviadas pelo Infoleg-Autenticador até ', sz=21, cor='5C120E')
      + r('23h59min do dia {{EMENDAS_FIM}}', sz=21, b=True, cor='5C120E') + r('.', sz=21, cor='5C120E'), jc='left', depois=0),
    f'<w:tcBorders>{bordas("8A1C16", 12)}</w:tcBorders><w:shd w:val="clear" w:color="auto" w:fill="FDF3F2"/>')], mar=(90, 150, 90, 150))
prazos = caixa('Prazos', cartoes + p(depois=0, sz_marca=10) + alerta + FIM_DE_CELULA)

# ---------------------------------------------------------------- texto
LINHA = 348          # entrelinha de 1,45, a da NTA
intro = p(r('{{INTRO}}“{{EMENTA}}”.'), antes=60, depois=120, linha=LINHA)
secao = p(r('Objetivos da Medida Provisória', sz=26, b=True, cor=VERDE_ESC), jc='left', antes=280, depois=100, borda=('bottom', 4, 'CCCCCC', 3), segue=True)
paragrafos = ''.join(p(r('{{P%d}}' % n), depois=120, linha=LINHA) for n in range(1, 6))
vigencia = caixa('Vigência', p(r('A Medida Provisória entra em vigor na data de sua publicação.'), depois=0, linha=LINHA))
assinatura = p(r('Documento produzido pela Assessoria Técnica da Liderança do Podemos na Câmara dos Deputados', sz=17, cor='9CA3AF'),
               jc='center', antes=360, depois=0, borda=('top', 4, 'E5E7EB', 8))

sect = ('<w:sectPr><w:headerReference w:type="default" r:id="rId8"/><w:footerReference w:type="default" r:id="rId9"/>'
        '<w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="794" w:right="850" w:bottom="964" w:left="850" w:header="340" w:footer="400" w:gutter="0"/>'
        '<w:cols w:space="708"/><w:docGrid w:linePitch="360"/></w:sectPr>')
# A caixa "Vigência" e a linha de assinatura vão numa moldura sem borda que não se divide entre páginas:
# sem ela, a assinatura podia ficar sozinha na página seguinte.
fecho = tabela([LARG], [(vigencia + assinatura, f'<w:tcBorders>{SEM_BORDA}</w:tcBorders>')])
corpo = topo + regua + meta + ementa + prazos + ESPACO + intro + secao + paragrafos + ESPACO + fecho + p(depois=0, sz_marca=2) + sect

doc = ler('word/document.xml')
ini = doc.index('<w:body>')
gravar('word/document.xml', doc[:ini] + '<w:body>' + corpo + '</w:body></w:document>')

# ---------------------------------------------------------------- cabeçalho e rodapé de página
hdr = ler('word/header1.xml')
raiz = re.match(r'(?s)(<\?xml[^>]*\?>\s*<w:hdr[^>]*>)', hdr).group(1)
gravar('word/header1.xml', raiz + p(depois=0, sz_marca=2) + '</w:hdr>')
ftr = ler('word/footer1.xml')
raiz = re.match(r'(?s)(<\?xml[^>]*\?>\s*<w:ftr[^>]*>)', ftr).group(1)
rpr = f'<w:rPr><w:rFonts w:ascii="{FONTE}" w:hAnsi="{FONTE}" w:cs="{FONTE}"/><w:noProof/><w:color w:val="888888"/><w:sz w:val="18"/><w:szCs w:val="18"/></w:rPr>'
pagina = (f'<w:r>{rpr}<w:fldChar w:fldCharType="begin"/></w:r><w:r>{rpr}<w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
          f'<w:r>{rpr}<w:fldChar w:fldCharType="separate"/></w:r><w:r>{rpr}<w:t>1</w:t></w:r><w:r>{rpr}<w:fldChar w:fldCharType="end"/></w:r>')
gravar('word/footer1.xml', raiz + p(pagina, jc='center', depois=0) + '</w:ftr>')

# ---------------------------------------------------------------- logo: sai o do cabeçalho antigo, entra o da NTA no corpo
for antigo in ('word/media/image1.png', 'word/_rels/header1.xml.rels'):
    if antigo in partes:
        del partes[antigo]
        nomes.remove(antigo)
if LOGO:
    if 'word/media/logo.png' not in partes:
        nomes.append('word/media/logo.png')
    partes['word/media/logo.png'] = open(LOGO, 'rb').read()
if 'word/media/logo.png' not in partes:
    sys.exit('o modelo ainda não tem word/media/logo.png: informe o arquivo do logo no segundo argumento')
rels = ler('word/_rels/document.xml.rels')
if 'rIdLogo' not in rels:
    rels = rels.replace('</Relationships>', '<Relationship Id="rIdLogo" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/logo.png"/></Relationships>')
    gravar('word/_rels/document.xml.rels', rels)

buf = io.BytesIO()
with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zout:
    for n in ['[Content_Types].xml'] + [x for x in nomes if x != '[Content_Types].xml']:   # [Content_Types].xml primeiro, como o Word grava
        info = zipfile.ZipInfo(n, date_time=(2026, 12, 4, 0, 0, 0))                       # data fixa: mesmo conteúdo, mesmo arquivo
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o644 << 16
        zout.writestr(info, partes[n])
open(MODELO, 'wb').write(buf.getvalue())
print('ok', os.path.relpath(MODELO), len(buf.getvalue()), 'bytes')
