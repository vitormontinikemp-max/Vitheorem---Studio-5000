import re
import html
from typing import List, Tuple, Union

TokenRLL = Union[str, List[List[str]]]

COR_FUNDO = "#0a0a0a"
COR_FUNDO_SVG = "#111111"
COR_BORDA_CONTAINER = "#262626"
COR_DIVISOR_RUNG = "#1f1f1f"
COR_BARRAMENTO = "#737373"
COR_FIO = "#8a8a8a"
COR_SIMBOLO = "#ffffff"
COR_TAG = "#e5e5e5"
COR_COMENTARIO = "#a3a3a3"
COR_BLOCO_FUNDO = "#171717"
COR_BLOCO_TOPO = "#262626"
COR_BLOCO_BORDA = "#525252"
COR_PARAM_LABEL = "#8a8a8a"
COR_PARAM_VALOR = "#f5f5f5"

LARGURA_CONTATO = 104
LARGURA_BLOCO = 164
PASSO_VERTICAL_RAMO = 64
Y_LINHA_BASE = 42

LABELS_PARAMETROS = {
    "TON": ["Timer", "Preset", "Accum"],
    "TOF": ["Timer", "Preset", "Accum"],
    "RTO": ["Timer", "Preset", "Accum"],
    "CTU": ["Counter", "Preset", "Accum"],
    "CTD": ["Counter", "Preset", "Accum"],
    "MOV": ["Source", "Dest"],
    "EQU": ["Source A", "Source B"],
    "NEQ": ["Source A", "Source B"],
    "GRT": ["Source A", "Source B"],
    "LES": ["Source A", "Source B"],
    "GEQ": ["Source A", "Source B"],
    "LEQ": ["Source A", "Source B"],
    "LIM": ["Low", "Test", "High"],
    "ADD": ["Source A", "Source B", "Dest"],
    "SUB": ["Source A", "Source B", "Dest"],
    "MUL": ["Source A", "Source B", "Dest"],
    "DIV": ["Source A", "Source B", "Dest"],
    "CPT": ["Dest", "Expr"],
    "RES": ["Structure"],
    "JSR": ["Routine", "Params"]
}


def _tokenizar_expressao_rll(codigo: str) -> List[TokenRLL]:
    cod = codigo.strip().rstrip(";").strip()
    tokens: List[TokenRLL] = []
    i = 0
    n = len(cod)

    while i < n:
        if cod[i].isspace():
            i += 1
            continue

        if cod[i] == "[":
            profundidade = 1
            inicio = i + 1
            i += 1
            while i < n and profundidade > 0:
                if cod[i] == "[":
                    profundidade += 1
                elif cod[i] == "]":
                    profundidade -= 1
                i += 1

            conteudo_ramo = cod[inicio : i - 1]
            ramos_divididos: List[str] = []
            prof_sub = 0
            prof_par = 0
            buf = []

            for ch in conteudo_ramo:
                if ch == "[":
                    prof_sub += 1
                elif ch == "]":
                    prof_sub -= 1
                elif ch == "(":
                    prof_par += 1
                elif ch == ")":
                    prof_par -= 1

                if ch == "," and prof_sub == 0 and prof_par == 0:
                    ramos_divididos.append("".join(buf).strip())
                    buf = []
                else:
                    buf.append(ch)

            if buf:
                ramos_divididos.append("".join(buf).strip())

            lista_ramos: List[List[str]] = []
            for r in ramos_divididos:
                sub_insts = re.findall(r'[A-Za-z_][A-Za-z0-9_]*\s*\([^()]*\)', r)
                if sub_insts:
                    lista_ramos.append([s.strip() for s in sub_insts])
            if lista_ramos:
                tokens.append(lista_ramos)
        else:
            match_inst = re.match(r'[A-Za-z_][A-Za-z0-9_]*\s*\([^()]*\)', cod[i:])
            if match_inst:
                tokens.append(match_inst.group(0).strip())
                i += match_inst.end()
            else:
                i += 1

    return tokens


