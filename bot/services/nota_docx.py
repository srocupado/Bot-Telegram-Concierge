"""Corpo do .docx da nota técnica de Medida Provisória — formato da Nota Técnica
Analítica da Liderança (dez/2026).

O modelo (`bot/assets/nota_template.docx`) guarda o que não muda de uma nota
para outra: estilos, fontes, o logo, cabeçalho e rodapé de página. O CORPO é
montado aqui, a cada nota, porque o formato novo tem partes de tamanho
variável — quadro de eixos, pontos de atenção, uma seção com quadro para cada
instrumento da MP — que marcador de texto ({{...}}) não resolve.

Duas formas de nota chegam aqui:

- ESTRUTURADA (a que a IA passa a entregar): frase-síntese, "O que a MP faz",
  "Pontos de atenção", objetivos, contexto, seções com quadro por dispositivo,
  leitura de conjunto, regulamentação e vigência.
- CLÁSSICA (ementa + P1..P5, ou nota nenhuma): sai no mesmo visual, com o
  texto corrido — é a rede para nota antiga em fila, para o retorno ao esquema
  antigo quando a geração estruturada falha e para resposta malformada.

Este módulo é puro (sem rede, sem banco, sem `settings`): recebe textos e
devolve XML. Todo texto que entra passa por `_esc`.
"""
from __future__ import annotations

import re
from xml.sax.saxutils import escape as _esc

FONTE = "Segoe UI"
VERDE_ESC, VERDE, AZUL, CINZA, TEXTO = "003C1F", "00A859", "0A4A7A", "6B7280", "1A1A1A"
BORDA_QUADRO, FUNDO_CAB, FUNDO_CAIXA = "C8D0D8", "EEF3F8", "F4F8FC"
LARG = 11906 - 2 * 850          # largura útil: A4 com margens laterais de 15 mm
PAD = 170                        # recuo interno das caixas
INT = LARG - 2 * PAD             # largura útil dentro de uma caixa
LINHA = 348                      # entrelinha de 1,45, a da NTA

VIGENCIA_PADRAO = "A Medida Provisória entra em vigor na data de sua publicação."
ASSINATURA = ("Documento produzido pela Assessoria Técnica da Liderança do Podemos "
              "na Câmara dos Deputados")

SECT = (
    '<w:sectPr><w:headerReference w:type="default" r:id="rId8"/>'
    '<w:footerReference w:type="default" r:id="rId9"/>'
    '<w:pgSz w:w="11906" w:h="16838"/>'
    '<w:pgMar w:top="794" w:right="850" w:bottom="964" w:left="850" '
    'w:header="340" w:footer="400" w:gutter="0"/>'
    '<w:cols w:space="708"/><w:docGrid w:linePitch="360"/></w:sectPr>'
)


# ──────────────────────── peças de WordprocessingML ────────────────────────

def r(texto: str, sz: int = 22, b: bool = False, i: bool = False,
      cor: str = TEXTO, caps: bool = False, esp: int | None = None) -> str:
    """Um trecho de texto. `sz` em meios-pontos (22 = 11 pt)."""
    pr = f'<w:rFonts w:ascii="{FONTE}" w:hAnsi="{FONTE}" w:cs="{FONTE}"/>'
    if b:
        pr += "<w:b/><w:bCs/>"
    if i:
        pr += "<w:i/><w:iCs/>"
    if caps:
        pr += "<w:caps/>"
    pr += f'<w:color w:val="{cor}"/>'
    if esp:
        pr += f'<w:spacing w:val="{esp}"/>'
    pr += f'<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/>'
    return f'<w:r><w:rPr>{pr}</w:rPr><w:t xml:space="preserve">{_esc(str(texto))}</w:t></w:r>'


