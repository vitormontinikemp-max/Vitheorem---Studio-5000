import os
from datetime import datetime
from pathlib import Path
import xml.sax.saxutils as saxutils

def gerar_rotina_st_l5x(
    nome_rotina: str,
    codigo_st: str,
    tags: list[dict] = None,
    versao_studio: str = "35.00",
    pasta_saida: str = "saida_l5x"
) -> str:
    """
    Gera um arquivo .L5X de uma Rotina em Texto Estruturado (ST)
    pronto para ser importado no Studio 5000 (Import Routine).
    
    tags: lista de dicts, ex: [{"nome": "Out_AlmCartaoCheio", "tipo": "BOOL", "descricao": "Alarme > 80%"}]
    """
    Path(pasta_saida).mkdir(parents=True, exist_ok=True)
    tags = tags or []
    
    # Data no formato esperado pelo cabeçalho XML da Rockwell
    data_export = datetime.now().strftime("%a %b %d %H:%M:%S %Y")
    
    # 1. Monta o bloco XML das Tags
    xml_tags = []
    for tag in tags:
        nome = tag["nome"]
        tipo = tag.get("tipo", "BOOL")
        desc = saxutils.escape(tag.get("descricao", ""))
        
        # Valor inicial padrão conforme o tipo
        valor_padrao = "0.0" if tipo == "REAL" else "0"
        
        xml_tags.append(f"""        <Tag Name="{nome}" TagType="Base" DataType="{tipo}" Constant="false" ExternalAccess="Read/Write">
          <Description><![CDATA[{desc}]]></Description>
          <Data Format="L5K"><![CDATA[{valor_padrao}]]></Data>
        </Tag>""")
    
    bloco_tags = "\n".join(xml_tags)

    # 2. Monta as linhas do Texto Estruturado (<Line Number="X"><![CDATA[...]]></Line>)
    linhas_st = codigo_st.strip().splitlines()
    xml_linhas = []
    for idx, linha in enumerate(linhas_st):
        xml_linhas.append(f'            <Line Number="{idx}"><![CDATA[{linha}]]></Line>')
    
    bloco_codigo = "\n".join(xml_linhas)

    # 3. Template oficial de exportação de Rotina do Studio 5000
    conteudo_l5x = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<RSLogix5000Content SchemaRevision="1.0" SoftwareRevision="{versao_studio}" TargetName="{nome_rotina}" TargetType="Routine" TargetSubType="ST" ContainsContext="true" ExportDate="{data_export}" ExportOptions="References NoRawData L5KData DecoratedData Context Dependencies ForceProtectedEncoding AllProjDocTrans">
  <Controller Use="Context" Name="Controller_IA">
    <Tags Use="Context">
{bloco_tags}
    </Tags>
    <Programs Use="Context">
      <Program Use="Context" Name="MainProgram">
        <Routines Use="Context">
          <Routine Use="Target" Name="{nome_rotina}" Type="ST">
            <STContent>
{bloco_codigo}
            </STContent>
          </Routine>
        </Routines>
      </Program>
    </Programs>
  </Controller>
</RSLogix5000Content>"""

    caminho_final = Path(pasta_saida) / f"{nome_rotina}.L5X"
    caminho_final.write_text(conteudo_l5x, encoding="utf-8")
    return str(caminho_final)

# --- TESTE DO GERADOR ---
if __name__ == "__main__":
    codigo_exemplo = """
/* Rotina gerada automaticamente pela IA */
IF (SDCard.Val_TotalSize > 0) THEN
    Val_PercentualUso := (DINT_TO_REAL(SDCard.Val_UsedSize) / DINT_TO_REAL(SDCard.Val_TotalSize)) * 100.0;
    Out_AlmCartaoCheio := (Val_PercentualUso > 80.0);
ELSE
    Val_PercentualUso := 0.0;
    Out_AlmCartaoCheio := 0;
END_IF;
"""
    tags_exemplo = [
        {"nome": "Out_AlmCartaoCheio", "tipo": "BOOL", "descricao": "Alarme de cartao SD acima de 80%"},
        {"nome": "Val_PercentualUso", "tipo": "REAL", "descricao": "Percentual ocupado do cartao SD"}
    ]
    
    arquivo_gerado = gerar_rotina_st_l5x("Alm_SDCardFull", codigo_exemplo, tags_exemplo)
    print(f"Arquivo .L5X gerado com sucesso em: {arquivo_gerado}")