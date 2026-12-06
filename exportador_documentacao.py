import csv
import io
from typing import List, Dict


def _classificar_funcao_tag(nome: str, tipo: str) -> Dict[str, str]:
    n_low = nome.lower()
    t_up = tipo.upper()

    if n_low.startswith("inp_"):
        categoria = "Entrada de Campo (I/O)"
        if t_up == "REAL":
            sinal = "Entrada Analogica (AI)"
        else:
            sinal = "Entrada Digital (DI)"
        acesso_ihm = "Leitura (R)"
    elif n_low.startswith("out_"):
        categoria = "Saida de Campo (I/O)"
        if t_up == "REAL":
            sinal = "Saida Analogica (AO)"
        else:
            sinal = "Saida Digital (DO)"
        acesso_ihm = "Leitura (R)"
    elif n_low.startswith("cfg_"):
        categoria = "Parametro / Setpoint IHM"
        sinal = "Setpoint Numerico"
        acesso_ihm = "Leitura/Escrita (R/W)"
    elif n_low.startswith("alm_"):
        categoria = "Alarme / Intertravamento"
        sinal = "Bit de Alarme (ISA-18.2)"
        acesso_ihm = "Trigger de Alarme"
    elif n_low.startswith("val_"):
        categoria = "Variavel de Processo (PV)"
        sinal = "Leitura Engenharia"
        acesso_ihm = "Leitura (R)"
    elif n_low.startswith("tmr_") or t_up == "TIMER":
        categoria = "Temporizador Interno"
        sinal = "Estrutura TIMER"
        acesso_ihm = "Diagnostico (.ACC/.PRE)"
    elif n_low.startswith("cnt_") or t_up == "COUNTER":
        categoria = "Contador Interno"
        sinal = "Estrutura COUNTER"
        acesso_ihm = "Diagnostico (.ACC/.PRE)"
    else:
        categoria = "Memoria Interna (Status)"
        sinal = "Bit/Registro Interno"
        acesso_ihm = "Leitura (R)"

    return {
        "categoria": categoria,
        "sinal": sinal,
        "acesso_ihm": acesso_ihm,
    }


def gerar_tabela_mapa_io(tags: List[Dict[str, str]], nome_rotina: str) -> List[Dict[str, str]]:
    linhas = []

    for idx, t in enumerate(tags):
        nome = t.get("nome", "")
        tipo = t.get("tipo", "BOOL").upper()
        desc = t.get("descricao", "")
        meta = _classificar_funcao_tag(nome, tipo)

        linha = {
            "Item": f"{idx + 1:02d}",
            "Tag_Logix": nome,
            "DataType": tipo,
            "Categoria_Engenharia": meta["categoria"],
            "Tipo_Sinal": meta["sinal"],
            "Acesso_IHM": meta["acesso_ihm"],
            "Rotina": nome_rotina,
            "Descricao_Tecnica": desc,
        }
        linhas.append(linha)

    return linhas


def gerar_csv_studio5000(tags: List[Dict[str, str]]) -> str:
    buffer = io.StringIO()
    buffer.write("0.3\n")
    writer = csv.writer(buffer, quoting=csv.QUOTE_MINIMAL)
    cabecalho = ["TYPE", "SCOPE", "NAME", "DESCRIPTION", "DATATYPE", "SPECIFIER", "ATTRIBUTES"]
    writer.writerow(cabecalho)

    for t in tags:
        nome = t.get("nome", "")
        tipo = t.get("tipo", "BOOL").upper()
        desc = t.get("descricao", "")

        radix = ""
        if tipo == "REAL":
            radix = "Float"
        elif tipo in {"DINT", "INT", "SINT"}:
            radix = "Decimal"

        if radix:
            attr = f"(RADIX := {radix}, Constant := false, ExternalAccess := Read/Write)"
        else:
            attr = "(Constant := false, ExternalAccess := Read/Write)"

        linha = ["TAG", "", nome, desc, tipo, "", attr]
        writer.writerow(linha)

    return buffer.getvalue()


def gerar_csv_factorytalk_ihm(tags: List[Dict[str, str]], topico_plc: str = "PLC_Principal") -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, quoting=csv.QUOTE_MINIMAL)
    cabecalho = ["Tag Name", "Tag Type", "Data Type", "Description", "Read/Write", "Address", "Min", "Max", "Scale", "Offset"]
    writer.writerow(cabecalho)

    for t in tags:
        nome = t.get("nome", "")
        tipo = t.get("tipo", "BOOL").upper()
        desc = t.get("descricao", "")
        meta = _classificar_funcao_tag(nome, tipo)

        if tipo in {"TIMER", "COUNTER"}:
            linha_pre = [f"{nome}_PRE", "Analog", "Long Integer", f"{desc} (Preset)", "R/W", f"[{topico_plc}]{nome}.PRE", "0", "2147483647", "1", "0"]
            linha_acc = [f"{nome}_ACC", "Analog", "Long Integer", f"{desc} (Acumulado)", "R", f"[{topico_plc}]{nome}.ACC", "0", "2147483647", "1", "0"]
            linha_dn = [f"{nome}_DN", "Digital", "Default", f"{desc} (Concluido)", "R", f"[{topico_plc}]{nome}.DN", "", "", "", ""]
            writer.writerow(linha_pre)
            writer.writerow(linha_acc)
            writer.writerow(linha_dn)
            continue

        if tipo == "BOOL":
            ft_type = "Digital"
            ft_dtype = "Default"
            min_v = ""
            max_v = ""
            scale = ""
            offset = ""
        else:
            ft_type = "Analog"
            scale = "1"
            offset = "0"
            if tipo == "REAL":
                ft_dtype = "Floating Point"
                min_v = "0.0"
                max_v = "100.0"
            else:
                ft_dtype = "Long Integer"
                min_v = "0"
                max_v = "32767"

        if "Escrita" in meta["acesso_ihm"]:
            rw = "R/W"
        else:
            rw = "R"

        endereco = f"[{topico_plc}]{nome}"
        linha = [nome, ft_type, ft_dtype, desc, rw, endereco, min_v, max_v, scale, offset]
        writer.writerow(linha)

    return buffer.getvalue()


def gerar_csv_mapa_engenharia(tags: List[Dict[str, str]], nome_rotina: str) -> str:
    tabela = gerar_tabela_mapa_io(tags, nome_rotina)

    if not tabela:
        return ""

    buffer = io.StringIO()
    colunas = list(tabela[0].keys())
    writer = csv.DictWriter(buffer, fieldnames=colunas, delimiter=";")
    writer.writeheader()
    writer.writerows(tabela)

    return buffer.getvalue()