def p(runs: str = "", jc: str = "both", antes: int = 0, depois: int = 120,
      linha: int | None = None, borda: tuple | None = None, segue: bool = False,
      sz_marca: int | None = None, recuo: int | None = None) -> str:
    """Um parágrafo. `recuo`: item de lista (marcador pendurado, em twips).
    `segue`: não se separa do parágrafo seguinte (em tabela: a linha não se
    separa da linha seguinte)."""
    pr = ""
    if segue:
        pr += "<w:keepNext/>"
    if borda:
        lado, tam, cor, esp = borda
        pr += (f'<w:pBdr><w:{lado} w:val="single" w:sz="{tam}" w:space="{esp}" '
               f'w:color="{cor}"/></w:pBdr>')
    if recuo:
        pr += f'<w:tabs><w:tab w:val="left" w:pos="{recuo}"/></w:tabs>'
    pr += f'<w:spacing w:before="{antes}" w:after="{depois}"'
    pr += f' w:line="{linha}" w:lineRule="auto"/>' if linha else "/>"
    if recuo:
        pr += f'<w:ind w:left="{recuo}" w:hanging="{recuo}"/>'
    pr += f'<w:jc w:val="{jc}"/>'
    if sz_marca:   # parágrafo vazio: o tamanho da marca define a altura da linha
        pr += (f'<w:rPr><w:rFonts w:ascii="{FONTE}" w:hAnsi="{FONTE}" w:cs="{FONTE}"/>'
               f'<w:sz w:val="{sz_marca}"/><w:szCs w:val="{sz_marca}"/></w:rPr>')
    return f"<w:p><w:pPr>{pr}</w:pPr>{runs}</w:p>"


def bordas(cor: str, tam: int, lados=("top", "left", "bottom", "right")) -> str:
    return "".join(
        f'<w:{lado} w:val="single" w:sz="{tam}" w:space="0" w:color="{cor}"/>'
        for lado in lados)


SEM_BORDA = "".join(f'<w:{lado} w:val="nil"/>' for lado in ("top", "left", "bottom", "right"))
FIM_DE_CELULA = p(depois=0, sz_marca=2)     # o Word exige parágrafo depois de tabela dentro de célula
ESPACO = p(depois=0, sz_marca=12)           # respiro entre blocos (duas tabelas seguidas se fundiriam)


def _tbl(larguras: list[int], linhas_xml: str, mar: tuple[int, int, int, int],
         moldura: str = "") -> str:
    """`moldura`: cor da borda de 1,5 pt em volta da tabela (sem linhas internas)."""
    t, e, b, d = mar
    grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in larguras)
    borda = (f"<w:tblBorders>{bordas(moldura, 12)}"
             '<w:insideH w:val="nil"/><w:insideV w:val="nil"/></w:tblBorders>') if moldura else ""
    return (
        f'<w:tbl><w:tblPr><w:tblW w:w="{sum(larguras)}" w:type="dxa"/>{borda}'
        '<w:tblLayout w:type="fixed"/><w:tblCellMar>'
        f'<w:top w:w="{t}" w:type="dxa"/><w:left w:w="{e}" w:type="dxa"/>'
        f'<w:bottom w:w="{b}" w:type="dxa"/><w:right w:w="{d}" w:type="dxa"/></w:tblCellMar>'
        '<w:tblLook w:val="0000" w:firstRow="0" w:lastRow="0" w:firstColumn="0" '
        'w:lastColumn="0" w:noHBand="1" w:noVBand="1"/></w:tblPr>'
        f"<w:tblGrid>{grid}</w:tblGrid>{linhas_xml}</w:tbl>")


def _tc(largura: int, conteudo: str, props: str = "") -> str:
    return f'<w:tc><w:tcPr><w:tcW w:w="{largura}" w:type="dxa"/>{props}</w:tcPr>{conteudo}</w:tc>'


def _mar(t: int, e: int, b: int, d: int) -> str:
    return (f'<w:tcMar><w:top w:w="{t}" w:type="dxa"/><w:left w:w="{e}" w:type="dxa"/>'
            f'<w:bottom w:w="{b}" w:type="dxa"/><w:right w:w="{d}" w:type="dxa"/></w:tcMar>')


def _linha(celulas_xml: str, cabecalho: bool = False) -> str:
    """Uma linha de tabela que não se parte no meio entre duas páginas."""
    return ("<w:tr><w:trPr><w:cantSplit/>" + ("<w:tblHeader/>" if cabecalho else "")
            + f"</w:trPr>{celulas_xml}</w:tr>")