def _parse_instrucao(inst_str: str) -> Tuple[str, List[str]]:
    m = re.match(r'^([A-Za-z_][A-Za-z0-9_]*)\s*\(([^()]*)\)$', inst_str.strip())
    if not m:
        return "NOP", []
    nome = m.group(1).upper()
    args = [a.strip() for a in m.group(2).split(",") if a.strip()]
    return nome, args


def _largura_elemento(inst_str: str) -> int:
    inst, _ = _parse_instrucao(inst_str)
    return LARGURA_CONTATO if inst in {"XIC", "XIO", "OTE", "OTL", "OTU", "ONS"} else LARGURA_BLOCO


def _truncar_texto(texto: str, limite: int = 16) -> str:
    return texto if len(texto) <= limite else texto[:limite - 2] + ".."


def _desenhar_contato_svg(inst: str, tag: str, cx: int, cy: int) -> str:
    meia_larg = LARGURA_CONTATO // 2
    tag_curta = html.escape(_truncar_texto(tag, 16))
    partes = [
        f'<text x="{cx}" y="{cy - 16}" fill="{COR_TAG}" font-family="Consolas, monospace" font-size="11" text-anchor="middle">{tag_curta}</text>',
        f'<line x1="{cx - meia_larg}" y1="{cy}" x2="{cx - 9}" y2="{cy}" stroke="{COR_FIO}" stroke-width="1.5"/>',
        f'<line x1="{cx + 9}" y1="{cy}" x2="{cx + meia_larg}" y2="{cy}" stroke="{COR_FIO}" stroke-width="1.5"/>',
        f'<line x1="{cx - 9}" y1="{cy - 10}" x2="{cx - 9}" y2="{cy + 10}" stroke="{COR_SIMBOLO}" stroke-width="2"/>',
        f'<line x1="{cx + 9}" y1="{cy - 10}" x2="{cx + 9}" y2="{cy + 10}" stroke="{COR_SIMBOLO}" stroke-width="2"/>'
    ]
    if inst == "XIO":
        partes.append(f'<line x1="{cx - 7}" y1="{cy + 9}" x2="{cx + 7}" y2="{cy - 9}" stroke="{COR_SIMBOLO}" stroke-width="1.8"/>')
    return "\n".join(partes)


def _desenhar_bobina_svg(inst: str, tag: str, cx: int, cy: int) -> str:
    meia_larg = LARGURA_CONTATO // 2
    tag_curta = html.escape(_truncar_texto(tag, 16))
    letra = {"OTE": "", "OTL": "L", "OTU": "U", "ONS": "ONS"}.get(inst, "")

    partes = [
        f'<text x="{cx}" y="{cy - 16}" fill="{COR_TAG}" font-family="Consolas, monospace" font-size="11" text-anchor="middle">{tag_curta}</text>',
        f'<line x1="{cx - meia_larg}" y1="{cy}" x2="{cx - 13}" y2="{cy}" stroke="{COR_FIO}" stroke-width="1.5"/>',
        f'<line x1="{cx + 13}" y1="{cy}" x2="{cx + meia_larg}" y2="{cy}" stroke="{COR_FIO}" stroke-width="1.5"/>',
        f'<path d="M {cx - 9} {cy - 11} A 12 12 0 0 0 {cx - 9} {cy + 11}" fill="none" stroke="{COR_SIMBOLO}" stroke-width="2"/>',
        f'<path d="M {cx + 9} {cy - 11} A 12 12 0 0 1 {cx + 9} {cy + 11}" fill="none" stroke="{COR_SIMBOLO}" stroke-width="2"/>'
    ]
    if letra:
        partes.append(f'<text x="{cx}" y="{cy + 4}" fill="{COR_SIMBOLO}" font-family="Consolas, monospace" font-size="10" font-weight="bold" text-anchor="middle">{letra}</text>')
    return "\n".join(partes)


