import argparse
import itertools
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


ORDEM_SEVERIDADE = {"ERRO": 0, "AVISO": 1, "INFO": 2}

REGRAS = {
    "1.1": ("ERRO", "DEGRAU SEM INSTRUÇÃO DE SAÍDA"),
    "1.2": ("ERRO", "COMPARAÇÃO OU EXPRESSÃO DENTRO DE XIC/XIO"),
    "1.3": ("ERRO", "COMENTÁRIO INLINE INVÁLIDO NO TEXTO DO DEGRAU"),
    "1.4": ("ERRO", "USO INCORRETO DE COLCHETES OU VÍRGULAS (SÉRIE x PARALELO)"),
    "1.5": ("ERRO", "PONTO E VÍRGULA FINAL AUSENTE"),
    "1.6": ("AVISO", "CONTATO OU CONDIÇÃO DEPOIS DE SAÍDA NO MESMO DEGRAU (SÉRIE)"),
    "2.1": ("ERRO", "PRESET OU ACUMULADOR INVÁLIDO EM TEMPORIZADOR/CONTADOR"),
    "2.2": ("ERRO", "CONTATO APONTANDO PARA A ESTRUTURA TIMER/COUNTER"),
    "2.3": ("ERRO", "ESCRITA BOOLEANA EM TIMER/COUNTER (USE RES)"),
    "2.4": ("AVISO", "TIMER/COUNTER SEM EFEITO (DEAD TIMER)"),
    "3.1": ("ERRO", "DOUBLE COIL"),
    "3.2": ("ERRO", "CONFLITO OTE x OTL/OTU NA MESMA TAG"),
    "3.3": ("ERRO", "LATCH SEM UNLATCH OU UNLATCH SEM LATCH"),
    "3.4": ("ERRO", "CONFLITO DE SCAN / RESET IMEDIATO"),
    "3.5": ("ERRO", "DEADLOCK / DEPENDÊNCIA CIRCULAR MÚTUA"),
    "3.6": ("AVISO", "SAÍDAS DE SENTIDOS OPOSTOS SEM INTERTRAVAMENTO CRUZADO"),
    "4.1": ("AVISO", "INCOMPATIBILIDADE DE TIPOS NUMÉRICOS"),
    "4.2": ("ERRO", "ACESSO INCORRETO A PALAVRA, ARRAY OU MEMBRO"),
    "4.3": ("ERRO", "TAG NÃO DECLARADA OU NOME FORA DO PADRÃO"),
    "5.2": ("INFO", "RAMO DESABILITADO POR AFI()"),
    "5.3": ("INFO", "OSCILADOR CÍCLICO TEMPORIZADO (NORMAL)"),
    "5.4": ("AVISO", "TAG ÓRFÃ"),
    "5.5": ("AVISO", "PISCA SEM OSCILADOR (TEMPORIZADOR NÃO SE REINICIA)"),
    "6.1": ("ERRO", "INSTRUÇÃO OU ARGUMENTOS INVÁLIDOS"),
    "6.2": ("AVISO", "TAG MORTA / BLOQUEIO PERMANENTE"),
    "6.3": ("AVISO", "ESCRITA EM ENTRADA FÍSICA"),
    "6.4": ("ERRO", "COLISÃO DE BLOCO TEMPORIZADOR/CONTADOR"),
    "6.5": ("AVISO", "PRESET ZERO"),
    "6.6": ("ERRO", "ERRO DE SINTAXE ESTRUTURAL"),
    "7.1": ("AVISO", "ÍNDICE DINÂMICO SEM GARANTIA DE LIMITE (OUT-OF-BOUNDS)"),
    "7.2": ("ERRO", "ÍNDICE DINÂMICO FORA DO LIMITE DO ARRAY"),
    "8.1": ("ERRO", "TIPO DO PRIMEIRO ARGUMENTO INCOMPATÍVEL (MOTION/PID)"),
    "8.2": ("ERRO", "AOI COM ARGUMENTOS INCOMPATÍVEIS COM ASSINATURA"),
    "8.3": ("AVISO", "MISTURA INT/REAL EM EXPRESSÃO CPT/CMP"),
    "8.4": ("AVISO", "COMPARAÇÃO DIRETA DE PONTO FLUTUANTE (PRECISÃO)"),
    "9.1": ("AVISO", "PROGRAMA NÃO AGENDADO EM NENHUMA TASK (NUNCA EXECUTA)"),
    "9.2": ("INFO", "ROTINA NÃO AUDITADA (SOMENTE RLL E ST SÃO ANALISADAS)"),
    "9.3": ("INFO", "PROGRAMA, TASK OU MÓDULO DESABILITADO/INIBIDO"),
    "9.4": ("INFO", "EDIÇÃO ONLINE PRESENTE NO ARQUIVO"),
}

PREFIXOS_INTERNOS = ("sts_", "alm_", "out_", "val_", "tmr_", "cnt_")
PREFIXOS_ENTRADA = ("inp_",)
PREFIXOS_PARAMETRO = ("cfg_",)

COMPARACOES = ("EQU", "NEQ", "GRT", "LES", "GEQ", "LEQ")
INVERSAO_COMPARACAO = {
    "EQU": "NEQ", "NEQ": "EQU", "GRT": "LEQ",
    "LEQ": "GRT", "LES": "GEQ", "GEQ": "LES",
}
BLOCOS_TEMPO = ("TON", "TOF", "RTO")
BLOCOS_CONTAGEM = ("CTU", "CTD")
BLOCOS = BLOCOS_TEMPO + BLOCOS_CONTAGEM
ESTRUTURAS_BLOCO = ("TIMER", "COUNTER", "CONTROL")
BITS_STATUS = ("dn", "tt", "en", "cu", "cd", "ov", "un")

LARGURA_BITS = {
    "SINT": 8, "INT": 16, "DINT": 32, "LINT": 64,
    "USINT": 8, "UINT": 16, "UDINT": 32, "ULINT": 64,
}
TIPOS_REAIS = ("REAL", "LREAL")



MOTION_AXIS = frozenset(
    "MSO MSF MAM MAG MAS MAJ MCD MCS MCLM MCCM MAPC MATC MDCC MDF MDO MDR "
    "MGS MGSD MGSP MGSR MASR MAAT MAFR".split()
)
MOTION_GROUP = frozenset("MRP MAR".split())
PID_BLOCKS = frozenset({"PID", "PIDE"})
MOTION_RAW = frozenset("MAW MCS MRHD".split())

TIPOS_MOTION = frozenset({
    "AXIS_CIP_DRIVE", "AXIS_CIP_ENCODER", "AXIS_VIRTUAL", "AXIS_GENERIC",
    "AXIS_SERVO", "AXIS_SERVO_DRIVE", "AXIS_CONSUMED", "MOTION_GROUP",
    "MOTION_CONTROL", "MOTION_AXIS",
})

MOTION_ARIDADE = {
    "MSO": (2, 3), "MSF": (2, 3), "MAM": (3, 5), "MAG": (3, 5),
    "MAS": (3, 5), "MAJ": (3, 5), "MCD": (2, 3), "MCS": (2, 3),
    "MCLM": (3, 6), "MCCM": (3, 5), "MAPC": (3, 5), "MATC": (3, 5),
    "MDCC": (3, 5), "MDF": (2, 3), "MDO": (2, 4), "MDR": (2, 4),
    "MGS": (2, 4), "MGSD": (2, 4), "MGSP": (2, 4), "MGSR": (2, 4),
    "MRP": (2, 3), "MAR": (2, 3),
    "PID": (2, 6), "PIDE": (2, 8),
}


def _membros(texto_bool, texto_dint):
    m = {}
    for nome in texto_dint.split():
        m[nome.lower()] = ("DINT", ())
    for nome in texto_bool.split():
        m[nome.lower()] = ("BOOL", ())
    return m


MEMBROS_NATIVOS = {
    "TIMER": _membros("EN TT DN", "PRE ACC"),
    "COUNTER": _membros("CU CD DN OV UN", "PRE ACC"),
    "CONTROL": _membros("EN EU DN EM ER UL IN FD", "LEN POS"),
}


@dataclass(frozen=True)
class InfoInstrucao:
    tipo: str
    minimo: int
    maximo: Optional[int]
    papeis: str
    resto: str = "A"

    def papel(self, indice):
        return self.papeis[indice] if indice < len(self.papeis) else self.resto


CATALOGO = {}


def _definir(tipo, nomes, minimo, maximo, papeis, resto="A"):
    for nome in nomes.split():
        CATALOGO[nome] = InfoInstrucao(tipo, minimo, maximo, papeis, resto)


_definir("entrada", "XIC XIO", 1, 1, "L")
_definir("entrada", "EQU NEQ GRT LES GEQ LEQ", 2, 2, "LL")
_definir("entrada", "LIM MEQ", 3, 3, "LLL")
_definir("entrada", "CMP", 1, 1, "X")
_definir("entrada", "ONS", 1, 1, "A")
_definir("entrada", "AFI", 0, 0, "")
_definir("saida", "OTE OTL OTU", 1, 1, "E")
_definir("saida", "OSR OSF", 2, 2, "AA")
_definir("saida", "TON TOF RTO CTU CTD", 3, 3, "EPC")
_definir("saida", "RES", 1, 1, "E")
_definir("saida", "MOV", 2, 2, "LE")
_definir("saida", "ADD SUB MUL DIV MOD XPY AND OR XOR", 3, 3, "LLE")
_definir("saida", "NEG ABS SQR SQRT LN LOG SIN COS TAN ASN ACS ATN DEG RAD TRN TOD FRD NOT", 2, 2, "LE")
_definir("saida", "CPT", 2, 2, "EX")
_definir("saida", "CLR", 1, 1, "E")
_definir("saida", "COP CPS FLL", 3, 3, "LEL")
_definir("saida", "MVM SWPB SIZE", 3, 3, "LLE")
_definir("saida", "BTD", 5, 5, "LLELL")
_definir("saida", "SCL", 4, 4, "LLLE")
_definir("saida", "SCP", 6, 6, "LLLLLE")
_definir("saida", "JSR", 1, None, "II", "A")
_definir("saida", "SBR RET", 0, None, "", "A")
_definir("saida", "JMP LBL", 1, 1, "I")
_definir("saida", "NOP", 0, 0, "")
_definir("saida", "GSV", 4, 4, "IIIE")
_definir("saida", "SSV", 4, 4, "IIIL")
_definir("saida", "MSG", 1, 1, "A")
_definir("saida", "EOT TND UID UIE MCR BRK NXT FOR", 0, None, "", "A")

for _nome, (_min, _max) in MOTION_ARIDADE.items():
    CATALOGO[_nome] = InfoInstrucao("saida", _min, _max, "E" + "A" * (_max - 1), "A")


COMPLEXAS = set(
    """FAL FSC AVE SRT STD SQI SQO SQL FFL FFU LFL LFU BSL BSR DDT DTR PID PIDE ALM ALMA ALMD
    D2SD D3SD DEDT DFF HPF LDL2 LDLG LPF NTCH OSFI OSRI PI POSP RLIM SCRV SNEG SOC SRTP TOT UPDN
    MAVE MAXC MINC MMC MSTD FGEN CC IOT SEL ESEL RMPS RTOR RTOT HLL MAS MAH MAJ MAM MAG MCD MCS
    MDF MDO MSF MSO MRP MAR MAAT MAFR MAPC MATC MAW MDR MGS MGSD MGSP MGSR MCCD MCCM MCCP MCLM
    MCSD MCT MCTP MDCC MDW MRAT MRHD MRMT PXRQ PPD GCP IPDF ISC OSRI OSFI""".split()
) | MOTION_AXIS | MOTION_GROUP | PID_BLOCKS

SAIDAS = {n for n, i in CATALOGO.items() if i.tipo == "saida" and n != "NOP"}
RE_SAIDA_NO_TRECHO = re.compile(r"\b(?:" + "|".join(sorted(SAIDAS)) + r")\s*\(")