def tabela(larguras: list[int], celulas: list[tuple[str, str]],
           mar: tuple[int, int, int, int] = (0, 0, 0, 0)) -> str:
    """Tabela de UMA linha, que não se divide entre páginas (molduras, cartões)."""
    return _tbl(larguras, _linha("".join(
        _tc(w, cont, props) for w, (cont, props) in zip(larguras, celulas))), mar)


_BORDA_DADO = f"<w:tcBorders>{bordas(BORDA_QUADRO, 6)}</w:tcBorders>"
_MAR_DADO = (60, 100, 60, 100)


def _celulas_do_quadro(larguras: list[int], textos: list[str], cabecalho: bool,
                       segue: bool = False) -> str:
    fundo = FUNDO_CAB if cabecalho else "FFFFFF"
    return "".join(
        _tc(w, p(r(t, sz=20, b=(cabecalho or n == 0)), jc="left", depois=0, linha=300, segue=segue),
            _BORDA_DADO + f'<w:shd w:val="clear" w:color="auto" w:fill="{fundo}"/>')
        for n, (w, t) in enumerate(zip(larguras, textos)))


def quadro(larguras: list[int], cabecalho: list[str], linhas: list[list[str]]) -> str:
    """Quadro de dados da NTA: cabeçalho azul-claro (repetido se o quadro passar
    de página), 1ª coluna em negrito, linha que não se parte no meio."""
    xml = _linha(_celulas_do_quadro(larguras, cabecalho, True), cabecalho=True)
    xml += "".join(_linha(_celulas_do_quadro(larguras, l, False)) for l in linhas)
    return _tbl(larguras, xml, _MAR_DADO)


# Caixas azuis da NTA. São tabelas de VÁRIAS linhas (uma por bloco/item), cada
# linha indivisível: quando a caixa não cabe no resto da página, ela CONTINUA
# na página seguinte, quebrando entre um item e outro. A 1ª versão fazia a
# caixa inteira numa célula indivisível — caixa de tamanho variável (eixos,
# pontos de atenção) pulava toda para a página seguinte e deixava meia página
# em branco: a nota da MP 1.404/2026 saiu com a 1ª e a 2ª páginas com uma
# caixa cada. O título vai na MESMA linha do 1º bloco, pra não ficar sozinho
# no pé da página.
_FUNDO_DA_CAIXA = f'<w:shd w:val="clear" w:color="auto" w:fill="{FUNDO_CAIXA}"/>'
_RESPIRO = 110                   # espaço entre a borda da caixa e o conteúdo, em cima e embaixo


def _titulo_de_caixa(titulo: str, segue: bool = False) -> str:
    return p(r(titulo, sz=22, b=True, cor=AZUL, caps=True, esp=6), jc="left", depois=60, segue=segue)


def caixa(titulo: str, blocos: list[str] | str) -> str:
    """Caixa azul: borda de 1,5 pt, fundo azul-claro e título em maiúsculas.
    `blocos`: cada um é uma linha da caixa, que não se parte entre páginas; a
    caixa pode quebrar ENTRE blocos. Um bloco só = caixa indivisível."""
    blocos = [blocos] if isinstance(blocos, str) else (list(blocos) or [""])
    blocos[0] = _titulo_de_caixa(titulo) + blocos[0]
    ultimo = len(blocos) - 1
    linhas = "".join(
        _linha(_tc(LARG, b, _FUNDO_DA_CAIXA + _mar(
            _RESPIRO if k == 0 else 0, PAD, _RESPIRO if k == ultimo else 0, PAD)))
        for k, b in enumerate(blocos))
    return _tbl([LARG], linhas, (0, PAD, 0, PAD), moldura=AZUL)


