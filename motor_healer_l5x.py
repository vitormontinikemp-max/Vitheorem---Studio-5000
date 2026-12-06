import copy
import re
import unicodedata
import xml.sax.saxutils as saxutils
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Dict, Iterator, List, Optional, Set, Tuple, Union

INSTRUCOES_RLL_VALIDAS = {
    "XIC", "XIO", "OTE", "OTL", "OTU", "ONS", "OSR", "OSF", "NOP", "AFI",
    "TON", "TOF", "RTO", "CTU", "CTD", "RES",
    "EQU", "NEQ", "LES", "GRT", "LEQ", "GEQ", "LIM", "MEQ", "CMP",
    "ADD", "SUB", "MUL", "DIV", "MOD", "SQR", "NEG", "ABS", "CPT",
    "TOD", "FRD", "DEG", "RAD", "SIN", "COS", "TAN", "ASN", "ACS", "ATN", "LN", "LOG", "XPY",
    "MOV", "MVM", "BTD", "CLR", "SWPB", "AND", "OR", "XOR", "NOT",
    "COP", "CPS", "FLL", "AVE", "SRT", "STD", "SIZE", "TRN", "SCL",
    "JSR", "RET", "SBR", "JMP", "LBL", "MCR", "TND", "UID", "UIE", "SFR", "SFP", "EVENT",
    "GSV", "SSV", "MSG", "PID", "PIDE", "ALMA", "ALMD",
    "FBC", "DDT", "FAL", "FSC", "FFL", "FFU", "LFL", "LFU", "BSL", "BSR",
}

INSTRUCOES_ENTRADA_RLL = {
    "XIC", "XIO", "ONS", "EQU", "NEQ", "LES", "GRT", "LEQ", "GEQ", "LIM", "MEQ", "CMP", "AFI",
}

INSTRUCOES_SAIDA_RLL = INSTRUCOES_RLL_VALIDAS - INSTRUCOES_ENTRADA_RLL

INSTRUCOES_ESPECIAIS_RLL = {"CTUD", "TP"}

ARIDADE_FIXA_RLL = {
    "NOP": 0, "AFI": 0, "TND": 0, "MCR": 0, "UID": 0, "UIE": 0,
    "XIC": 1, "XIO": 1, "OTE": 1, "OTL": 1, "OTU": 1, "ONS": 1, "RES": 1,
    "CLR": 1, "JMP": 1, "LBL": 1, "EVENT": 1, "CMP": 1,
    "MOV": 2, "EQU": 2, "NEQ": 2, "LES": 2, "GRT": 2, "LEQ": 2, "GEQ": 2,
    "SQR": 2, "NEG": 2, "ABS": 2, "TOD": 2, "FRD": 2, "DEG": 2, "RAD": 2,
    "SIN": 2, "COS": 2, "TAN": 2, "ASN": 2, "ACS": 2, "ATN": 2, "LN": 2, "LOG": 2,
    "NOT": 2, "CPT": 2, "OSR": 2, "OSF": 2,
    "TON": 3, "TOF": 3, "RTO": 3, "CTU": 3, "CTD": 3,
    "ADD": 3, "SUB": 3, "MUL": 3, "DIV": 3, "MOD": 3, "XPY": 3,
    "LIM": 3, "MEQ": 3, "MVM": 3, "AND": 3, "OR": 3, "XOR": 3,
    "COP": 3, "CPS": 3, "FLL": 3, "SWPB": 3, "SIZE": 3,
}

ARIDADE_VARIAVEL_RLL = {
    "JSR": (1, None), "RET": (0, None), "SBR": (0, None),
    "GSV": (4, 4), "SSV": (4, 4), "MSG": (1, 1),
    "PID": (1, None), "PIDE": (1, None), "ALMA": (1, None), "ALMD": (1, None),
    "BTD": (5, 5), "AVE": (5, 5), "SRT": (4, 4), "STD": (5, 5),
    "SFR": (1, None), "SFP": (1, None),
    "FBC": (1, None), "DDT": (1, None), "FAL": (1, None), "FSC": (1, None),
    "FFL": (1, None), "FFU": (1, None), "LFL": (1, None), "LFU": (1, None),
    "BSL": (1, None), "BSR": (1, None),
}

INSTRUCOES_BIT = {"XIC", "XIO", "OTE", "OTL", "OTU", "ONS", "OSR", "OSF"}

INSTRUCOES_NUMERICAS = {
    "EQU", "NEQ", "LES", "GRT", "LEQ", "GEQ", "LIM", "MEQ",
    "ADD", "SUB", "MUL", "DIV", "MOD", "SQR", "NEG", "ABS", "TOD", "FRD", "DEG", "RAD",
    "SIN", "COS", "TAN", "ASN", "ACS", "ATN", "LN", "LOG", "XPY",
    "MOV", "MVM", "CLR", "AND", "OR", "XOR", "NOT", "SWPB", "COP", "CPS", "FLL", "SIZE", "TRN", "SCL",
}

INSTRUCOES_REAL = {"DIV", "SQR", "SIN", "COS", "TAN", "ASN", "ACS", "ATN", "LN", "LOG", "XPY", "DEG", "RAD"}

INSTRUCOES_SEM_REGISTRO = {
    "MSG", "PID", "PIDE", "ALMA", "ALMD", "GSV", "SSV", "SFR", "SFP", "FBC", "DDT", "FAL", "FSC",
    "FFL", "FFU", "LFL", "LFU", "BSL", "BSR", "SRT", "STD", "AVE", "BTD", "EVENT",
    "JSR", "JMP", "LBL", "RET", "SBR",
}

MAPA_TRADUCAO_INSTRUCOES = {
    "LD": "XIC", "LDN": "XIO", "LDI": "XIO", "ANI": "XIO", "ANDN": "XIO",
    "ORI": "XIO", "ORN": "XIO", "CONTACT": "XIC", "NC": "XIO", "NO": "XIC",
    "OUT": "OTE", "COIL": "OTE", "SET": "OTL", "S": "OTL", "LATCH": "OTL",
    "RST": "OTU", "R": "OTU", "RESET": "OTU", "UNLATCH": "OTU",
    "TONR": "RTO", "TIMER": "TON", "COUNTER": "CTU",
    "EQ": "EQU", "NE": "NEQ", "LT": "LES", "GT": "GRT", "LE": "LEQ", "GE": "GEQ",
    "MOVE": "MOV", "CALL": "JSR", "PULSE": "ONS", "R_TRIG": "ONS", "F_TRIG": "ONS",
    "SQRT": "SQR", "TRUNC": "TRN",
}

PALAVRAS_RESERVADAS_ST = {
    "IF", "THEN", "ELSIF", "ELSE", "END_IF",
    "CASE", "OF", "END_CASE",
    "FOR", "TO", "BY", "DO", "END_FOR",
    "WHILE", "END_WHILE",
    "REPEAT", "UNTIL", "END_REPEAT",
    "EXIT", "RETURN",
    "AND", "OR", "XOR", "NOT", "MOD",
    "DINT_TO_REAL", "REAL_TO_DINT", "INT_TO_DINT", "DINT_TO_INT",
    "SINT_TO_DINT", "DINT_TO_SINT", "REAL_TO_INT", "INT_TO_REAL",
    "TONR", "TOFR", "RTOR", "CTUD", "GSV", "SSV", "COP", "CPS", "MSG", "JSR",
    "ABS", "SQRT", "SQR", "LN", "LOG", "DEG", "RAD", "SIN", "COS", "TAN", "ASN", "ACS", "ATN", "TRUNC", "TRN",
}

FUNCOES_EXPRESSAO = {"ABS", "SQR", "LN", "LOG", "DEG", "RAD", "SIN", "COS", "TAN", "ASN", "ACS", "ATN", "TRN"}

ALIAS_FUNCOES_EXPRESSAO = {
    "SQRT": "SQR", "TRUNC": "TRN", "ASIN": "ASN", "ACOS": "ACS", "ATAN": "ATN", "LOG10": "LOG",
}

OPERADORES_PALAVRA = {"AND", "OR", "NOT", "XOR", "MOD"}

TIPOS_DADOS_ROCKWELL = {
    "BOOL", "SINT", "INT", "DINT", "LINT", "REAL", "TIMER", "COUNTER", "CONTROL", "STRING"
}

TIPOS_ESTRUTURAIS = {"TIMER", "COUNTER", "CONTROL", "STRING"}

ORDEM_NUMERICA = {"BOOL": 0, "SINT": 1, "INT": 1, "DINT": 1, "LINT": 1, "REAL": 2}

MAPA_NORMALIZACAO_TIPOS = {
    "BIT": "BOOL", "BOOLEAN": "BOOL", "DIGITAL": "BOOL",
    "BYTE": "SINT", "CHAR": "SINT", "SHORT": "INT", "WORD": "INT", "UINT": "DINT",
    "INTEGER": "DINT", "LONG": "LINT", "DWORD": "DINT", "UDINT": "DINT",
    "FLOAT": "REAL", "DOUBLE": "REAL", "LREAL": "REAL", "DECIMAL": "REAL",
    "TON": "TIMER", "TOF": "TIMER", "RTO": "TIMER", "TONR": "TIMER", "TIME": "TIMER",
    "CTU": "COUNTER", "CTD": "COUNTER", "CTUD": "COUNTER", "STR": "STRING",
}

MEMBROS_TIMER_AMBIGUOS = {"PRE", "ACC", "DN", "EN", "TT"}
MEMBROS_COUNTER_EXCLUSIVOS = {"CU", "CD", "OV", "UN"}
MEMBROS_CONTROL_EXCLUSIVOS = {"EU", "EM", "ER", "UL", "IN", "FD", "POS"}

PALAVRAS_PARADA_CRITICA = (
    "stop", "desl", "parada", "emerg", "emg", "fault", "falha", "trip", "ovl", "termico", "reset"
)
PALAVRAS_PARTIDA = (
    "start", "liga", "part", "run", "aciona", "enable", "hab", "open", "abre", "abrir",
    "close", "fecha", "fechar", "move", "mov", "present", "presenca"
)

PADRAO_TOKEN_REF = re.compile(
    r'(?<![\w.\x23\x27])([A-Za-z_]\w*)((?:\[[^\[\]]*\]|\.[A-Za-z_0-9]+)*)'
)

PADRAO_REF_SIMPLES = re.compile(r'[A-Za-z_][A-Za-z0-9_.\[\]]*')

PREFIXO_IO = {"I": "Inp", "Q": "Out", "O": "Out", "M": "Mem"}


def _nome_endereco(letra: str, a: str, b: Optional[str]) -> str:
    nome = f"{PREFIXO_IO[letra.upper()]}_{letra.upper()}{a}"
    if b:
        nome += f"_{b}"
    return nome


def _nome_endereco_local(letra: str, modulo: str, bit: Optional[str]) -> str:
    nome = f"{PREFIXO_IO[letra.upper()]}_Local{modulo}_Data"
    if bit:
        nome += f"_{bit}"
    return nome


PADROES_ENDERECO_FISICO = [
    (re.compile(r'%([IQMiqm])[XBWDxbwd]?(\d+)(?:\.(\d+))?'),
     lambda m: _nome_endereco(m.group(1), m.group(2), m.group(3))),
    (re.compile(r'(?<![\w.])([IOQ]):(\d+)/(\d+)(?![\w])'),
     lambda m: _nome_endereco(m.group(1), m.group(2), m.group(3))),
    (re.compile(r'(?<![\w.])Local:(\d+):([IO])\.Data(?:\.(\d+))?'),
     lambda m: _nome_endereco_local(m.group(2), m.group(1), m.group(3))),
    (re.compile(r'(?<![\w.:%])([IQ])(\d+)\.(\d+)(?![\w.\[(])'),
     lambda m: _nome_endereco(m.group(1), m.group(2), m.group(3))),
]

FATORES_TEMPO_MS = {"ms": 1.0, "s": 1000.0, "m": 60000.0, "h": 3600000.0, "d": 86400000.0}


@dataclass
class NoInstrucao:
    nome: str
    args: List[str] = field(default_factory=list)


@dataclass
class NoRamo:
    caminhos: List[List[object]] = field(default_factory=list)


def iterar_instrucoes(nos: List[object]) -> Iterator[NoInstrucao]:
    for no in nos:
        if isinstance(no, NoInstrucao):
            yield no
        else:
            for caminho in no.caminhos:
                yield from iterar_instrucoes(caminho)


def eh_entrada(no: object) -> bool:
    if isinstance(no, NoInstrucao):
        return no.nome.upper() in INSTRUCOES_ENTRADA_RLL
    return all(eh_entrada(n) for caminho in no.caminhos for n in caminho)


def eh_entrada_sequencia(nos: List[object]) -> bool:
    return all(eh_entrada(n) for n in nos)


def serializar_nos(nos: List[object]) -> str:
    partes = []
    for no in nos:
        if isinstance(no, NoInstrucao):
            partes.append(f"{no.nome}({','.join(no.args)})")
        else:
            caminhos = [serializar_nos(c) for c in no.caminhos]
            partes.append("[" + " , ".join(caminhos) + "]")
    return " ".join(partes)


def eh_literal_numerico(texto: str) -> bool:
    return bool(re.fullmatch(r'-?\d+(?:\.\d+)?', texto.strip()))


def eh_literal(texto: str) -> bool:
    t = texto.strip()
    return eh_literal_numerico(t) or t == "?" or (len(t) >= 2 and t.startswith("'") and t.endswith("'"))


def escapar_cdata(texto: str) -> str:
    return "<![CDATA[" + str(texto).replace("]]>", "]]]]><![CDATA[>") + "]]>"


def escapar_atributo(texto: str) -> str:
    return saxutils.escape(str(texto), {'"': "&quot;"})