RE_CHAMADA = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*\(")
RE_LITERAL_NUM = re.compile(r"^[+-]?(?:\d+#[0-9A-Fa-f_]+|\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|\.\d+)$")
RE_PREFIXO_RUNG = re.compile(r"^\s*(?:rung|degrau|linha)?\s*\d+\s*[:.)\-]\s*", re.IGNORECASE)
RE_TAG_SIMPLES = re.compile(r"^[A-Za-z_\\][\w.:\[\]\\]*$")
RE_NOME_PISCA = re.compile(r"pisc|blink|flash", re.IGNORECASE)
PARES_OPOSTOS = (
    ("abre", "fecha"), ("open", "close"), ("avanca", "recua"),
    ("forward", "reverse"), ("fwd", "rev"), ("sobe", "desce"),
    ("horario", "antihorario"), ("direita", "esquerda"),
)


@dataclass
class Achado:
    codigo: str
    severidade: str
    titulo: str
    local: str
    mensagem: str
    sugestao: str = ""
    corrigivel: bool = False

    def como_dict(self):
        return {
            "codigo": self.codigo, "severidade": self.severidade,
            "titulo": self.titulo, "local": self.local,
            "mensagem": self.mensagem, "sugestao": self.sugestao,
            "corrigivel": self.corrigivel,
        }

    def como_texto(self):
        linhas = [
            f"[{self.severidade}][{self.codigo}] {self.titulo}",
            f"    Local: {self.local}",
            f"    {self.mensagem}",
        ]
        if self.sugestao:
            linhas.append(f"    Sugestão: {self.sugestao}")
        if self.corrigivel:
            linhas.append("    Correção automática disponível (--corrigir).")
        return "\n".join(linhas)

    def como_linha(self):
        base = f"[{self.codigo} {self.titulo}] {self.local}: {self.mensagem}"
        if self.sugestao:
            base += f" Sugestão: {self.sugestao}"
        return base


class Relatorio:
    def __init__(self):
        self.itens = []
        self.vistos = set()

    def adicionar(self, codigo, local, mensagem, sugestao="", severidade=None, corrigivel=False):
        if codigo not in REGRAS:
            severidade_padrao, titulo = "AVISO", codigo
        else:
            severidade_padrao, titulo = REGRAS[codigo]
        chave = (codigo, local, mensagem)
        if chave in self.vistos:
            return
        self.vistos.add(chave)
        self.itens.append(
            Achado(codigo, severidade or severidade_padrao, titulo, local, mensagem, sugestao, corrigivel)
        )

    def ordenados(self):
        return sorted(self.itens, key=lambda a: (ORDEM_SEVERIDADE[a.severidade], a.codigo, a.local))

    def contagem(self):
        total = {s: 0 for s in ORDEM_SEVERIDADE}
        for item in self.itens:
            total[item.severidade] += 1
        return total


VERDADEIRO = ("T",)


def conjuncao(a, b):
    if a == VERDADEIRO:
        return b
    if b == VERDADEIRO:
        return a
    filhos = []
    for x in (a, b):
        if x[0] == "E":
            filhos.extend(x[1])
        else:
            filhos.append(x)
    return ("E", tuple(dict.fromkeys(filhos)))


def disjuncao(lista):
    itens = []
    for x in lista:
        if x == VERDADEIRO:
            return VERDADEIRO
        if x[0] == "O":
            itens.extend(x[1])
        else:
            itens.append(x)
    unicos = list(dict.fromkeys(itens))
    if not unicos:
        return VERDADEIRO
    if len(unicos) == 1:
        return unicos[0]
    return ("O", tuple(unicos))


def atomos(cond):
    if cond[0] == "L":
        return [cond]
    if cond[0] in ("E", "O"):
        saida = []
        for filho in cond[1]:
            saida.extend(atomos(filho))
        return saida
    return []


def variaveis(cond):
    return {a[1] for a in atomos(cond)}


def avaliar(cond, valores):
    tipo = cond[0]
    if tipo == "T":
        return True
    if tipo == "L":
        return valores[cond[1]] == cond[2]
    if tipo == "E":
        return all(avaliar(f, valores) for f in cond[1])
    return any(avaliar(f, valores) for f in cond[1])


def implica(a, b, limite=14):
    nomes = sorted(variaveis(a) | variaveis(b))
    if len(nomes) > limite:
        return None
    for combinacao in itertools.product((False, True), repeat=len(nomes)):
        valores = dict(zip(nomes, combinacao))
        if avaliar(a, valores) and not avaliar(b, valores):
            return False
    return True


def satisfativel(a, limite=14):
    nomes = sorted(variaveis(a))
    if len(nomes) > limite:
        return True
    for combinacao in itertools.product((False, True), repeat=len(nomes)):
        if avaliar(a, dict(zip(nomes, combinacao))):
            return True
    return False


def variaveis_raiz(auditor, cond):
    return {auditor.raiz_da_chave(v) for v in variaveis(cond)}


def formatar_lista(itens, limite=6):
    unicos = list(dict.fromkeys(itens))
    if len(unicos) <= limite:
        return ", ".join(unicos)
    return ", ".join(unicos[:limite]) + f" (+{len(unicos) - limite})"



@dataclass
class NoInstrucao:
    nome: str
    args: list
    pos: int = 0


@dataclass
class NoRamo:
    pernas: list
    pos: int = 0


def percorrer(seq):
    for no in seq:
        if isinstance(no, NoInstrucao):
            yield no
        else:
            for perna in no.pernas:
                yield from percorrer(perna)


def remover_comentarios(texto):
    saida, comentarios = [], []
    i, n = 0, len(texto)
    em_texto = False
    while i < n:
        c = texto[i]
        if em_texto:
            saida.append(c)
            if c == "'":
                em_texto = False
            i += 1
            continue
        if c == "'":
            em_texto = True
            saida.append(c); i += 1; continue
        if texto.startswith("//", i):
            fim = texto.find("\n", i)
            if fim == -1:
                fim = n
            comentarios.append((texto.count("\n", 0, i) + 1, texto[i + 2:fim].strip()))
            i = fim
            continue
        if texto.startswith("/*", i):
            fim = texto.find("*/", i + 2)
            if fim == -1:
                comentarios.append((texto.count("\n", 0, i) + 1, texto[i + 2:].strip()))
                i = n
            else:
                comentarios.append((texto.count("\n", 0, i) + 1, texto[i + 2:fim].strip()))
                saida.append(" ")
                i = fim + 2
            continue
        saida.append(c); i += 1
    return "".join(saida), [(linha, c) for linha, c in comentarios if c]


def remover_comentarios_st(texto):
    saida, i, n, em_texto = [], 0, len(texto), False
    while i < n:
        c = texto[i]
        if em_texto:
            saida.append(c)
            if c == "'":
                em_texto = False
            i += 1; continue
        if c == "'":
            em_texto = True; saida.append(c); i += 1; continue
        if texto.startswith("//", i):
            fim = texto.find("\n", i)
            i = n if fim == -1 else fim; continue
        if texto.startswith("/*", i):
            fim = texto.find("*/", i + 2)
            i = n if fim == -1 else fim + 2; saida.append(" "); continue
        if texto.startswith("(*", i):
            fim = texto.find("*)", i + 2)
            i = n if fim == -1 else fim + 2; saida.append(" "); continue
        saida.append(c); i += 1
    return "".join(saida)


class AnalisadorSintatico:
    def __init__(self, texto):
        self.t, self.n, self.i = texto, len(texto), 0
        self.problemas = []

    def pular(self):
        while self.i < self.n and self.t[self.i].isspace():
            self.i += 1

    def analisar(self):
        return self.sequencia(False)

    def sequencia(self, dentro_de_ramo):
        itens = []
        while True:
            self.pular()
            if self.i >= self.n:
                break
            c = self.t[self.i]
            if c == "[":
                itens.append(self.ramo())
            elif c in ",]":
                if dentro_de_ramo:
                    break
                if c == ",":
                    self.problemas.append(("1.4", "Vírgula fora de ramo paralelo.", self.i))
                else:
                    self.problemas.append(("6.6", "Colchete ']' sem '[' correspondente.", self.i))
                self.i += 1
            elif c in "();":
                self.problemas.append(("6.6", f"Caractere inesperado '{c}' na posição {self.i}.", self.i))
                self.i += 1
            else:
                no = self.instrucao()
                if no is not None:
                    itens.append(no)
        return itens

    def ramo(self):
        inicio = self.i
        self.i += 1
        pernas = []
        fechado = False
        while True:
            pernas.append(self.sequencia(True))
            if self.i >= self.n:
                break
            c = self.t[self.i]; self.i += 1
            if c == "]":
                fechado = True; break
        if not fechado:
            self.problemas.append(("6.6", "Colchete '[' não fechado.", inicio))
        preenchidas = [p for p in pernas if p]
        if not preenchidas:
            self.problemas.append(("6.6", "Ramo paralelo vazio.", inicio))
        elif len(pernas) == 1:
            self.problemas.append(("1.4", "Colchetes sem ramo paralelo.", inicio))
        return NoRamo(pernas, inicio)

    def instrucao(self):
        inicio = self.i
        while self.i < self.n and not (self.t[self.i].isspace() or self.t[self.i] in "()[],;"):
            self.i += 1
        nome = self.t[inicio:self.i]
        self.pular()
        if self.i < self.n and self.t[self.i] == "(":
            return NoInstrucao(nome, self.argumentos(), inicio)
        self.problemas.append(("6.6", f"'{nome}' aparece sem parênteses de argumentos.", inicio))
        return None

    def argumentos(self):
        self.i += 1
        profundidade, colchetes = 1, 0
        atual, args = [], []
        em_texto, fechado = False, False
        while self.i < self.n:
            c = self.t[self.i]; self.i += 1
            if em_texto:
                atual.append(c)
                if c == "'":
                    em_texto = False
                continue
            if c == "'":
                em_texto = True; atual.append(c)
            elif c == "(":
                profundidade += 1; atual.append(c)
            elif c == ")":
                profundidade -= 1
                if profundidade == 0:
                    fechado = True; break
                atual.append(c)
            elif c == "[":
                colchetes += 1; atual.append(c)
            elif c == "]":
                colchetes -= 1; atual.append(c)
            elif c == "," and profundidade == 1 and colchetes <= 0:
                args.append("".join(atual).strip()); atual = []
            else:
                atual.append(c)
        if not fechado:
            self.problemas.append(("6.6", "Parêntese '(' não fechado.", self.i))
        ultimo = "".join(atual).strip()
        if args or ultimo:
            args.append(ultimo)
        return args


def interpretar_texto_degrau(texto):
    limpo, comentarios = remover_comentarios(texto)
    limpo = limpo.strip()
    tem_pv = limpo.endswith(";")
    corpo = limpo[:-1] if tem_pv else limpo
    analisador = AnalisadorSintatico(corpo)
    seq = analisador.analisar()
    return seq, analisador.problemas, [c for _, c in comentarios], tem_pv


def analisar_chamada(texto):
    analisador = AnalisadorSintatico(texto.strip())
    seq = analisador.analisar()
    if len(seq) == 1 and isinstance(seq[0], NoInstrucao) and not analisador.problemas:
        return seq[0]
    return None


def serializar_sequencia(seq):
    partes = []
    for no in seq:
        if isinstance(no, NoInstrucao):
            partes.append(f"{no.nome}({','.join(no.args)})")
        else:
            partes.append("[" + " ,".join(serializar_sequencia(p) for p in no.pernas) + " ]")
    return "".join(partes)


def serializar_degrau(seq):
    return serializar_sequencia(seq) + ";"


def podar_afi(seq):
    removidos = []

    def podar(sequencia):
        resultado = []
        for no in sequencia:
            if isinstance(no, NoInstrucao):
                if no.nome.upper() == "AFI":
                    removidos.append(sequencia)
                    return None
                resultado.append(no)
            else:
                ativas = []
                for perna in no.pernas:
                    podada = podar(perna)
                    if podada is not None:
                        ativas.append(podada)
                if not ativas:
                    return None
                if len(ativas) == 1:
                    resultado.extend(ativas[0])
                else:
                    resultado.append(NoRamo(ativas, no.pos))
        return resultado

    ativa = podar(seq)
    return ativa, removidos


def separar_degraus(texto):
    degraus = []
    buffer = []
    paren, colch = 0, 0
    ultima_topo, nome_pendente = "", ""
    inicio_ramo = 0
    em_texto = False
    n = len(texto); i = 0

    def fechar(com_pv):
        corpo = "".join(buffer).strip()
        if corpo:
            degraus.append((corpo, com_pv))

    while i < n:
        c = texto[i]
        if em_texto:
            buffer.append(c)
            if c == "'":
                em_texto = False
            i += 1; continue
        if c == "'":
            em_texto = True; buffer.append(c); i += 1; continue
        if c == "(":
            if paren == 0 and colch == 0:
                m = re.search(r"([A-Za-z_][A-Za-z0-9_]*)\s*$", "".join(buffer))
                nome_pendente = m.group(1).upper() if m else ""
            paren += 1
        elif c == ")":
            paren = max(paren - 1, 0)
            if paren == 0 and colch == 0:
                ultima_topo = nome_pendente
        elif c == "[" and paren == 0:
            if colch == 0:
                inicio_ramo = len(buffer)
            colch += 1
        elif c == "]" and paren == 0:
            colch = max(colch - 1, 0)
            if colch == 0:
                trecho = "".join(buffer[inicio_ramo:])
                ultima_topo = "RAMO" if RE_SAIDA_NO_TRECHO.search(trecho) else ""
        elif c == ";" and paren == 0 and colch == 0:
            fechar(True); buffer = []; ultima_topo = ""; i += 1; continue
        elif c == "\n" and paren == 0 and colch == 0:
            if ultima_topo and (ultima_topo == "RAMO" or ultima_topo in SAIDAS):
                resto = texto[i + 1:].lstrip()
                if resto and resto[0] not in ",];":
                    fechar(False); buffer = []; ultima_topo = ""; i += 1; continue
        buffer.append(" " if c == "\n" else c)
        i += 1
    fechar(False)
    return degraus


def sem_indices(texto):
    saida, profundidade = [], 0
    for c in texto:
        if c == "[":
            if profundidade == 0:
                saida.append(c)
            profundidade += 1
        elif c == "]":
            profundidade = max(profundidade - 1, 0)
            if profundidade == 0:
                saida.append(c)
        elif profundidade == 0:
            saida.append(c)
    return "".join(saida)


def dividir_topo(texto):
    partes, atual = [], []
    parenteses, colchetes = 0, 0
    for ch in texto:
        if ch == "(":
            parenteses += 1
        elif ch == ")":
            parenteses -= 1
        elif ch == "[":
            colchetes += 1
        elif ch == "]":
            colchetes -= 1
        if ch == "," and parenteses == 0 and colchetes == 0:
            partes.append("".join(atual).strip()); atual = []
        else:
            atual.append(ch)
    partes.append("".join(atual).strip())
    return partes


def eh_literal(texto):
    t = texto.strip()
    if not t or t == "?":
        return True
    if t.upper() in ("TRUE", "FALSE"):
        return True
    if t.startswith("'") and t.endswith("'") and len(t) >= 2:
        return True
    return bool(RE_LITERAL_NUM.match(t))


def literal_real(texto):
    t = texto.strip()
    if "#" in t:
        return False
    return bool(re.search(r"[.eE]", t))


def tem_operador(texto):
    base = sem_indices(texto)
    if re.search(r"[<>=!+\-*/&|]", base):
        return True
    return bool(re.search(r"\s(?:AND|OR|XOR|NOT|MOD)\s", base, re.IGNORECASE))


def extrair_tag_base(expressao):
    return re.split(r"[\.\[]", expressao.strip())[0].strip()



@dataclass
class Decomposicao:
    raiz: str = ""
    acessos: list = field(default_factory=list)
    prefixo_programa: str = ""
    resto: str = ""
    valido: bool = True
    erro: str = ""


def decompor_operando(texto):
    dec = Decomposicao()
    t = re.sub(r"\s+", "", texto)
    if t.startswith("\\"):
        m = re.match(r"^\\([^.\[\]]+)\.(.+)$", t)
        if not m:
            dec.valido = False
            dec.erro = "referência de programa mal formada"
            return dec
        dec.prefixo_programa = m.group(1)
        t = m.group(2)
    m = re.match(r"^[^.\[\]]+", t)
    if not m:
        dec.valido = False
        dec.erro = "operando sem nome de tag"
        return dec
    dec.raiz = m.group(0)
    dec.resto = t[m.end():]
    resto = dec.resto
    while resto:
        if resto[0] == ".":
            m = re.match(r"^\.([^.\[\]]+)", resto)
            if not m:
                dec.valido = False
                dec.erro = "membro vazio após '.'"
                return dec
            nome = m.group(1)
            dec.acessos.append(("bit", int(nome)) if nome.isdigit() else ("mem", nome))
            resto = resto[m.end():]
        elif resto[0] == "[":
            profundidade, fim = 0, -1
            for posicao, ch in enumerate(resto):
                if ch == "[":
                    profundidade += 1
                elif ch == "]":
                    profundidade -= 1
                    if profundidade == 0:
                        fim = posicao; break
            if fim == -1:
                dec.valido = False
                dec.erro = "colchete de índice não fechado"
                return dec
            dec.acessos.append(("idx", dividir_topo(resto[1:fim])))
            resto = resto[fim + 1:]
        else:
            dec.valido = False
            dec.erro = f"caractere inesperado '{resto[0]}' no operando"
            return dec
    return dec


@dataclass
class Operando:
    original: str
    texto: str
    raiz: str
    escopo: str
    acessos: list
    valido: bool = True
    erro: str = ""
    raiz_original: str = ""
    escopo_original: str = ""

    @property
    def chave(self):
        return f"{self.escopo}::{self.texto.lower()}"

    @property
    def chave_raiz(self):
        return f"{self.escopo}::{self.raiz.lower()}"

    @property
    def chave_raiz_original(self):
        return f"{self.escopo_original}::{self.raiz_original.lower()}"


@dataclass
class InfoTag:
    nome: str
    tipo: str = ""
    dimensoes: tuple = ()
    escopo: str = "controller"
    alias: str = ""
    tag_type: str = "Base"
    descricao: str = ""
    externo: bool = False
    pre: Optional[int] = None


@dataclass
class ResultadoTipo:
    tipo: Optional[str]
    dims: tuple = ()
    erro: str = ""
    pai: Optional[str] = None


def categoria(tipo):
    if tipo is None:
        return "UNK"
    maiusculo = tipo.upper()
    if maiusculo in LARGURA_BITS:
        return "INT"
    if maiusculo in TIPOS_REAIS:
        return "FLOAT"
    if maiusculo == "BOOL":
        return "BOOL"
    return "OUT"


def normalizar_tipo(tipo):
    maiusculo = tipo.upper()
    if (maiusculo in MEMBROS_NATIVOS or maiusculo in LARGURA_BITS
            or maiusculo in TIPOS_REAIS or maiusculo in ("BOOL", "STRING")):
        return maiusculo
    return tipo



class ContextoTags:
    def __init__(self):
        self.simbolos = defaultdict(dict)
        self.tipos = {}
        self.aois = {}
        self.aoi_parametros = {}
        self.inferidos = {}
        self.confiavel = False
        self.declaracoes = False

    def adicionar(self, info):
        self.simbolos[info.escopo][info.nome.lower()] = info
        self.declaracoes = True

    def resolver_escopo(self, raiz_minuscula, escopo, prefixo=""):
        if prefixo:
            return prefixo
        if raiz_minuscula in self.simbolos.get(escopo, {}):
            return escopo
        return "controller"

    def operando(self, texto, escopo, expandir=True):
        """Expande aliases sem limite fixo de profundidade.

        A profundidade fixa em 6 foi substituída por
        detecção de ciclos via conjunto `visitados`; isso permite
        resolver cadeias longas de alias legítimas, mas interrompe
        imediatamente loops de alias.
        """
        dec = decompor_operando(texto)
        if not dec.valido:
            limpo = re.sub(r"\s+", "", texto)
            return Operando(texto.strip(), limpo, limpo, escopo, [], False, dec.erro, limpo, escopo)
        esc = self.resolver_escopo(dec.raiz.lower(), escopo, dec.prefixo_programa)
        raiz, resto, acessos = dec.raiz, dec.resto, dec.acessos
        raiz_original, escopo_original = raiz, esc
        visitados = set()
        while expandir:
            info = self.simbolos.get(esc, {}).get(raiz.lower())
            if not info or not info.alias:
                break
            chave_alias = (esc, raiz.lower())
            if chave_alias in visitados:
                break
            visitados.add(chave_alias)
            novo = decompor_operando(info.alias + resto)
            if not novo.valido:
                break
            esc = self.resolver_escopo(novo.raiz.lower(), esc, novo.prefixo_programa)
            raiz, resto, acessos = novo.raiz, novo.resto, novo.acessos
        return Operando(
            texto.strip(), raiz + resto, raiz, esc, acessos, True, "", raiz_original, escopo_original
        )

    def membros(self, tipo, caminho=None):
        """Retorna os membros diretos de `tipo` ou, se `caminho` for
        fornecido, navega recursivamente pela UDT aninhada."""
        atual = normalizar_tipo(tipo)
        atual_dims = ()
        for nome_membro in (caminho or ()):
            if atual_dims:
                return None
            diretos = self._membros_diretos(atual)
            if diretos is None:
                return None
            encontrado = diretos.get(nome_membro.lower())
            if encontrado is None:
                return None
            atual = normalizar_tipo(encontrado[0])
            atual_dims = encontrado[1]
        return self._membros_diretos(atual)

    def _membros_diretos(self, tipo):
        nativo = MEMBROS_NATIVOS.get(tipo.upper())
        if nativo is not None:
            return nativo
        return self.tipos.get(tipo.lower())

    def resolver_tipo(self, op):
        """Resolve o tipo do operando navegando recursivamente por UDTs.

        A travessia agora é protegida contra referências
        circulares dentro da própria UDT: se o mesmo par (tipo, membro)
        for revisitado, a resolução é interrompida com erro descritivo.
        """
        if not op.valido:
            return ResultadoTipo(None)
        info = self.simbolos.get(op.escopo, {}).get(op.raiz.lower())
        if info and info.tipo:
            tipo = normalizar_tipo(info.tipo)
            dims = info.dimensoes
        else:
            tipo = self.inferidos.get(op.chave_raiz)
            dims = ()
            if not tipo:
                return ResultadoTipo(None)
        pai = None
        visitados = set()
        for acesso in op.acessos:
            pai = tipo
            if acesso[0] == "idx":
                if not dims:
                    return ResultadoTipo(None, (), f"índice aplicado a '{op.raiz}', que não é array")
                quantidade = len(acesso[1])
                if quantidade > len(dims):
                    return ResultadoTipo(
                        None, (),
                        f"'{op.raiz}' tem {len(dims)} dimensão(ões), mas foram usados {quantidade} índices",
                    )
                dims = dims[quantidade:]
            elif acesso[0] == "mem":
                if dims:
                    return ResultadoTipo(
                        None, (), f"membro '{acesso[1]}' acessado em array sem índice"
                    )
                chave_circular = (str(tipo).lower(), acesso[1].lower())
                if chave_circular in visitados:
                    return ResultadoTipo(
                        None, (),
                        f"referência circular detectada ao resolver {tipo}.{acesso[1]}",
                    )
                visitados.add(chave_circular)
                membros = self._membros_diretos(tipo)
                if membros is None:
                    return ResultadoTipo(None)
                encontrado = membros.get(acesso[1].lower())
                if encontrado is None:
                    return ResultadoTipo(
                        None, (), f"membro '{acesso[1]}' não existe no tipo {tipo}"
                    )
                tipo = normalizar_tipo(encontrado[0])
                dims = encontrado[1]
            else:
                if dims:
                    return ResultadoTipo(
                        None, (), f"acesso ao bit {acesso[1]} em array sem índice"
                    )
                tipo_maiusculo = tipo.upper()
                if tipo_maiusculo in LARGURA_BITS:
                    if acesso[1] >= LARGURA_BITS[tipo_maiusculo]:
                        return ResultadoTipo(
                            None, (),
                            f"bit {acesso[1]} fora da faixa de {tipo_maiusculo} "
                            f"(0 a {LARGURA_BITS[tipo_maiusculo] - 1})",
                        )
                elif (tipo_maiusculo in TIPOS_REAIS
                      or tipo_maiusculo in MEMBROS_NATIVOS
                      or tipo_maiusculo == "BOOL"):
                    return ResultadoTipo(
                        None, (), f"acesso a bit em tipo {tipo_maiusculo}, que não é inteiro"
                    )
                else:
                    return ResultadoTipo(None)
                tipo = "BOOL"; dims = ()
        return ResultadoTipo(tipo, dims, "", pai)



@dataclass
class Degrau:
    programa: str
    rotina: str
    numero: str
    escopo: str
    texto: str
    comentario: str
    elemento: Optional[ET.Element]
    indice: int
    seq: list = field(default_factory=list)
    problemas: list = field(default_factory=list)
    comentarios_inline: list = field(default_factory=list)
    tem_pv: bool = True
    seq_ativa: Optional[list] = None
    removidos: list = field(default_factory=list)
    vazio: bool = False

    @property
    def ref(self):
        return f"{self.programa}/{self.rotina}:Rung {self.numero}"


@dataclass
class LocalST:
    programa: str
    rotina: str
    escopo: str
    indice: int = -1

    @property
    def ref(self):
        return f"{self.programa}/{self.rotina}:ST"


@dataclass
class UnidadeRotina:
    programa: str
    nome: str
    tipo: str
    escopo: str
    degraus: list = field(default_factory=list)
    codigo_st: str = ""
    elemento: Optional[ET.Element] = None
    extra: dict = field(default_factory=dict)


@dataclass
class Projeto:
    contexto: ContextoTags
    rotinas: list
    cabecalho: dict
    raiz: Optional[ET.Element] = None
    comentarios_texto: list = field(default_factory=list)
    modo_texto: bool = False
    modulos: list = field(default_factory=list)
    tarefas: list = field(default_factory=list)
    programas: list = field(default_factory=list)
    programas_especiais: set = field(default_factory=set)



def ler_preset(tag):
    for membro in tag.iter("DataValueMember"):
        if membro.attrib.get("Name") == "PRE":
            try:
                return int(membro.attrib.get("Value", ""))
            except ValueError:
                return None
    for dados in tag.findall("Data"):
        texto = (dados.text or "").strip()
        m = re.match(r"^\[\s*-?\d+\s*,\s*(-?\d+)\s*,\s*-?\d+\s*\]$", texto)
        if m:
            return int(m.group(1))
    return None


def registrar_tags(ctx, escopo, tags):
    for tag in tags:
        nome = tag.attrib.get("Name")
        if not nome:
            continue
        tag_type = tag.attrib.get("TagType", "Base")
        dims = tuple(
            d for d in (int(x) for x in re.findall(r"\d+", tag.attrib.get("Dimensions", ""))) if d > 0
        )
        ctx.adicionar(InfoTag(
            nome=nome,
            tipo=tag.attrib.get("DataType", ""),
            dimensoes=dims,
            escopo=escopo,
            alias=tag.attrib.get("AliasFor", ""),
            tag_type=tag_type,
            descricao=(tag.findtext("Description") or "").strip(),
            externo=(tag_type == "Consumed"),
            pre=None if dims else ler_preset(tag),
        ))


def registrar_parametros(ctx, escopo, parametros, aoi=False):
    coletados = []
    for param in parametros:
        nome = param.attrib.get("Name")
        if not nome:
            continue
        uso = param.attrib.get("Usage", "")
        dims = tuple(
            d for d in (int(x) for x in re.findall(r"\d+", param.attrib.get("Dimensions", ""))) if d > 0
        )
        externo = True if not aoi else uso in ("Input", "InOut")
        info = InfoTag(
            nome=nome,
            tipo=param.attrib.get("DataType", ""),
            dimensoes=dims,
            escopo=escopo,
            tag_type="Parameter",
            descricao=(param.findtext("Description") or "").strip(),
            externo=externo,
        )
        ctx.adicionar(info)
        coletados.append(info)
    return coletados


def registrar_tipo_usuario(ctx, tipo_elem):
    nome = tipo_elem.attrib.get("Name")
    if not nome:
        return
    membros = {}
    for membro in tipo_elem.findall("Members/Member"):
        if membro.attrib.get("Hidden", "false").lower() == "true":
            continue
        dims = tuple(
            d for d in (int(x) for x in re.findall(r"\d+", membro.attrib.get("Dimension", ""))) if d > 0
        )
        membros[membro.attrib.get("Name", "").lower()] = (membro.attrib.get("DataType", ""), dims)
    ctx.tipos[nome.lower()] = membros


RAIZ_L5X = "RSLogix5000Content"


class ErroL5X(ValueError):
    """Arquivo ausente, XML corrompido ou que não é um L5X."""


def ler_l5x(caminho):
    """Lê e valida um .L5X. Remove namespaces das tags para o resto do parser funcionar igual."""
    caminho = Path(caminho)
    if not caminho.exists():
        raise ErroL5X(f"Arquivo não encontrado: {caminho}")
    try:
        root = ET.parse(caminho).getroot()
    except ET.ParseError as e:
        raise ErroL5X(f"XML inválido ou corrompido ({e}).") from e
    for elemento in root.iter():
        if isinstance(elemento.tag, str) and "}" in elemento.tag:
            elemento.tag = elemento.tag.split("}", 1)[1]
    if root.tag != RAIZ_L5X:
        raise ErroL5X(
            f"Não é um arquivo L5X: o elemento raiz é '{root.tag}', esperado '{RAIZ_L5X}'."
        )
    return root


def info_controlador(controlador):
    revisao = ".".join(
        x for x in (controlador.attrib.get("MajorRev", ""), controlador.attrib.get("MinorRev", "")) if x
    )
    return {
        "controlador": controlador.attrib.get("Name", ""),
        "processador": controlador.attrib.get("ProcessorType", ""),
        "firmware": revisao,
        "descricao_controlador": (controlador.findtext("Description") or "").strip().replace("\n", " "),
    }


def ler_tarefas(controlador):
    tarefas = []
    for tarefa in controlador.findall("Tasks/Task"):
        tarefas.append({
            "nome": tarefa.attrib.get("Name", ""),
            "tipo": tarefa.attrib.get("Type", ""),
            "taxa": tarefa.attrib.get("Rate", ""),
            "prioridade": tarefa.attrib.get("Priority", ""),
            "watchdog": tarefa.attrib.get("Watchdog", ""),
            "inibida": tarefa.attrib.get("InhibitTask", "false").lower() == "true",
            "programas": [
                p.attrib.get("Name", "") for p in tarefa.findall("ScheduledPrograms/ScheduledProgram")
                if p.attrib.get("Name")
            ],
        })
    return tarefas


def ler_modulos(controlador):
    modulos = []
    for modulo in controlador.findall("Modules/Module"):
        modulos.append({
            "nome": modulo.attrib.get("Name", ""),
            "catalogo": modulo.attrib.get("CatalogNumber", ""),
            "pai": modulo.attrib.get("ParentModule", ""),
            "porta": modulo.attrib.get("ParentModPortId", ""),
            "inibido": modulo.attrib.get("Inhibited", "false").lower() == "true",
        })
    return modulos


def resumir_rotina_grafica(rot, tipo):
    """Contagem aproximada de FBD/SFC, linguagens que o auditor não analisa."""
    if tipo == "FBD":
        folhas = rot.findall("FBDContent/Sheet")
        blocos = sum(1 for f in folhas for c in f if c.tag in ("Block", "AddOnInstruction"))
        fios = sum(1 for f in folhas for c in f if c.tag == "Wire")
        return f"{len(folhas)} folha(s), {blocos} bloco(s), {fios} fio(s)"
    if tipo == "SFC":
        sfc = rot.find("SFCContent")
        if sfc is None:
            return ""
        return (f"{len(sfc.findall('Step'))} step(s), {len(sfc.findall('Transition'))} transição(ões), "
                f"{len(list(sfc.iter('Action')))} ação(ões)")
    return ""


def escolher_conteudo_st(blocos):
    """Com edições online há vários <STContent>; usa a versão original e informa as demais."""
    if not blocos:
        return [], []
    preferidos = [b for b in blocos if b.attrib.get("OnlineEditType", "") in ("", "Original")]
    escolhido = preferidos[0] if preferidos else blocos[0]
    ignoradas = [b.attrib.get("OnlineEditType", "") or "sem tipo" for b in blocos if b is not escolhido]
    return escolhido.findall("Line"), ignoradas


def montar_rotina(programa, escopo, rot):
    nome = rot.attrib.get("Name", "Rotina")
    tipo = rot.attrib.get("Type", "")
    unidade = UnidadeRotina(programa, nome, tipo, escopo, [], "", rot)
    if tipo == "RLL":
        rungs = rot.findall("RLLContent/Rung")
        for indice, rung in enumerate(rungs):
            unidade.degraus.append(Degrau(
                programa=programa, rotina=nome,
                numero=rung.attrib.get("Number", str(indice)),
                escopo=escopo,
                texto=(rung.findtext("Text") or "").strip(),
                comentario=(rung.findtext("Comment") or "").strip(),
                elemento=rung, indice=indice,
            ))
        tipos_edicao = sorted({r.attrib["OnlineEditType"] for r in rungs if r.attrib.get("OnlineEditType")})
        if tipos_edicao:
            unidade.extra["rungs_edicao_online"] = tipos_edicao
    elif tipo == "ST":
        linhas, ignoradas = escolher_conteudo_st(rot.findall("STContent"))
        unidade.codigo_st = "\n".join((linha.text or "") for linha in linhas)
        if ignoradas:
            unidade.extra["st_edicoes_ignoradas"] = ignoradas
    else:
        unidade.extra["resumo"] = resumir_rotina_grafica(rot, tipo)
    return unidade


def carregar_projeto(root):
    ctx = ContextoTags()
    cabecalho = {
        "versao": root.attrib.get("SoftwareRevision", "Desconhecida"),
        "tipo_alvo": root.attrib.get("TargetType", "Desconhecido"),
        "nome_alvo": root.attrib.get("TargetName", "Desconhecido"),
    }
    ctx.confiavel = cabecalho["tipo_alvo"] == "Controller"
    controlador = root.find("Controller")
    if controlador is None:
        controlador = root
    else:
        cabecalho.update(info_controlador(controlador))

    for tipo_elem in controlador.iter("DataType"):
        registrar_tipo_usuario(ctx, tipo_elem)

    tags_ctrl = controlador.find("Tags")
    if tags_ctrl is not None:
        registrar_tags(ctx, "controller", tags_ctrl.findall("Tag"))

    rotinas = []
    programas = []
    for programa in controlador.iter("Program"):
        nome = programa.attrib.get("Name", "Programa")
        programas.append({
            "nome": nome,
            "desabilitado": programa.attrib.get("Disabled", "false").lower() == "true",
            "pai": programa.attrib.get("Parent", ""),
        })
        registrar_tags(ctx, nome, programa.findall("Tags/Tag"))
        registrar_parametros(ctx, nome, programa.findall("Parameters/Parameter"))
        for rot in programa.findall("Routines/Routine"):
            rotinas.append(montar_rotina(nome, nome, rot))

    for aoi in controlador.iter("AddOnInstructionDefinition"):
        nome_aoi = aoi.attrib.get("Name")
        if not nome_aoi:
            continue
        escopo = f"AOI:{nome_aoi}"
        ctx.aois[nome_aoi.upper()] = True
        parametros = aoi.findall("Parameters/Parameter")
        coletados = registrar_parametros(ctx, escopo, parametros, aoi=True)
        ctx.aoi_parametros[nome_aoi.upper()] = [
            p for p in coletados if p.nome.lower() not in ("enablein", "enableout")
        ]
        registrar_tags(ctx, escopo, aoi.findall("LocalTags/LocalTag"))
        for implicito in ("EnableIn", "EnableOut"):
            if implicito.lower() not in ctx.simbolos[escopo]:
                ctx.adicionar(InfoTag(implicito, "BOOL", (), escopo, tag_type="Parameter", externo=True))
        membros = {}
        for param in parametros:
            dims = tuple(
                d for d in (int(x) for x in re.findall(r"\d+", param.attrib.get("Dimensions", ""))) if d > 0
            )
            membros[param.attrib.get("Name", "").lower()] = (param.attrib.get("DataType", ""), dims)
        membros["enablein"] = ("BOOL", ())
        membros["enableout"] = ("BOOL", ())
        ctx.tipos[nome_aoi.lower()] = membros
        for rot in aoi.findall("Routines/Routine"):
            rotinas.append(montar_rotina(f"AOI {nome_aoi}", escopo, rot))

    projeto = Projeto(ctx, rotinas, cabecalho, root)
    projeto.programas = programas
    if controlador is not root:
        projeto.tarefas = ler_tarefas(controlador)
        projeto.modulos = ler_modulos(controlador)
        # Programas ligados ao controlador por atributo (ex: MajorFaultProgram, PowerLossProgram)
        projeto.programas_especiais = {
            valor.lower() for chave, valor in controlador.attrib.items()
            if chave.endswith("Program") and valor
        }
    return projeto


def carregar_tags_arquivo(caminho):
    infos = []
    for linha in Path(caminho).read_text(encoding="utf-8", errors="replace").splitlines():
        linha = linha.strip()
        if not linha:
            continue
        colunas = [c.strip() for c in re.split(r"[;,\t]", linha)]
        nome = colunas[0]
        if not nome or nome.lower() in ("name", "nome", "tag", "tagname"):
            continue
        tipo_texto = colunas[1] if len(colunas) > 1 and colunas[1] else "BOOL"
        m = re.match(r"^(\w+)(?:\[(\d+(?:\s*,\s*\d+)*)\])?$", tipo_texto)
        tipo = m.group(1) if m else tipo_texto
        dims = tuple(int(x) for x in re.findall(r"\d+", m.group(2) or "")) if m else ()
        if not dims and len(colunas) > 2:
            dims = tuple(int(x) for x in re.findall(r"\d+", colunas[2]))
        infos.append(InfoTag(nome=nome, tipo=tipo, dimensoes=dims))
    return infos


def projeto_de_texto(texto, tags=None):
    ctx = ContextoTags()
    for info in tags or []:
        ctx.adicionar(info)
    sem_comentarios, comentarios = remover_comentarios(texto)
    degraus = []
    for indice, (corpo, com_pv) in enumerate(separar_degraus(sem_comentarios)):
        corpo = RE_PREFIXO_RUNG.sub("", corpo)
        degraus.append(Degrau(
            programa="Texto", rotina="Entrada", numero=str(indice),
            escopo="controller",
            texto=corpo + (";" if com_pv else ""),
            comentario="", elemento=None, indice=indice,
        ))
    rotina = UnidadeRotina("Texto", "Entrada", "RLL", "controller", degraus, "", None)
    cabecalho = {"versao": "-", "tipo_alvo": "Texto", "nome_alvo": "Ladder ASCII"}
    return Projeto(ctx, [rotina], cabecalho, None, comentarios, True)



RE_TOKEN = re.compile(
    r"(?P<str>'(?:[^'$]|\$.)*')"
    r"|(?P<num>\d+#[0-9A-Fa-f_]+|\d+\.\d+(?:[eE][+-]?\d+)?|\d+(?:[eE][+-]?\d+)?)"
    r"|(?P<id>[A-Za-z_][A-Za-z0-9_]*(?::[A-Za-z0-9_]+)*)"
    r"|(?P<op>:=|<>|<=|>=|\*\*|[-+*/<>=().,\[\];:])"
    r"|(?P<esp>\s+)"
    r"|(?P<outro>.)"
)

PALAVRAS_RESERVADAS = {
    "IF", "THEN", "ELSIF", "ELSE", "END_IF", "FOR", "TO", "BY", "DO", "END_FOR",
    "WHILE", "END_WHILE", "REPEAT", "UNTIL", "END_REPEAT", "CASE", "OF", "END_CASE",
    "AND", "OR", "XOR", "NOT", "MOD", "TRUE", "FALSE", "EXIT", "RETURN",
}

FUNCOES_REAIS = {
    "SQRT", "SQR", "LN", "LOG", "SIN", "COS", "TAN", "ASIN", "ACOS", "ATAN",
    "ASN", "ACS", "ATN", "EXP",
}
FUNCOES_INTEIRAS = {"TRUNC", "TRN"}


def tokenizar(texto):
    return [(m.lastgroup, m.group(m.lastgroup)) for m in RE_TOKEN.finditer(texto) if m.lastgroup != "esp"]


def juntar_tokens(tokens):
    partes, anterior = [], None
    for tipo, valor in tokens:
        if anterior in ("id", "num", "str") and tipo in ("id", "num", "str"):
            partes.append(" ")
        partes.append(valor)
        anterior = tipo
    return "".join(partes)


def ler_cadeia(tokens, i):
    texto = tokens[i][1]
    consumidos = set()
    j, n = i + 1, len(tokens)
    while j < n:
        tipo, valor = tokens[j]
        if tipo == "op" and valor == "." and j + 1 < n and tokens[j + 1][0] in ("id", "num"):
            texto += "." + tokens[j + 1][1]
            consumidos.update((j, j + 1)); j += 2
        elif tipo == "op" and valor == "[":
            profundidade, k = 0, j
            while k < n:
                if tokens[k] == ("op", "["):
                    profundidade += 1
                elif tokens[k] == ("op", "]"):
                    profundidade -= 1
                    if profundidade == 0:
                        break
                k += 1
            if k >= n:
                break
            texto += "[" + juntar_tokens(tokens[j + 1:k]) + "]"
            consumidos.update((j, k)); j = k + 1
        else:
            break
    return texto, j, consumidos


def extrair_operandos_tokens(tokens):
    resultado, consumidos = [], set()
    n, i = len(tokens), 0
    while i < n:
        if i in consumidos:
            i += 1; continue
        tipo, valor = tokens[i]
        if tipo == "id" and valor.upper() not in PALAVRAS_RESERVADAS:
            proximo = tokens[i + 1] if i + 1 < n else None
            if proximo == ("op", "("):
                i += 1; continue
            texto, _, usados = ler_cadeia(tokens, i)
            resultado.append(texto)
            consumidos.update(usados)
        i += 1
    return resultado


def extrair_operandos_expressao(texto):
    return extrair_operandos_tokens(tokenizar(texto))



def _mistura_categorias(a, b):
    """Retorna True quando a combinação INT/REAL exige conversão explícita.

    Diferente da versão anterior (que só flagrava INT-tag com FLOAT),
    esta versão também sinaliza REAL-literal combinado com INT-tag
    (pode esconder truncamento silencioso) e INT-tag com FLOAT-literal.
    """
    ca, la = a
    cb, lb = b
    if "UNK" in (ca, cb):
        return False
    par = {ca, cb}
    if par == {"INT", "FLOAT"}:
        if not la or not lb:
            return True
    return False


def _mistura_truncamento(a, b):
    """Detecta cenário de truncamento REAL→INT."""
    ca, la = a
    cb, lb = b
    if ca == "FLOAT" and not la and cb == "INT":
        return True
    if cb == "FLOAT" and not lb and ca == "INT":
        return True
    return False


@dataclass
class TipoExpr:
    cat: str = "UNK"
    texto: str = ""
    literal: bool = False
    valor: Optional[float] = None
    div_int: str = ""
    contem_real: bool = False


PRECEDENCIA = {
    "OR": 1, "XOR": 1, "AND": 2,
    "=": 3, "<>": 3, "<": 3, ">": 3, "<=": 3, ">=": 3,
    "+": 4, "-": 4, "*": 5, "/": 5, "MOD": 5, "**": 6,
}


class TipadorExpressao:
    def __init__(self, auditor, local, ao_ler=None):
        self.auditor, self.local, self.ao_ler = auditor, local, ao_ler
        self.tokens, self.pos, self.falhou = [], 0, False

    def tipar(self, entrada):
        self.tokens = tokenizar(entrada) if isinstance(entrada, str) else list(entrada)
        self.pos, self.falhou = 0, False
        if not self.tokens:
            return TipoExpr()
        try:
            resultado = self.expressao(1)
        except (IndexError, ValueError):
            self.falhou = True
            return TipoExpr()
        if self.pos < len(self.tokens):
            self.falhou = True
        return resultado

    def avisar(self, mensagem, sugestao="", severidade=None, codigo="4.1"):
        self.auditor.rel.adicionar(codigo, self.local.ref, mensagem, sugestao, severidade)

    def espiar(self):
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def operador_atual(self):
        atual = self.espiar()
        if atual is None:
            return None
        tipo, valor = atual
        if tipo == "op" and valor in PRECEDENCIA:
            return valor
        if tipo == "id" and valor.upper() in ("OR", "XOR", "AND", "MOD"):
            return valor.upper()
        return None

    def expressao(self, minimo):
        esquerdo = self.unario()
        while True:
            op = self.operador_atual()
            if op is None or PRECEDENCIA[op] < minimo:
                break
            self.pos += 1
            direito = self.expressao(PRECEDENCIA[op] + 1)
            esquerdo = self.combinar(op, esquerdo, direito)
        return esquerdo

    def unario(self):
        atual = self.espiar()
        if atual is None:
            raise IndexError
        tipo, valor = atual
        if tipo == "op" and valor in ("-", "+"):
            self.pos += 1
            interno = self.unario()
            novo = -interno.valor if (valor == "-" and interno.valor is not None) else interno.valor
            return TipoExpr(interno.cat, valor + interno.texto, interno.literal, novo,
                            interno.div_int, interno.contem_real)
        if tipo == "id" and valor.upper() == "NOT":
            self.pos += 1
            interno = self.unario()
            cat = interno.cat if interno.cat in ("BOOL", "INT") else "UNK"
            return TipoExpr(cat, "NOT " + interno.texto, False, None, "", interno.contem_real)
        return self.primario()

    def primario(self):
        tipo, valor = self.tokens[self.pos]
        if tipo == "num":
            self.pos += 1
            if "#" in valor:
                return TipoExpr("INT", valor, True, None)
            if re.search(r"[.eE]", valor):
                return TipoExpr("FLOAT", valor, True, float(valor), "", True)
            return TipoExpr("INT", valor, True, float(int(valor)))
        if tipo == "str":
            self.pos += 1
            return TipoExpr("OUT", valor, True)
        if tipo == "op" and valor == "(":
            self.pos += 1
            interno = self.expressao(1)
            self.esperar(")")
            return TipoExpr(interno.cat, "(" + interno.texto + ")",
                            interno.literal, interno.valor, interno.div_int, interno.contem_real)
        if tipo == "id":
            if valor.upper() in ("TRUE", "FALSE"):
                self.pos += 1
                return TipoExpr("BOOL", valor, True)
            proximo = self.tokens[self.pos + 1] if self.pos + 1 < len(self.tokens) else None
            if proximo == ("op", "("):
                return self.chamada()
            texto, fim, _ = ler_cadeia(self.tokens, self.pos)
            self.pos = fim
            return self.operando(texto)
        raise ValueError

    def esperar(self, simbolo):
        if self.espiar() != ("op", simbolo):
            raise ValueError
        self.pos += 1

    def operando(self, texto):
        if self.ao_ler is not None:
            self.ao_ler(texto)
            for interno in re.findall(r"\[([^\]]*)\]", texto):
                for sub in extrair_operandos_expressao(interno):
                    self.ao_ler(sub)
        cat_op, _ = self.auditor.categoria_arg(texto, self.local)
        return TipoExpr(cat_op, texto, False, None, "", cat_op == "FLOAT")

    def chamada(self):
        nome = self.tokens[self.pos][1]
        self.pos += 2
        args = []
        if self.espiar() == ("op", ")"):
            self.pos += 1
        else:
            while True:
                args.append(self.expressao(1))
                atual = self.espiar()
                if atual == ("op", ","):
                    self.pos += 1; continue
                if atual == ("op", ")"):
                    self.pos += 1; break
                raise ValueError
        texto = nome + "(" + ",".join(a.texto for a in args) + ")"
        maiusculo = nome.upper()
        contem_real = any(a.contem_real for a in args)
        if "_TO_" in maiusculo:
            alvo = categoria(maiusculo.split("_TO_")[1])
            return TipoExpr(
                alvo if alvo in ("INT", "FLOAT", "BOOL") else "UNK",
                texto, False, None, "", alvo == "FLOAT",
            )
        if maiusculo in ("ABS", "NEG") and args:
            return TipoExpr(args[0].cat, texto, False, None, "", contem_real)
        if maiusculo in FUNCOES_REAIS:
            return TipoExpr("FLOAT", texto, False, None, "", True)
        if maiusculo in FUNCOES_INTEIRAS:
            return TipoExpr("INT", texto, False, None, "", False)
        return TipoExpr("UNK", texto, False, None, "", contem_real)

    def combinar(self, operador, a, b):
        simbolico = operador not in ("AND", "OR", "XOR", "MOD")
        texto = (f"{a.texto}{operador}{b.texto}" if simbolico
                 else f"{a.texto} {operador} {b.texto}")
        if operador in ("AND", "OR", "XOR"):
            if a.cat == "BOOL" and b.cat == "BOOL":
                return TipoExpr("BOOL", texto)
            if a.cat == "INT" and b.cat == "INT":
                return TipoExpr("INT", texto)
            return TipoExpr("UNK", texto)

        if _mistura_truncamento((a.cat, a.literal), (b.cat, b.literal)):
            self.avisar(
                f"Operador '{operador}' combina REAL (não-literal) com INT em '{texto}': "
                f"o resultado pode ser truncado silenciosamente.",
                "Converta explicitamente com REAL_TO_DINT / TRN ou use DINT_TO_REAL antes da operação.",
                codigo="8.3",
            )
        elif _mistura_categorias((a.cat, a.literal), (b.cat, b.literal)):
            self.avisar(
                f"Mistura de INT e REAL sem conversão explícita em '{texto}'.",
                "Converta explicitamente (DINT_TO_REAL / REAL_TO_DINT) antes de combinar os tipos.",
                codigo="4.1",
            )

        contexto_real = "FLOAT" in (a.cat, b.cat) or a.contem_real or b.contem_real
        if contexto_real:
            for lado in (a, b):
                if lado.div_int and lado.cat == "INT":
                    self.avisar(
                        f"A divisão inteira '{lado.div_int}' é truncada antes de ser usada em "
                        f"'{texto}', que envolve REAL.",
                        "Converta um dos operandos para REAL antes de dividir (DINT_TO_REAL).",
                    )
        if operador in ("=", "<>", "<", ">", "<=", ">="):
            if operador in ("=", "<>") and (a.cat == "FLOAT" and b.cat == "FLOAT"):
                self.avisar(
                    f"Comparação de igualdade entre dois REAIs em '{texto}' é sensível a "
                    f"precisão de ponto flutuante.",
                    "Use uma tolerância (ABS(a-b) <= eps) ou compare tags inteiras/BOOL.",
                    codigo="8.4",
                )
            return TipoExpr("BOOL", texto)
        if operador == "/" and a.cat == "INT" and b.cat == "INT":
            if (a.literal and b.literal and a.valor is not None
                    and b.valor not in (None, 0) and a.valor % b.valor != 0):
                self.avisar(
                    f"Divisão de literais inteiros '{texto}' é truncada (resultado inteiro).",
                    "Use literais REAL (ex.: 50.0 / 100.0).",
                    "ERRO",
                )
            return TipoExpr("INT", texto, False, None, texto)
        if operador == "MOD":
            return TipoExpr(a.cat if a.cat == b.cat else "UNK", texto)
        if contexto_real:
            return TipoExpr("FLOAT", texto, False, None, "", True)
        if a.cat == "INT" and b.cat == "INT":
            return TipoExpr("INT", texto, False, None, a.div_int or b.div_int)
        return TipoExpr("UNK", texto, False, None, "", a.contem_real or b.contem_real)



class RastreadorIndices:
    """Rastreia usos de índices dinâmicos em arrays e valores atribuídos
    às variáveis usadas como índice, cruzando-os para detectar
    possíveis estouros de limite."""

    def __init__(self, auditor):
        self.auditor = auditor
        self.usos = defaultdict(list)
        self.atribuicoes = defaultdict(list)

    def registrar_uso(self, op_array, dim_idx, expr, local, dims):
        expr = expr.strip()
        if eh_literal(expr):
            try:
                valor = int(expr, 0)
            except (ValueError, TypeError):
                return
            if dim_idx < len(dims):
                dim = dims[dim_idx]
                if valor < 0 or valor >= dim:
                    self.auditor.rel.adicionar(
                        "4.2", local.ref,
                        f"Índice literal {valor} fora do limite 0..{dim - 1} "
                        f"de '{op_array.original}'.",
                        "Ajuste o índice ou redimensione o array.",
                    )
            return
        self.usos[op_array.chave_raiz].append({
            "expr": expr,
            "dim_idx": dim_idx,
            "local": local.ref,
            "dims": dims,
            "array_original": op_array.original,
        })

    def registrar_atribuicao(self, chave_var, valor_expr, local):
        if not valor_expr:
            return
        try:
            valor = int(valor_expr.strip(), 0)
        except (ValueError, TypeError):
            return
        self.atribuicoes[chave_var].append({"valor": valor, "local": local.ref})

    def verificar(self):
        for chave_array, usos in self.usos.items():
            for uso in usos:
                expr = uso["expr"]
                if not RE_TAG_SIMPLES.match(expr):
                    continue
                chave_var = self._normalizar_chave(expr, uso["local"])
                if chave_var is None:
                    continue
                atribs = self.atribuicoes.get(chave_var, [])
                dim_idx = uso["dim_idx"]
                dims = uso["dims"]
                if not atribs:
                    if dim_idx < len(dims):
                        self.auditor.rel.adicionar(
                            "7.1", uso["local"],
                            f"Índice dinâmico '{expr}' usado em '{uso['array_original']}' "
                            f"não possui atribuição rastreada; não é possível garantir 0..{dims[dim_idx] - 1}.",
                            "Adicione checagem de limite (LIM/GEQ+LES) antes do acesso ou use índice literal.",
                        )
                    continue
                for at in atribs:
                    if dim_idx >= len(dims):
                        break
                    dim = dims[dim_idx]
                    if at["valor"] < 0 or at["valor"] >= dim:
                        self.auditor.rel.adicionar(
                            "7.2", uso["local"],
                            f"Índice '{expr}' recebe {at['valor']} em {at['local']}, "
                            f"fora do limite 0..{dim - 1} de '{uso['array_original']}'.",
                            "Restrinja o índice ao tamanho do array antes do acesso "
                            "(LIM/GEQ+LES) ou redimensione o array.",
                        )
                        break

    def _normalizar_chave(self, expr, ref):
        base = expr.lower()
        for chave in self.atribuicoes:
            if chave.endswith("::" + base) or chave == base:
                return chave
        return base



@dataclass
class Operacao:
    inst: str
    args: list
    degrau: object
    cond: tuple
    alvos: list


def parece_operando(texto):
    t = texto.strip()
    if not t:
        return False
    return bool(re.fullmatch(r"[^\s()<>=!+*/&|,]+", sem_indices(t)))


def componentes_fortes(grafo):
    indice, baixo, pilha, na_pilha, resultado = {}, {}, [], set(), []
    contador = [0]

    def visitar(v):
        indice[v] = baixo[v] = contador[0]
        contador[0] += 1
        pilha.append(v); na_pilha.add(v)
        for w in grafo.get(v, ()):
            if w not in indice:
                visitar(w); baixo[v] = min(baixo[v], baixo[w])
            elif w in na_pilha:
                baixo[v] = min(baixo[v], indice[w])
        if baixo[v] == indice[v]:
            componente = []
            while True:
                w = pilha.pop(); na_pilha.discard(w); componente.append(w)
                if w == v:
                    break
            resultado.append(componente)

    for v in list(grafo):
        if v not in indice:
            visitar(v)
    return resultado



class AuditorLadder:
    def __init__(self, projeto, max_profundidade=None):
        self.proj = projeto
        self.ctx = projeto.contexto
        self.modo_texto = projeto.modo_texto
        self.rel = Relatorio()
        self.max_profundidade = max_profundidade
        self.operacoes = []
        self.escritas = defaultdict(lambda: defaultdict(list))
        self.escritas_palavra = defaultdict(list)
        self.escritas_livres = defaultdict(list)
        self.escritas_por_degrau = defaultdict(set)
        self.raizes_escritas = set()
        self.leituras_ativas = defaultdict(list)
        self.usadas = set()
        self.nomes = {}
        self.nomes_operandos = {}
        self.blocos = defaultdict(list)
        self.produtores = defaultdict(list)
        self.mapa_leituras = defaultdict(list)
        self.mapa_afi = defaultdict(list)
        self.pares_osciladores = set()
        self.alias_de = {}
        self.chaves_escritas_bool = set()
        self.degraus_por_rotina = defaultdict(list)
        self.rastreador = RastreadorIndices(self)
        self.osciladores = set()

    def executar(self):
        for rot in self.proj.rotinas:
            if rot.tipo == "RLL":
                for d in rot.degraus:
                    self.preparar_degrau(d)
                    self.degraus_por_rotina[(rot.programa, rot.nome)].append(d)
        self.inferir_tipos()
        for linha, comentario in self.proj.comentarios_texto:
            self.rel.adicionar(
                "1.3", f"Texto:linha {linha}",
                f"Comentário dentro do texto ladder: '{comentario[:60]}'.",
                "O parser ASCII não reconhece // nem /* */. Em .L5X o comentário vai na tag <Comment> do degrau.",
                corrigivel=True,
            )
        for rot in self.proj.rotinas:
            if rot.tipo == "RLL":
                for d in rot.degraus:
                    self.verificar_degrau(d)
                    self.coletar_degrau(d)
        for rot in self.proj.rotinas:
            if rot.tipo == "ST":
                self.analisar_st(rot)
        self.rastreador.verificar()
        self.verificar_globais()
        return self.rel

    def preparar_degrau(self, d):
        seq, problemas, comentarios, tem_pv = interpretar_texto_degrau(d.texto)
        d.seq = seq
        d.problemas = problemas
        d.comentarios_inline = comentarios
        d.tem_pv = tem_pv
        d.vazio = not d.texto.strip() or (
            len(seq) == 1 and isinstance(seq[0], NoInstrucao)
            and seq[0].nome.upper() == "NOP" and not problemas
        )
        d.seq_ativa, d.removidos = podar_afi(seq)

    def inferir_tipos(self):
        for rot in self.proj.rotinas:
            if rot.tipo != "RLL":
                continue
            for d in rot.degraus:
                for no in percorrer(d.seq):
                    nome = no.nome.upper()
                    if nome in BLOCOS and no.args:
                        op = self.ctx.operando(no.args[0], d.escopo)
                        if not op.valido or op.acessos:
                            continue
                        info = self.ctx.simbolos.get(op.escopo, {}).get(op.raiz.lower())
                        if not (info and info.tipo):
                            self.ctx.inferidos[op.chave_raiz] = (
                                "TIMER" if nome in BLOCOS_TEMPO else "COUNTER"
                            )

    def registrar_nome(self, op):
        if op.raiz_original.lower() != op.raiz.lower():
            self.nomes.setdefault(op.chave_raiz, op.raiz_original)
            self.alias_de.setdefault(op.chave_raiz, op.raiz)
        else:
            self.nomes.setdefault(op.chave_raiz, op.raiz)

    def validar_nome(self, nome, ref):
        problemas = []
        if len(nome) > 40:
            problemas.append(f"{len(nome)} caracteres (máximo 40)")
        if not re.match(r"^[A-Za-z_]", nome):
            problemas.append("não começa com letra ou '_'")
        if "__" in nome:
            problemas.append("contém '__' consecutivos")
        if nome.endswith("_"):
            problemas.append("termina com '_'")
        if problemas:
            self.rel.adicionar(
                "4.3", ref,
                f"Nome de tag '{nome}' fora do padrão Logix/PlantPAx: {'; '.join(problemas)}.",
                "Use até 40 caracteres ASCII (letras, números e '_'), sem '__' e sem '_' no final.",
            )

    def conferir_operando(self, texto, local):
        texto = texto.strip()
        if not texto or eh_literal(texto):
            return None
        base = sem_indices(texto)
        if re.search(r"\s", base):
            self.rel.adicionar(
                "4.3", local.ref, f"Operando '{texto}' contém espaço.",
                "Use '_' no lugar de espaços.",
            )
            return None
        invalidos = sorted(set(re.findall(r"[^A-Za-z0-9_.:\\\[\]]", base)))
        if invalidos:
            self.rel.adicionar(
                "4.3", local.ref,
                f"Operando '{texto}' contém caracteres inválidos: {' '.join(invalidos)}.",
                "Use somente letras ASCII, números e '_' (sem acentos nem símbolos).",
            )
            return None
        dec = decompor_operando(texto)
        if not dec.valido:
            self.rel.adicionar("4.3", local.ref, f"Operando '{texto}' mal formado: {dec.erro}.")
            return None
        if ":" not in dec.raiz:
            self.validar_nome(dec.raiz, local.ref)
        op = self.ctx.operando(texto, local.escopo)
        if op.valido:
            for idx, acesso in enumerate(op.acessos):
                if acesso[0] == "idx":
                    parcial = Operando(
                        op.original, "", op.raiz, op.escopo,
                        op.acessos[:idx], True, "", op.raiz_original, op.escopo_original,
                    )
                    res = self.ctx.resolver_tipo(parcial)
                    dims = res.dims if not res.erro else ()
                    for pos_dim, expressao_idx in enumerate(acesso[1]):
                        if "[" in expressao_idx:
                            continue
                        self.rastreador.registrar_uso(op, pos_dim, expressao_idx, local, dims)
        for acesso in dec.acessos:
            if acesso[0] == "idx":
                for indice in acesso[1]:
                    for ident in extrair_operandos_expressao(indice):
                        self.conferir_operando(ident, local)
        if self.ctx.declaracoes and ":" not in dec.raiz:
            escopo_busca = self.ctx.resolver_escopo(
                dec.raiz.lower(), local.escopo, dec.prefixo_programa
            )
            if dec.raiz.lower() not in self.ctx.simbolos.get(escopo_busca, {}):
                severidade = "ERRO" if self.ctx.confiavel else "AVISO"
                self.rel.adicionar(
                    "4.3", local.ref,
                    f"A tag '{dec.raiz}' é usada na lógica, mas não está declarada no escopo acessível.",
                    "Declare a tag no .L5X/banco de tags (ou corrija o nome).",
                    severidade,
                )
        self.usadas.add(op.chave_raiz)
        self.usadas.add(op.chave_raiz_original)
        self.registrar_nome(op)
        return op

    def verificar_degrau(self, d):
        if d.vazio:
            return
        for codigo, mensagem, _ in d.problemas:
            self.rel.adicionar(codigo, d.ref, mensagem, corrigivel=(codigo == "1.4"))
        if not d.tem_pv:
            self.rel.adicionar(
                "1.5", d.ref, "O degrau não termina com ';'.",
                "Toda linha executável do Logix termina com ponto e vírgula.",
                corrigivel=True,
            )
        for comentario in d.comentarios_inline:
            self.rel.adicionar(
                "1.3", d.ref,
                f"Comentário inline no texto do degrau: '{comentario[:60]}'.",
                "Mova o comentário para a tag XML <Comment> do degrau.",
                corrigivel=True,
            )
        for trecho in d.removidos:
            self.rel.adicionar(
                "5.2", d.ref,
                f"Lógica bloqueada por AFI(): '{serializar_sequencia(trecho)}' "
                f"(ignorada na análise de intertravamentos ativos).",
            )
        self.verificar_saida(d)
        for no in percorrer(d.seq):
            self.verificar_instrucao(no, d)

    def tipo_do_no(self, no):
        info = CATALOGO.get(no.nome.upper())
        return info.tipo if info else "saida"

    def verificar_saida(self, d):
        instrucoes = list(percorrer(d.seq))
        if not instrucoes:
            return
        saidas = [n for n in instrucoes if self.tipo_do_no(n) == "saida" and n.nome.upper() != "NOP"]
        if not saidas:
            self.rel.adicionar(
                "1.1", d.ref,
                "O degrau possui somente condições de leitura e nenhuma instrução de saída.",
                "Finalize com OTE, OTL, OTU, TON, TOF, RTO, CTU, CTD, RES, MOV, CPT, JSR etc.",
            )
            return
        ultimo = d.seq[-1] if d.seq else None
        if isinstance(ultimo, NoInstrucao) and self.tipo_do_no(ultimo) == "entrada":
            self.rel.adicionar(
                "1.1", d.ref,
                f"O degrau termina com a instrução de entrada {ultimo.nome.upper()}, "
                f"depois da última saída.",
                "Posicione as condições antes das saídas.",
                severidade="AVISO",
            )
        achado = self.achar_entrada_apos_saida(d.seq)
        if achado is not None:
            saida, entrada = achado
            self.rel.adicionar(
                "1.6", d.ref,
                f"A instrução de entrada {entrada.nome.upper()}({','.join(entrada.args)}) vem depois da saída "
                f"{saida.nome.upper()}({','.join(saida.args)}) no mesmo degrau: ela fica em série com o que "
                f"veio antes, então as saídas seguintes só executam se todas as condições anteriores também "
                f"forem verdadeiras.",
                "Use um degrau por saída, com as condições à esquerda de cada uma.",
            )

    def achar_entrada_apos_saida(self, seq):
        ultima_saida = None
        for no in seq:
            if isinstance(no, NoRamo):
                for perna in no.pernas:
                    achado = self.achar_entrada_apos_saida(perna)
                    if achado is not None:
                        return achado
                for interno in percorrer([no]):
                    if self.tipo_do_no(interno) == "saida" and interno.nome.upper() != "NOP":
                        ultima_saida = interno
                continue
            if self.tipo_do_no(no) == "saida":
                if no.nome.upper() != "NOP":
                    ultima_saida = no
            elif ultima_saida is not None:
                return ultima_saida, no
        return None

    def verificar_instrucao(self, no, d):
        nome = no.nome.upper()
        info = CATALOGO.get(nome)
        if info is not None and no.nome != nome:
            self.rel.adicionar(
                "6.1", d.ref,
                f"Mnemônico '{no.nome}' escrito em minúsculas.",
                f"Use '{nome}'.", "AVISO", True,
            )

        if info is None:
            if nome in self.ctx.aois:
                self.verificar_aoi_args(no, d, nome)
            elif nome in MOTION_AXIS or nome in MOTION_GROUP or nome in MOTION_RAW:
                self.verificar_motion(no, d)
            elif nome in PID_BLOCKS:
                self.verificar_pid(no, d)
            elif nome not in COMPLEXAS:
                severidade = "ERRO" if self.modo_texto else "AVISO"
                self.rel.adicionar(
                    "6.1", d.ref,
                    f"A instrução '{no.nome}' não existe no conjunto Logix 5000 "
                    f"conhecido nem como AOI neste projeto.",
                    "Confirme o mnemônico; instruções inventadas por IA não compilam.",
                    severidade,
                )
        else:
            quantidade = len(no.args)
            if quantidade < info.minimo or (info.maximo is not None and quantidade > info.maximo):
                if info.maximo is None:
                    esperado = f"no mínimo {info.minimo}"
                elif info.minimo == info.maximo:
                    esperado = str(info.minimo)
                else:
                    esperado = f"{info.minimo} a {info.maximo}"
                self.rel.adicionar(
                    "6.1", d.ref,
                    f"{nome} recebeu {quantidade} argumento(s); esperado {esperado}.",
                )
            if nome in MOTION_AXIS or nome in MOTION_GROUP or nome in MOTION_RAW:
                self.verificar_motion(no, d)
            elif nome in PID_BLOCKS:
                self.verificar_pid(no, d)
        if nome in ("XIC", "XIO"):
            self.verificar_contato(no, d)
        elif nome in ("OTE", "OTL", "OTU"):
            self.verificar_bobina(no, d)
        elif nome in BLOCOS:
            self.verificar_bloco(no, d)
        else:
            self.conferir_args(no, d)
            if nome == "RES" and no.args:
                self.verificar_res(no, d)
            self.verificar_tipos_numericos(no, d)

    def conferir_args(self, no, d):
        nome = no.nome.upper()
        info = CATALOGO.get(nome)
        for indice, arg in enumerate(no.args):
            papel = info.papel(indice) if info else "A"
            if papel == "I":
                continue
            if papel == "X":
                for ident in extrair_operandos_expressao(arg):
                    self.conferir_operando(ident, d)
            else:
                self.conferir_operando(arg, d)

    def verificar_contato(self, no, d):
        nome = no.nome.upper()
        arg = no.args[0].strip() if no.args else ""
        if not arg:
            return
        m = RE_CHAMADA.match(arg)
        if m:
            interior = m.group(1).upper()
            if interior in COMPARACOES or interior in ("LIM", "MEQ", "CMP"):
                if nome == "XIO" and interior in INVERSAO_COMPARACAO:
                    sugestao = f"Use {INVERSAO_COMPARACAO[interior]}(...) solta no ramo, sem XIO."
                elif nome == "XIO":
                    sugestao = ("LIM, MEQ e CMP não têm inverso direto: reescreva a condição "
                                "com NEQ/LES/GRT equivalentes.")
                else:
                    sugestao = f"Use {interior}(...) solta no ramo, sem XIC."
                corrigivel = interior in COMPARACOES or (
                    interior in ("LIM", "MEQ") and nome == "XIC"
                )
            else:
                sugestao = "XIC/XIO aceitam somente endereços BOOL."
                corrigivel = False
            self.rel.adicionar(
                "1.2", d.ref,
                f"{nome}({arg}) é inválido: XIC/XIO aceitam exclusivamente endereços "
                f"booleanos; comparações já são condições autônomas.",
                sugestao, corrigivel=corrigivel,
            )
            interno = analisar_chamada(arg)
            if interno is not None:
                self.verificar_instrucao(interno, d)
            return
        if eh_literal(arg) or tem_operador(arg):
            self.rel.adicionar(
                "1.2", d.ref,
                f"{nome}({arg}) não recebe um endereço de tag BOOL (literal ou expressão).",
                "Use um endereço BOOL ou uma instrução de comparação (EQU, GRT, CMP...).",
            )
            return
        op = self.conferir_operando(arg, d)
        if op is not None:
            self.verificar_booleano(op, arg, nome, d)

    def verificar_bobina(self, no, d):
        nome = no.nome.upper()
        arg = no.args[0].strip() if no.args else ""
        if not arg:
            return
        if RE_CHAMADA.match(arg) or eh_literal(arg) or tem_operador(arg):
            self.rel.adicionar(
                "4.2", d.ref,
                f"{nome}({arg}) não recebe um endereço de tag BOOL.",
                "Informe uma tag BOOL (ou bit de uma palavra) como operando.",
            )
            return
        op = self.conferir_operando(arg, d)
        if op is not None:
            self.verificar_booleano(op, arg, nome, d)

    def verificar_booleano(self, op, texto, inst, local):
        resultado = self.ctx.resolver_tipo(op)
        leitura = inst in ("XIC", "XIO")
        if resultado.erro:
            self.rel.adicionar("4.2", local.ref, f"{inst}({texto}): {resultado.erro}.")
            return
        if resultado.tipo is None:
            return
        tipo = resultado.tipo
        if resultado.dims:
            self.rel.adicionar(
                "4.2", local.ref,
                f"{inst}({texto}) aponta para um array {tipo}"
                f"{''.join(f'[{x}]' for x in resultado.dims)} sem índice completo.",
                "Informe o índice e o bit, por exemplo Tag[0].1.",
            )
            return
        if (tipo == "BOOL" and not leitura
                and resultado.pai in ("TIMER", "COUNTER")
                and op.acessos and op.acessos[-1][0] == "mem"
                and op.acessos[-1][1].lower() in BITS_STATUS):
            self.rel.adicionar(
                "2.3", local.ref,
                f"{inst}({texto}) escreve diretamente em um bit de status de "
                f"{resultado.pai}, que é controlado pela instrução do bloco.",
                "Use RES para zerar o bloco e deixe o status por conta do TON/TOF/RTO/CTU/CTD.",
                severidade="AVISO",
            )
            return
        if tipo == "BOOL":
            return
        if tipo in ESTRUTURAS_BLOCO:
            if leitura:
                self.rel.adicionar(
                    "2.2", local.ref,
                    f"{inst}({texto}) aponta para a estrutura {tipo}, que não é BOOL.",
                    f"Use um membro de status, por exemplo {texto}.DN, {texto}.TT ou {texto}.EN.",
                    corrigivel=tipo in ("TIMER", "COUNTER"),
                )
            else:
                self.rel.adicionar(
                    "2.3", local.ref,
                    f"{inst}({texto}) tenta manipular uma estrutura {tipo} com instrução de bit.",
                    f"Use RES({texto}) para zerar.",
                    corrigivel=True,
                )
            return
        categoria_tipo = categoria(tipo)
        if categoria_tipo == "INT":
            descricao = f"a palavra inteira {tipo}"
            sugestao = "Especifique o bit (Tag.3) ou o índice e o bit (Tag[0].3)."
        elif categoria_tipo == "FLOAT":
            descricao = f"um valor {tipo}"
            sugestao = "Instruções de bit exigem BOOL; use comparação (GRT, EQU...) para valores REAL."
        else:
            descricao = f"a estrutura {tipo}"
            sugestao = "Aponte para um membro BOOL da estrutura."
        self.rel.adicionar(
            "4.2", local.ref,
            f"{inst}({texto}) usa {descricao} em instrução booleana.", sugestao,
        )

    def verificar_res(self, no, d):
        arg = no.args[0].strip()
        op = self.conferir_operando(arg, d)
        if op is None:
            return
        resultado = self.ctx.resolver_tipo(op)
        if resultado.erro:
            self.rel.adicionar("4.2", d.ref, f"RES({arg}): {resultado.erro}.")
            return
        if resultado.tipo is None:
            return
        if resultado.dims or resultado.tipo not in ESTRUTURAS_BLOCO:
            self.rel.adicionar(
                "4.2", d.ref,
                f"RES({arg}) exige TIMER, COUNTER ou CONTROL, mas a tag é {resultado.tipo}.",
                "Para zerar um BOOL use OTU; para um valor numérico use CLR ou MOV.",
            )

    def verificar_bloco(self, no, d):
        nome = no.nome.upper()
        args = no.args
        if not args:
            return
        alvo, op = args[0], self.conferir_operando(args[0], d)
        esperado = "TIMER" if nome in BLOCOS_TEMPO else "COUNTER"
        if op is not None:
            resultado = self.ctx.resolver_tipo(op)
            if resultado.erro:
                self.rel.adicionar("4.2", d.ref, f"{nome}({alvo}): {resultado.erro}.")
            elif resultado.tipo is not None and (resultado.tipo != esperado or resultado.dims):
                self.rel.adicionar(
                    "4.2", d.ref,
                    f"{nome} exige uma tag {esperado}, mas '{alvo}' é {resultado.tipo}"
                    + ("[...]" if resultado.dims else "") + ".",
                    f"Declare '{alvo}' como {esperado}.",
                )
        if len(args) != 3:
            return
        preset, acumulado = args[1].strip(), args[2].strip()
        if preset == "?":
            if self.modo_texto:
                self.rel.adicionar(
                    "2.1", d.ref,
                    f"{nome}({alvo},?,?) usa '?', que só existe em .L5X exportado pelo Studio 5000.",
                    "Informe um literal inteiro no preset (ex.: 5000) ou carregue o valor em .PRE com MOV.",
                    severidade="AVISO",
                )
        elif re.fullmatch(r"\d+", preset):
            if int(preset) > 2147483647:
                self.rel.adicionar("2.1", d.ref, f"Preset {preset} excede o limite de um DINT.")
        elif re.fullmatch(r"-\d+", preset):
            self.rel.adicionar("2.1", d.ref, f"Preset negativo ({preset}) em {nome}({alvo}).")
        else:
            for ident in extrair_operandos_expressao(preset):
                self.conferir_operando(ident, d)
            self.rel.adicionar(
                "2.1", d.ref,
                f"{nome}({alvo},{preset},...) usa tag ou expressão no parâmetro Preset; "
                f"o Studio 5000 exige literal inteiro.",
                f"Use MOV({preset},{alvo}.PRE) {nome}({alvo},0,0); ou um literal numérico.",
                corrigivel=bool(RE_TAG_SIMPLES.match(preset)),
            )
        if acumulado not in ("0", "?"):
            self.rel.adicionar(
                "2.1", d.ref,
                f"{nome}({alvo},...,{acumulado}) usa '{acumulado}' no parâmetro Accum; "
                f"o valor deve ser o literal 0.",
                "Use 0 no acumulador.", corrigivel=True,
            )

    def verificar_motion(self, no, d):
        nome = no.nome.upper()
        if not no.args:
            return
        primeiro = no.args[0].strip()
        if eh_literal(primeiro) or not parece_operando(primeiro):
            return
        op = self.ctx.operando(primeiro, d.escopo)
        if not op.valido:
            return
        info = self.ctx.simbolos.get(op.escopo, {}).get(op.raiz.lower())
        if info is None or not info.tipo:
            return
        tipo_tag = normalizar_tipo(info.tipo).upper()
        if tipo_tag in TIPOS_MOTION:
            return
        self.rel.adicionar(
            "8.1", d.ref,
            f"{nome} espera uma tag de controle de movimento como primeiro argumento, "
            f"mas '{primeiro}' é {info.tipo}.",
            "Use AXIS_CIP_DRIVE, AXIS_VIRTUAL, MOTION_GROUP ou equivalente "
            "(verifique a definição da tag no .L5X).",
        )

    def verificar_pid(self, no, d):
        nome = no.nome.upper()
        if not no.args:
            return
        primeiro = no.args[0].strip()
        if eh_literal(primeiro) or not parece_operando(primeiro):
            return
        op = self.ctx.operando(primeiro, d.escopo)
        if not op.valido:
            return
        info = self.ctx.simbolos.get(op.escopo, {}).get(op.raiz.lower())
        if info is None or not info.tipo:
            return
        tipo_tag = normalizar_tipo(info.tipo).upper()
        if tipo_tag not in ("PID", "PIDE"):
            self.rel.adicionar(
                "8.1", d.ref,
                f"{nome} espera tag PID/PIDE como primeiro argumento, "
                f"mas '{primeiro}' é {info.tipo}.",
                "Declare a tag do loop como PID ou PIDE.",
            )

    def verificar_aoi_args(self, no, d, nome_aoi):
        parametros = self.ctx.aoi_parametros.get(nome_aoi, [])
        if not parametros:
            return
        if len(no.args) != len(parametros):
            self.rel.adicionar(
                "8.2", d.ref,
                f"AOI '{nome_aoi}' espera {len(parametros)} argumento(s) "
                f"conforme assinatura, recebeu {len(no.args)}.",
                "Ajuste a chamada para casar com Parameters/Parameter do AOI.",
            )
            return
        for arg, param in zip(no.args, parametros):
            if eh_literal(arg) or not parece_operando(arg):
                continue
            op = self.ctx.operando(arg, d.escopo)
            if not op.valido:
                continue
            res = self.ctx.resolver_tipo(op)
            if res.tipo is None:
                continue
            esperado = normalizar_tipo(param.tipo)
            if esperado and res.tipo != esperado and categoria(res.tipo) != categoria(esperado):
                if categoria(res.tipo) == "UNK" or categoria(esperado) == "UNK":
                    continue
                self.rel.adicionar(
                    "8.2", d.ref,
                    f"AOI '{nome_aoi}', parâmetro '{param.nome}': esperado {esperado}, "
                    f"recebeu {res.tipo}.",
                    "Verifique o tipo declarado do parâmetro do AOI.",
                )

    def categoria_arg(self, texto, local):
        t = texto.strip()
        if not t or t == "?":
            return ("UNK", True)
        if t.startswith("'"):
            return ("OUT", True)
        if eh_literal(t):
            if t.upper() in ("TRUE", "FALSE"):
                return ("BOOL", True)
            return ("FLOAT" if literal_real(t) else "INT", True)
        op = self.ctx.operando(t, local.escopo)
        if not op.valido:
            return ("UNK", False)
        resultado = self.ctx.resolver_tipo(op)
        if resultado.tipo is None or resultado.dims or resultado.erro:
            return ("UNK", False)
        return (categoria(resultado.tipo), False)

    def verificar_atribuicao(self, categoria_destino, rhs, local, destino):
        if categoria_destino == "FLOAT" and rhs.div_int:
            self.rel.adicionar(
                "4.1", local.ref,
                f"A divisão inteira '{rhs.div_int}' é truncada antes de ser gravada em "
                f"'{destino}' (REAL).",
                "Converta um dos operandos para REAL antes de dividir (DINT_TO_REAL).",
            )
        if categoria_destino == "INT" and rhs.cat == "FLOAT" and not rhs.literal:
            self.rel.adicionar(
                "4.1", local.ref,
                f"A expressão REAL '{rhs.texto}' é gravada em '{destino}' (inteiro) "
                f"sem conversão explícita.",
                "Use REAL_TO_DINT ou TRN para tornar o arredondamento intencional.",
            )

    def verificar_tipos_numericos(self, no, d):
        nome = no.nome.upper()
        args = no.args
        if nome in COMPARACOES and len(args) == 2:
            a = self.categoria_arg(args[0], d)
            b = self.categoria_arg(args[1], d)
            if _mistura_categorias(a, b) or _mistura_truncamento(a, b):
                self.rel.adicionar(
                    "4.1", d.ref,
                    f"{nome}({args[0]},{args[1]}) compara inteiro com REAL sem conversão.",
                    "Converta um dos lados para o mesmo tipo (MOV/CPT para tag intermediária) "
                    "antes de comparar.",
                )
        elif nome in ("ADD", "SUB", "MUL", "DIV", "MOD", "XPY") and len(args) == 3:
            a = self.categoria_arg(args[0], d)
            b = self.categoria_arg(args[1], d)
            destino = self.categoria_arg(args[2], d)
            if _mistura_categorias(a, b):
                self.rel.adicionar(
                    "4.1", d.ref,
                    f"{nome}({args[0]},{args[1]},{args[2]}) mistura inteiro e REAL nas fontes.",
                    "Converta as fontes para o mesmo tipo antes da operação.",
                )
            if nome == "DIV" and a[0] == "INT" and b[0] == "INT":
                if a[1] and b[1]:
                    try:
                        numerador, divisor = int(args[0]), int(args[1])
                    except ValueError:
                        numerador, divisor = 0, 0
                    if divisor and numerador % divisor != 0:
                        self.rel.adicionar(
                            "4.1", d.ref,
                            f"DIV({args[0]},{args[1]},...) divide literais inteiros e "
                            f"trunca o resultado "
                            f"({args[0]}/{args[1]} = {int(numerador / divisor)}).",
                            "Use literais REAL (ex.: 50.0 e 100.0) e destino REAL.",
                            "ERRO",
                        )
                elif destino[0] == "FLOAT":
                    self.rel.adicionar(
                        "4.1", d.ref,
                        f"DIV({args[0]},{args[1]},{args[2]}) divide dois inteiros e só "
                        f"depois grava em REAL, truncando a fração.",
                        "Converta uma das fontes para REAL antes de dividir.",
                    )
            if destino[0] == "INT" and "FLOAT" in (a[0], b[0]):
                self.rel.adicionar(
                    "4.1", d.ref,
                    f"{nome}({args[0]},{args[1]},{args[2]}) grava resultado de fonte REAL "
                    f"em destino inteiro.",
                    "Use destino REAL ou converta explicitamente com TRN/TOD.",
                )
        elif nome == "MOV" and len(args) == 2:
            origem = self.categoria_arg(args[0], d)
            destino = self.categoria_arg(args[1], d)
            if origem[0] == "FLOAT" and destino[0] == "INT":
                self.rel.adicionar(
                    "4.1", d.ref,
                    f"MOV({args[0]},{args[1]}) move REAL para destino inteiro "
                    f"(arredondamento implícito).",
                    "Use TRN/TOD ou destino REAL para deixar a conversão explícita.",
                )
        elif nome == "CPT" and len(args) == 2:
            tipador = TipadorExpressao(self, d, ao_ler=lambda t: self.conferir_operando(t, d))
            rhs = tipador.tipar(args[1])
            destino = self.categoria_arg(args[0], d)
            self.verificar_atribuicao(destino[0], rhs, d, args[0])
            if destino[0] == "INT" and rhs.cat == "FLOAT" and not rhs.literal:
                self.rel.adicionar(
                    "4.1", d.ref,
                    f"CPT({args[0]}, {args[1]}) atribui expressão REAL a destino "
                    f"inteiro sem conversão.",
                    "Use TRN() em volta da expressão ou destino REAL.",
                )
        elif nome == "CMP" and len(args) == 1:
            tipador = TipadorExpressao(self, d, ao_ler=lambda t: self.conferir_operando(t, d))
            tipador.tipar(args[0])

    def classificar_args(self, no, d):
        nome = no.nome.upper()
        info = CATALOGO.get(nome)
        leituras, escritas = [], []
        if nome in ("XIC", "XIO") and no.args and RE_CHAMADA.match(no.args[0]):
            interno = analisar_chamada(no.args[0])
            if interno is not None:
                return self.classificar_args(interno, d)
            return leituras, escritas
        if info is None and nome not in self.ctx.aois and nome not in COMPLEXAS:
            for arg in no.args:
                if eh_literal(arg) or not parece_operando(arg) or RE_CHAMADA.match(arg):
                    continue
                op = self.ctx.operando(arg, d.escopo)
                if op.valido:
                    leituras.append(op)
            return leituras, escritas
        for indice, arg in enumerate(no.args):
            papel = info.papel(indice) if info else "A"
            if papel == "I":
                continue
            if papel == "X":
                for ident in extrair_operandos_expressao(arg):
                    op = self.ctx.operando(ident, d.escopo)
                    if op.valido:
                        leituras.append(op)
                continue
            if eh_literal(arg) or not parece_operando(arg) or RE_CHAMADA.match(arg):
                continue
            op = self.ctx.operando(arg, d.escopo)
            if not op.valido:
                continue
            if papel in ("P", "C"):
                leituras.append(op)
                continue
            if papel in ("L", "A"):
                leituras.append(op)
            if papel in ("E", "A"):
                escritas.append(op)
        return leituras, escritas

    def eh_entrada(self, no):
        info = CATALOGO.get(no.nome.upper())
        return bool(info) and info.tipo == "entrada"

    def saidas_do_no(self, no, d):
        rotulo = no.nome.upper() if no.nome.upper() in CATALOGO else no.nome
        _, escritas = self.classificar_args(no, d)
        if escritas:
            return [(op.raiz, rotulo) for op in escritas]
        return [(no.args[0].strip() if no.args else no.nome, rotulo)]

    def mapear_controlados(self, seq, d):
        resultado = {}

        def processar(sequencia, depois):
            proprias = []
            for no in reversed(sequencia):
                if isinstance(no, NoRamo):
                    dentro = []
                    for perna in no.pernas:
                        dentro.extend(processar(perna, proprias + depois))
                    proprias = dentro + proprias
                elif self.eh_entrada(no):
                    resultado[id(no)] = proprias + depois
                else:
                    proprias = self.saidas_do_no(no, d) + proprias
            return proprias

        processar(seq, [])
        return resultado

    def atomo(self, no, d):
        nome = no.nome.upper()
        if nome in ("XIC", "XIO"):
            arg = no.args[0].strip() if no.args else ""
            if RE_CHAMADA.match(arg):
                interno = analisar_chamada(arg)
                if interno is not None:
                    base = self.atomo(interno, d)
                    if nome == "XIO":
                        return ("L", base[1], not base[2], base[3])
                    return base
                return ("L", "cmp::" + arg.lower(), nome == "XIC", ())
            if eh_literal(arg) or not parece_operando(arg):
                return ("L", "lit::" + arg.lower(), nome == "XIC", ())
            op = self.ctx.operando(arg, d.escopo)
            metas = ((nome, op.original, op.raiz, op.chave_raiz),)
            return ("L", op.chave, nome == "XIC", metas)
        partes, metas = [], []
        if nome == "CMP" and no.args:
            partes.append(re.sub(r"\s+", "", no.args[0]).lower())
            candidatos = extrair_operandos_expressao(no.args[0])
        else:
            candidatos = list(no.args)
        for arg in candidatos:
            if eh_literal(arg) or not parece_operando(arg):
                if nome != "CMP":
                    partes.append(arg.strip().lower())
                continue
            op = self.ctx.operando(arg, d.escopo)
            if nome != "CMP":
                partes.append(op.chave)
            metas.append((nome, ",".join(no.args), op.raiz, op.chave_raiz))
        prefixo = "ons" if nome == "ONS" else "cmp"
        return ("L", f"{prefixo}::{nome}({','.join(partes)})", True, tuple(metas))

    def registrar_escrita(self, nome, alvo, operacao, local):
        self.escritas[alvo.chave][nome].append((local.ref, alvo))
        self.nomes_operandos.setdefault(alvo.chave, alvo.original)
        self.usadas.add(alvo.chave_raiz)
        self.usadas.add(alvo.chave_raiz_original)
        self.registrar_nome(alvo)
        self.escritas_por_degrau[(local.programa, local.rotina, local.indice)].add(alvo.chave_raiz)
        if nome in BLOCOS:
            self.blocos[alvo.chave_raiz].append(operacao)
        elif nome in ("OTE", "OTL"):
            self.chaves_escritas_bool.add(alvo.chave)
        elif nome not in ("OTU", "RES"):
            self.escritas_palavra[alvo.chave_raiz].append(local.ref)
            if nome != "CLR":
                self.escritas_livres[alvo.chave_raiz].append(local.ref)
        if nome not in ("OTU", "RES", "CLR"):
            self.raizes_escritas.add(alvo.chave_raiz)
        if operacao is not None and nome in (
            "MOV", "ADD", "SUB", "MUL", "DIV", "MOD", "CLR", "CPT", "MVM", "SWPB",
        ):
            if operacao.args:
                if nome == "MOV" and len(operacao.args) >= 2:
                    self.rastreador.registrar_atribuicao(alvo.chave_raiz, operacao.args[0], local)
                elif nome == "CLR":
                    self.rastreador.registrar_atribuicao(alvo.chave_raiz, "0", local)
        condicoes, vistos = [], set()
        if operacao is not None:
            for at in atomos(operacao.cond):
                for meta in at[3]:
                    chave = (meta[0], meta[1], meta[3])
                    if chave in vistos:
                        continue
                    vistos.add(chave)
                    condicoes.append({
                        "inst": meta[0], "raw": meta[1],
                        "tag_base": meta[2], "chave": meta[3],
                    })
        invalidas = []
        if operacao is not None:
            for at in atomos(operacao.cond):
                if at[1].startswith("lit::") and not at[3]:
                    invalidas.append({"inst": "XIC" if at[2] else "XIO", "raw": at[1][5:]})
        self.produtores[alvo.chave_raiz].append(
            {
                "ref": local.ref, "tipo": nome, "condicoes": condicoes,
                "condicoes_invalidas": invalidas,
                "cond": operacao.cond if operacao is not None else VERDADEIRO,
            }
        )

    def coletar_degrau(self, d):
        if d.vazio:
            return
        for removido in d.removidos:
            for no in percorrer(removido):
                leituras, escritas = self.classificar_args(no, d)
                for op in leituras + escritas:
                    self.usadas.add(op.chave_raiz)
                    self.usadas.add(op.chave_raiz_original)
                    self.registrar_nome(op)
                    self.mapa_afi[op.chave_raiz].append(d.ref)
        if not d.seq_ativa:
            return
        controlados = self.mapear_controlados(d.seq_ativa, d)
        self.visitar(d.seq_ativa, VERDADEIRO, d, controlados)

    def visitar(self, seq, cond, d, controlados):
        for no in seq:
            if isinstance(no, NoRamo):
                finais = [self.visitar(perna, cond, d, controlados) for perna in no.pernas]
                cond = disjuncao(finais)
                continue
            nome = no.nome.upper()
            if nome not in CATALOGO:
                nome = no.nome
            leituras, escritas = self.classificar_args(no, d)
            entrada = self.eh_entrada(no)
            saidas = controlados.get(id(no), []) if entrada else self.saidas_do_no(no, d)
            for op in leituras:
                self.usadas.add(op.chave_raiz)
                self.usadas.add(op.chave_raiz_original)
                self.registrar_nome(op)
                self.leituras_ativas[op.chave_raiz].append(d.ref)
                bruto = (",".join(no.args)
                         if (nome in COMPARACOES or nome in ("LIM", "MEQ")) else op.original)
                self.mapa_leituras[op.chave_raiz].append(
                    {"ref": d.ref, "inst": nome, "raw": bruto, "saidas": saidas}
                )
            if escritas:
                operacao = Operacao(nome, no.args, d, cond, escritas)
                self.operacoes.append(operacao)
                for alvo in escritas:
                    self.registrar_escrita(nome, alvo, operacao, d)
            if entrada and nome != "AFI":
                cond = conjuncao(cond, self.atomo(no, d))
        return cond

    def registrar_leitura_st(self, texto, local, saidas):
        op = self.conferir_operando(texto, local)
        if op is None:
            return
        self.leituras_ativas[op.chave_raiz].append(local.ref)
        self.mapa_leituras[op.chave_raiz].append(
            {"ref": local.ref, "inst": "ST_READ", "raw": texto, "saidas": saidas}
        )

    def registrar_escrita_st(self, texto, local, ler, nome="ASSIGN(:=)"):
        op = self.conferir_operando(texto, local)
        if op is None:
            return None
        self.registrar_escrita(nome, op, None, local)
        for interno in re.findall(r"\[([^\]]*)\]", texto):
            for sub in extrair_operandos_expressao(interno):
                ler(sub)
        return op

    def indice_palavra(self, tokens, inicio, palavras):
        for k in range(inicio, len(tokens)):
            if tokens[k][0] == "id" and tokens[k][1].upper() in palavras:
                return k
        return len(tokens)

    def indice_ponto_virgula(self, tokens, inicio):
        profundidade = 0
        for k in range(inicio, len(tokens)):
            if tokens[k] in (("op", "("), ("op", "[")):
                profundidade += 1
            elif tokens[k] in (("op", ")"), ("op", "]")):
                profundidade -= 1
            elif tokens[k] == ("op", ";") and profundidade <= 0:
                return k
        return len(tokens)

    def indice_fecha_paren(self, tokens, abre):
        profundidade = 0
        for k in range(abre, len(tokens)):
            if tokens[k] == ("op", "("):
                profundidade += 1
            elif tokens[k] == ("op", ")"):
                profundidade -= 1
                if profundidade == 0:
                    return k
        return len(tokens)

    def tipar_st(self, tipador, tokens, ler):
        resultado = tipador.tipar(tokens)
        if tipador.falhou:
            for cadeia in extrair_operandos_tokens(tokens):
                ler(cadeia)
        return resultado

    def analisar_st(self, rot):
        local = LocalST(rot.programa, rot.nome, rot.escopo)
        codigo = remover_comentarios_st(rot.codigo_st)
        for palavra in re.findall(r"\w+", codigo):
            if not palavra.isascii():
                self.rel.adicionar(
                    "4.3", local.ref,
                    f"Identificador '{palavra}' contém caracteres não ASCII (acentos).",
                    "Use somente letras ASCII, números e '_'.",
                )
        tokens = tokenizar(codigo)
        n = len(tokens)
        saidas_st = []
        i = 0
        while i < n:
            if tokens[i][0] == "id" and tokens[i][1].upper() not in PALAVRAS_RESERVADAS:
                cadeia, j, _ = ler_cadeia(tokens, i)
                if j < n and tokens[j] == ("op", ":="):
                    saidas_st.append((extrair_tag_base(cadeia), "ASSIGN(:=)"))
                i = max(j, i + 1)
            else:
                i += 1

        def ler(texto):
            self.registrar_leitura_st(texto, local, saidas_st)

        tipador = TipadorExpressao(self, local, ao_ler=ler)
        i = 0
        while i < n:
            tipo, valor = tokens[i]
            maiusculo = valor.upper() if tipo == "id" else ""
            if maiusculo in ("IF", "ELSIF"):
                j = self.indice_palavra(tokens, i + 1, ("THEN",))
                self.tipar_st(tipador, tokens[i + 1:j], ler)
                i = j + 1
            elif maiusculo == "WHILE":
                j = self.indice_palavra(tokens, i + 1, ("DO",))
                self.tipar_st(tipador, tokens[i + 1:j], ler)
                i = j + 1
            elif maiusculo == "UNTIL":
                j = self.indice_palavra(tokens, i + 1, ("END_REPEAT",))
                self.tipar_st(tipador, tokens[i + 1:j], ler)
                i = j
            elif maiusculo == "CASE":
                j = self.indice_palavra(tokens, i + 1, ("OF",))
                self.tipar_st(tipador, tokens[i + 1:j], ler)
                i = j + 1
            elif maiusculo == "FOR":
                j = self.indice_palavra(tokens, i + 1, ("DO",))
                trecho = tokens[i + 1:j]
                if trecho and trecho[0][0] == "id":
                    cadeia, fim, _ = ler_cadeia(trecho, 0)
                    self.registrar_escrita_st(cadeia, local, ler)
                    resto = [
                        t for t in trecho[fim:]
                        if not (t[0] == "id" and t[1].upper() in ("TO", "BY"))
                        and t != ("op", ":=")
                    ]
                    for cad in extrair_operandos_tokens(resto):
                        ler(cad)
                i = j + 1
            elif tipo == "id" and maiusculo not in PALAVRAS_RESERVADAS:
                cadeia, j, _ = ler_cadeia(tokens, i)
                proximo = tokens[j] if j < n else None
                if proximo == ("op", ":="):
                    fim = self.indice_ponto_virgula(tokens, j + 1)
                    self.registrar_escrita_st(cadeia, local, ler)
                    resultado = self.tipar_st(tipador, tokens[j + 1:fim], ler)
                    cat_destino = self.categoria_arg(cadeia, local)[0]
                    self.verificar_atribuicao(cat_destino, resultado, local, cadeia)
                    i = fim + 1
                elif proximo == ("op", "("):
                    fim = self.indice_fecha_paren(tokens, j)
                    corpo = tokens[j + 1:fim]
                    chamada = cadeia.upper()
                    if chamada in CATALOGO or chamada in COMPLEXAS or chamada in self.ctx.aois:
                        for cad in extrair_operandos_tokens(corpo):
                            self.registrar_escrita_st(cad, local, ler, "ST_CALL")
                            ler(cad)
                    else:
                        for cad in extrair_operandos_tokens(corpo):
                            ler(cad)
                    i = fim + 1
                else:
                    i = max(j, i + 1)
            else:
                i += 1

    def nome_exibicao(self, chave):
        return self.nomes.get(chave) or chave.partition("::")[2]

    def nome_operando(self, chave):
        return self.nomes_operandos.get(chave) or chave.partition("::")[2]

    def raiz_da_chave(self, var):
        escopo, _, texto = var.partition("::")
        raiz = re.split(r"[.\[]", texto)[0]
        return escopo + "::" + raiz

    def raiz_morta(self, chave_raiz):
        escopo, _, nome = chave_raiz.partition("::")
        if ":" in nome or not nome.startswith(PREFIXOS_INTERNOS):
            return False
        info = self.ctx.simbolos.get(escopo, {}).get(nome)
        if info and (info.externo or info.tag_type == "Consumed"):
            return False
        return chave_raiz not in self.raizes_escritas

    def construir_arvore(self, chave_raiz, profundidade_max=None, visitados=None):
        """Constrói recursivamente a árvore de intertravamentos.

        O limite fixo de 6 níveis foi substituído por:
        - detecção de ciclos reais via `visitados` (garante parada em
          dependências circulares);
        - limite opcional `profundidade_max` (parametrizável pela CLI).
        """
        if visitados is None:
            visitados = set()
        if chave_raiz in visitados:
            return {"tag": chave_raiz, "ciclo": True, "produtores": []}
        if profundidade_max is not None and len(visitados) >= profundidade_max:
            return {"tag": chave_raiz, "truncado": True, "produtores": []}
        visitados = visitados | {chave_raiz}
        arvore = {"tag": chave_raiz, "produtores": []}
        for prod in self.produtores.get(chave_raiz, []):
            for cond in prod.get("condicoes", []):
                sub = self.construir_arvore(
                    cond["chave"], profundidade_max, visitados
                )
                arvore["produtores"].append({
                    "ref": prod["ref"], "tipo": prod["tipo"],
                    "condicao": cond, "subarvore": sub,
                })
        return arvore

    def verificar_globais(self):
        self.verificar_bobinas()
        self.verificar_blocos()
        self.verificar_conflito_scan()
        self.verificar_alcance()
        self.verificar_timers_sem_efeito()
        self.verificar_osciladores()
        self.verificar_pisca_sem_oscilador()
        self.verificar_intertravamento_opostas()
        self.verificar_entradas_fisicas()
        self.verificar_preset_zero()
        self.verificar_orfas()
        self.verificar_nomes_declarados()
        self.verificar_estrutura()

    def verificar_estrutura(self):
        proj = self.proj
        for rot in proj.rotinas:
            local = f"{rot.programa}/{rot.nome}"
            if rot.tipo not in ("RLL", "ST"):
                resumo = rot.extra.get("resumo", "")
                self.rel.adicionar(
                    "9.2", local,
                    f"Rotina {rot.tipo or 'de tipo desconhecido'} '{rot.nome}' não foi auditada"
                    + (f" ({resumo})." if resumo else "."),
                    "Revise esta lógica manualmente: as regras de ladder e ST não se aplicam a ela.",
                )
            ignoradas = rot.extra.get("st_edicoes_ignoradas")
            if ignoradas:
                self.rel.adicionar(
                    "9.4", local,
                    f"A rotina ST tem versões de edição online ({', '.join(ignoradas)}). "
                    "Foi auditada a versão original; as demais foram ignoradas.",
                    "Finalize ou descarte as edições online no Studio 5000 e exporte o projeto novamente.",
                )
            tipos_rll = rot.extra.get("rungs_edicao_online")
            if tipos_rll:
                self.rel.adicionar(
                    "9.4", local,
                    f"Há degraus com OnlineEditType ({', '.join(tipos_rll)}). Todos são analisados como lógica ativa, "
                    "o que pode duplicar degraus e gerar falsos positivos (ex: 3.1 double coil).",
                    "Finalize ou descarte as edições online no Studio 5000 e exporte o projeto novamente.",
                )
        if proj.modo_texto:
            return
        for prog in proj.programas:
            if prog["desabilitado"]:
                self.rel.adicionar(
                    "9.3", prog["nome"],
                    f"O programa '{prog['nome']}' está desabilitado (Disabled=true) e não executa.",
                )
        for tarefa in proj.tarefas:
            if tarefa["inibida"]:
                agendados = ", ".join(tarefa["programas"]) or "nenhum"
                self.rel.adicionar(
                    "9.3", f"Task {tarefa['nome']}",
                    f"A task '{tarefa['nome']}' está inibida; programas agendados que não executam: {agendados}.",
                )
        for modulo in proj.modulos:
            if modulo["inibido"]:
                self.rel.adicionar(
                    "9.3", f"Módulo {modulo['nome']}",
                    f"O módulo '{modulo['nome']}' ({modulo['catalogo']}) está inibido; suas E/S não são atualizadas.",
                )
        if proj.tarefas and proj.cabecalho.get("tipo_alvo") == "Controller":
            agendados = {p.lower() for t in proj.tarefas for p in t["programas"]}
            for prog in proj.programas:
                nome = prog["nome"].lower()
                if nome in agendados or nome in proj.programas_especiais or prog["pai"]:
                    continue
                self.rel.adicionar(
                    "9.1", prog["nome"],
                    f"O programa '{prog['nome']}' não está agendado em nenhuma task, então sua lógica nunca executa.",
                    "Agende o programa em uma task (Controller Organizer > Tasks) ou remova-o.",
                )

    def verificar_bobinas(self):
        for chave, por_instrucao in self.escritas.items():
            otes = por_instrucao.get("OTE", [])
            otls = por_instrucao.get("OTL", [])
            otus = por_instrucao.get("OTU", [])
            nome = self.nome_operando(chave)
            if len(otes) > 1:
                refs = [r for r, _ in otes]
                self.rel.adicionar(
                    "3.1", formatar_lista(refs, 3),
                    f"A tag '{nome}' possui {len(otes)} OTE em: {formatar_lista(refs, 10)}. "
                    f"Durante o scan o último degrau avaliado sobrescreve os anteriores.",
                    "Mantenha um único OTE por tag e una as condições com ramos paralelos.",
                )
            if otes and (otls or otus):
                refs_ote = [r for r, _ in otes]
                refs_latch = [r for r, _ in otls + otus]
                self.rel.adicionar(
                    "3.2", formatar_lista(refs_ote + refs_latch, 3),
                    f"A tag '{nome}' mistura OTE ({formatar_lista(refs_ote)}) "
                    f"com OTL/OTU ({formatar_lista(refs_latch)}); o OTE zera a tag sempre "
                    f"que sua linha for falsa e quebra o selo do OTL.",
                    "Use apenas OTE (com selo) ou apenas o par OTL/OTU.",
                )
                continue
            raiz = self.raiz_da_chave(chave)
            if otls and not otus and raiz not in self.escritas_palavra:
                refs = [r for r, _ in otls]
                self.rel.adicionar(
                    "3.3", formatar_lista(refs, 3),
                    f"A tag '{nome}' recebe OTL em {formatar_lista(refs)}, mas não possui "
                    f"nenhum OTU para desligá-la; a máquina fica travada após o primeiro disparo.",
                    "Crie a condição de reset com OTU na mesma tag.",
                )
            if otus and not otls and raiz not in self.escritas_livres:
                refs = [r for r, _ in otus]
                self.rel.adicionar(
                    "3.3", formatar_lista(refs, 3),
                    f"A tag '{nome}' recebe OTU em {formatar_lista(refs)}, mas nunca é "
                    f"acionada por OTL.",
                    "Inclua o OTL correspondente ou remova o OTU inútil.",
                    severidade="AVISO",
                )

    def verificar_blocos(self):
        for raiz, operacoes in self.blocos.items():
            nome = self.nome_exibicao(raiz)
            tempos = [op for op in operacoes if op.inst in BLOCOS_TEMPO]
            if len(tempos) > 1:
                refs = [op.degrau.ref for op in tempos]
                self.rel.adicionar(
                    "6.4", formatar_lista(refs, 3),
                    f"O temporizador '{nome}' é instanciado {len(tempos)} vezes em: "
                    f"{formatar_lista(refs, 10)}.",
                    "Use uma instrução por instância de TIMER.",
                )
            for instrucao in BLOCOS_CONTAGEM:
                repetidas = [op for op in operacoes if op.inst == instrucao]
                if len(repetidas) > 1:
                    refs = [op.degrau.ref for op in repetidas]
                    self.rel.adicionar(
                        "6.4", formatar_lista(refs, 3),
                        f"O contador '{nome}' possui {len(repetidas)} instruções "
                        f"{instrucao} em: {formatar_lista(refs, 10)}.",
                        "Use uma instrução CTU e uma CTD por instância de COUNTER.",
                    )

    def escrita_intermediaria(self, programa, rotina, acionamento, zeramento):
        raizes = set()
        for at in atomos(acionamento.cond):
            for meta in at[3]:
                raizes.add(meta[3])
        for indice in range(acionamento.degrau.indice + 1, zeramento.degrau.indice):
            if self.escritas_por_degrau.get((programa, rotina, indice), set()) & raizes:
                return True
        return False

    def verificar_conflito_scan(self):
        por_rotina = defaultdict(list)
        for op in self.operacoes:
            por_rotina[(op.degrau.programa, op.degrau.rotina)].append(op)
        for (programa, rotina), operacoes in por_rotina.items():
            acionamentos = [op for op in operacoes if op.inst == "OTL" or op.inst in BLOCOS]
            zeramentos = [op for op in operacoes if op.inst in ("OTU", "RES")]
            for z in zeramentos:
                for a in acionamentos:
                    if a.alvos[0].chave != z.alvos[0].chave:
                        continue
                    if a.degrau.indice >= z.degrau.indice:
                        continue
                    if not satisfativel(a.cond) or implica(a.cond, z.cond) is not True:
                        continue
                    if self.escrita_intermediaria(programa, rotina, a, z):
                        continue
                    nome = self.nome_operando(a.alvos[0].chave)
                    self.rel.adicionar(
                        "3.4",
                        f"{a.degrau.ref} -> {z.degrau.ref}",
                        f"A tag '{nome}' é acionada por {a.inst} em {a.degrau.ref} "
                        f"e zerada por {z.inst} em {z.degrau.ref} sem condição "
                        f"intermediária — o reset ocorre no mesmo scan do acionamento.",
                        "Separe o acionamento e o reset em degraus diferentes, idealmente "
                        "com uma tag de ciclo ou estado intermediário.",
                    )

    def exige_a_propria(self, cond, alvo):
        nomes = sorted(variaveis(cond))
        livres = [n for n in nomes if self.raiz_da_chave(n) != alvo]
        proprios = [n for n in nomes if self.raiz_da_chave(n) == alvo]
        if len(livres) > 14:
            return False
        for combinacao in itertools.product((False, True), repeat=len(livres)):
            valores = dict(zip(livres, combinacao))
            for nome in proprios:
                valores[nome] = False
            if avaliar(cond, valores):
                return False
        return True

    def verificar_alcance(self):
        grafo = defaultdict(set)
        for alvo, produtores in self.produtores.items():
            for prod in produtores:
                if prod["tipo"] in ("OTU", "RES"):
                    continue
                cond = prod.get("cond", VERDADEIRO)
                if self.exige_a_propria(cond, alvo) and alvo in variaveis_raiz(self, cond):
                    self.rel.adicionar(
                        "3.5", prod["ref"],
                        f"A tag '{self.nome_operando(alvo)}' só pode ser acionada se ela própria "
                        f"já estiver ligada (sem ramo paralelo de partida).",
                        "Inclua uma condição de partida em paralelo com o contato de selo.",
                    )
                for at in atomos(cond):
                    if not at[2]:
                        continue
                    for meta in at[3]:
                        if meta[3] != alvo:
                            grafo[alvo].add(meta[3])
        for componente in componentes_fortes(grafo):
            if len(componente) <= 1:
                continue
            nomes = [self.nome_exibicao(c) for c in componente]
            self.rel.adicionar(
                "3.5", formatar_lista(componente, 3),
                f"Dependência circular mútua detectada entre: {formatar_lista(nomes, 6)}.",
                "Reorganize os intertravamentos para eliminar o ciclo fechado.",
            )

    def verificar_timers_sem_efeito(self):
        for raiz, operacoes in self.blocos.items():
            for op in operacoes:
                if op.inst not in BLOCOS_TEMPO:
                    continue
                if not op.alvos:
                    continue
                alvo = op.alvos[0]
                lido = any(
                    re.search(r"\.(dn|tt|en)\b", leitura["raw"], re.IGNORECASE)
                    for leitura in self.mapa_leituras.get(alvo.chave_raiz, [])
                )
                if not lido:
                    self.rel.adicionar(
                        "2.4", op.degrau.ref,
                        f"O temporizador '{self.nome_exibicao(raiz)}' ({op.inst}) não "
                        f"tem seu bit .DN lido em nenhum ponto do programa.",
                        "Se o timer não controla nada, remova-o; caso contrário, leia o "
                        "bit .DN (ou .TT) para que ele tenha efeito.",
                    )

    def verificar_osciladores(self):
        depende = defaultdict(set)
        for raiz, operacoes in self.blocos.items():
            for op in operacoes:
                if op.inst not in BLOCOS_TEMPO:
                    continue
                for at in atomos(op.cond):
                    for meta in at[3]:
                        if (meta[0] in ("XIC", "XIO")
                                and re.search(r"\.(dn|tt)\b", meta[1], re.IGNORECASE)
                                and meta[3] in self.blocos):
                            depende[raiz].add(meta[3])
        osciladores = set()
        for raiz, alvos in depende.items():
            if raiz in alvos:
                osciladores.add(raiz)
            for outro in alvos:
                if raiz in depende.get(outro, ()):
                    osciladores.update((raiz, outro))
        self.osciladores = osciladores
        for raiz in sorted(osciladores):
            op = self.blocos[raiz][0]
            self.rel.adicionar(
                "5.3", op.degrau.ref,
                f"O temporizador '{self.nome_exibicao(raiz)}' participa de um oscilador cíclico "
                f"(reinício por .DN/.TT); comportamento esperado.",
            )

    def verificar_pisca_sem_oscilador(self):
        for op in self.operacoes:
            if op.inst not in ("OTE", "OTL") or not op.alvos:
                continue
            if not RE_NOME_PISCA.search(op.alvos[0].original):
                continue
            for at in atomos(op.cond):
                for meta in at[3]:
                    if (meta[0] in ("XIC", "XIO")
                            and re.search(r"\.dn\b", meta[1], re.IGNORECASE)
                            and meta[3] in self.blocos
                            and meta[3] not in self.osciladores):
                        self.rel.adicionar(
                            "5.5", op.degrau.ref,
                            f"'{op.alvos[0].original}' parece um sinal de pisca acionado por "
                            f"'{meta[1]}', mas o temporizador '{self.nome_exibicao(meta[3])}' não "
                            f"se reinicia sozinho: depois do primeiro ciclo o bit .DN permanece em 1 "
                            f"e a saída não pisca.",
                            "Use dois temporizadores (o .DN de um habilita o outro e o do outro "
                            "desabilita o primeiro) ou XIO(Tmr.DN) na habilitação do próprio TON.",
                        )

    def contraparte(self, chave):
        escopo, _, nome = chave.partition("::")
        for a, b in PARES_OPOSTOS:
            for x, y in ((a, b), (b, a)):
                if x in nome:
                    candidato = f"{escopo}::{nome.replace(x, y, 1)}"
                    if candidato != chave and candidato in self.produtores:
                        return candidato
        return None

    def verificar_intertravamento_opostas(self):
        vistos = set()
        for chave in list(self.produtores):
            outra = self.contraparte(chave)
            if outra is None:
                continue
            par = frozenset((chave, outra))
            if par in vistos:
                continue
            vistos.add(par)
            sem_bloqueio, refs = [], []
            for alvo, oposta in ((chave, outra), (outra, chave)):
                ops = [
                    op for op in self.operacoes
                    if op.inst in ("OTE", "OTL") and op.alvos and op.alvos[0].chave_raiz == alvo
                ]
                for op in ops:
                    bloqueia = any(
                        meta[0] == "XIO" and meta[3] == oposta
                        for at in atomos(op.cond) for meta in at[3]
                    )
                    if not bloqueia:
                        if self.nome_exibicao(alvo) not in sem_bloqueio:
                            sem_bloqueio.append(self.nome_exibicao(alvo))
                        refs.append(op.degrau.ref)
            if sem_bloqueio:
                self.rel.adicionar(
                    "3.6", formatar_lista(refs, 3),
                    f"As saídas '{self.nome_exibicao(chave)}' e '{self.nome_exibicao(outra)}' "
                    f"parecem comandar sentidos opostos, mas {formatar_lista(sem_bloqueio)} "
                    f"não tem XIO da saída oposta na condição; as duas podem ligar ao mesmo tempo.",
                    "Inclua XIO(saída oposta) na condição de cada saída.",
                )

    def verificar_entradas_fisicas(self):
        for chave_raiz, refs in self.escritas_palavra.items():
            escopo, _, nome = chave_raiz.partition("::")
            info = self.ctx.simbolos.get(escopo, {}).get(nome)
            if info is None:
                continue
            if nome.startswith(PREFIXOS_ENTRADA) or (
                info.externo and info.tag_type == "Consumed"
            ):
                self.rel.adicionar(
                    "6.3", formatar_lista(refs, 3),
                    f"A entrada física '{self.nome_exibicao(chave_raiz)}' é sobrescrita "
                    f"por instrução de escrita em: {formatar_lista(refs, 6)}.",
                    "Não escreva em entradas físicas; escreva em tags internas e "
                    "use-as na lógica.",
                )

    def verificar_preset_zero(self):
        for raiz, operacoes in self.blocos.items():
            for op in operacoes:
                if op.inst not in BLOCOS or len(op.args) < 2:
                    continue
                preset = op.args[1].strip()
                if preset == "0":
                    self.rel.adicionar(
                        "6.5", op.degrau.ref,
                        f"O bloco '{op.inst}' em '{self.nome_exibicao(raiz)}' usa preset 0, "
                        f"que dispara imediatamente.",
                        "Verifique se o preset zero é intencional (pode causar falsos "
                        "acionamentos).",
                    )

    def verificar_orfas(self):
        for chave_raiz in list(self.leituras_ativas):
            if not self.raiz_morta(chave_raiz):
                continue
            refs = self.leituras_ativas[chave_raiz]
            nome = self.nome_exibicao(chave_raiz)
            self.rel.adicionar(
                "5.4", formatar_lista(refs, 3),
                f"A tag '{nome}' é lida em {formatar_lista(refs, 6)} mas não possui "
                f"nenhum produtor no projeto.",
                "Declare o produtor (entrada externa, MOV, OTL etc.) ou remova a leitura.",
            )
        for chave_raiz in self.raizes_escritas:
            if chave_raiz not in self.leituras_ativas and self.raiz_morta(chave_raiz):
                refs = [r for r, _ in self.escritas.get(
                    chave_raiz, {}).get("OTE", [])] or [r for r in self.escritas_palavra.get(chave_raiz, [])]
                if not refs:
                    continue
                self.rel.adicionar(
                    "6.2", formatar_lista(refs, 3),
                    f"A tag '{self.nome_exibicao(chave_raiz)}' é escrita, mas nunca lida.",
                    "Remova a escrita ou consuma a tag em alguma lógica de controle.",
                )

    def verificar_nomes_declarados(self):
        for escopo, simbolos in self.ctx.simbolos.items():
            if escopo.startswith("AOI:"):
                continue
            for nome_lower, info in simbolos.items():
                if info.tag_type == "Parameter":
                    continue
                self.validar_nome(info.nome, f"{escopo}::{info.nome}")



def carregar_entrada(caminho, tags_path=None):
    p = Path(caminho)
    if p.suffix.lower() == ".l5x":
        return carregar_projeto(ler_l5x(caminho))
    texto = p.read_text(encoding="utf-8", errors="replace")
    tags = carregar_tags_arquivo(tags_path) if tags_path else None
    return projeto_de_texto(texto, tags)


def imprimir_relatorio(rel, fmt="text"):
    if fmt == "json":
        print(json.dumps(
            {"cabecalho": rel.contagem(),
             "itens": [a.como_dict() for a in rel.ordenados()]},
            indent=2, ensure_ascii=False,
        ))
        return
    contagem = rel.contagem()
    print(f"Resumo: {contagem['ERRO']} erro(s), {contagem['AVISO']} aviso(s), "
          f"{contagem['INFO']} info(s).")
    for item in rel.ordenados():
        print(item.como_texto())
        print()


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Auditor de lógica L5X / Ladder ASCII do Vitheorem."
    )
    parser.add_argument("entrada", help="Arquivo .L5X ou texto ladder.")
    parser.add_argument("--tags", help="Arquivo CSV de tags (nome;tipo;dims).")
    parser.add_argument("--json", action="store_true", help="Saída em JSON.")
    parser.add_argument(
        "--max-profundidade", type=int, default=None,
        help="limite opcional de profundidade na árvore de "
             "intertravamentos. Se omitido, usa apenas detecção de ciclos.",
    )
    parser.add_argument(
        "--arvore", help="Construir árvore de intertravamentos para a tag informada.",
    )
    args = parser.parse_args(argv)

    try:
        projeto = carregar_entrada(args.entrada, args.tags)
    except (OSError, ET.ParseError, ValueError) as e:
        print(f"Falha ao carregar '{args.entrada}': {e}", file=sys.stderr)
        return 2

    auditor = AuditorLadder(projeto, max_profundidade=args.max_profundidade)
    rel = auditor.executar()

    if args.arvore:
        chave = f"controller::{args.arvore.lower()}"
        if chave not in auditor.produtores:
            for k in auditor.produtores:
                if k.endswith("::" + args.arvore.lower()):
                    chave = k
                    break
        arvore = auditor.construir_arvore(chave, auditor.max_profundidade)
        print(json.dumps(arvore, indent=2, ensure_ascii=False))

    imprimir_relatorio(rel, "json" if args.json else "text")
    return 1 if rel.contagem()["ERRO"] else 0