def caixa_com_quadro(titulo: str, larguras: list[int], cabecalho: list[str],
                     linhas: list[list[str]], obs: str = "") -> str:
    """Caixa azul cujo conteúdo é um quadro de dados (ex.: "O que a MP faz").

    Caixa e quadro são UMA tabela só: colunas de respiro nas laterais e, no
    meio, as colunas do quadro. Assim cada linha do quadro é uma linha comum
    de tabela e a caixa quebra de página entre linhas. (Quadro posto DENTRO de
    uma célula da caixa não quebra bem: ou a caixa pula inteira de página, ou
    o conteúdo é cortado na quebra.) `larguras` somam INT.

    Título e cabeçalho levam "manter com o próximo": em tabela, a marca prende
    a linha à linha seguinte — título, cabeçalho e 1ª linha de dados ficam
    juntos."""
    cols = [PAD] + list(larguras) + [PAD]
    vazio = p(depois=0, sz_marca=2)
    lado = _tc(PAD, vazio, _FUNDO_DA_CAIXA + _mar(0, 0, 0, 0))
    inteira = f'<w:gridSpan w:val="{len(cols)}"/>' + _FUNDO_DA_CAIXA

    xml = _linha(_tc(LARG, _titulo_de_caixa(titulo, segue=True),
                     inteira + _mar(_RESPIRO, PAD, 0, PAD)))
    xml += _linha(lado + _celulas_do_quadro(larguras, cabecalho, True, segue=True) + lado)
    fecho = "".join(p(r(t), depois=0, linha=LINHA) for t in _partes(obs))
    # a observação de fecho não fica sozinha na página seguinte: a última linha
    # de dados vai com ela
    xml += "".join(
        _linha(lado + _celulas_do_quadro(larguras, l, False,
                                         segue=bool(fecho) and k == len(linhas) - 1) + lado)
        for k, l in enumerate(linhas))
    xml += _linha(_tc(LARG, fecho or vazio,
                      inteira + _mar(80 if fecho else 0, PAD, _RESPIRO, PAD)))
    return _tbl(cols, xml, _MAR_DADO, moldura=AZUL)


def titulo_secao(texto: str, dispositivos: str = "") -> str:
    runs = r(texto, sz=26, b=True, cor=VERDE_ESC)
    if dispositivos:
        runs += r("  " + dispositivos, sz=18, cor=CINZA)
    return p(runs, jc="left", antes=280, depois=100, borda=("bottom", 4, "CCCCCC", 3), segue=True)


def _partes(texto: str) -> list[str]:
    """Um campo de texto em parágrafos (a IA separa com linha em branco)."""
    return [t.strip() for t in re.split(r"\s*\n\s*", texto or "") if t.strip()]


def paragrafos(texto: str, depois: int = 120) -> str:
    return "".join(p(r(t), depois=depois, linha=LINHA) for t in _partes(texto))


def item(runs: str, depois: int = 60) -> str:
    """Item de lista com marcador pendurado (sem depender de numeração do Word)."""
    marcador = (f'<w:r><w:rPr><w:rFonts w:ascii="{FONTE}" w:hAnsi="{FONTE}" w:cs="{FONTE}"/>'
                f'<w:color w:val="{TEXTO}"/><w:sz w:val="22"/><w:szCs w:val="22"/></w:rPr>'
                "<w:t>•</w:t><w:tab/></w:r>")
    return p(marcador + runs, depois=depois, linha=LINHA, recuo=300)


# ──────────────────────── nota: forma canônica ────────────────────────

def _s(v) -> str:
    return v.strip() if isinstance(v, str) else ""


def _lista(v, campos: tuple[str, ...]) -> list[dict]:
    if not isinstance(v, list):
        return []
    out = []
    for x in v:
        if isinstance(x, dict):
            d = {c: _s(x.get(c)) for c in campos}
            if any(d.values()):
                out.append(d)
    return out