def _desenhar_bloco_svg(inst: str, args: List[str], cx: int, cy: int) -> str:
    meia_larg = LARGURA_BLOCO // 2
    larg_caixa = 136
    qtd_linhas = max(1, min(len(args), 4))
    alt_caixa = 22 + qtd_linhas * 14
    x0 = cx - larg_caixa // 2
    y0 = cy - 16
    labels = LABELS_PARAMETROS.get(inst, [])

    partes = [
        f'<line x1="{cx - meia_larg}" y1="{cy}" x2="{x0}" y2="{cy}" stroke="{COR_FIO}" stroke-width="1.5"/>',
        f'<line x1="{x0 + larg_caixa}" y1="{cy}" x2="{cx + meia_larg}" y2="{cy}" stroke="{COR_FIO}" stroke-width="1.5"/>',
        f'<rect x="{x0}" y="{y0}" width="{larg_caixa}" height="{alt_caixa}" fill="{COR_BLOCO_FUNDO}" stroke="{COR_BLOCO_BORDA}" stroke-width="1"/>',
        f'<rect x="{x0}" y="{y0}" width="{larg_caixa}" height="16" fill="{COR_BLOCO_TOPO}"/>',
        f'<line x1="{x0}" y1="{y0 + 16}" x2="{x0 + larg_caixa}" y2="{y0 + 16}" stroke="{COR_BLOCO_BORDA}" stroke-width="1"/>',
        f'<text x="{cx}" y="{y0 + 12}" fill="#ffffff" font-family="Consolas, monospace" font-size="10" font-weight="bold" text-anchor="middle">{inst}</text>'
    ]

    if not args:
        partes.append(f'<text x="{cx}" y="{y0 + 30}" fill="{COR_PARAM_LABEL}" font-family="Consolas, monospace" font-size="10" text-anchor="middle">--</text>')
    else:
        for i_arg, val in enumerate(args[:4]):
            y_linha = y0 + 29 + i_arg * 14
            rotulo = labels[i_arg] if i_arg < len(labels) else f"P{i_arg + 1}"
            val_limpo = html.escape(_truncar_texto(val, 13))
            partes.append(f'<text x="{x0 + 5}" y="{y_linha}" fill="{COR_PARAM_LABEL}" font-family="Consolas, monospace" font-size="9">{rotulo}:</text>')
            partes.append(f'<text x="{x0 + larg_caixa - 5}" y="{y_linha}" fill="{COR_PARAM_VALOR}" font-family="Consolas, monospace" font-size="10" text-anchor="end">{val_limpo}</text>')

    return "\n".join(partes)


def _desenhar_elemento_svg(inst_str: str, cx: int, cy: int) -> str:
    inst, args = _parse_instrucao(inst_str)
    tag_principal = args[0] if args else ""

    if inst in {"XIC", "XIO"}:
        return _desenhar_contato_svg(inst, tag_principal, cx, cy)
    if inst in {"OTE", "OTL", "OTU", "ONS"}:
        return _desenhar_bobina_svg(inst, tag_principal, cx, cy)
    return _desenhar_bloco_svg(inst, args, cx, cy)


def _calcular_dimensoes_rung(tokens: List[TokenRLL]) -> Tuple[int, int]:
    x_cursor = 48
    max_ramos = 1
    max_args_bloco = 1

    for tok in tokens:
        if isinstance(tok, list):
            max_ramos = max(max_ramos, len(tok))
            larg_ramo = max((sum(_largura_elemento(el) for el in r) for r in tok), default=LARGURA_CONTATO) + 32
            x_cursor += larg_ramo
        else:
            _, args = _parse_instrucao(tok)
            max_args_bloco = max(max_args_bloco, len(args))
            x_cursor += _largura_elemento(tok)

    largura_total = max(720, x_cursor + 48)
    altura_ramos = 50 + max_ramos * PASSO_VERTICAL_RAMO
    altura_bloco = 62 + max(0, max_args_bloco - 1) * 14
    altura_total = max(86, altura_ramos, altura_bloco)
    return largura_total, altura_total