MARCADOR_ARVORE = "=== ARVORE DE INTERTRAVAMENTOS E DEPENDENCIAS (BACKTRACKING) ==="
PROFUNDIDADE_ARVORE_PADRAO = 6


def rotulo_condicao_arvore(auditor, chave):
    escopo, _, nome = chave.partition("::")
    info = auditor.ctx.simbolos.get(escopo, {}).get(nome)
    if info is None and auditor.ctx.declaracoes and ":" not in nome:
        return "TAG NAO DECLARADA NO PROJETO"
    if nome.startswith(PREFIXOS_ENTRADA) or (
        info is not None and (info.externo or info.tag_type == "Consumed")
    ):
        return "ENTRADA FISICA DE CAMPO"
    if chave in auditor.produtores:
        return "INTERTRAVAMENTO INTERNO"
    if auditor.raiz_morta(chave):
        return "BLOQUEIO RAIZ: TAG MORTA (NUNCA ESCRITA)"
    return "SEM PRODUTOR IDENTIFICADO"


def aviso_estrutura_arvore(auditor, cond):
    if cond["inst"] not in ("XIC", "XIO"):
        return ""
    escopo = cond["chave"].partition("::")[0]
    op = auditor.ctx.operando(cond["raw"], escopo)
    if not op.valido or op.acessos:
        return ""
    resultado = auditor.ctx.resolver_tipo(op)
    if resultado.erro or resultado.dims or resultado.tipo not in ESTRUTURAS_BLOCO:
        return ""
    return (f" [ATENCAO 2.2: estrutura {resultado.tipo} usada como BOOL; "
            f"use .DN, .TT ou .EN]")