def normalizar_nota(nota: dict | None) -> dict:
    """A nota como o montador espera: todo campo presente e do tipo certo.

    Resposta de modelo é dado não confiável — campo faltando, lista que veio
    string, item que veio texto solto. Nada disso pode derrubar o DOCX: o que
    não serve vira vazio e o bloco correspondente simplesmente não sai."""
    n = nota if isinstance(nota, dict) else {}
    secoes = []
    for s in (n.get("secoes") if isinstance(n.get("secoes"), list) else []):
        if not isinstance(s, dict):
            continue
        sec = {c: _s(s.get(c)) for c in ("titulo", "dispositivos", "abertura", "fecho")}
        sec["quadro"] = _lista(s.get("quadro"), ("aspecto", "onde", "regra"))
        if sec["titulo"] or sec["abertura"] or sec["quadro"]:
            secoes.append(sec)
    reg = n.get("regulamentacao")
    if isinstance(reg, str):
        reg = _partes(reg)
    out = {c: _s(n.get(c)) for c in (
        "ementa", "sintese", "p1_contexto", "eixos_obs", "contexto", "contexto_fecho",
        "leitura", "vigencia",
        "p2_dispositivos", "p3_continuacao", "p4_sintese", "p5_fechamento")}
    out["eixos"] = _lista(n.get("eixos"), ("eixo", "dispositivo", "conteudo"))
    out["pontos_atencao"] = _lista(n.get("pontos_atencao"), ("titulo", "texto"))
    out["contexto_atos"] = _lista(n.get("contexto_atos"), ("ato", "data", "objeto"))
    out["secoes"] = secoes
    out["regulamentacao"] = [_s(x) for x in reg if _s(x)] if isinstance(reg, list) else []
    return out


def estruturada(n: dict) -> bool:
    """A nota (já normalizada) veio no formato novo?"""
    return bool(n["secoes"] or n["eixos"] or n["pontos_atencao"])


# ──────────────────────── blocos da nota ────────────────────────

def _logo() -> str:
    cx, cy = 104 * 9525, 47 * 9525
    return (
        f'<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{cx}" cy="{cy}"/>'
        '<wp:docPr id="1" name="Logo Podemos" descr="Podemos"/><wp:cNvGraphicFramePr>'
        '<a:graphicFrameLocks xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" noChangeAspect="1"/>'
        '</wp:cNvGraphicFramePr><a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr>'
        '<pic:cNvPr id="1" name="podemos-logo.png"/><pic:cNvPicPr/></pic:nvPicPr>'
        '<pic:blipFill><a:blip r:embed="rIdLogo"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
        f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic>'
        "</a:graphicData></a:graphic></wp:inline></w:drawing></w:r>")


def _abertura(d: dict) -> str:
    centro = '<w:vAlign w:val="center"/>'
    lado = 1760
    topo = tabela([lado, LARG - 2 * lado, lado], [
        (p(depois=0), centro),
        (p(r("Nota Técnica — Medida Provisória", sz=32, b=True, cor=VERDE_ESC), jc="center", depois=20)
         + p(r("Liderança do Podemos na Câmara dos Deputados", sz=20, cor=VERDE_ESC), jc="center", depois=0),
         centro),
        (p(_logo(), jc="right", depois=0), centro),
    ])
    regua = p(depois=100, borda=("bottom", 16, VERDE, 4), sz_marca=4)
    meta = p(r(f"MPV nº {d['num']}/{d['ano']} · publicada no Diário Oficial da União de {d['data_pub']}",
               sz=18, i=True, cor=CINZA), jc="center", depois=120)
    ementa = p(r(d["ementa"], sz=19, cor="444444"), jc="center", depois=160, linha=276)
    return topo + regua + meta + ementa