def renderizar_rotina_ladder_svg(degraus: list) -> str:
    blocos_html = [
        f'<div style="background-color:{COR_FUNDO} !important; padding:10px 12px; border:1px solid {COR_BORDA_CONTAINER}; overflow-x:auto;">'
    ]

    for idx, d in enumerate(degraus):
        comentario = html.escape(str(d.get("comentario", "")))
        codigo = str(d.get("codigo", "NOP();"))
        tokens = _tokenizar_expressao_rll(codigo)
        largura_total, altura_total = _calcular_dimensoes_rung(tokens)

        svg_parts = [
            f'<div style="background-color:{COR_FUNDO} !important; margin-bottom:8px; border-bottom:1px solid {COR_DIVISOR_RUNG}; padding-bottom:6px;">',
            f'<div style="color:{COR_COMENTARIO}; font-family:Consolas, monospace; font-size:11px; margin-bottom:4px;">'
            f'<span style="color:#ffffff; font-weight:bold;">[{idx:02d}]</span> {comentario}</div>',
            f'<svg width="{largura_total}" height="{altura_total}" style="background-color:{COR_FUNDO_SVG}; border:1px solid #1f1f1f; display:block;" xmlns="http://www.w3.org/2000/svg">',
            f'<rect width="100%" height="100%" fill="{COR_FUNDO_SVG}"/>',
            f'<line x1="16" y1="8" x2="16" y2="{altura_total - 8}" stroke="{COR_BARRAMENTO}" stroke-width="3"/>',
            f'<line x1="{largura_total - 16}" y1="8" x2="{largura_total - 16}" y2="{altura_total - 8}" stroke="{COR_BARRAMENTO}" stroke-width="3"/>'
        ]

        x_atual = 16
        for tok in tokens:
            if isinstance(tok, list):
                larg_bloco_ramo = max((sum(_largura_elemento(el) for el in r) for r in tok), default=LARGURA_CONTATO) + 32
                x_ini = x_atual + 14
                x_fim = x_atual + larg_bloco_ramo - 14
                y_ult = Y_LINHA_BASE + (len(tok) - 1) * PASSO_VERTICAL_RAMO

                svg_parts.append(f'<line x1="{x_atual}" y1="{Y_LINHA_BASE}" x2="{x_ini}" y2="{Y_LINHA_BASE}" stroke="{COR_FIO}" stroke-width="1.5"/>')
                svg_parts.append(f'<line x1="{x_ini}" y1="{Y_LINHA_BASE}" x2="{x_ini}" y2="{y_ult}" stroke="{COR_FIO}" stroke-width="1.5"/>')
                svg_parts.append(f'<line x1="{x_fim}" y1="{Y_LINHA_BASE}" x2="{x_fim}" y2="{y_ult}" stroke="{COR_FIO}" stroke-width="1.5"/>')

                for r_idx, ramo in enumerate(tok):
                    y_r = Y_LINHA_BASE + r_idx * PASSO_VERTICAL_RAMO
                    x_sub = x_ini
                    for el in ramo:
                        w_el = _largura_elemento(el)
                        svg_parts.append(_desenhar_elemento_svg(el, x_sub + w_el // 2, y_r))
                        x_sub += w_el
                    if x_sub < x_fim:
                        svg_parts.append(f'<line x1="{x_sub}" y1="{y_r}" x2="{x_fim}" y2="{y_r}" stroke="{COR_FIO}" stroke-width="1.5"/>')

                svg_parts.append(f'<line x1="{x_fim}" y1="{Y_LINHA_BASE}" x2="{x_atual + larg_bloco_ramo}" y2="{Y_LINHA_BASE}" stroke="{COR_FIO}" stroke-width="1.5"/>')
                x_atual += larg_bloco_ramo
            else:
                w_el = _largura_elemento(tok)
                svg_parts.append(_desenhar_elemento_svg(tok, x_atual + w_el // 2, Y_LINHA_BASE))
                x_atual += w_el

        if x_atual < largura_total - 16:
            svg_parts.append(f'<line x1="{x_atual}" y1="{Y_LINHA_BASE}" x2="{largura_total - 16}" y2="{Y_LINHA_BASE}" stroke="{COR_FIO}" stroke-width="1.5"/>')

        svg_parts.append('</svg></div>')
        blocos_html.append("\n".join(svg_parts))

    blocos_html.append('</div>')
    return "\n".join(blocos_html)