def linhas_subarvore(auditor, chave, prefixo, caminho, profundidade, limite, mostrados, origem):
    linhas = []
    produtores = auditor.produtores.get(chave, [])
    for i, prod in enumerate(produtores):
        ultimo = i == len(produtores) - 1
        ramo = "└── " if ultimo else "├── "
        continuacao = "    " if ultimo else "│   "
        condicoes = prod.get("condicoes", [])
        cabecalho = f"{prefixo}{ramo}[{prod['tipo']} em {prod['ref']}]"
        if any(c["chave"] == chave for c in condicoes):
            cabecalho += " [SELO/RETENCAO]"
        linhas.append(cabecalho)
        filhos = [c for c in condicoes if c["chave"] != chave]
        filhos += [dict(c, invalida=True) for c in prod.get("condicoes_invalidas", [])]
        if not filhos:
            linhas.append(f"{prefixo}{continuacao}└── (Acionamento direto incondicional)")
            continue
        for j, cond in enumerate(filhos):
            ultimo_filho = j == len(filhos) - 1
            ramo_filho = "└── " if ultimo_filho else "├── "
            continuacao_filho = "    " if ultimo_filho else "│   "
            if cond.get("invalida"):
                linhas.append(
                    f"{prefixo}{continuacao}{ramo_filho}{cond['inst']}({cond['raw']}) -> "
                    "[CONDICAO INVALIDA: EXPRESSAO NO LUGAR DE ENDERECO BOOL; use GRT/LES/GEQ/LEQ/EQU/NEQ]"
                )
                continue
            rotulo = rotulo_condicao_arvore(auditor, cond["chave"])
            em_ciclo = cond["chave"] in caminho
            if em_ciclo:
                rotulo = "DEPENDENCIA CIRCULAR (JA EXPANDIDA NESTE CAMINHO)"
            linhas.append(
                f"{prefixo}{continuacao}{ramo_filho}{cond['inst']}({cond['raw']}) -> [{rotulo}]"
                f"{aviso_estrutura_arvore(auditor, cond)}"
            )
            if rotulo == "INTERTRAVAMENTO INTERNO":
                recuo = f"{prefixo}{continuacao}{continuacao_filho}"
                if cond["chave"] in mostrados:
                    linhas.append(f"{recuo}└── (detalhado na árvore de {mostrados[cond['chave']]})")
                elif profundidade >= limite:
                    linhas.append(f"{recuo}└── (profundidade maxima atingida)")
                else:
                    mostrados[cond["chave"]] = origem
                    linhas.extend(linhas_subarvore(
                        auditor, cond["chave"], recuo,
                        caminho | {cond["chave"]}, profundidade + 1, limite,
                        mostrados, origem,
                    ))
    return linhas