def _prazos(d: dict) -> str:
    def cartao(rotulo: str, valor: str, obs: str = ""):
        c = p(r(rotulo, sz=17, b=True, cor=CINZA, caps=True, esp=6), jc="left", depois=10)
        c += p(r(valor, sz=22, b=True, cor=VERDE_ESC), jc="left", depois=10 if obs else 0)
        if obs:
            c += p(r(obs, sz=18, cor="555555"), jc="left", depois=0)
        return c, (f"<w:tcBorders>{bordas(BORDA_QUADRO, 6)}</w:tcBorders>"
                   '<w:shd w:val="clear" w:color="auto" w:fill="FFFFFF"/>')

    vao = 120
    larg = (INT - 2 * vao) // 3
    vazio = (p(depois=0, sz_marca=2), f"<w:tcBorders>{SEM_BORDA}</w:tcBorders>")
    cartoes = tabela([larg, vao, larg, vao, INT - 2 * larg - 2 * vao], [
        cartao("Eficácia", d["eficacia_range"], "prorrogável por mais 60 dias"), vazio,
        cartao("Sobrestamento", d["sobrestamento"]), vazio,
        cartao("Emendas", d["emendas_range"]),
    ], mar=(70, 110, 70, 110))
    alerta = tabela([INT], [(
        p(r("Atenção! ", sz=21, b=True, cor="5C120E")
          + r("As emendas deverão ser enviadas pelo Infoleg-Autenticador até ", sz=21, cor="5C120E")
          + r(f"23h59min do dia {d['emendas_fim']}", sz=21, b=True, cor="5C120E")
          + r(".", sz=21, cor="5C120E"), jc="left", depois=0),
        f'<w:tcBorders>{bordas("8A1C16", 12)}</w:tcBorders>'
        '<w:shd w:val="clear" w:color="auto" w:fill="FDF3F2"/>')], mar=(90, 150, 90, 150))
    return caixa("Prazos", cartoes + p(depois=0, sz_marca=10) + alerta + FIM_DE_CELULA)


def _fecho(vigencia: str) -> str:
    """Caixa "Vigência" + assinatura, numa moldura sem borda que não se divide
    entre páginas (sem ela, a assinatura podia ficar sozinha na página seguinte)."""
    cx = caixa("Vigência", "".join(
        p(r(t), depois=0, linha=LINHA) for t in (_partes(vigencia) or [VIGENCIA_PADRAO])))
    assinatura = p(r(ASSINATURA, sz=17, cor="9CA3AF"), jc="center", antes=360, depois=0,
                   borda=("top", 4, "E5E7EB", 8))
    return tabela([LARG], [(cx + assinatura, f"<w:tcBorders>{SEM_BORDA}</w:tcBorders>")])


def _corpo_classico(d: dict, n: dict) -> str:
    """Texto corrido: intro + "Objetivos" + P1..P5 (só os que têm texto)."""
    intro = p(r(d["intro"] + "“" + d["ementa"] + "”."), antes=60, depois=120, linha=LINHA)
    textos = [n["p1_contexto"] or d["ementa"], n["p2_dispositivos"], n["p3_continuacao"],
              n["p4_sintese"], n["p5_fechamento"]]
    # nota que veio pela metade no formato novo: o que houver de texto corrido entra
    textos += [n["contexto"], n["contexto_fecho"], n["leitura"]]
    return (intro + titulo_secao("Objetivos da Medida Provisória")
            + "".join(paragrafos(t) for t in textos if t))


def _corpo_estruturado(n: dict) -> str:
    x = ""
    if n["sintese"]:
        x += p(r(n["sintese"], sz=27, b=True, cor=VERDE_ESC), jc="left", antes=40, depois=180, linha=LINHA)
    return x


def _caixas_de_abertura(n: dict) -> str:
    x = ""
    if n["eixos"]:
        l1, l2 = int(INT * 0.21), int(INT * 0.14)
        x += ESPACO + caixa_com_quadro(
            "O que a MP faz", [l1, l2, INT - l1 - l2], ["Eixo", "Dispositivo", "Conteúdo"],
            [[e["eixo"], e["dispositivo"], e["conteudo"]] for e in n["eixos"]], obs=n["eixos_obs"])
    if n["pontos_atencao"]:
        itens = [
            item((r(pt["titulo"].rstrip(".: ") + ". ", b=True) if pt["titulo"] else "") + r(pt["texto"]),
                 depois=0 if k == len(n["pontos_atencao"]) - 1 else 60)
            for k, pt in enumerate(n["pontos_atencao"])]
        x += ESPACO + caixa("Pontos de atenção", itens)
    return x