class AnalisadorLadder:
    PADRAO_IDENT = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')

    def __init__(self, texto: str):
        self.texto = texto
        self.tam = len(texto)
        self.ramos_nao_fechados = 0
        self.parenteses_nao_fechados = 0
        self.identificadores_soltos: List[str] = []

    def analisar(self) -> List[object]:
        nos, _ = self._ler_sequencia(0, False)
        return nos

    def _ler_sequencia(self, pos: int, dentro_ramo: bool) -> Tuple[List[object], int]:
        nos: List[object] = []
        while pos < self.tam:
            c = self.texto[pos]
            if c.isspace() or c == ";":
                pos += 1
                continue
            if c == "[":
                pos += 1
                caminhos = []
                while True:
                    sub, pos = self._ler_sequencia(pos, True)
                    caminhos.append(sub)
                    if pos < self.tam and self.texto[pos] == ",":
                        pos += 1
                        continue
                    break
                cauda: List[object] = []
                if pos < self.tam and self.texto[pos] == "]":
                    pos += 1
                else:
                    self.ramos_nao_fechados += 1
                    ultimo = caminhos[-1]
                    for i, n in enumerate(ultimo):
                        if not eh_entrada(n):
                            cauda = ultimo[i:]
                            caminhos[-1] = ultimo[:i]
                            break
                nos.append(NoRamo(caminhos))
                nos.extend(cauda)
                continue
            if c in "],":
                if dentro_ramo:
                    return nos, pos
                pos += 1
                continue
            m = self.PADRAO_IDENT.match(self.texto, pos)
            if m:
                fim = m.end()
                p = fim
                while p < self.tam and self.texto[p].isspace():
                    p += 1
                if p < self.tam and self.texto[p] == "(":
                    args, pos = self._ler_argumentos(p)
                    nos.append(NoInstrucao(m.group(0), args))
                else:
                    self.identificadores_soltos.append(m.group(0))
                    pos = fim
                continue
            pos += 1
        return nos, pos

    def _ler_argumentos(self, inicio: int) -> Tuple[List[str], int]:
        profundidade = 1
        colchetes = 0
        aspas = False
        atual: List[str] = []
        args: List[str] = []
        i = inicio + 1
        fechado = False
        while i < self.tam:
            ch = self.texto[i]
            if aspas:
                atual.append(ch)
                if ch == "$" and i + 1 < self.tam:
                    atual.append(self.texto[i + 1])
                    i += 2
                    continue
                if ch == "'":
                    aspas = False
                i += 1
                continue
            if ch == "'":
                aspas = True
                atual.append(ch)
            elif ch == "(":
                profundidade += 1
                atual.append(ch)
            elif ch == ")":
                profundidade -= 1
                if profundidade == 0:
                    i += 1
                    fechado = True
                    break
                atual.append(ch)
            elif ch == "[":
                colchetes += 1
                atual.append(ch)
            elif ch == "]":
                colchetes = max(0, colchetes - 1)
                atual.append(ch)
            elif ch == "," and profundidade == 1 and colchetes == 0:
                args.append("".join(atual).strip())
                atual = []
            else:
                atual.append(ch)
            i += 1
        if not fechado:
            self.parenteses_nao_fechados += 1
        args.append("".join(atual).strip())
        return [a for a in args if a != ""], i


@dataclass
class RelatorioHealer:
    correcoes_aplicadas: List[str] = field(default_factory=list)
    avisos_engenharia: List[str] = field(default_factory=list)
    erros_fatais: List[str] = field(default_factory=list)
    tags_auto_criadas: List[Dict[str, str]] = field(default_factory=list)
    tentativas_ia: int = 1