def gerar_texto_arvore(auditor, limite=None):
    limite = limite or auditor.max_profundidade or PROFUNDIDADE_ARVORE_PADRAO
    blocos = []
    mostrados = {}
    for chave in auditor.produtores:
        escopo, _, nome = chave.partition("::")
        info = auditor.ctx.simbolos.get(escopo, {}).get(nome)
        tipo = info.tipo if info is not None and info.tipo else "?"
        if info is not None and info.dimensoes:
            tipo += "[" + ",".join(str(x) for x in info.dimensoes) + "]"
        titulo = auditor.nome_exibicao(chave)
        linhas = [f"ALVO: {titulo} ({tipo})"]
        if chave in mostrados:
            linhas.append(f"└── (detalhado na árvore de {mostrados[chave]})")
        else:
            mostrados[chave] = titulo
            linhas.extend(linhas_subarvore(
                auditor, chave, "", frozenset([chave]), 1, limite, mostrados, titulo,
            ))
        blocos.append("\n".join(linhas))
    if not blocos:
        return "(Nenhum produtor de lógica encontrado no projeto)"
    return "\n\n".join(blocos)


LIMITE_MODULOS_CONTEXTO = 80


def linhas_estrutura(projeto):
    linhas = []
    cab = projeto.cabecalho
    if cab.get("controlador"):
        partes = [f"Nome: {cab['controlador']}"]
        if cab.get("processador"):
            partes.append(f"Processador: {cab['processador']}")
        if cab.get("firmware"):
            partes.append(f"Firmware: {cab['firmware']}")
        linhas.append("=== CONTROLADOR ===")
        linhas.append(" | ".join(partes))
        if cab.get("descricao_controlador"):
            linhas.append(f"Descrição: {cab['descricao_controlador']}")
        linhas.append("")
    if projeto.tarefas:
        linhas.append(f"=== TASKS E PROGRAMAS AGENDADOS ({len(projeto.tarefas)}) ===")
        for t in projeto.tarefas:
            detalhes = [t["tipo"] or "?"]
            if t["taxa"]:
                detalhes.append(f"{t['taxa']} ms")
            if t["prioridade"]:
                detalhes.append(f"prioridade {t['prioridade']}")
            if t["watchdog"]:
                detalhes.append(f"watchdog {t['watchdog']} ms")
            if t["inibida"]:
                detalhes.append("INIBIDA")
            linhas.append(f"- {t['nome']} [{', '.join(detalhes)}]: {', '.join(t['programas']) or '(nenhum programa)'}")
        linhas.append("")
    if projeto.modulos:
        linhas.append(f"=== MÓDULOS DE I/O ({len(projeto.modulos)}) ===")
        for m in projeto.modulos[:LIMITE_MODULOS_CONTEXTO]:
            pai = f" | pai: {m['pai']}:{m['porta']}" if m["pai"] else ""
            inibido = " | INIBIDO" if m["inibido"] else ""
            linhas.append(f"- {m['nome']} | {m['catalogo'] or '?'}{pai}{inibido}")
        if len(projeto.modulos) > LIMITE_MODULOS_CONTEXTO:
            linhas.append(f"... e mais {len(projeto.modulos) - LIMITE_MODULOS_CONTEXTO} módulo(s) omitido(s)")
        linhas.append("")
    return linhas