def _secoes(n: dict) -> str:
    x = ""
    if n["p1_contexto"]:
        x += titulo_secao("Objetivos da Medida Provisória") + paragrafos(n["p1_contexto"])
    if n["contexto"] or n["contexto_atos"] or n["contexto_fecho"]:
        x += titulo_secao("Contexto") + paragrafos(n["contexto"])
        if n["contexto_atos"]:
            l1, l2 = int(LARG * 0.17), int(LARG * 0.21)
            x += quadro([l1, l2, LARG - l1 - l2], ["Ato", "Data", "Objeto"],
                        [[a["ato"], a["data"], a["objeto"]] for a in n["contexto_atos"]])
            x += p(depois=0, sz_marca=12)
        x += paragrafos(n["contexto_fecho"])
    for k, s in enumerate(n["secoes"], 1):
        titulo = s["titulo"] or "Dispositivos"
        x += titulo_secao(f"{k}. {titulo}", s["dispositivos"]) + paragrafos(s["abertura"])
        if s["quadro"]:
            l1, l2 = int(LARG * 0.22), int(LARG * 0.11)
            x += quadro([l1, l2, LARG - l1 - l2], ["Aspecto", "Onde", "Regra"],
                        [[q["aspecto"], q["onde"], q["regra"]] for q in s["quadro"]])
            x += p(depois=0, sz_marca=12)
        x += paragrafos(s["fecho"])
    # nota estruturada que ainda trouxe parágrafos do formato antigo: não se perde texto
    resto = [n["p2_dispositivos"], n["p3_continuacao"]] if not n["secoes"] else []
    x += "".join(paragrafos(t) for t in resto if t)
    leitura = [t for t in (n["leitura"], n["p4_sintese"], n["p5_fechamento"]) if t]
    if leitura:
        x += titulo_secao("Leitura de conjunto e impacto fiscal") + "".join(paragrafos(t) for t in leitura)
    if n["regulamentacao"]:
        itens = [item(r(t), depois=0 if k == len(n["regulamentacao"]) - 1 else 60)
                 for k, t in enumerate(n["regulamentacao"])]
        abre = p(r("A efetividade das medidas depende de regulamentação infralegal:"),
                 depois=60, linha=LINHA)
        x += ESPACO + caixa("Regulamentação de que a MP depende", [abre + itens[0]] + itens[1:])
    return x


def corpo(d: dict, nota: dict | None) -> str:
    """O conteúdo de <w:body> da nota. `d`: num, ano, data_pub, ementa, intro,
    eficacia_range, sobrestamento, emendas_range, emendas_fim (tudo texto)."""
    n = normalizar_nota(nota)
    x = _abertura(d)
    if estruturada(n):
        x += _corpo_estruturado(n) + _prazos(d) + _caixas_de_abertura(n) + _secoes(n)
    else:
        x += _prazos(d) + ESPACO + _corpo_classico(d, n)
    return x + ESPACO + _fecho(n["vigencia"]) + p(depois=0, sz_marca=2) + SECT


def trocar_corpo(document_xml: str, corpo_xml: str) -> str:
    """Põe `corpo_xml` no lugar do que houver entre <w:body> e </w:body>."""
    ini = document_xml.index("<w:body>")
    fim = document_xml.rindex("</w:body>")
    return document_xml[:ini] + "<w:body>" + corpo_xml + document_xml[fim:]


# ──────────────────────── cabeçalho e rodapé de página (para o modelo) ────────────────────────

def cabecalho_de_pagina() -> str:
    """Conteúdo de <w:hdr>: vazio — o título da nota vai no corpo, só na 1ª página."""
    return p(depois=0, sz_marca=2)


def rodape_de_pagina() -> str:
    """Conteúdo de <w:ftr>: o número da página, centralizado."""
    rpr = (f'<w:rPr><w:rFonts w:ascii="{FONTE}" w:hAnsi="{FONTE}" w:cs="{FONTE}"/><w:noProof/>'
           '<w:color w:val="888888"/><w:sz w:val="18"/><w:szCs w:val="18"/></w:rPr>')
    pagina = (
        f'<w:r>{rpr}<w:fldChar w:fldCharType="begin"/></w:r>'
        f'<w:r>{rpr}<w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
        f'<w:r>{rpr}<w:fldChar w:fldCharType="separate"/></w:r><w:r>{rpr}<w:t>1</w:t></w:r>'
        f'<w:r>{rpr}<w:fldChar w:fldCharType="end"/></w:r>')
    return p(pagina, jc="center", depois=0)