class RockwellCodeHealer:
    def __init__(self, dados_json: dict, linguagem: str):
        self.dados = dados_json if isinstance(dados_json, dict) else {}
        self.linguagem = linguagem
        self.relatorio = RelatorioHealer()
        self.mapa_tags: Dict[str, Dict[str, str]] = {}
        self.mapa_renomeacao: Dict[str, str] = {}
        self.tags_declaradas: Set[str] = set()
        self.tags_array: Set[str] = set()
        self.dimensoes: Dict[str, int] = {}
        self.dimensoes_declaradas: Dict[str, int] = {}
        self.indices_dinamicos: Set[str] = set()
        self.pulsos: Dict[str, str] = {}
        self.contador_aux = 0
        self.texto_codigo_util = ""
        self._carregar_tags_iniciais()

    @staticmethod
    def _remover_acentos(texto: str) -> str:
        nfkd = unicodedata.normalize("NFKD", str(texto))
        return "".join([c for c in nfkd if not unicodedata.combining(c)])

    def _sanitizar_nome(self, nome: str) -> str:
        original = str(nome).strip()
        base = self._remover_acentos(original)
        limpo = re.sub(r'[^A-Za-z0-9_]', '_', base)
        limpo = re.sub(r'_+', '_', limpo).strip('_')
        if not limpo or not limpo[0].isalpha():
            limpo = "Tag_" + limpo.lstrip('_')
        alto = limpo.upper()
        if alto in INSTRUCOES_RLL_VALIDAS or alto in PALAVRAS_RESERVADAS_ST or alto in TIPOS_DADOS_ROCKWELL:
            limpo = "Tag_" + limpo
        limpo = limpo[:40].rstrip('_')
        if not limpo:
            limpo = "Tag_Auto"
        if original and original != limpo:
            self.mapa_renomeacao[original] = limpo
        return limpo

    @staticmethod
    def _dividir_virgulas(texto: str) -> List[str]:
        partes: List[str] = []
        atual: List[str] = []
        prof = 0
        for ch in texto:
            if ch in "([":
                prof += 1
            elif ch in ")]":
                prof = max(0, prof - 1)
            if ch == "," and prof == 0:
                partes.append("".join(atual).strip())
                atual = []
            else:
                atual.append(ch)
        partes.append("".join(atual).strip())
        return [p for p in partes if p != ""]

    @staticmethod
    def _dividir_referencia(ref: str) -> Tuple[str, List[Tuple[str, str]]]:
        ref = ref.strip()
        m = re.match(r'[^.\[\]]*', ref)
        base = m.group(0).strip()
        i = m.end()
        n = len(ref)
        partes: List[Tuple[str, str]] = []
        while i < n:
            ch = ref[i]
            if ch == "[":
                prof = 1
                j = i + 1
                while j < n and prof > 0:
                    if ref[j] == "[":
                        prof += 1
                    elif ref[j] == "]":
                        prof -= 1
                    j += 1
                conteudo = ref[i + 1:j - 1] if prof == 0 else ref[i + 1:j]
                partes.append(("i", conteudo))
                i = j
            elif ch == ".":
                m2 = re.match(r'[^.\[\]]*', ref[i + 1:])
                partes.append(("m", m2.group(0)))
                i = i + 1 + m2.end()
            else:
                i += 1
        return base, partes

    def _substituir_enderecos_fisicos(self, texto: str) -> str:
        for padrao, formatador in PADROES_ENDERECO_FISICO:
            def trocar(m, fmt=formatador):
                novo = fmt(m)
                self.relatorio.correcoes_aplicadas.append(
                    f"[IO] Endereco fisico '{m.group(0)}' convertido para tag simbolica '{novo}'."
                )
                self._registrar_tag_unica(novo, "BOOL", "Endereco fisico convertido pelo Healer")
                return novo
            texto = padrao.sub(trocar, texto)
        return texto

    def _sanitizar_referencia(self, ref: str) -> str:
        ref = self._substituir_enderecos_fisicos(str(ref).strip())
        base, partes = self._dividir_referencia(ref)
        resultado = self._sanitizar_nome(base)
        for tipo, conteudo in partes:
            if tipo == "i":
                indices = [self._sanitizar_indice(x) for x in self._dividir_virgulas(conteudo)]
                resultado += "[" + ",".join(indices) + "]"
            else:
                membro = re.sub(r'[^A-Za-z0-9_]', '', self._remover_acentos(conteudo))
                if membro:
                    resultado += "." + membro
        return resultado

    def _sanitizar_indice(self, texto: str) -> str:
        t = texto.strip()
        if re.fullmatch(r'\d+', t):
            return t
        return self._sanitizar_expressao(t, "DINT", "indice de array")

    @staticmethod
    def _normalizar_operadores_expr(expr: str) -> str:
        expr = re.sub(r'\bTRUE\b', '1', expr, flags=re.IGNORECASE)
        expr = re.sub(r'\bFALSE\b', '0', expr, flags=re.IGNORECASE)
        expr = expr.replace("==", "=").replace("!=", "<>")
        expr = expr.replace("&&", " AND ").replace("||", " OR ")
        expr = re.sub(r'!(?!=)', ' NOT ', expr)
        expr = expr.replace("^", "**")
        expr = expr.replace("%", " MOD ")
        return re.sub(r'\s{2,}', ' ', expr).strip()

    def _avaliar_contexto(self, texto: str, inicio: int, fim: int) -> Optional[Tuple[str, bool]]:
        antes = texto[:inicio].rstrip()
        depois = texto[fim:].lstrip()
        tem_decimal = bool(re.search(r'(?<![\w.])\d+\.\d+', texto))
        tem_divisao = "/" in texto
        numerico = "REAL" if (tem_decimal or tem_divisao) else "DINT"
        if re.search(r'(TONR|TOFR|RTOR|TON|TOF|RTO)\s*\($', antes, re.IGNORECASE):
            return ("TIMER", True)
        if re.search(r'(CTUD|CTU|CTD)\s*\($', antes, re.IGNORECASE):
            return ("COUNTER", True)
        if re.match(r'(\+|-|\*|/|<=|>=|<>|<|>|MOD\b)', depois, re.IGNORECASE) or \
                re.search(r'(\+|-|\*|/|<=|>=|<>|<|>|\bMOD)$', antes, re.IGNORECASE):
            return (numerico, True)
        if depois.startswith(":="):
            rhs = depois[2:]
            if re.search(r'<=|>=|<>|<|>|\bAND\b|\bOR\b|\bXOR\b|\bNOT\b', rhs, re.IGNORECASE):
                return ("BOOL", False)
            if re.search(r'\d+\.\d+', rhs):
                return ("REAL", True)
            if re.search(r'[+\-*/]', rhs):
                return (numerico, True)
            lit = re.match(r'\s*(-?\d+)\s*;?', rhs)
            if lit and lit.group(1) not in ("0", "1"):
                return ("DINT", True)
            return None
        candidato = None
        if depois.startswith("=") and not depois.startswith("=="):
            candidato = re.match(r'=\s*(-?\d+(?:\.\d+)?)', depois)
        elif antes.endswith("=") and not antes.endswith(":="):
            candidato = re.search(r'(-?\d+(?:\.\d+)?)\s*=$', antes)
        if candidato:
            valor = candidato.group(1)
            if "." in valor:
                return ("REAL", True)
            if valor not in ("0", "1"):
                return ("DINT", True)
            return None
        if re.search(r'(\bAND|\bOR|\bXOR|\bNOT)$', antes, re.IGNORECASE) or \
                re.match(r'(AND|OR|XOR)\b', depois, re.IGNORECASE):
            return ("BOOL", False)
        return None

    def _sanitizar_expressao(self, expr: str, padrao: str, contexto: str) -> str:
        expr = self._remover_acentos(expr)
        expr = self._substituir_enderecos_fisicos(expr)
        expr = self._normalizar_operadores_expr(expr)

        def trocar(m):
            nome = m.group(1)
            resto = m.group(2)
            texto = m.string
            alto = nome.upper()
            proximo = texto[m.end():].lstrip()[:1]
            if proximo == "(":
                if alto in ALIAS_FUNCOES_EXPRESSAO:
                    return ALIAS_FUNCOES_EXPRESSAO[alto] + resto
                if alto in FUNCOES_EXPRESSAO:
                    return alto + resto
                return nome + resto
            if alto in OPERADORES_PALAVRA:
                return alto + resto
            limpa = self._sanitizar_referencia(nome + resto)
            ctx = self._avaliar_contexto(texto, m.start(), m.end())
            tipo, forcar = ctx if ctx else (padrao, False)
            self._registrar_referencia(limpa, tipo, f"Auto-declarada ({contexto})", forcar)
            return limpa

        return PADRAO_TOKEN_REF.sub(trocar, expr)

    def _aplicar_mapa_renomeacao(self, texto: str) -> str:
        for original in sorted(self.mapa_renomeacao, key=len, reverse=True):
            destino = self.mapa_renomeacao[original]
            if original == destino or not original:
                continue
            padrao = r'(?<![\w.])' + re.escape(original) + r'(?![\w])(?!\s*\()'
            texto = re.sub(padrao, lambda m, d=destino: d, texto)
        return texto

    def _normalizar_tipo(self, tipo_bruto: str) -> str:
        t = self._remover_acentos(str(tipo_bruto)).upper().strip()
        if t in TIPOS_DADOS_ROCKWELL:
            return t
        if t in MAPA_NORMALIZACAO_TIPOS:
            return MAPA_NORMALIZACAO_TIPOS[t]
        m_int = re.fullmatch(r'U?(?:S|D|L)?INT(8|16|32|64)', t)
        if m_int:
            return {"8": "SINT", "16": "INT", "32": "DINT", "64": "LINT"}[m_int.group(1)]
        for chave, alvo in sorted(MAPA_NORMALIZACAO_TIPOS.items(), key=lambda kv: -len(kv[0])):
            if chave in t:
                return alvo
        return "BOOL"

    def _carregar_tags_iniciais(self):
        tags_brutas = self.dados.get("tags", [])
        if not isinstance(tags_brutas, list):
            tags_brutas = []
        for t in tags_brutas:
            if not (isinstance(t, dict) and "nome" in t):
                continue
            nome_original = str(t["nome"]).strip()
            nome_bruto = nome_original.split(".")[0]
            dimensao = 0
            m_dim_nome = re.search(r'\[\s*(\d+)\s*\]$', nome_bruto)
            if m_dim_nome:
                dimensao = int(m_dim_nome.group(1))
            nome_bruto = nome_bruto.split("[")[0]
            nome_limpo = self._sanitizar_nome(nome_bruto)
            tipo_original = str(t.get("tipo", "BOOL")).upper().strip()
            m_dim_tipo = re.match(r'^(.*?)\s*\[\s*(\d+)\s*\]$', tipo_original)
            if m_dim_tipo:
                tipo_original = m_dim_tipo.group(1).strip()
                dimensao = max(dimensao, int(m_dim_tipo.group(2)))
            for chave_dim in ("dimensoes", "dimensions", "dimensao"):
                valor = t.get(chave_dim)
                if valor is not None and str(valor).strip().isdigit():
                    dimensao = max(dimensao, int(str(valor).strip()))
            tipo_limpo = self._normalizar_tipo(tipo_original)
            if tipo_limpo != tipo_original:
                self.relatorio.correcoes_aplicadas.append(
                    f"[TIPO] DataType '{tipo_original}' da tag '{nome_limpo}' normalizado para '{tipo_limpo}'."
                )
            chave = nome_limpo.lower()
            self.mapa_tags[chave] = {
                "nome": nome_limpo,
                "tipo": tipo_limpo,
                "descricao": str(t.get("descricao", "Tag validada pelo Healer")),
            }
            self.tags_declaradas.add(chave)
            if dimensao > 0:
                self.dimensoes_declaradas[chave] = dimensao
                self.tags_array.add(chave)

    def _registrar_tag_unica(self, tag_base: str, tipo: str, descricao: str, forcar_upgrade: bool = False):
        chave = tag_base.lower()
        if chave not in self.mapa_tags:
            nova_tag = {"nome": tag_base, "tipo": tipo, "descricao": descricao}
            self.mapa_tags[chave] = nova_tag
            self.relatorio.tags_auto_criadas.append(dict(nova_tag))
            self.relatorio.correcoes_aplicadas.append(
                f"[AUTO-TAG] Variavel '{tag_base}' criada automaticamente como '{tipo}'."
            )
            return
        if not forcar_upgrade:
            return
        info = self.mapa_tags[chave]
        atual = info["tipo"]
        if atual == tipo:
            return
        declarada = chave in self.tags_declaradas
        if tipo in TIPOS_ESTRUTURAIS:
            if atual in TIPOS_ESTRUTURAIS:
                if declarada:
                    self.relatorio.avisos_engenharia.append(
                        f"[TIPO] Tag '{tag_base}' declarada como '{atual}' mas usada como '{tipo}'."
                    )
                    return
            info["tipo"] = tipo
            self.relatorio.correcoes_aplicadas.append(
                f"[TIPO] Tag '{tag_base}' atualizada de '{atual}' para '{tipo}'."
            )
            return
        if declarada:
            return
        if atual in ORDEM_NUMERICA and tipo in ORDEM_NUMERICA and ORDEM_NUMERICA[tipo] > ORDEM_NUMERICA[atual]:
            info["tipo"] = tipo
            self.relatorio.correcoes_aplicadas.append(
                f"[TIPO] Tag '{tag_base}' usada em operacao numerica promovida de '{atual}' para '{tipo}'."
            )

    def _registrar_referencia(self, ref: str, tipo: Optional[str], descricao: str, forcar: bool = False):
        base, partes = self._dividir_referencia(ref)
        if not base or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', base):
            return
        chave = base.lower()
        tem_indice = False
        primeiro_indice: Optional[int] = None
        dinamico = False
        primeiro_membro: Optional[str] = None
        for tp, conteudo in partes:
            if tp == "i":
                tem_indice = True
                if primeiro_membro is None and primeiro_indice is None and not dinamico:
                    itens = self._dividir_virgulas(conteudo)
                    if itens and re.fullmatch(r'\d+', itens[0].strip()):
                        primeiro_indice = int(itens[0])
                    else:
                        dinamico = True
            elif primeiro_membro is None:
                primeiro_membro = conteudo.upper()
        atual = self.mapa_tags[chave]["tipo"] if chave in self.mapa_tags else None
        tipo_final = tipo
        forcar_final = forcar
        if primeiro_membro is not None:
            if primeiro_membro.isdigit():
                tipo_final, forcar_final = "DINT", True
            elif primeiro_membro in MEMBROS_COUNTER_EXCLUSIVOS:
                tipo_final, forcar_final = "COUNTER", True
            elif primeiro_membro in MEMBROS_CONTROL_EXCLUSIVOS:
                tipo_final, forcar_final = "CONTROL", True
            elif primeiro_membro == "DATA":
                tipo_final, forcar_final = "STRING", True
            elif primeiro_membro in MEMBROS_TIMER_AMBIGUOS:
                if atual is None or atual in ORDEM_NUMERICA:
                    tipo_final, forcar_final = "TIMER", True
                else:
                    tipo_final = None
            elif primeiro_membro == "LEN":
                tipo_final = "STRING" if atual is None else None
                forcar_final = False
            else:
                tipo_final = None
                if atual is None:
                    self.relatorio.avisos_engenharia.append(
                        f"[ESTRUTURA] Membro '.{primeiro_membro}' de '{base}' nao reconhecido; declare o UDT correspondente."
                    )
        if tipo_final is not None:
            self._registrar_tag_unica(base, tipo_final, descricao, forcar_final)
        if chave in self.mapa_tags:
            if tem_indice:
                self.tags_array.add(chave)
                if primeiro_indice is not None:
                    self.dimensoes[chave] = max(self.dimensoes.get(chave, 0), primeiro_indice + 1)
                if dinamico:
                    self.indices_dinamicos.add(chave)

    def _novo_aux(self, prefixo: str, tipo: str = "BOOL", descricao: str = "Auxiliar criado pelo Healer") -> str:
        while True:
            self.contador_aux += 1
            nome = f"{prefixo}_{self.contador_aux:02d}"
            if nome.lower() not in self.mapa_tags:
                break
        self._registrar_tag_unica(nome, tipo, descricao)
        return nome

    def executar_cura_completa(self) -> Tuple[dict, RelatorioHealer]:
        nome_rot = self.dados.get("nome_rotina", "Rotina_Logix")
        self.dados["nome_rotina"] = self._sanitizar_nome(str(nome_rot).replace(".", "_"))

        if self.linguagem == "Ladder (RLL)":
            self._curar_rotina_ladder()
        else:
            self._curar_rotina_st()

        self._remover_tags_nao_utilizadas()
        self.dados["tags"] = self._montar_tags_finais()
        return self.dados, self.relatorio

    def _dimensao_final(self, chave: str, tipo: str) -> int:
        dim = max(self.dimensoes_declaradas.get(chave, 0), self.dimensoes.get(chave, 0))
        if chave in self.indices_dinamicos:
            dim = max(dim, 10)
        if chave in self.tags_array:
            dim = max(dim, 1)
        if dim == 0:
            return 0
        if tipo == "BOOL":
            dim = ((dim + 31) // 32) * 32
        return dim

    def _montar_tags_finais(self) -> List[Dict[str, object]]:
        finais = []
        for chave, info in self.mapa_tags.items():
            item: Dict[str, object] = {
                "nome": info["nome"], "tipo": info["tipo"], "descricao": info["descricao"]
            }
            dim = self._dimensao_final(chave, info["tipo"])
            if dim:
                item["dimensoes"] = dim
                if chave not in self.dimensoes_declaradas:
                    self.relatorio.correcoes_aplicadas.append(
                        f"[ARRAY] Tag '{info['nome']}' declarada como array com {dim} elemento(s)."
                    )
            finais.append(item)
        return finais

    def _curar_rotina_ladder(self):
        degraus = self.dados.get("degraus", [])
        if not isinstance(degraus, list) or len(degraus) == 0:
            codigo_st_fallback = str(self.dados.get("codigo_st", "")).strip()
            if codigo_st_fallback:
                degraus = [
                    {"comentario": "Convertido automaticamente", "codigo": linha}
                    for linha in codigo_st_fallback.splitlines() if linha.strip()
                ]
            else:
                self.relatorio.erros_fatais.append("Nenhum degrau (Rung) foi fornecido.")
                return

        degraus = self._remover_degraus_contaminados(degraus)
        fila: List[Dict[str, object]] = []

        for idx, degrau in enumerate(degraus):
            if isinstance(degrau, str):
                degrau = {"comentario": f"Degrau {idx}", "codigo": degrau}
            if not isinstance(degrau, dict):
                continue

            comentario = str(degrau.get("comentario", f"Degrau {idx}")).strip()
            cod = str(degrau.get("codigo", "")).strip()
            cod, comentario = self._extrair_comentarios_inline_rll(cod, comentario, idx)
            cod = " ".join(cod.splitlines()).strip()
            if not cod or cod == ";":
                continue

            cod = self._aplicar_mapa_renomeacao(cod)
            cod = self._substituir_enderecos_fisicos(cod)
            cod = self._converter_st_vazado_rll(cod, idx)

            analisador = AnalisadorLadder(cod)
            nos = analisador.analisar()
            self._relatar_estrutura(analisador, cod, idx)
            if not nos:
                continue

            nos = self._transformar_nos(nos, lambda no, i=idx: self._traduzir_no(no, i))

            for nos_x, coment_x in self._expandir_instrucoes_especiais(nos, comentario, idx):
                nos_x = self._processar_sequencia(nos_x, idx)
                antes = serializar_nos(nos_x)
                nos_x = self._normalizar_ast(nos_x)
                if serializar_nos(nos_x) != antes:
                    self.relatorio.correcoes_aplicadas.append(
                        f"[Rung {idx}] Estrutura de ramos paralelos '[...]' sanitizada."
                    )
                nos_x = self._corrigir_serie_vs_paralelo(nos_x, coment_x, idx)
                nos_x = self._reordenar_entradas(nos_x, idx)
                fila.append({"nos": nos_x, "comentario": coment_x, "idx": idx})

        self._validar_one_shots(fila)

        for d in fila:
            idx = d["idx"]
            nos = self._transformar_nos(d["nos"], lambda no, i=idx: self._corrigir_no_estrutura(no, i))
            nos = self._corrigir_inversao_seguranca_rll(nos, d["comentario"], idx)
            nos = self._corrigir_desligamento_emergencia_rll(nos, d["comentario"], idx)
            d["nos"] = self._normalizar_ast(nos)

        fila = self._unificar_saidas_duplicadas(fila, {"TON", "TOF", "RTO"}, "OTIMIZACAO")
        fila = self._unificar_saidas_duplicadas(fila, {"OTE"}, "DOUBLE COIL")
        self._avisar_conflitos_bobinas(fila)

        tags_latch = self._coletar_tags_latch(fila)
        for d in fila:
            d["nos"] = self._garantir_instrucao_saida_rll(d["nos"], d["idx"], tags_latch)

        degraus_curados = []
        for d in fila:
            cod_final = re.sub(r'\s{2,}', ' ', serializar_nos(d["nos"])).strip() + ";"
            degraus_curados.append({"comentario": d["comentario"], "codigo": cod_final})

        if not degraus_curados:
            degraus_curados.append({"comentario": "Degrau de seguranca padrao", "codigo": "NOP();"})

        self.dados["degraus"] = degraus_curados

    def _transformar_nos(self, nos: List[object], fn: Callable[[NoInstrucao], List[NoInstrucao]]) -> List[object]:
        novos: List[object] = []
        for no in nos:
            if isinstance(no, NoRamo):
                novos.append(NoRamo([self._transformar_nos(c, fn) for c in no.caminhos]))
            else:
                novos.extend(fn(no))
        return novos

    def _relatar_estrutura(self, analisador: AnalisadorLadder, cod: str, idx: int):
        if analisador.parenteses_nao_fechados:
            self.relatorio.correcoes_aplicadas.append(f"[Rung {idx}] Parenteses ')' ausentes corrigidos.")
        elif cod.count(")") > cod.count("("):
            self.relatorio.correcoes_aplicadas.append(f"[Rung {idx}] Parenteses ')' excedentes removidos.")
        if analisador.ramos_nao_fechados:
            self.relatorio.correcoes_aplicadas.append(f"[Rung {idx}] Colchete de ramo paralelo ']' fechado.")
        elif cod.count("]") > cod.count("["):
            self.relatorio.correcoes_aplicadas.append(f"[Rung {idx}] Colchete ']' excedente removido.")
        for solto in analisador.identificadores_soltos:
            self.relatorio.avisos_engenharia.append(
                f"[Rung {idx}] Identificador '{solto}' sem parenteses ignorado."
            )

    def _extrair_comentarios_inline_rll(self, cod: str, comentario: str, idx: int) -> Tuple[str, str]:
        alterado = False
        for padrao in (r'/\*(.*?)\*/', r'\(\*(.*?)\*\)'):
            for m in re.finditer(padrao, cod, flags=re.DOTALL):
                trecho = m.group(1).strip()
                if trecho:
                    comentario = f"{comentario} | {trecho}".strip(" |")
                alterado = True
            cod = re.sub(padrao, '', cod, flags=re.DOTALL)
        if "//" in cod:
            partes = cod.split("//", 1)
            cod = partes[0].strip()
            extra = partes[1].strip().rstrip(";")
            if extra:
                comentario = f"{comentario} | {extra}".strip(" |")
            alterado = True
        if alterado:
            self.relatorio.correcoes_aplicadas.append(
                f"[Rung {idx}] Comentarios inline removidos do codigo Ladder e transferidos para a tag <Comment>."
            )
        return cod.strip(), comentario

    def _remover_degraus_contaminados(self, degraus: list) -> list:
        if len(degraus) <= 1:
            return degraus
        nome_rot_lower = str(self.dados.get("nome_rotina", "")).lower()
        assinaturas = {
            "[xic(inp_start),xic(out_motor)]xio(inp_stop)ote(out_motor);",
            "[xic(inp_condicaoliga),xic(out_dispositivo)]xio(inp_condicaodesliga)ote(out_dispositivo);",
            "[xic(tagliga),xic(tagsaida)]xio(tagdesliga)ote(tagsaida);",
        }
        filtrados = []
        for idx, d in enumerate(degraus):
            if not isinstance(d, dict):
                filtrados.append(d)
                continue
            cod_compacto = re.sub(r'\s+', '', str(d.get("codigo", "")).lower())
            coment_lower = str(d.get("comentario", "")).lower()
            if (cod_compacto in assinaturas or "selo padrão" in coment_lower or "selo padrao" in coment_lower) \
                    and "motor" not in nome_rot_lower:
                self.relatorio.correcoes_aplicadas.append(
                    f"[FILTRO] Rung {idx} descartado por conter logica de exemplo nao solicitada."
                )
            else:
                filtrados.append(d)
        return filtrados if filtrados else degraus

    @staticmethod
    def _parentese_fecha_no_fim(texto: str) -> bool:
        if not texto.startswith("("):
            return False
        prof = 0
        for i, ch in enumerate(texto):
            if ch == "(":
                prof += 1
            elif ch == ")":
                prof -= 1
                if prof == 0:
                    return i == len(texto) - 1
        return False

    @staticmethod
    def _dividir_nivel_zero(texto: str, padrao: str) -> List[str]:
        regex = re.compile(padrao, re.IGNORECASE)
        partes: List[str] = []
        prof = 0
        inicio = 0
        aspas = False
        i = 0
        while i < len(texto):
            ch = texto[i]
            if ch == "'":
                aspas = not aspas
            elif not aspas:
                if ch in "([":
                    prof += 1
                elif ch in ")]":
                    prof = max(0, prof - 1)
                elif prof == 0:
                    m = regex.match(texto, i)
                    if m and m.end() > i:
                        partes.append(texto[inicio:i])
                        i = m.end()
                        inicio = i
                        continue
            i += 1
        partes.append(texto[inicio:])
        return partes

    def _termo_st_para_rll(self, termo: str) -> Optional[str]:
        termo = termo.strip()
        if not termo:
            return None
        if termo.startswith("(") and self._parentese_fecha_no_fim(termo):
            return self._condicao_st_para_rll(termo[1:-1])
        m_not = re.match(r'^NOT\s+(.+)$', termo, re.IGNORECASE)
        if m_not:
            interno = m_not.group(1).strip()
            if PADRAO_REF_SIMPLES.fullmatch(interno) and interno.upper() not in ("TRUE", "FALSE"):
                return f"XIO({interno})"
            return None
        if PADRAO_REF_SIMPLES.fullmatch(termo) and termo.upper() not in ("TRUE", "FALSE"):
            return f"XIC({termo})"
        m_cmp = re.match(r'^(.+?)\s*(<=|>=|<>|!=|==|=|<|>)\s*(.+)$', termo)
        if m_cmp:
            esquerda, op, direita = m_cmp.group(1).strip(), m_cmp.group(2), m_cmp.group(3).strip()
            mapa_op = {"<=": "LEQ", ">=": "GEQ", "<>": "NEQ", "!=": "NEQ", "==": "EQU", "=": "EQU", "<": "LES", ">": "GRT"}
            if all(PADRAO_REF_SIMPLES.fullmatch(x) or eh_literal_numerico(x) for x in (esquerda, direita)):
                return f"{mapa_op[op]}({esquerda},{direita})"
        return None

    def _condicao_st_para_rll(self, expr: str) -> Optional[str]:
        expr = expr.strip()
        while expr.startswith("(") and self._parentese_fecha_no_fim(expr):
            expr = expr[1:-1].strip()
        if not expr:
            return None
        ramos_or = self._dividir_nivel_zero(expr, r'\bOR\b')
        if len(ramos_or) > 1:
            ramos = [self._condicao_st_para_rll(r) for r in ramos_or]
            if any(r is None or r == "" for r in ramos):
                return None
            return "[" + " , ".join(ramos) + "]"
        partes = []
        for termo in self._dividir_nivel_zero(expr, r'\bAND\b'):
            convertido = self._termo_st_para_rll(termo)
            if convertido is None:
                return None
            partes.append(convertido)
        return " ".join(partes)

    def _converter_st_vazado_rll(self, cod: str, idx: int) -> str:
        original = cod
        if re.search(r'\bCPT\s*\(', cod, re.IGNORECASE):
            return cod
        condicao = ""
        corpo = cod
        m_if = re.match(r'^IF\s+(.+?)\s+THEN\s+(.+?)\s*END_IF\s*;?$', cod, re.IGNORECASE | re.DOTALL)
        if m_if:
            condicao_rll = self._condicao_st_para_rll(m_if.group(1))
            if condicao_rll is None:
                condicao_rll = f"CMP({m_if.group(1).strip()})"
            condicao = condicao_rll
            corpo = m_if.group(2).strip()
        elif ":=" not in cod:
            return cod
        saidas: List[str] = []
        prefixo_livre = ""
        for cmd in self._dividir_nivel_zero(corpo, r';'):
            cmd = cmd.strip()
            if not cmd:
                continue
            m = re.match(r'^(.*?)\b([A-Za-z_][A-Za-z0-9_.\[\]]*)\s*:=\s*(.+)$', cmd, re.DOTALL)
            if not m:
                return original
            prefixo = m.group(1).strip()
            alvo = m.group(2).strip()
            expr = m.group(3).strip().rstrip(";").strip()
            if prefixo:
                if m_if or prefixo_livre:
                    return original
                prefixo_livre = prefixo
            alto = expr.upper()
            if alto in {"1", "TRUE"}:
                saidas.append(f"OTL({alvo})")
            elif alto in {"0", "FALSE"}:
                saidas.append(f"OTU({alvo})")
            elif eh_literal_numerico(expr) or PADRAO_REF_SIMPLES.fullmatch(expr):
                saidas.append(f"MOV({expr},{alvo})")
            else:
                cond_bool = self._condicao_st_para_rll(expr)
                if cond_bool:
                    if condicao or prefixo_livre:
                        saidas.append(f"CPT({alvo},{expr})")
                    else:
                        condicao = cond_bool
                        saidas.append(f"OTE({alvo})")
                else:
                    saidas.append(f"CPT({alvo},{expr})")
        if not saidas:
            return original
        novo = " ".join([p for p in (prefixo_livre, condicao) if p] + saidas) + ";"
        self.relatorio.correcoes_aplicadas.append(
            f"[Rung {idx}] Expressao ST '{original}' convertida automaticamente para instrucao Ladder '{novo}'."
        )
        return novo

    def _traduzir_no(self, no: NoInstrucao, idx: int) -> List[NoInstrucao]:
        nome = no.nome
        alto = nome.upper()
        args = list(no.args)
        if alto in ("AND", "OR", "NOT") and len(args) == 1:
            novo = "XIO" if alto == "NOT" else "XIC"
        elif alto in MAPA_TRADUCAO_INSTRUCOES and alto not in INSTRUCOES_RLL_VALIDAS:
            novo = MAPA_TRADUCAO_INSTRUCOES[alto]
        elif alto in INSTRUCOES_RLL_VALIDAS or alto in INSTRUCOES_ESPECIAIS_RLL:
            return [NoInstrucao(alto, args)]
        else:
            self.relatorio.erros_fatais.append(f"[Rung {idx}] Instrucao invalida '{nome}' detectada.")
            return [no]
        self.relatorio.correcoes_aplicadas.append(
            f"[Rung {idx}] Instrucao '{nome}' convertida para instrucao nativa Rockwell '{novo}'."
        )
        return [NoInstrucao(novo, args)]

    def _expandir_instrucoes_especiais(self, nos: List[object], comentario: str, idx: int) -> List[Tuple[List[object], str]]:
        for pos, no in enumerate(nos):
            if not isinstance(no, NoInstrucao):
                continue
            alto = no.nome.upper()
            if alto == "CTUD":
                return self._expandir_ctud(nos, pos, comentario, idx)
            if alto == "TP":
                return self._expandir_tp(nos, pos, comentario, idx)
        return [(nos, comentario)]

    def _expandir_ctud(self, nos, pos, comentario, idx):
        no = nos[pos]
        args = no.args
        prefixo = nos[:pos]
        sufixo = nos[pos + 1:]
        if len(args) < 4:
            self.relatorio.avisos_engenharia.append(
                f"[Rung {idx}] CTUD sem parametros Up/Down; convertido apenas para CTU."
            )
            return [(prefixo + [NoInstrucao("CTU", list(args))] + sufixo, comentario)]

        def contato(expr: str) -> NoInstrucao:
            m = re.match(r'^(?:NOT\s+|!)\s*(.+)$', expr.strip(), re.IGNORECASE)
            if m:
                return NoInstrucao("XIO", [m.group(1).strip()])
            return NoInstrucao("XIC", [expr.strip()])

        contador, subida, descida, preset = args[0], args[1], args[2], args[3]
        rung_up = copy.deepcopy(prefixo) + [contato(subida), NoInstrucao("CTU", [contador, preset, "0"])] + copy.deepcopy(sufixo)
        rung_down = copy.deepcopy(prefixo) + [contato(descida), NoInstrucao("CTD", [contador, preset, "0"])]
        self.relatorio.correcoes_aplicadas.append(
            f"[Rung {idx}] CTUD('{contador}') dividido em dois degraus nativos CTU e CTD compartilhando a mesma tag COUNTER."
        )
        return [
            (rung_up, f"{comentario} | Contagem crescente".strip(" |")),
            (rung_down, f"{comentario} | Contagem decrescente".strip(" |")),
        ]

    def _expandir_tp(self, nos, pos, comentario, idx):
        no = nos[pos]
        args = no.args
        prefixo = nos[:pos]
        sufixo = nos[pos + 1:]
        timer_bruto = args[0] if args else f"Tmr_Pulso_{idx}"
        timer = self._sanitizar_referencia(timer_bruto.split(".")[0])
        preset = args[1] if len(args) > 1 else "5000"
        pulso = self._sanitizar_nome(f"{timer}_Pulso")
        aux = self._sanitizar_nome(f"{timer}_OnsAux")
        self._registrar_tag_unica(pulso, "BOOL", f"Saida do pulso emulado de {timer}")
        self._registrar_tag_unica(aux, "BOOL", f"Armazenamento ONS do pulso {timer}")
        self.pulsos[timer.lower()] = pulso
        gatilho = copy.deepcopy(prefixo) + [NoInstrucao("ONS", [aux])]
        rung_pulso = [
            NoRamo([gatilho, [NoInstrucao("XIC", [pulso])]]),
            NoInstrucao("XIO", [f"{timer}.DN"]),
            NoInstrucao("OTE", [pulso]),
        ] + copy.deepcopy(sufixo)
        rung_timer = [NoInstrucao("XIC", [pulso]), NoInstrucao("TON", [timer, preset, "0"])]
        self.relatorio.correcoes_aplicadas.append(
            f"[Rung {idx}] TP('{timer}') emulado com ONS + TON; saida de pulso disponivel em '{pulso}'."
        )
        return [
            (rung_pulso, f"{comentario} | Emulacao de pulso IEC (TP)".strip(" |")),
            (rung_timer, f"{comentario} | Temporizacao do pulso".strip(" |")),
        ]

    @staticmethod
    def _converter_tempo(valor: str) -> Optional[str]:
        m = re.fullmatch(r'(?:T|TIME)?\x23?\s*((?:\d+(?:\.\d+)?(?:ms|s|m|h|d)_?)+)', valor.strip(), re.IGNORECASE)
        if not m:
            return None
        total = 0.0
        for numero, unidade in re.findall(r'(\d+(?:\.\d+)?)(ms|s|m|h|d)', m.group(1), flags=re.IGNORECASE):
            total += float(numero) * FATORES_TEMPO_MS[unidade.lower()]
        return str(int(total))

    def _processar_sequencia(self, nos: List[object], idx: int) -> List[object]:
        novos: List[object] = []
        for no in nos:
            if isinstance(no, NoRamo):
                novos.append(NoRamo([self._processar_sequencia(c, idx) for c in no.caminhos]))
                continue
            pre, final = self._ajustar_instrucao(no, idx)
            for p in pre:
                duplicado = p.nome == "NEQ" and any(
                    isinstance(n, NoInstrucao) and n.nome == "NEQ" and n.args == p.args for n in novos
                )
                if not duplicado:
                    novos.append(p)
            novos.append(final)
        return novos

    def _tipo_arg(self, inst: str, pos: int, args: List[str]) -> Optional[Tuple[str, bool]]:
        if inst in INSTRUCOES_SEM_REGISTRO:
            return None
        if inst in INSTRUCOES_BIT:
            return ("BOOL", False)
        if inst in {"TON", "TOF", "RTO"} and pos == 0:
            return ("TIMER", True)
        if inst in {"CTU", "CTD"} and pos == 0:
            return ("COUNTER", True)
        if inst == "RES":
            return ("TIMER", False)
        if inst in INSTRUCOES_NUMERICAS:
            tem_decimal = any(re.fullmatch(r'-?\d+\.\d+', a) for a in args)
            real = tem_decimal or inst in INSTRUCOES_REAL
            return ("REAL" if real else "DINT", True)
        return ("DINT", False)

    def _referencia_sem_membro(self, ref: str) -> Tuple[str, bool]:
        base, partes = self._dividir_referencia(ref)
        resultado = base
        removeu = False
        for tp, conteudo in partes:
            if tp == "m":
                removeu = True
                break
            resultado += f"[{conteudo}]"
        return resultado, removeu

    def _ajustar_instrucao(self, no: NoInstrucao, idx: int) -> Tuple[List[NoInstrucao], NoInstrucao]:
        inst = no.nome.upper()
        args = [a.strip() for a in no.args if a and a.strip()]

        if inst in {"NOP", "AFI", "TND", "MCR", "UID", "UIE"}:
            if args:
                self.relatorio.correcoes_aplicadas.append(f"[Rung {idx}] Argumentos removidos de '{inst}()'.")
            return [], NoInstrucao(inst, [])

        if inst in {"TON", "TOF", "RTO", "CTU", "CTD"}:
            return self._ajustar_temporizador_contador(inst, args, idx)

        if inst == "RES":
            if not args:
                return [], NoInstrucao("NOP", [])
            ref, removeu = self._referencia_sem_membro(args[0])
            if removeu:
                self.relatorio.correcoes_aplicadas.append(
                    f"[Rung {idx}] Instrucao RES({args[0]}) ajustada para estrutura base RES({ref})."
                )
            ref = self._sanitizar_referencia(ref)
            self._registrar_referencia(ref, "TIMER", f"Auto-declarada (RES no Rung {idx})", False)
            return [], NoInstrucao("RES", [ref])

        if inst in {"OSR", "OSF", "ONS"}:
            return self._ajustar_one_shot(inst, args, idx)

        if inst == "CPT":
            return self._ajustar_cpt(args, idx)

        if inst == "CMP":
            expr = ",".join(args) if args else "1=1"
            padrao = "REAL" if re.search(r'\d+\.\d+', expr) else "DINT"
            expr_s = self._sanitizar_expressao(expr, padrao, f"CMP no Rung {idx}")
            pre = self._guardas_divisao(expr_s)
            return pre, NoInstrucao("CMP", [expr_s])

        if inst in {"JSR", "JMP", "LBL"}:
            return self._ajustar_salto(inst, args, idx)

        pre: List[NoInstrucao] = []
        if inst in ARIDADE_FIXA_RLL:
            esperado = ARIDADE_FIXA_RLL[inst]
            if len(args) < esperado:
                while len(args) < esperado:
                    args.append("0")
                self.relatorio.correcoes_aplicadas.append(
                    f"[Rung {idx}] Parametros faltantes em '{inst}' preenchidos automaticamente."
                )
            elif len(args) > esperado:
                args = args[:esperado]
                self.relatorio.correcoes_aplicadas.append(
                    f"[Rung {idx}] Parametros excedentes em '{inst}' truncados para {esperado}."
                )
        elif inst in ARIDADE_VARIAVEL_RLL:
            minimo, maximo = ARIDADE_VARIAVEL_RLL[inst]
            if len(args) < minimo:
                self.relatorio.avisos_engenharia.append(
                    f"[Rung {idx}] Instrucao '{inst}' possui {len(args)} parametro(s); minimo esperado e {minimo}."
                )
            elif maximo is not None and len(args) > maximo:
                args = args[:maximo]
                self.relatorio.correcoes_aplicadas.append(
                    f"[Rung {idx}] Parametros excedentes em '{inst}' truncados para {maximo}."
                )

        novos_args = []
        for pos, arg in enumerate(args):
            if eh_literal(arg):
                novos_args.append(arg)
                continue
            limpo = self._sanitizar_referencia(arg)
            if limpo != arg:
                self.relatorio.correcoes_aplicadas.append(
                    f"[Rung {idx}] Identificador '{arg}' sanitizado para '{limpo}'."
                )
            info = self._tipo_arg(inst, pos, args)
            if info is not None:
                self._registrar_referencia(limpo, info[0], f"Auto-declarada ({inst} no Rung {idx})", info[1])
            novos_args.append(limpo)

        if inst in {"DIV", "MOD"} and len(novos_args) >= 2:
            divisor = novos_args[1]
            if not eh_literal(divisor) and divisor != "0":
                pre.append(NoInstrucao("NEQ", [divisor, "0"]))
                self.relatorio.correcoes_aplicadas.append(
                    f"[SEGURANCA - Rung {idx}] Protecao NEQ({divisor},0) inserida antes de {inst} para evitar divisao por zero."
                )

        return pre, NoInstrucao(inst, novos_args)


    def _guardas_divisao(self, expr: str) -> List[NoInstrucao]:
        guardas: List[NoInstrucao] = []
        vistos: Set[str] = set()
        for m in re.finditer(r'/\s*([A-Za-z_][\w.\[\]]*)(?![\w.\[\]])(?!\s*\()', expr):
            divisor = m.group(1)
            if divisor.lower() in vistos:
                continue
            vistos.add(divisor.lower())
            guardas.append(NoInstrucao("NEQ", [divisor, "0"]))
            self.relatorio.correcoes_aplicadas.append(
                f"[SEGURANCA] Protecao NEQ({divisor},0) inserida antes de divisao por variavel."
            )
        return guardas

    def _ajustar_temporizador_contador(self, inst: str, args: List[str], idx: int):
        eh_timer = inst in {"TON", "TOF", "RTO"}
        pre: List[NoInstrucao] = []
        
        args = [a.strip() for a in args if a and a.strip()]
        if not args:
            args = [f"{'Tmr' if eh_timer else 'Cnt'}_Auto_{idx}"]
            
        ref, removeu = self._referencia_sem_membro(args[0])
        if removeu:
            self.relatorio.correcoes_aplicadas.append(
                f"[Rung {idx}] Membro '{args[0]}' removido de {inst}; estrutura base '{ref}' aplicada."
            )
            
        tag_ref = self._sanitizar_referencia(ref)
        padrao_preset = "5000" if eh_timer else "10"
        
        if len(args) == 1:
            self.relatorio.correcoes_aplicadas.append(f"[Rung {idx}] Preset e Accum adicionados em {inst}({tag_ref}).")
            preset = padrao_preset
            accum = "0"
        elif len(args) == 2:
            self.relatorio.correcoes_aplicadas.append(f"[Rung {idx}] Accum '0' adicionado em {inst}({tag_ref}).")
            preset = args[1]
            accum = "0"
        else:
            preset = args[1]
            accum = args[2]

        tempo = self._converter_tempo(preset)
        if tempo is not None:
            self.relatorio.correcoes_aplicadas.append(
                f"[Rung {idx}] Literal de tempo '{preset}' em {inst} convertido para '{tempo}' ms."
            )
            preset = tempo
        elif re.fullmatch(r'-?\d+', preset) or preset == "?":
            pass
        elif re.fullmatch(r'-?\d+\.\d+', preset):
            convertido = str(int(float(preset)))
            self.relatorio.correcoes_aplicadas.append(
                f"[Rung {idx}] Preset decimal '{preset}' em {inst} convertido para inteiro '{convertido}'."
            )
            preset = convertido
        else:
            tag_preset = self._sanitizar_referencia(preset)
            self._registrar_referencia(tag_preset, "DINT", f"Preset dinamico de {tag_ref}", True)
            pre.append(NoInstrucao("MOV", [tag_preset, f"{tag_ref}.PRE"]))
            preset = "0"
            self.relatorio.correcoes_aplicadas.append(
                f"[Rung {idx}] Tag dinamica '{tag_preset}' no Preset de {inst} convertida para 'MOV({tag_preset},{tag_ref}.PRE)' antes do bloco."
            )

        if re.fullmatch(r'-?\d+', accum) or accum == "?":
            pass
        elif re.fullmatch(r'-?\d+\.\d+', accum):
            accum = str(int(float(accum)))
        else:
            accum_limpo = self._sanitizar_referencia(accum)
            self._registrar_referencia(accum_limpo, "DINT", f"Accumulador de {tag_ref}", True)
            accum = accum_limpo

        self._registrar_referencia(
            tag_ref, "TIMER" if eh_timer else "COUNTER", f"Auto-declarada ({inst} no Rung {idx})", True
        )
        return pre, NoInstrucao(inst, [tag_ref, preset, accum])

    def _ajustar_one_shot(self, inst: str, args: List[str], idx: int):
        limite = 1 if inst == "ONS" else 2
        if len(args) > limite:
            args = args[:limite]
            self.relatorio.correcoes_aplicadas.append(
                f"[Rung {idx}] Parametros excedentes em '{inst}' truncados para {limite}."
            )
        while len(args) < limite:
            prefixo = "ONS_Storage" if len(args) == 0 else f"{inst}_Out"
            aux = self._novo_aux(prefixo, "BOOL", f"Auxiliar de {inst} no Rung {idx}")
            args.append(aux)
            self.relatorio.correcoes_aplicadas.append(
                f"[Rung {idx}] Parametro ausente em '{inst}' preenchido com tag auxiliar '{aux}'."
            )
        novos = []
        for arg in args:
            limpo = self._sanitizar_referencia(arg)
            self._registrar_referencia(limpo, "BOOL", f"Auto-declarada ({inst} no Rung {idx})", False)
            novos.append(limpo)
        return [], NoInstrucao(inst, novos)

    def _ajustar_cpt(self, args: List[str], idx: int):
        if len(args) == 0:
            return [], NoInstrucao("NOP", [])
        if len(args) == 1:
            args = args + ["0"]
            self.relatorio.correcoes_aplicadas.append(f"[Rung {idx}] Expressao ausente em 'CPT' preenchida com '0'.")
        dest = self._sanitizar_referencia(args[0])
        self._registrar_referencia(dest, "REAL", f"Destino de CPT no Rung {idx}", True)
        expr = ",".join(args[1:])
        expr_s = self._sanitizar_expressao(expr, "REAL", f"CPT no Rung {idx}")
        if expr_s != expr:
            self.relatorio.correcoes_aplicadas.append(
                f"[Rung {idx}] Expressao CPT '{expr}' normalizada para sintaxe Rockwell '{expr_s}'."
            )
        return self._guardas_divisao(expr_s), NoInstrucao("CPT", [dest, expr_s])

    def _ajustar_salto(self, inst: str, args: List[str], idx: int):
        if inst in {"JMP", "LBL"}:
            alvo = self._sanitizar_nome(args[0]) if args else "Lbl_Auto"
            return [], NoInstrucao(inst, [alvo])
        if not args:
            return [], NoInstrucao("NOP", [])
        rotina = self._sanitizar_nome(args[0])
        restantes = []
        for arg in args[1:]:
            if eh_literal(arg):
                restantes.append(arg)
            else:
                limpo = self._sanitizar_referencia(arg)
                self._registrar_referencia(limpo, "DINT", f"Parametro de JSR no Rung {idx}", False)
                restantes.append(limpo)
        if not restantes:
            restantes = ["0"]
        return [], NoInstrucao("JSR", [rotina] + restantes)

    def _normalizar_ast(self, nos: List[object]) -> List[object]:
        saida: List[object] = []
        for no in nos:
            if isinstance(no, NoInstrucao):
                saida.append(no)
                continue
            caminhos = [self._normalizar_ast(c) for c in no.caminhos]
            vazios = [c for c in caminhos if not c]
            nao_vazios = [c for c in caminhos if c]
            if vazios and all(eh_entrada_sequencia(c) for c in nao_vazios):
                continue
            if not nao_vazios:
                continue
            if len(nao_vazios) == 1:
                saida.extend(nao_vazios[0])
                continue
            saida.append(NoRamo(nao_vazios))
        return saida

    def _ramo_deve_ser_serie(self, ramo: NoRamo, simultaneo: bool) -> bool:
        if len(ramo.caminhos) < 2:
            return False
        for caminho in ramo.caminhos:
            if len(caminho) != 1 or not isinstance(caminho[0], NoInstrucao):
                return False
            if caminho[0].nome.upper() not in {"XIC", "XIO"} or not caminho[0].args:
                return False
        unicos = [c[0] for c in ramo.caminhos]
        xios = [n for n in unicos if n.nome.upper() == "XIO"]
        xics = [n for n in unicos if n.nome.upper() == "XIC"]
        if not xios:
            return False
        if simultaneo:
            return True
        tem_partida = any(any(p in n.args[0].lower() for p in PALAVRAS_PARTIDA) for n in xics)
        tem_parada = any(any(p in n.args[0].lower() for p in PALAVRAS_PARADA_CRITICA) for n in xios)
        return tem_partida and tem_parada

    def _corrigir_serie_vs_paralelo(self, nos: List[object], comentario: str, idx: int) -> List[object]:
        coment = self._remover_acentos(comentario).lower()
        simultaneo = any(k in coment for k in ("simultaneamente", "ao mesmo tempo", "somente se"))
        if any(i.nome.upper() == "OTU" for i in iterar_instrucoes(nos)):
            return nos

        def converter(sequencia: List[object]) -> List[object]:
            novos: List[object] = []
            for no in sequencia:
                if isinstance(no, NoRamo):
                    ramo = NoRamo([converter(c) for c in no.caminhos])
                    if self._ramo_deve_ser_serie(ramo, simultaneo):
                        self.relatorio.correcoes_aplicadas.append(
                            f"[LOGICA - Rung {idx}] Ramo paralelo (OR) com intertravamentos convertido para circuito SERIE (AND)."
                        )
                        for caminho in ramo.caminhos:
                            novos.extend(caminho)
                        continue
                    novos.append(ramo)
                else:
                    novos.append(no)
            return novos

        return converter(nos)

    def _reordenar_entradas(self, nos: List[object], idx: int) -> List[object]:
        indices_saida = [i for i, n in enumerate(nos) if not eh_entrada(n)]
        if not indices_saida:
            return nos
        primeira, ultima = indices_saida[0], indices_saida[-1]
        tardias = [n for n in nos[ultima + 1:] if eh_entrada(n)]
        entre = [n for n in nos[primeira:ultima + 1] if eh_entrada(n)]
        if entre:
            self.relatorio.avisos_engenharia.append(
                f"[Rung {idx}] Condicoes intercaladas entre bobinas de saida; ordem mantida, revise a logica."
            )
            return nos
        if not tardias:
            return nos
        self.relatorio.correcoes_aplicadas.append(
            f"[Rung {idx}] Condicoes de entrada posicionadas apos bobina de saida foram reordenadas para o inicio do degrau."
        )
        return nos[:primeira] + tardias + nos[primeira:ultima + 1]

    def _validar_one_shots(self, fila: List[Dict[str, object]]):
        usos: Dict[str, int] = {}
        for d in fila:
            for i in iterar_instrucoes(d["nos"]):
                alto = i.nome.upper()
                for pos, arg in enumerate(i.args):
                    if eh_literal(arg) or not arg:
                        continue
                    if alto in {"ONS", "OSR", "OSF"} and pos == 0:
                        continue
                    chave = arg.strip().lower()
                    usos[chave] = usos.get(chave, 0) + 1

        armazenamentos: Set[str] = set()
        for d in fila:
            for i in iterar_instrucoes(d["nos"]):
                if i.nome.upper() not in {"ONS", "OSR", "OSF"} or not i.args:
                    continue
                arg_original = i.args[0].strip()
                if not arg_original or eh_literal(arg_original):
                    continue
                chave = arg_original.lower()
                
                if usos.get(chave, 0) > 0 or chave in armazenamentos:
                    novo = self._novo_aux("ONS_Storage", "BOOL", "Bit de armazenamento exclusivo de one-shot")
                    self.relatorio.correcoes_aplicadas.append(
                        f"[ONE-SHOT - Rung {d['idx']}] Bit '{arg_original}' de {i.nome.upper()} reutilizado em outra logica ou compartilhado; substituido por '{novo}'."
                    )
                    i.args[0] = novo
                    chave = novo.lower()
                
                armazenamentos.add(chave)
                self._registrar_referencia(i.args[0], "BOOL", "Bit de armazenamento one-shot", False)
                
    def _aplicar_ref_pulso(self, arg: str) -> str:
        if not self.pulsos or eh_literal(arg):
            return arg
        base, partes = self._dividir_referencia(arg)
        if base.lower() in self.pulsos and len(partes) == 1 and partes[0][0] == "m" and partes[0][1].upper() == "Q":
            return self.pulsos[base.lower()]
        return arg

    def _corrigir_no_estrutura(self, no: NoInstrucao, idx: int) -> List[NoInstrucao]:
        inst = no.nome.upper()
        args = [self._aplicar_ref_pulso(a) for a in no.args]
        no = NoInstrucao(no.nome, args)
        
        if inst not in {"XIC", "XIO", "OTE", "OTL", "OTU", "RES"} or not args:
            return [no]
            
        arg = args[0]
        base, partes = self._dividir_referencia(arg)
        
        membro_atual = partes[0][1].upper() if partes and partes[0][0] == "m" else None
        
        info = self.mapa_tags.get(base.lower())
        if not info:
            return [no]
            
        tipo = info["tipo"]
        
        if tipo in {"TIMER", "COUNTER"}:
            if inst == "RES":
                if partes:
                    self.relatorio.correcoes_aplicadas.append(
                        f"[Rung {idx}] Membro removido de RES({arg}); ajustado para estrutura base RES({base})."
                    )
                return [NoInstrucao("RES", [base])]
                
            if inst in {"XIC", "XIO"}:
                if not membro_atual:
                    bit_padrao = "DN"
                    self.relatorio.correcoes_aplicadas.append(
                        f"[Rung {idx}] Estrutura {tipo} '{arg}' usada em '{inst}' sem bit de status; corrigido para '{inst}({base}.{bit_padrao})'."
                    )
                    return [NoInstrucao(inst, [f"{base}.{bit_padrao}"])]
                elif membro_atual in {"ACC", "PRE"}:
                    comp = "GRT" if inst == "XIC" else "LES"
                    self.relatorio.correcoes_aplicadas.append(
                        f"[Rung {idx}] Membro numerico '{arg}' em contato booleano '{inst}' convertido para comparacao '{comp}({arg},0)'."
                    )
                    return [NoInstrucao(comp, [arg, "0"])]
                elif membro_atual in {"EN", "TT", "DN", "CU", "CD", "OV", "UN"}:
                    return [no]
                    
            if inst in {"OTE", "OTL", "OTU"}:
                if not membro_atual:
                    if inst == "OTU":
                        self.relatorio.correcoes_aplicadas.append(
                            f"[Rung {idx}] Bobina OTU aplicada sobre estrutura {tipo} '{base}'; convertida para RES({base})."
                        )
                        return [NoInstrucao("RES", [base])]
                    else:
                        self.relatorio.correcoes_aplicadas.append(
                            f"[Rung {idx}] Bobina '{inst}' em estrutura {tipo} '{base}' ajustada para '{inst}({base}.DN)'."
                        )
                        return [NoInstrucao(inst, [f"{base}.DN"])]
                elif membro_atual in {"ACC", "PRE"}:
                    self.relatorio.correcoes_aplicadas.append(
                        f"[Rung {idx}] Bobina '{inst}' aplicada sobre membro numerico '{arg}'; convertida para MOV."
                    )
                    val_mov = "0" if inst == "OTU" else "1"
                    return [NoInstrucao("MOV", [val_mov, arg])]
                        
        if tipo in {"DINT", "INT", "SINT", "REAL"} and inst in {"XIC", "XIO"}:
            if not membro_atual:
                comp = "GRT" if inst == "XIC" else "LES"
                zero = "0.0" if tipo == "REAL" else "0"
                self.relatorio.correcoes_aplicadas.append(
                    f"[Rung {idx}] Tag numerica ({tipo}) '{arg}' em contato '{inst}' convertida para comparacao '{comp}({arg},{zero})'."
                )
                return [NoInstrucao(comp, [arg, zero])]
                
        return [no]

    def _corrigir_inversao_seguranca_rll(self, nos: List[object], comentario: str, idx: int) -> List[object]:
        coment = self._remover_acentos(comentario).lower()
        instrucoes = list(iterar_instrucoes(nos))
        xic_tags = [i.args[0].lower() for i in instrucoes if i.nome.upper() == "XIC" and i.args]
        tem_dn = any(
            i.nome.upper() in {"XIC", "XIO"} and i.args and i.args[0].lower().endswith(".dn") for i in instrucoes
        )
        eh_reset = any(p in coment for p in ("reset", "limpa", "reconhec", "desliga alarme", "clear", "acknowledge"))
        eh_acionamento = any(
            p in coment for p in ("abertura", "fechamento", "partida", "aciona", "liga", "inicia", "abrir", "fechar", "seta", "latch:", "run")
        ) and not any(p in coment for p in ("deslatch", "unlatch", "desliga", "parada", "stop"))

        def corrigir(no: NoInstrucao) -> List[NoInstrucao]:
            inst = no.nome.upper()
            if inst not in {"OTU", "OTL", "OTE"} or not no.args:
                return [no]
            alvo = no.args[0]
            alvo_l = alvo.lower()
            
            if inst == "OTU" and (alvo_l.startswith("alm_") or "fault" in alvo_l or "alarme" in alvo_l) and not eh_reset and tem_dn:
                self.relatorio.correcoes_aplicadas.append(
                    f"[SEGURANCA - Rung {idx}] OTU em disparo de alarme crítico '{alvo}' corrigido para OTL."
                )
                return [NoInstrucao("OTL", [alvo])]
                
            if inst in {"OTL", "OTE"}:
                if alvo_l.startswith("alm_") or "fault" in alvo_l or "alarme" in alvo_l or eh_acionamento:
                    return [no]
                if xic_tags:
                    todos_parada = all(any(p in t for p in PALAVRAS_PARADA_CRITICA) for t in xic_tags)
                    nenhum_partida = not any(any(p in t for p in PALAVRAS_PARTIDA) for t in xic_tags)
                    if todos_parada and nenhum_partida:
                        self.relatorio.correcoes_aplicadas.append(
                            f"[SEGURANCA - Rung {idx}] Instrução de retenção em '{alvo}' acionada exclusivamente por segurança/parada convertida para OTU."
                        )
                        return [NoInstrucao("OTU", [alvo])]
            return [no]

        return self._transformar_nos(nos, corrigir)

    def _corrigir_desligamento_emergencia_rll(self, nos: List[object], comentario: str, idx: int) -> List[object]:
        coment = self._remover_acentos(comentario).lower()
        if "reset" in coment or len(nos) != 3:
            return nos
        e1, e2, saida = nos
        if not all(isinstance(n, NoInstrucao) for n in nos):
            return nos
        if saida.nome.upper() != "OTU" or e1.nome.upper() not in {"XIC", "XIO"} or e2.nome.upper() not in {"XIC", "XIO"}:
            return nos
        if not e1.args or not e2.args:
            return nos
        tem_ou = bool(re.search(r'\bou\b', coment))
        tag2 = e2.args[0].lower()
        if e2.nome.upper() == "XIO" and any(p in tag2 for p in ("emerg", "estop", "emg")) and (tem_ou or "emerg" in coment):
            novo = NoInstrucao("XIC", [e2.args[0]])
            self.relatorio.correcoes_aplicadas.append(
                f"[SEGURANCA - Rung {idx}] Desligamento com emergencia em serie 'XIO({e2.args[0]})' corrigido para ramo paralelo OR."
            )
            return [NoRamo([[e1], [novo]]), saida]
        tag1 = e1.args[0].lower()
        oposto = (
            ("open" in tag1 and "close" in tag2) or ("close" in tag1 and "open" in tag2) or
            ("abert" in tag1 and "fechad" in tag2) or ("fechad" in tag1 and "abert" in tag2)
        )
        if oposto or tem_ou:
            self.relatorio.correcoes_aplicadas.append(
                f"[LOGICA - Rung {idx}] Condicoes mutuamente exclusivas em serie em OTU convertidas para ramo paralelo OR."
            )
            return [NoRamo([[e1], [e2]]), saida]
        return nos

    @staticmethod
    def _chave_saida_simples(nos: List[object], instrucoes: Set[str]) -> Optional[Tuple[str, str]]:
        if not nos:
            return None
        ultimo = nos[-1]
        if not isinstance(ultimo, NoInstrucao) or ultimo.nome.upper() not in instrucoes or not ultimo.args:
            return None
        if not all(eh_entrada(n) for n in nos[:-1]):
            return None
        return (ultimo.nome.upper(), ultimo.args[0].lower())

    def _unificar_saidas_duplicadas(self, fila: List[Dict[str, object]], instrucoes: Set[str], rotulo: str):
        vistos: Dict[Tuple[str, str], int] = {}
        resultado: List[Dict[str, object]] = []
        for d in fila:
            chave = self._chave_saida_simples(d["nos"], instrucoes)
            if chave is None:
                resultado.append(d)
                continue
            if chave not in vistos:
                vistos[chave] = len(resultado)
                resultado.append(d)
                continue
            alvo = resultado[vistos[chave]]
            cond_a = alvo["nos"][:-1]
            cond_b = d["nos"][:-1]
            saida_a = alvo["nos"][-1]
            if not cond_a or not cond_b:
                nova: List[object] = []
            else:
                caminhos = []
                for cond in (cond_a, cond_b):
                    if len(cond) == 1 and isinstance(cond[0], NoRamo):
                        caminhos.extend(cond[0].caminhos)
                    else:
                        caminhos.append(cond)
                nova = [NoRamo(caminhos)]
            alvo["nos"] = self._normalizar_ast(nova + [saida_a])
            alvo["comentario"] = " | ".join([c for c in (alvo["comentario"], d["comentario"]) if c])
            self.relatorio.correcoes_aplicadas.append(
                f"[{rotulo} - Rung {d['idx']}] Saida '{chave[0]}({saida_a.args[0]})' duplicada fundida em ramo paralelo no Rung {alvo['idx']}."
            )
        return resultado

    def _avisar_conflitos_bobinas(self, fila: List[Dict[str, object]]):
        ote_por_tag: Dict[str, List[int]] = {}
        otu_por_tag: Dict[str, List[int]] = {}
        for d in fila:
            for i in iterar_instrucoes(d["nos"]):
                if not i.args:
                    continue
                alto = i.nome.upper()
                if alto == "OTE":
                    ote_por_tag.setdefault(i.args[0].lower(), []).append(d["idx"])
                elif alto == "OTU":
                    otu_por_tag.setdefault(i.args[0].lower(), []).append(d["idx"])
        for tag, rungs in ote_por_tag.items():
            if len(rungs) > 1:
                self.relatorio.avisos_engenharia.append(
                    f"[DOUBLE COIL] Saida OTE({tag}) duplicada nos Rungs {', '.join(str(r) for r in rungs)}."
                )
            if tag in otu_por_tag:
                self.relatorio.avisos_engenharia.append(
                    f"[CONFLITO] OTE({tag}) nos Rungs {rungs} e OTU({tag}) nos Rungs {otu_por_tag[tag]} controlam a mesma tag."
                )

    @staticmethod
    def _coletar_tags_latch(fila: List[Dict[str, object]]) -> List[str]:
        tags: List[str] = []
        for d in fila:
            for i in iterar_instrucoes(d["nos"]):
                if i.nome.upper() in {"OTL", "OTE"} and i.args and i.args[0] not in tags:
                    tags.append(i.args[0])
        return tags

    def _garantir_instrucao_saida_rll(self, nos: List[object], idx: int, tags_latch: List[str]) -> List[object]:
        instrucoes = list(iterar_instrucoes(nos))
        if any(i.nome.upper() in INSTRUCOES_SAIDA_RLL for i in instrucoes):
            return nos
        texto = serializar_nos(nos).lower()
        if tags_latch and any(p in texto for p in PALAVRAS_PARADA_CRITICA):
            self.relatorio.avisos_engenharia.append(
                f"[SEGURANCA - Rung {idx}] Degrau de parada/emergencia sem saida; NOP() inserido. "
                f"Conecte manualmente a um OTU (tags candidatas: {', '.join(tags_latch[:3])})."
            )
        else:
            self.relatorio.correcoes_aplicadas.append(
                f"[Rung {idx}] Degrau sem instrucao de saida finalizado automaticamente com 'NOP();'."
            )
        return nos + [NoInstrucao("NOP", [])]

    @staticmethod
    def _mascarar_st(codigo: str) -> Tuple[str, List[str]]:
        blocos: List[str] = []
        saida: List[str] = []
        i = 0
        n = len(codigo)
        while i < n:
            c = codigo[i]
            if c == "'":
                j = i + 1
                while j < n:
                    if codigo[j] == "$" and j + 1 < n:
                        j += 2
                        continue
                    if codigo[j] == "'":
                        j += 1
                        break
                    if codigo[j] == "\n":
                        break
                    j += 1
                blocos.append(codigo[i:j])
                saida.append(f"\x01{len(blocos) - 1}\x02")
                i = j
            elif codigo.startswith("//", i):
                j = codigo.find("\n", i)
                j = n if j == -1 else j
                blocos.append(codigo[i:j])
                saida.append(f"\x03{len(blocos) - 1}\x04")
                i = j
            elif codigo.startswith("/*", i):
                j = codigo.find("*/", i + 2)
                j = n if j == -1 else j + 2
                blocos.append(codigo[i:j])
                saida.append(f"\x03{len(blocos) - 1}\x04")
                i = j
            elif codigo.startswith("(*", i):
                j = codigo.find("*)", i + 2)
                j = n if j == -1 else j + 2
                blocos.append(codigo[i:j])
                saida.append(f"\x03{len(blocos) - 1}\x04")
                i = j
            else:
                saida.append(c)
                i += 1
        return "".join(saida), blocos

    @staticmethod
    def _restaurar_st(texto: str, blocos: List[str]) -> str:
        return re.sub(r'[\x01\x03](\d+)[\x02\x04]', lambda m: blocos[int(m.group(1))], texto)

    @staticmethod
    def _separar_comentario_final(linha: str) -> Tuple[str, str]:
        m = re.match(r'^(.*?)((?:\s*\x03\d+\x04)*)\s*$', linha)
        return m.group(1), m.group(2)

    def _normalizar_operadores_st(self, codigo: str) -> str:
        def converter_tempo(m):
            valor = self._converter_tempo(m.group(0))
            return valor if valor is not None else m.group(0)

        codigo_novo = re.sub(
            r'\b(?:TIME|T)\x23\s*(?:\d+(?:\.\d+)?(?:ms|s|m|h|d)_?)+', converter_tempo, codigo, flags=re.IGNORECASE
        )
        if codigo_novo != codigo:
            self.relatorio.correcoes_aplicadas.append("[ST] Literais de tempo convertidos para milissegundos.")
            codigo = codigo_novo

        substituicoes = [
            (r'\bTRUE\b', '1', "[ST] 'TRUE' convertido para '1'."),
            (r'\bFALSE\b', '0', "[ST] 'FALSE' convertido para '0'."),
            (r'!=', '<>', "[ST] Operador '!=' corrigido para '<>'."),
            (r'&&', ' AND ', "[ST] Operador '&&' corrigido para 'AND'."),
            (r'\|\|', ' OR ', "[ST] Operador '||' corrigido para 'OR'."),
            (r'!(?!=)', ' NOT ', "[ST] Operador '!' corrigido para 'NOT'."),
            (r'\^', '**', "[ST] Operador '^' corrigido para '**'."),
            (r'%', ' MOD ', "[ST] Operador '%' corrigido para 'MOD'."),
            (r'\bELSEIF\b', 'ELSIF', "[ST] 'ELSEIF' normalizado para 'ELSIF'."),
            (r'\bEND\s+IF\b', 'END_IF', "[ST] 'END IF' normalizado para 'END_IF'."),
            (r'\bENDIF\b', 'END_IF', "[ST] 'ENDIF' normalizado para 'END_IF'."),
            (r'\bENDFOR\b', 'END_FOR', "[ST] 'ENDFOR' normalizado para 'END_FOR'."),
            (r'\bENDWHILE\b', 'END_WHILE', "[ST] 'ENDWHILE' normalizado para 'END_WHILE'."),
            (r'\bENDCASE\b', 'END_CASE', "[ST] 'ENDCASE' normalizado para 'END_CASE'."),
            (r'\bENDREPEAT\b', 'END_REPEAT', "[ST] 'ENDREPEAT' normalizado para 'END_REPEAT'."),
        ]
        for padrao_op, sub_op, msg in substituicoes:
            if re.search(padrao_op, codigo, flags=re.IGNORECASE):
                codigo = re.sub(padrao_op, sub_op, codigo, flags=re.IGNORECASE)
                self.relatorio.correcoes_aplicadas.append(msg)
        return codigo

    @staticmethod
    def _precisa_ponto_virgula(c: str, proximo: str) -> bool:
        alto = c.upper().rstrip()
        if alto.endswith(";"):
            return False
        if alto in ("ELSE", "REPEAT"):
            return False
        if re.search(r'\b(THEN|DO|OF)$', alto) or alto.endswith(":"):
            return False
        if c.count("(") > c.count(")"):
            return False
        if re.search(r'(\+|-|\*|/|,|<|>|=|\bAND|\bOR|\bXOR|\bNOT|\bMOD)$', alto):
            return False
        if re.match(r'^(AND\b|OR\b|XOR\b|MOD\b|\+|-|\*|/|<|>|=)', proximo.upper()):
            return False
        return True

    def _corrigir_cabecalho_st(self, c: str, proximo: str, idx: int) -> str:
        c = c.rstrip()
        eh_while = bool(re.match(r'^WHILE\b', c, re.IGNORECASE))
        palavra = "DO" if eh_while else "THEN"
        m = re.search(rf'\b{palavra}\b', c, re.IGNORECASE)
        if m:
            cond, resto = c[:m.start()], c[m.start():]
        else:
            cond, resto = c, ""
        cond = cond.rstrip()
        if cond.endswith(";"):
            cond = cond[:-1].rstrip()
        if ":=" in cond:
            cond = cond.replace(":=", "=")
            self.relatorio.correcoes_aplicadas.append(f"[ST - Linha {idx}] ':=' dentro de condicional corrigido para '='.")
        cond = cond.replace("==", "=")
        if not resto:
            continua = (
                cond.count("(") > cond.count(")")
                or re.search(r'(\bAND|\bOR|\bXOR|\bNOT|\+|-|\*|/|,|<|>|=)$', cond.upper())
                or re.match(r'^(AND\b|OR\b|XOR\b|THEN\b|DO\b)', proximo.upper())
            )
            if continua:
                return cond
            self.relatorio.correcoes_aplicadas.append(f"[ST - Linha {idx}] '{palavra}' ausente adicionado ao cabecalho.")
            c = f"{cond} {palavra}"
        else:
            resto = re.sub(rf'^({palavra})\s*;+\s*$', r'\1', resto.strip(), flags=re.IGNORECASE)
            c = f"{cond} {resto}"
        if re.search(r'\bEND_IF\s*$', c, re.IGNORECASE):
            c += ";"
        return c

    def _corrigir_linha_st(self, c: str, proximo: str, idx: int) -> str:
        m_rll = re.match(r'^(XIC|XIO)\(([^)]+)\)\s+OTE\(([^)]+)\);?$', c, flags=re.IGNORECASE)
        if m_rll:
            origem = m_rll.group(2).strip()
            valor = origem if m_rll.group(1).upper() == "XIC" else f"NOT {origem}"
            c = f"{m_rll.group(3).strip()} := {valor};"
            self.relatorio.correcoes_aplicadas.append(f"[ST - Linha {idx}] Sintaxe RLL convertida para atribuicao ST.")
        rotulo = ""
        m_rot = re.match(r'^(\d+(?:\s*(?:,|\.\.)\s*\d+)*\s*:(?!=))\s*(.*)$', c)
        if m_rot:
            if not m_rot.group(2):
                return c
            rotulo = m_rot.group(1) + " "
            c = m_rot.group(2)
        if re.match(r'^(?:ELSE\s+)?(?:IF|ELSIF)\b', c, re.IGNORECASE) or re.match(r'^WHILE\b', c, re.IGNORECASE):
            return rotulo + self._corrigir_cabecalho_st(c, proximo, idx)
        if re.match(r'^UNTIL\b', c, re.IGNORECASE):
            c = re.sub(r';+\s*$', '', c).replace(":=", "=").replace("==", "=")
            return rotulo + c
        if re.match(r'^FOR\b', c, re.IGNORECASE):
            c = re.sub(r';+\s*$', '', c)
            if ":=" not in c:
                c = re.sub(r'^(FOR\s+[A-Za-z_][\w.\[\]]*)\s*=(?!=)', r'\1 :=', c, flags=re.IGNORECASE)
            if re.search(r'\bTO\b', c, re.IGNORECASE) and not re.search(r'\bDO\b', c, re.IGNORECASE):
                c += " DO"
            return rotulo + c
        if re.match(r'^CASE\b', c, re.IGNORECASE):
            c = re.sub(r';+\s*$', '', c)
            if not re.search(r'\bOF\b', c, re.IGNORECASE):
                c += " OF"
            return rotulo + c
        if re.fullmatch(r'(ELSE|REPEAT)\s*;?', c, re.IGNORECASE):
            return rotulo + c.rstrip(";").strip().upper()
        c = c.replace("==", "=")
        if ":=" not in c:
            m_at = re.match(r'^([A-Za-z_][\w.\[\],]*)\s*=\s*(.+)$', c)
            if m_at and m_at.group(1).upper() not in PALAVRAS_RESERVADAS_ST:
                c = f"{m_at.group(1)} := {m_at.group(2)}"
                self.relatorio.correcoes_aplicadas.append(f"[ST - Linha {idx}] '=' corrigido para ':='.")
        if self._precisa_ponto_virgula(c, proximo):
            c = c.rstrip() + ";"
            self.relatorio.correcoes_aplicadas.append(f"[ST - Linha {idx}] Ponto e virgula (;) adicionado.")
        return rotulo + c

    def _corrigir_linhas_st(self, linhas: List[str]) -> List[str]:
        partes = [self._separar_comentario_final(l) for l in linhas]
        codigos = [p[0].strip() for p in partes]
        resultado = []
        for idx, (codigo_linha, coment) in enumerate(partes):
            c = codigo_linha.strip()
            if not c:
                resultado.append(linhas[idx])
                continue
            indent = codigo_linha[:len(codigo_linha) - len(codigo_linha.lstrip())]
            proximo = next((x for x in codigos[idx + 1:] if x), "")
            resultado.append(indent + self._corrigir_linha_st(c, proximo, idx) + coment)
        return resultado

    def _balancear_blocos_st(self, linhas: List[str]) -> List[str]:
        pares = {"IF": "END_IF", "FOR": "END_FOR", "WHILE": "END_WHILE", "CASE": "END_CASE", "REPEAT": "END_REPEAT"}
        fechadores = {v: k for k, v in pares.items()}
        padrao = re.compile(r'\b(END_IF|END_FOR|END_WHILE|END_CASE|END_REPEAT|IF|FOR|WHILE|CASE|REPEAT)\b', re.IGNORECASE)
        pilha: List[str] = []
        resultado: List[str] = []
        for linha in linhas:
            inserir_antes: List[str] = []
            remover: List[Tuple[int, int]] = []
            for m in padrao.finditer(linha):
                tok = m.group(1).upper()
                if tok in pares:
                    pilha.append(tok)
                    continue
                alvo = fechadores[tok]
                if alvo in pilha:
                    while pilha and pilha[-1] != alvo:
                        aberto = pilha.pop()
                        inserir_antes.append(pares[aberto] + ";")
                        self.relatorio.correcoes_aplicadas.append(
                            f"[ST] Bloco '{aberto}' ausente fechado automaticamente com '{pares[aberto]};'."
                        )
                    pilha.pop()
                else:
                    resto = re.match(r'\s*;?', linha[m.end():])
                    remover.append((m.start(), m.end() + (resto.end() if resto else 0)))
                    self.relatorio.correcoes_aplicadas.append(f"[ST] '{tok}' excedente removido.")
            indent = linha[:len(linha) - len(linha.lstrip())]
            for ins in inserir_antes:
                resultado.append(indent + ins)
            for ini, fim in reversed(remover):
                linha = linha[:ini] + linha[fim:]
            if remover and not linha.strip():
                continue
            resultado.append(linha)
        for aberto in reversed(pilha):
            resultado.append(pares[aberto] + ";")
            self.relatorio.correcoes_aplicadas.append(
                f"[ST] Bloco '{aberto}' ausente fechado automaticamente com '{pares[aberto]};'."
            )
        return resultado

    def _tipo_por_nome(self, nome: str) -> str:
        chave = nome.lower()
        if any(p in chave for p in ("val_", "cfg_", "real_", "pct", "percent", "temp", "press", "nivel")):
            return "REAL"
        if any(p in chave for p in ("cnt_", "count", "idx", "step", "passo", "estado")):
            return "DINT"
        return "BOOL"

    def _trocar_token_st(self, m) -> str:
        nome = m.group(1)
        resto = m.group(2)
        texto = m.string
        alto = nome.upper()
        if alto in PALAVRAS_RESERVADAS_ST or alto in TIPOS_DADOS_ROCKWELL:
            return nome + resto
        proximo = texto[m.end():].lstrip()[:1]
        if proximo == "(":
            return nome + resto
        limpa = self._sanitizar_referencia(nome + resto)
        ctx = self._avaliar_contexto(texto, m.start(), m.end())
        tipo, forcar = ctx if ctx else (self._tipo_por_nome(limpa), False)
        self._registrar_referencia(limpa, tipo, "Auto-declarada pelo Healer ST", forcar)
        return limpa

    def _sanitizar_e_registrar_st(self, linhas: List[str]) -> List[str]:
        return [PADRAO_TOKEN_REF.sub(self._trocar_token_st, linha) for linha in linhas]

    def _corrigir_soma_booleana_st(self, linhas: List[str]) -> List[str]:
        resultado = []
        for linha in linhas:
            codigo, coment = self._separar_comentario_final(linha)
            m = re.match(r'^(\s*)([A-Za-z_]\w*)\s*:=\s*\2\s*([+-])\s*([A-Za-z_]\w*)\s*;$', codigo)
            if m:
                info = self.mapa_tags.get(m.group(4).lower())
                alvo = self.mapa_tags.get(m.group(2).lower())
                if info and alvo and info["tipo"] == "BOOL" and alvo["tipo"] in ORDEM_NUMERICA and alvo["tipo"] != "BOOL":
                    indent = m.group(1)
                    resultado.append(f"{indent}IF {m.group(4)} THEN")
                    resultado.append(f"{indent}  {m.group(2)} := {m.group(2)} {m.group(3)} 1;{coment}")
                    resultado.append(f"{indent}END_IF;")
                    self.relatorio.correcoes_aplicadas.append(
                        f"[TIPO] Soma de BOOL '{m.group(4)}' em '{m.group(2)}' convertida para IF ... THEN incremento."
                    )
                    continue
            resultado.append(linha)
        return resultado

    def _proteger_divisoes_st(self, linhas: List[str]) -> List[str]:
        resultado: List[str] = []
        for linha in linhas:
            codigo, coment = self._separar_comentario_final(linha)
            m = re.match(r'^(\s*)([A-Za-z_][\w.\[\]]*)\s*:=\s*(.+);$', codigo)
            if not m or "/" not in m.group(3):
                resultado.append(linha)
                continue
            divisores: List[str] = []
            for d in re.finditer(r'/\s*([A-Za-z_][\w.\[\]]*)(?![\w.\[\]])(?!\s*\()', m.group(3)):
                nome = d.group(1)
                if nome.upper() in PALAVRAS_RESERVADAS_ST or nome in divisores:
                    continue
                divisores.append(nome)
            recentes = " ".join(l for l in resultado[-3:])
            divisores = [
                d for d in divisores
                if not re.search(rf'\b{re.escape(d)}\b\s*(<>|>)\s*0', recentes)
            ]
            if not divisores:
                resultado.append(linha)
                continue
            indent = m.group(1)
            guarda = " AND ".join(f"{d} <> 0" for d in divisores)
            resultado.append(f"{indent}IF {guarda} THEN")
            resultado.append(f"{indent}  {codigo.strip()}{coment}")
            resultado.append(f"{indent}END_IF;")
            self.relatorio.correcoes_aplicadas.append(
                f"[SEGURANCA] Divisao por variavel protegida com 'IF {guarda} THEN'."
            )
        return resultado

    def _proteger_loops_while(self, linhas: List[str]) -> List[str]:
        inicios: List[Tuple[int, int]] = []
        n = len(linhas)
        for i, linha in enumerate(linhas):
            if not re.match(r'^\s*WHILE\b', linha, re.IGNORECASE):
                continue
            prof = 0
            fim = None
            for j in range(i, n):
                prof += len(re.findall(r'\bWHILE\b', linhas[j], re.IGNORECASE))
                prof -= len(re.findall(r'\bEND_WHILE\b', linhas[j], re.IGNORECASE))
                if prof <= 0:
                    fim = j
                    break
            if fim is not None:
                inicios.append((i, fim))
        resultado = list(linhas)
        for i, fim in sorted(inicios, reverse=True):
            cabecalho = linhas[i]
            m_cond = re.match(r'^\s*WHILE\s+(.*?)\s*(?:\bDO\b.*)?$', cabecalho, re.IGNORECASE)
            cond = m_cond.group(1) if m_cond else ""
            corpo = "\n".join(linhas[i + 1:fim])
            refs_cond = {
                t.lower() for t in re.findall(r'[A-Za-z_]\w*', cond)
                if t.upper() not in PALAVRAS_RESERVADAS_ST
            }
            alvos = {
                m.group(1).split(".")[0].split("[")[0].lower()
                for m in re.finditer(r'^\s*([A-Za-z_][\w.\[\]]*)\s*:=', corpo, flags=re.MULTILINE)
            }
            tem_saida = bool(re.search(r'\b(EXIT|RETURN)\b', corpo, re.IGNORECASE))
            if refs_cond & alvos or tem_saida:
                continue
            aux = self._novo_aux("Wd_Count", "DINT", "Contador de seguranca de loop WHILE")
            indent = cabecalho[:len(cabecalho) - len(cabecalho.lstrip())]
            injecao = [
                f"{indent}  {aux} := {aux} + 1;",
                f"{indent}  IF {aux} > 10000 THEN",
                f"{indent}    EXIT;",
                f"{indent}  END_IF;",
            ]
            resultado[i + 1:i + 1] = injecao
            resultado.insert(i, f"{indent}{aux} := 0;")
            self.relatorio.avisos_engenharia.append(
                f"[LOOP] WHILE na linha {i + 1} nao altera a condicao; contador de seguranca '{aux}' injetado para evitar watchdog."
            )
        return resultado

    def _curar_rotina_st(self):
        codigo = str(self.dados.get("codigo_st", "")).strip()
        if not codigo and isinstance(self.dados.get("degraus"), list):
            codigo = "\n".join(str(d.get("codigo", "")) for d in self.dados["degraus"] if isinstance(d, dict))
        if not codigo:
            self.relatorio.erros_fatais.append("Codigo ST vazio.")
            return

        codigo = re.sub(r'^```[A-Za-z]*\s*', '', codigo)
        codigo = re.sub(r'\s*```$', '', codigo)

        codigo, blocos = self._mascarar_st(codigo)
        codigo = self._aplicar_mapa_renomeacao(codigo)
        codigo = self._remover_acentos(codigo)
        codigo = self._substituir_enderecos_fisicos(codigo)
        codigo = self._normalizar_operadores_st(codigo)

        linhas = codigo.splitlines()
        linhas = self._corrigir_linhas_st(linhas)
        linhas = self._balancear_blocos_st(linhas)
        linhas = self._sanitizar_e_registrar_st(linhas)
        linhas = self._corrigir_soma_booleana_st(linhas)
        linhas = self._proteger_divisoes_st(linhas)
        linhas = self._proteger_loops_while(linhas)

        codigo_mascarado = "\n".join(linhas)
        self.texto_codigo_util = codigo_mascarado
        self.dados["codigo_st"] = self._restaurar_st(codigo_mascarado, blocos)

    def _remover_tags_nao_utilizadas(self):
        if self.linguagem == "Ladder (RLL)":
            texto_codigo = " ".join(str(d.get("codigo", "")) for d in self.dados.get("degraus", []))
        else:
            texto_codigo = self.texto_codigo_util or str(self.dados.get("codigo_st", ""))
        remover = []
        for chave, info in self.mapa_tags.items():
            nome_tag = info["nome"]
            if not re.search(rf'(?<![\w.]){re.escape(nome_tag)}(?!\w)', texto_codigo, flags=re.IGNORECASE):
                remover.append(chave)
                self.relatorio.correcoes_aplicadas.append(
                    f"[OTIMIZACAO] Tag nao utilizada '{nome_tag}' removida da tabela XML."
                )
        for chave in remover:
            del self.mapa_tags[chave]


def _valor_padrao_l5k(tipo: str) -> str:
    if tipo in {"TIMER", "COUNTER", "CONTROL"}:
        return "[0,0,0]"
    if tipo == "STRING":
        return "[0,'" + ("$00" * 82) + "']"
    if tipo == "REAL":
        return "0.0"
    return "0"


def _montar_tag_xml(tag: dict) -> str:
    nome = escapar_atributo(tag["nome"])
    tipo = str(tag.get("tipo", "BOOL")).upper()
    if tipo not in TIPOS_DADOS_ROCKWELL:
        tipo = "BOOL"
    desc = escapar_cdata(tag.get("descricao", ""))
    dim = int(tag.get("dimensoes", 0) or 0)
    estrutural = tipo in TIPOS_ESTRUTURAIS
    radix = "Float" if tipo == "REAL" else "Decimal"
    padrao = _valor_padrao_l5k(tipo)

    atributos = f'Name="{nome}" TagType="Base" DataType="{tipo}"'
    if dim:
        atributos += f' Dimensions="{dim}"'
    if not estrutural:
        atributos += f' Radix="{radix}"'
    atributos += ' Constant="false" ExternalAccess="Read/Write"'

    if dim:
        if tipo == "BOOL":
            l5k = "[" + ",".join(["0"] * (dim // 32)) + "]"
        else:
            l5k = "[" + ",".join([padrao] * dim) + "]"
    else:
        l5k = padrao

    blocos = [
        f"        <Tag {atributos}>",
        f"          <Description>{desc}</Description>",
        f'          <Data Format="L5K">{escapar_cdata(l5k)}</Data>',
    ]
    if not estrutural:
        if dim:
            elementos = "\n".join(
                f'              <Element Index="[{i}]" Value="{padrao}"/>' for i in range(dim)
            )
            blocos.append(
                '          <Data Format="Decorated">\n'
                f'            <Array DataType="{tipo}" Dimensions="{dim}" Radix="{radix}">\n'
                f'{elementos}\n'
                '            </Array>\n'
                '          </Data>'
            )
        else:
            blocos.append(
                '          <Data Format="Decorated">\n'
                f'            <DataValue DataType="{tipo}" Radix="{radix}" Value="{padrao}"/>\n'
                '          </Data>'
            )
    blocos.append("        </Tag>")
    return "\n".join(blocos)


def construir_xml_l5x(dados: dict, linguagem: str, versao: str, modo_exportacao: str = "Rotina Individual") -> str:
    nome_rotina = dados.get("nome_rotina", "Rotina_Logix")
    tags = dados.get("tags", [])
    data_export = datetime.now().strftime("%a %b %d %H:%M:%S %Y")

    bloco_tags = "\n".join(_montar_tag_xml(tag) for tag in tags)

    if linguagem == "Ladder (RLL)":
        subtipo = "RLL"
        xml_rungs = []
        for idx, degrau in enumerate(dados.get("degraus", [])):
            coment = escapar_cdata(degrau.get("comentario", ""))
            cod = escapar_cdata(degrau.get("codigo", "NOP();"))
            xml_rungs.append(
                f'              <Rung Number="{idx}" Type="N">\n'
                f'                <Comment>{coment}</Comment>\n'
                f'                <Text>{cod}</Text>\n'
                f'              </Rung>'
            )
        corpo_rotina = "            <RLLContent>\n" + "\n".join(xml_rungs) + "\n            </RLLContent>"
    else:
        subtipo = "ST"
        linhas_st = str(dados.get("codigo_st", "")).strip().splitlines()
        xml_linhas = [
            f'              <Line Number="{idx}">{escapar_cdata(linha)}</Line>' for idx, linha in enumerate(linhas_st)
        ]
        corpo_rotina = "            <STContent>\n" + "\n".join(xml_linhas) + "\n            </STContent>"

    programa_completo = modo_exportacao == "Programa Completo (Com MainRoutine + JSR)"
    nome_attr = escapar_atributo(nome_rotina)
    rotina_main_xml = ""
    if programa_completo:
        target_type = "Program"
        target_name = "MainProgram"
        program_use = 'Use="Target" '
        routine_use = ""
        rotina_main_xml = (
            '          <Routine Name="MainRoutine" Type="RLL">\n'
            '            <RLLContent>\n'
            '              <Rung Number="0" Type="N">\n'
            '                <Comment><![CDATA[Chamada automatica da sub-rotina gerada pelo Studio 5000 Copilot]]></Comment>\n'
            f'                <Text>{escapar_cdata(f"JSR({nome_rotina},0);")}</Text>\n'
            '              </Rung>\n'
            '            </RLLContent>\n'
            '          </Routine>\n'
        )
    else:
        target_type = "Routine"
        target_name = nome_attr
        program_use = 'Use="Context" '
        routine_use = 'Use="Target" '

    subtipo_attr = f' TargetSubType="{subtipo}"' if target_type == "Routine" else ""

    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<RSLogix5000Content SchemaRevision="1.0" SoftwareRevision="{escapar_atributo(versao)}" TargetName="{target_name}" TargetType="{target_type}"{subtipo_attr} ContainsContext="true" ExportDate="{data_export}" ExportOptions="References NoRawData L5KData DecoratedData Context Dependencies ForceProtectedEncoding AllProjDocTrans">
  <Controller Use="Context" Name="Controller_Logix">
    <Tags Use="Context">
{bloco_tags}
    </Tags>
    <Programs Use="Context">
      <Program {program_use}Name="MainProgram" MainRoutineName="MainRoutine">
        <Routines Use="Context">
{rotina_main_xml}          <Routine {routine_use}Name="{nome_attr}" Type="{subtipo}">
{corpo_rotina}
          </Routine>
        </Routines>
      </Program>
    </Programs>
  </Controller>
</RSLogix5000Content>"""