def montar_contexto(projeto, relatorio, auditor=None):
    linhas = []
    linhas.append("=== CABEÇALHO DO PROJETO ===")
    linhas.append(f"Versão: {projeto.cabecalho.get('versao')}")
    linhas.append(f"Alvo: {projeto.cabecalho.get('nome_alvo')} ({projeto.cabecalho.get('tipo_alvo')})")
    linhas.append("")
    linhas.extend(linhas_estrutura(projeto))
    linhas.append("=== RELATÓRIO DE PRÉ-AUDITORIA ESTÁTICA (PYTHON) ===")
    contagem = relatorio.contagem()
    linhas.append(f"Total: {contagem['ERRO']} erro(s), {contagem['AVISO']} aviso(s), {contagem['INFO']} info(s)")
    for item in relatorio.ordenados():
        linhas.append(item.como_linha())
    if auditor is not None:
        linhas.append("")
        linhas.append(MARCADOR_ARVORE)
        linhas.append(gerar_texto_arvore(auditor))
    return "\n".join(linhas)


def extrair_contexto_l5x(caminho_arquivo):
    """Levanta ErroL5X (subclasse de ValueError) se o arquivo não existir, estiver corrompido ou não for um L5X."""
    projeto = carregar_projeto(ler_l5x(caminho_arquivo))
    auditor = AuditorLadder(projeto)
    relatorio = auditor.executar()
    return montar_contexto(projeto, relatorio, auditor)


if __name__ == "__main__":
    sys.exit(main())
