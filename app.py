import streamlit as st
import streamlit.components.v1 as components
import json
import tempfile
import os
import importlib
import re
import uuid
import pandas as pd

import parser_l5x
import motor_healer_l5x
import renderizador_ladder
import exportador_documentacao

importlib.reload(parser_l5x)
importlib.reload(motor_healer_l5x)
importlib.reload(renderizador_ladder)
importlib.reload(exportador_documentacao)

from parser_l5x import extrair_contexto_l5x
from motor_healer_l5x import RockwellCodeHealer, construir_xml_l5x
from renderizador_ladder import renderizar_rotina_ladder_svg
from exportador_documentacao import (
    gerar_tabela_mapa_io,
    gerar_csv_studio5000,
    gerar_csv_factorytalk_ihm,
    gerar_csv_mapa_engenharia
)

URL_LOGO = "https://i.postimg.cc/MThSS2bC/vitheorem-simbol.png"

MARCADOR_ARVORE = "=== ARVORE DE INTERTRAVAMENTOS E DEPENDENCIAS (BACKTRACKING) ==="

PROVEDORES_MODELOS = {
    "Groq": ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "llama-3.3-70b-versatile"],
    "OpenAI": [
        "gpt-6-astra", "gpt-6-sol", "gpt-6-luna",
        "gpt-5.6-sol", "gpt-5.6-terra", "gpt-5.6-luna",
        "gpt-5.4", "gpt-5.4-mini", "gpt-4o"
    ],
    "Google Gemini": [
        "gemini-4-argon", "gemini-4-carbon", "gemini-4-neon", "gemini-4-hydrogen",
        "gemini-2.5-pro", "gemini-2.5-flash"
    ],
    "Anthropic Claude": [
        "claude-opus-4-20250514", "claude-sonnet-4-20250514",
        "claude-3-7-sonnet-latest", "claude-3-5-sonnet-latest",
        "claude-3-5-haiku-latest", "claude-3-opus-latest", "claude-3-haiku-20240307"
    ],
    "OpenRouter": [
        "openai/gpt-oss-120b:free", "meta-llama/llama-3.3-70b-instruct:free",
        "qwen/qwen3-coder:free", "z-ai/glm-4.5-air:free", "deepseek/deepseek-r1:free"
    ],
    "Hugging Face": [
        "openai/gpt-oss-120b", "meta-llama/Llama-3.3-70B-Instruct",
        "Qwen/Qwen3-235B-A22B-Instruct-2507", "deepseek-ai/DeepSeek-V3"
    ],
    "Cohere": ["command-a-03-2025", "command-r-plus-08-2024", "command-r-08-2024"],
    "Fireworks AI": [
        "accounts/fireworks/models/gpt-oss-120b",
        "accounts/fireworks/models/llama-v3p3-70b-instruct",
        "accounts/fireworks/models/deepseek-v3",
        "accounts/fireworks/models/qwen3-235b-a22b"
    ],
    "DeepInfra": [
        "openai/gpt-oss-120b", "meta-llama/Llama-3.3-70B-Instruct",
        "deepseek-ai/DeepSeek-V3", "Qwen/Qwen3-235B-A22B"
    ],
    "Ollama": ["gpt-oss:20b", "llama3.3", "qwen3", "deepseek-r1"],
    "LM Studio": ["openai/gpt-oss-20b", "qwen/qwen3-30b-a3b", "meta-llama-3.1-8b-instruct"],
    "Puter": ["claude-sonnet-5", "gpt-5-nano", "gemini-2.5-flash", "deepseek-chat"],
    "SambaNova": [
        "gpt-oss-120b", "Meta-Llama-3.3-70B-Instruct", "DeepSeek-V3.1", "Qwen3-235B"
    ],
    "Novita AI": [
        "openai/gpt-oss-120b", "meta-llama/llama-3.3-70b-instruct",
        "deepseek/deepseek-v3-0324", "qwen/qwen3-235b-a22b-fp8"
    ],
    "Kado": ["kado", "kado-overflow"],
    "NVIDIA NIM": [
        "openai/gpt-oss-120b", "meta/llama-3.3-70b-instruct",
        "deepseek-ai/deepseek-v3.1", "qwen/qwen3-235b-a22b",
        "nvidia/llama-3.3-nemotron-super-49b-v1"
    ],
    "Cloudflare Workers AI": [
        "@cf/openai/gpt-oss-120b", "@cf/meta/llama-3.3-70b-instruct-fp8-fast",
        "@cf/qwen/qwen3-30b-a3b-fp8", "@cf/mistralai/mistral-small-3.1-24b-instruct"
    ],
    "Z.ai (Zhipu)": ["glm-4.7-flash", "glm-4.5-flash", "glm-4.6v-flash", "glm-4.7"],
}

# Provedores acessados pelo SDK 'openai' via endpoint compativel (Groq, OpenAI,
# Gemini e Claude continuam usando seus SDKs nativos em _chamar_provedor).
PROVEDORES_OPENAI_COMPAT = {
    "OpenRouter": {"base_url": "https://openrouter.ai/api/v1"},
    "Hugging Face": {"base_url": "https://router.huggingface.co/v1"},
    "Cohere": {"base_url": "https://api.cohere.ai/compatibility/v1"},
    "Fireworks AI": {"base_url": "https://api.fireworks.ai/inference/v1"},
    "DeepInfra": {"base_url": "https://api.deepinfra.com/v1/openai"},
    "Ollama": {"base_url": "http://localhost:11434/v1", "sem_chave": True,
               "base_url_editavel": True, "local": True},
    "LM Studio": {"base_url": "http://localhost:1234/v1", "sem_chave": True,
                  "base_url_editavel": True, "local": True},
    "Puter": {"base_url": "https://api.puter.com/puterai/openai/v1/"},
    "SambaNova": {"base_url": "https://api.sambanova.ai/v1"},
    "Novita AI": {"base_url": "https://api.novita.ai/openai"},
    "Kado": {"base_url": "https://api.kado.so/v1", "safety_identifier": True},
    "NVIDIA NIM": {"base_url": "https://integrate.api.nvidia.com/v1"},
    "Cloudflare Workers AI": {"base_url": None, "cloudflare": True},
    "Z.ai (Zhipu)": {"base_url": "https://api.z.ai/api/paas/v4"},
}

# env: variaveis de ambiente / st.secrets lidas como valor inicial da chave.
PROVEDORES_CHAVE = {
    "Groq": {"env": ("GROQ_API_KEY",), "label": "Groq API Key",
             "ajuda": "console.groq.com/keys. Plano gratuito com limites por modelo."},
    "OpenAI": {"env": ("OPENAI_API_KEY",), "label": "OpenAI API Key",
               "ajuda": "platform.openai.com/api-keys. API paga."},
    "Google Gemini": {"env": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
                      "label": "Google AI Studio API Key",
                      "ajuda": "aistudio.google.com/apikey. Nível gratuito com limites por modelo."},
    "Anthropic Claude": {"env": ("ANTHROPIC_API_KEY",), "label": "Anthropic API Key",
                         "ajuda": "console.anthropic.com. API paga."},
    "OpenRouter": {"env": ("OPENROUTER_API_KEY",), "label": "OpenRouter API Key",
                   "ajuda": "openrouter.ai/keys. Modelos ':free': 20 req/min e 50 req/dia (1.000 com $10+ de crédito)."},
    "Hugging Face": {"env": ("HF_TOKEN", "HUGGINGFACE_API_KEY"), "label": "Hugging Face Token",
                     "ajuda": "huggingface.co/settings/tokens (permissão de Inference Providers). Créditos pré-pagos."},
    "Cohere": {"env": ("COHERE_API_KEY",), "label": "Cohere API Key",
               "ajuda": "dashboard.cohere.com/api-keys. Trial: 1.000 chamadas/mês e 20 req/min."},
    "Fireworks AI": {"env": ("FIREWORKS_API_KEY",), "label": "Fireworks API Key",
                     "ajuda": "fireworks.ai/account/api-keys. US$ 1 em créditos gratuitos."},
    "DeepInfra": {"env": ("DEEPINFRA_API_KEY",), "label": "DeepInfra API Key",
                  "ajuda": "deepinfra.com/dash/api_keys. Créditos gratuitos no cadastro."},
    "Ollama": {"env": (), "label": "", "ajuda": ""},
    "LM Studio": {"env": (), "label": "", "ajuda": ""},
    "Puter": {"env": ("PUTER_AUTH_TOKEN",), "label": "Puter Auth Token",
              "ajuda": "Sem API key: use o auth token da sua conta Puter (puter.com/dashboard > Create token). Usa a franquia mensal gratuita da conta."},
    "SambaNova": {"env": ("SAMBANOVA_API_KEY",), "label": "SambaNova API Key",
                  "ajuda": "cloud.sambanova.ai. Nível gratuito sem cartão, com limite por modelo."},
    "Novita AI": {"env": ("NOVITA_API_KEY",), "label": "Novita API Key",
                  "ajuda": "novita.ai/settings/key-management. US$ 0,50 em créditos gratuitos."},
    "Kado": {"env": ("KADO_API_KEY",), "label": "Kado API Key",
             "ajuda": "kado.so. Nível $0 mantido por anúncios: limites por usuário final; um safety_identifier é enviado a cada requisição."},
    "NVIDIA NIM": {"env": ("NVIDIA_API_KEY",), "label": "NVIDIA API Key",
                   "ajuda": "build.nvidia.com. Acesso gratuito para prototipagem (NVIDIA Developer Program), com limite de taxa."},
    "Cloudflare Workers AI": {"env": ("CLOUDFLARE_API_TOKEN",), "label": "Cloudflare API Token",
                              "ajuda": "Token com permissão Workers AI. Exige também o Account ID (em 'Chaves & endpoints'). 10.000 Neurons/dia gratuitos."},
    "Z.ai (Zhipu)": {"env": ("ZAI_API_KEY", "Z_AI_API_KEY"), "label": "Z.ai API Key",
                     "ajuda": "z.ai. GLM-4.7-Flash, GLM-4.5-Flash e GLM-4.6V-Flash são gratuitos."},
}

MODELO_CUSTOM = "✎ Outro (digite abaixo)"

st.set_page_config(
    page_title="Vitheorem",
    page_icon=URL_LOGO,
    layout="wide",
    initial_sidebar_state="expanded"
)

st.logo(URL_LOGO, icon_image=URL_LOGO, size="large")

if "resultado_compilacao" not in st.session_state:
    st.session_state.resultado_compilacao = None
if "resultado_diagnostico" not in st.session_state:
    st.session_state.resultado_diagnostico = None
if "resultado_analise_codal" not in st.session_state:
    st.session_state.resultado_analise_codal = None
if "chaves_persistidas" not in st.session_state:
    st.session_state.chaves_persistidas = {}
if "plano_fallback" not in st.session_state:
    st.session_state.plano_fallback = []
if "ultimo_uso_llm" not in st.session_state:
    st.session_state.ultimo_uso_llm = None


def extrair_json_seguro(texto: str) -> dict:
    inicio = texto.find('{')
    fim = texto.rfind('}') + 1
    if inicio != -1 and fim != 0:
        return json.loads(texto[inicio:fim])
    raise ValueError("JSON estruturado nao encontrado na resposta do modelo.")


def separar_topicos_texto(texto) -> list:
    if isinstance(texto, list):
        return [str(i).strip() for i in texto if str(i).strip()]
    if not isinstance(texto, str) or not texto.strip():
        return []
    formatado = texto
    pos = 0
    # Quebra em itens "2. ", "3. ", ... (qualquer quantidade), exigindo a sequência
    # correta para não cortar frases como "no degrau 5. Em seguida".
    for n in range(2, 100):
        m = re.compile(rf"[ \t]+{n}\.[ \t]+").search(formatado, pos)
        if not m:
            break
        formatado = formatado[:m.start()] + f"\n{n}. " + formatado[m.end():]
        pos = m.start() + 1
    return [linha.strip() for linha in formatado.split("\n") if linha.strip()]


def _chamar_provedor(provedor: str, api_key: str, modelo: str, mensagens: list, temperatura: float) -> str:
    if provedor == "Groq":
        from groq import Groq
        client = Groq(api_key=api_key)
        res = client.chat.completions.create(
            messages=mensagens, model=modelo, temperature=temperatura,
            response_format={"type": "json_object"}
        )
        return res.choices[0].message.content
    elif provedor == "OpenAI":
        from openai import OpenAI
        client = OpenAI(api_key=api_key)
        res = client.chat.completions.create(
            messages=mensagens, model=modelo, temperature=temperatura,
            response_format={"type": "json_object"}
        )
        return res.choices[0].message.content
    elif provedor == "Google Gemini":
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=api_key)
        system_instruction = next((m["content"] for m in mensagens if m["role"] == "system"), "")
        conteudo_usuario = "\n\n".join([f"{m['role'].upper()}: {m['content']}" for m in mensagens if m["role"] != "system"])
        res = client.models.generate_content(
            model=modelo, contents=conteudo_usuario,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=temperatura,
                response_mime_type="application/json"
            )
        )
        return res.text
    elif provedor == "Anthropic Claude":
        from anthropic import Anthropic
        client = Anthropic(api_key=api_key)
        system_prompt = next((m["content"] for m in mensagens if m["role"] == "system"), "")
        msgs_claude = [m for m in mensagens if m["role"] != "system"]
        if modelo in ("claude-3-opus-latest", "claude-3-haiku-20240307"):
            limite_tokens = 4096
        elif modelo in ("claude-3-5-sonnet-latest", "claude-3-5-haiku-latest"):
            limite_tokens = 8192
        else:
            limite_tokens = 16000
        res = client.messages.create(
            model=modelo, max_tokens=limite_tokens,
            system=system_prompt, messages=msgs_claude, temperature=temperatura
        )
        return res.content[0].text
    elif provedor in PROVEDORES_OPENAI_COMPAT:
        return _chamar_openai_compat(provedor, api_key, modelo, mensagens, temperatura)
    raise ValueError(f"Provedor '{provedor}' nao suportado.")


def precisa_chave(provedor: str) -> bool:
    return not PROVEDORES_OPENAI_COMPAT.get(provedor, {}).get("sem_chave", False)


def _segredo(nomes) -> str:
    for nome in nomes:
        valor = os.environ.get(nome, "")
        if not valor:
            try:
                valor = st.secrets.get(nome, "")
            except Exception:
                valor = ""
        if valor:
            return str(valor)
    return ""


def _semear_estado(chave: str, padrao: str):
    if chave not in st.session_state:
        st.session_state[chave] = padrao


def _campo_chave(provedor: str, **kwargs) -> str:
    """Campo de API key com valor persistido entre trocas de provedor e preenchido por env/secrets."""
    info = PROVEDORES_CHAVE[provedor]
    k = f"apikey_{provedor}"
    _semear_estado(k, st.session_state.chaves_persistidas.get(provedor) or _segredo(info["env"]))
    st.text_input(info["label"], type="password", key=k, help=info["ajuda"] or None, **kwargs)
    st.session_state.chaves_persistidas[provedor] = st.session_state[k]
    return st.session_state[k]


def _chave_atual(provedor: str) -> str:
    return (st.session_state.get(f"apikey_{provedor}")
            or st.session_state.chaves_persistidas.get(provedor, "")
            or "").strip()


def _resolver_base_url(provedor: str) -> str:
    cfg = PROVEDORES_OPENAI_COMPAT[provedor]
    if cfg.get("cloudflare"):
        conta = st.session_state.get("cf_account_id", "").strip()
        if not conta:
            raise ValueError("Informe o Account ID da Cloudflare em 'Chaves & endpoints'.")
        return f"https://api.cloudflare.com/client/v4/accounts/{conta}/ai/v1"
    if cfg.get("base_url_editavel"):
        return (st.session_state.get(f"base_url_{provedor}") or cfg["base_url"]).strip().rstrip("/")
    return cfg["base_url"]


@st.cache_data(ttl=20, show_spinner=False)
def _listar_modelos_locais(base_url: str) -> list:
    try:
        from openai import OpenAI
        cli = OpenAI(api_key="local", base_url=base_url, timeout=2.0, max_retries=0)
        return sorted(m.id for m in cli.models.list().data)
    except Exception:
        return []


def modelos_do_provedor(provedor: str) -> list:
    """Lista de modelos; para Ollama/LM Studio tenta descobrir os modelos instalados no servidor local."""
    if PROVEDORES_OPENAI_COMPAT.get(provedor, {}).get("local"):
        try:
            locais = _listar_modelos_locais(_resolver_base_url(provedor))
        except Exception:
            locais = []
        if locais:
            return locais
    return PROVEDORES_MODELOS[provedor]


def validar_configuracao(provedor: str, api_key: str, modelo: str):
    if precisa_chave(provedor) and not api_key.strip():
        return f"Insira a chave da API {provedor} na barra lateral."
    if PROVEDORES_OPENAI_COMPAT.get(provedor, {}).get("cloudflare") and not st.session_state.get("cf_account_id", "").strip():
        return "Informe o Account ID da Cloudflare em 'Chaves & endpoints' na barra lateral."
    if not modelo.strip():
        return "Informe o nome do modelo."
    return None


def _limpar_resposta(texto) -> str:
    if not texto:
        raise ValueError("O modelo retornou uma resposta vazia.")
    return re.sub(r"<think>.*?</think>", "", texto, flags=re.DOTALL).strip()


def _chamar_openai_compat(provedor: str, api_key: str, modelo: str, mensagens: list, temperatura: float) -> str:
    from openai import OpenAI, BadRequestError, UnprocessableEntityError
    cfg = PROVEDORES_OPENAI_COMPAT[provedor]
    if precisa_chave(provedor) and not (api_key or "").strip():
        raise ValueError("chave de API nao configurada")
    client = OpenAI(
        api_key=(api_key or "").strip() or "local",
        base_url=_resolver_base_url(provedor),
        timeout=180.0
    )
    base = {"model": modelo, "messages": mensagens, "temperature": temperatura}
    if cfg.get("safety_identifier"):
        uid = st.session_state.setdefault("kado_uid", "vitheorem-" + uuid.uuid4().hex[:16])
        base["extra_body"] = {"safety_identifier": uid}
    # Nem todo provedor aceita response_format/max_tokens: tenta do mais estrito ao mais simples.
    variantes = [
        {"response_format": {"type": "json_object"}, "max_tokens": 8192},
        {"max_tokens": 8192},
        {},
    ]
    ultimo_erro = None
    for extra in variantes:
        try:
            res = client.chat.completions.create(**base, **extra)
            return _limpar_resposta(res.choices[0].message.content)
        except (BadRequestError, UnprocessableEntityError) as e:
            ultimo_erro = e
    raise ultimo_erro


def chamar_llm(provedor: str, api_key: str, modelo: str, mensagens: list, temperatura: float) -> str:
    """Chama o provedor principal e, se falhar, percorre o plano de fallback definido na barra lateral."""
    plano = [(provedor, api_key, modelo)]
    for prov_fb, modelo_fb in st.session_state.get("plano_fallback", []):
        if prov_fb != provedor:
            plano.append((prov_fb, _chave_atual(prov_fb), modelo_fb))
    falhas, ultimo_erro = [], None
    for prov, chave, mod in plano:
        try:
            texto = _chamar_provedor(prov, chave, mod, mensagens, temperatura)
            st.session_state.ultimo_uso_llm = {"provedor": prov, "modelo": mod, "falhas": falhas}
            return texto
        except Exception as e:
            ultimo_erro = e
            falhas.append(f"{prov} ({mod}): {str(e)[:220]}")
    if len(plano) == 1:
        raise ultimo_erro
    raise RuntimeError("Todos os provedores falharam:\n" + "\n".join(falhas))


def obter_system_prompt(lang: str) -> str:
    base = """Você é um Compilador e Engenheiro Sênior especialista em Rockwell Studio 5000 Logix Designer (IEC 61131-3).
Regras universais obrigatórias:
1. Nomenclatura PlantPAx estrita (apenas caracteres ASCII sem acentos, máximo 40 caracteres): Inp_ (Entradas), Out_ (Saídas), Sts_ (Status/Memória interna), Cfg_ (Setpoints/Parâmetros), Val_ (Variáveis analógicas/calculadas), Tmr_ (Timers), Cnt_ (Counters), Alm_ (Alarmes).
2. Declare absolutamente todas as tags utilizadas na lista 'tags' com DataTypes nativos Rockwell: BOOL, DINT, REAL, TIMER, COUNTER. Não declare tags que não sejam utilizadas no código. Setpoints de tempo e contagem são DINT; níveis e valores analógicos são REAL.
3. Escreva exclusivamente a lógica solicitada pelo usuário. É estritamente proibido incluir degraus ou blocos de exemplo genéricos que não façam parte do pedido.
4. Entregue TODA a lógica em UMA única rotina. Não crie sub-rotinas extras e não use JSR: o sistema monta a MainRoutine e a chamada da sua rotina automaticamente. O campo 'nome_rotina' deve ser um nome próprio (ex: Rtn_Bombas) e nunca 'MainRoutine'.
5. Cada tag de saída (Out_) e cada tag de status (Sts_) escrita por OTE deve ser escrita em UM ÚNICO degrau. Se houver várias condições de acionamento, combine-as em paralelo dentro do mesmo degrau. Nunca escreva a mesma tag com OTE em dois degraus (double coil).
6. Antes de responder, confira: toda tag usada no código está declarada em 'tags', todo OTL tem um OTU correspondente, e nenhuma tag recebe OTE junto com OTL/OTU.
Implemente integralmente TODOS os itens numerados do pedido do usuário sem omitir nenhum degrau final de desligamento, alarme ou reset.
"""
    if lang == "Ladder (RLL)":
        return base + """
Regras estritas de compilação para LADDER (RLL) em formato ASCII da Rockwell:
1. Instruções permitidas: XIC, XIO, OTE, OTL, OTU, ONS, TON, TOF, RTO, CTU, CTD, RES, EQU, NEQ, GRT, LES, GEQ, LEQ, LIM, MOV, ADD, SUB, MUL, DIV, CPT, CLR, NOP.
2. Estrutura de cada Rung: todas as condições de entrada (XIC, XIO, EQU, GRT, LES, etc.) devem ficar à esquerda e toda linha deve obrigatoriamente terminar com pelo menos uma instrução de saída válida (OTE, OTL, OTU, TON, TOF, RTO, CTU, CTD, RES, MOV, CPT) seguida de ponto e vírgula (;). Nunca gere degraus contendo apenas condições de entrada sem bobina ou bloco de saída.
3. Proibido colocar comentários inline (// ou /* */) dentro do campo 'codigo' do degrau. Todo texto explicativo deve ficar exclusivamente no campo 'comentario'.
4. Lógica SÉRIE (AND) vs PARALELO (OR):
  - Para condições E (AND) — ex: "quando A e B forem verdadeiros", "simultaneamente", ou intertravamentos de segurança — coloque as instruções LADO A LADO SEM COLCHETES: XIC(Tag_A) XIO(Tag_B) OTE(Tag_Saida);
  - Use colchetes [ , ] EXCLUSIVAMENTE para condições OU (OR) — ex: "quando A ou B acontecer": [XIC(Tag_A) , XIC(Tag_B)] OTE(Tag_Saida);
  - Nunca misture OTE(Tag) com OTL(Tag)/OTU(Tag) na mesma tag.
5. Segurança em Latch/Unlatch: use OTL(Tag) exclusivamente para condições de acionamento/partida e use obrigatoriamente OTU(Tag) para condições de desligamento, parada, falha ou emergência. Para retenção simples (selo) prefira OTE com contato da própria tag em paralelo, em vez de OTL/OTU.
6. Temporizadores (TON, TOF, RTO) e Contadores (CTU, CTD):
  - Exigem 3 parâmetros com literais numéricos inteiros no Preset e Accum: TON(Tmr_Exemplo,5000,0).
  - O Studio 5000 proíbe colocar tags variáveis diretamente no segundo parâmetro do bloco TON/TOF/RTO/CTU/CTD. Se o tempo/contagem vier de um setpoint configurável (ex: Cfg_Tempo), mova o valor antes para o membro .PRE: MOV(Cfg_Tempo,Tmr_Exemplo.PRE) TON(Tmr_Exemplo,0,0);
  - Em contatos XIC ou XIO que consultam temporizadores ou contadores, acesse sempre os bits de status (.DN, .TT, .EN, .CU, .CD), nunca a estrutura base pura.
  - Para zerar um TIMER ou COUNTER, use exclusivamente a instrução RES(Tmr_Exemplo), nunca OTU ou OTE.
7. Comparações com valores analógicos usam as instruções GRT, LES, GEQ, LEQ, EQU, NEQ com dois argumentos, ex: GRT(Val_Nivel,Cfg_NivelLiga). Nunca coloque operadores (>, <, =, +) dentro de XIC ou XIO. Evite EQU/NEQ com REAL; prefira GEQ/LEQ.
8. Reset manual de alarmes por borda: use ONS com uma tag BOOL própria declarada, ex: XIC(Inp_Reset) ONS(Sts_OnsReset) OTU(Alm_Falha);
9. Ordem dos degraus: primeiro intertravamentos e comandos, depois temporizadores e contadores, depois alarmes e, por último, as saídas físicas (Out_).
Padrões de referência (use apenas se forem necessários ao pedido, com os nomes das tags do pedido):
  - Selo com parada e histerese de nível: [GRT(Val_Nivel,Cfg_NivelLiga) , XIC(Sts_Bomba)] GRT(Val_Nivel,Cfg_NivelDesliga) XIO(Inp_Parada) OTE(Sts_Bomba);
  - Auto/Manual na mesma saída, em um único degrau: [XIC(Inp_ModoAuto) XIC(Sts_Bomba) , XIO(Inp_ModoAuto) XIC(Inp_LigaManual)] OTE(Out_Bomba);
  - Temporizador com setpoint: XIC(Sts_Bomba) MOV(Cfg_Tempo,Tmr_Atraso.PRE) TON(Tmr_Atraso,0,0);
  - Contador com zeramento: XIC(Sts_Ciclo) CTU(Cnt_Ciclos,10,0); e em outro degrau XIC(Cnt_Ciclos.DN) RES(Cnt_Ciclos);
  - Alarme travado e reset por borda: XIC(Tmr_Atraso.DN) OTL(Alm_Falha); e em outro degrau XIC(Inp_Reset) ONS(Sts_OnsReset) OTU(Alm_Falha);
10. Responda EXCLUSIVAMENTE com um objeto JSON válido seguindo este schema:
{"explicacao": "Resumo técnico direto da arquitetura criada", "nome_rotina": "Nome_Da_Rotina", "tags": [{"nome": "Nome_Tag", "tipo": "BOOL|DINT|REAL|TIMER|COUNTER", "descricao": "Função da tag"}], "degraus": [{"comentario": "Descrição funcional do degrau", "codigo": "Instruções RLL terminadas com ;"}]}
Implemente integralmente TODOS os itens numerados do pedido do usuário sem omitir nenhum degrau final de desligamento, alarme ou reset.
"""
    return base + """
Regras estritas de compilação para TEXTO ESTRUTURADO (ST) da Rockwell:
1. Atribuição: use exclusivamente ':=' (ex: Out_Valvula := 1;). Dentro de expressões condicionais (IF, ELSIF, WHILE, UNTIL), use '=' para igualdade e '<>' para diferença.
2. Valores booleanos: use estritamente 1 e 0. É proibido usar as palavras TRUE ou FALSE.
3. Operadores lógicos e matemáticos: use AND, OR, XOR, NOT, MOD. Para evitar overflow ou truncamento inteiro em divisões e porcentagens de DINT, converta com DINT_TO_REAL() antes de dividir.
4. Delimitadores: finalize todas as linhas executáveis e fechamentos de bloco (END_IF;, END_FOR;, END_WHILE;, END_CASE;, END_REPEAT;) com ponto e vírgula (;). Nunca coloque ponto e vírgula imediatamente após THEN, ELSE ou DO.
5. Atribua cada saída (Out_) em um único trecho do código, consolidando as condições em uma só expressão, para evitar escritas conflitantes da mesma tag.
6. Responda EXCLUSIVAMENTE com um objeto JSON válido seguindo este schema:
{"explicacao": "Resumo técnico direto da arquitetura criada", "nome_rotina": "Nome_Da_Rotina", "tags": [{"nome": "Nome_Tag", "tipo": "BOOL|DINT|REAL", "descricao": "Função da tag"}], "codigo_st": "Código completo em Texto Estruturado"}
Implemente integralmente TODOS os itens numerados do pedido do usuário sem omitir nenhum degrau final de desligamento, alarme ou reset.
"""


def obter_prompt_diagnostico() -> str:
    return """Você é um Engenheiro de Manutenção Sênior especialista em troubleshooting de Rockwell Logix 5000.
O usuário fornecerá o código L5X atual (incluindo o RELATORIO DE PRE-AUDITORIA ESTATICA e a ARVORE DE INTERTRAVAMENTOS E DEPENDENCIAS gerados pelo Python) e o sintoma da falha.
Sua missão é atuar como um painel "First-Out" e analisador de intertravamentos em cascata:
1. Analise com prioridade máxima todos os itens apontados na seção 'RELATORIO DE PRE-AUDITORIA ESTATICA (PYTHON)' (como [TAG MORTA], [DOUBLE COIL], [CONFLITO DE SCAN], [DEADLOCK], [LATCH SEM UNLATCH], [PROGRAMA NÃO AGENDADO EM NENHUMA TASK]), começando pelos de severidade ERRO, depois AVISO, e rastreie a cadeia completa na seção 'ARVORE DE INTERTRAVAMENTOS E DEPENDENCIAS (BACKTRACKING)' até chegar às entradas físicas ou bloqueios raiz.
2. Na árvore, cada ALVO lista suas escritas (OTE, OTL, OTU, TON...) com a rotina e o degrau, e abaixo delas as condições exigidas. Os rótulos indicam o ponto final de cada ramo: [TAG NAO DECLARADA NO PROJETO] (erro de declaração: nunca a trate como entrada física de campo, mesmo que o nome comece com Inp_), [ENTRADA FISICA DE CAMPO] (verifique o sinal em campo), [BLOQUEIO RAIZ: TAG MORTA (NUNCA ESCRITA)] (a condição nunca será atendida), [INTERTRAVAMENTO INTERNO] (continue rastreando), [SELO/RETENCAO], DEPENDENCIA CIRCULAR, SEM PRODUTOR IDENTIFICADO e [CONDICAO INVALIDA: EXPRESSAO NO LUGAR DE ENDERECO BOOL] (o contato recebeu uma expressão como XIC(Tag>10); é erro de sintaxe e a saída desse degrau NÃO é incondicional). Quando uma linha disser "(detalhado na árvore de X)", a cadeia completa dessa tag está dentro do bloco de X; procure lá. Linhas com [ATENCAO 2.2 ...] indicam contato apontando para a estrutura TIMER/COUNTER em vez de um bit de status. Dê prioridade às tags em [BLOQUEIO RAIZ] e às ligadas ao sintoma descrito.
3. Encontre todas as causas raízes exatas do problema lógico, relacionando-as ao sintoma relatado. Cite sempre a tag e a localização (rotina e degrau) exatamente como aparecem no contexto. Cite o código e o título das regras exatamente como no relatório (por exemplo, 3.1 DOUBLE COIL é diferente de 3.4 CONFLITO DE SCAN) e o tipo de instrução exatamente como aparece na árvore (OTE, OTL, OTU, TON...): nunca chame uma bobina OTE de latch nem confunda OTE com OTL. Não invente tags, rotinas ou degraus que não estejam no contexto. Se a árvore estiver ausente, truncada ou o contexto não bastar para concluir, diga isso de forma explícita em vez de supor.
4. Não gere códigos completos nem XML. Ao sugerir correções, siga as regras do Studio 5000: (a) comparação numérica é uma instrução de condição própria, em série no degrau, ex.: GRT(Val_Nivel,10); nunca dentro de XIC/XIO, e nunca use EQU para representar 'maior que'; (b) o preset de TON/TOF/CTU é um valor literal, ou ajustado com MOV em .PRE; um valor que apareceu no lugar do preset não é uma tag a declarar; (c) nunca sugira converter uma tag numérica (DINT/INT/REAL) para BOOL nem usar um bit (.0) para representar um valor analógico; (d) tag em [TAG NAO DECLARADA NO PROJETO] deve ser declarada com tipo coerente com o uso, ou o degrau corrigido/removido; (e) OTE em programa não agendado não executa: o conflito de double coil só passa a existir se o programa for agendado, e você deve dizer isso.
5. Escreva 'causa_raiz' e 'sugestao_correcao' como texto com itens numerados no formato "1. ... 2. ... 3. ...", um item por falha ou por passo, em ordem de prioridade.
6. Em 'tags_investigar', liste apenas nomes de tags reais do contexto, as mais importantes primeiro.
7. Retorne EXCLUSIVAMENTE um JSON com esta estrutura exata:
{
  "diagnostico_curto": "Resumo direto de 1 linha englobando todas as falhas encontradas",
  "causa_raiz": "Explicação técnica detalhada de cada falha, rastreando a árvore de intertravamentos e por que a lógica está travada",
  "tags_investigar": ["Tag_1", "Tag_2"],
  "sugestao_correcao": "Passos exatos que o usuário deve alterar nos degraus para resolver todas as falhas"
}"""


def obter_prompt_analise_codal() -> str:
    return """Você é um Engenheiro Sênior de Automação e Segurança de Processos especialista em Rockwell Studio 5000 Logix Designer.
O usuário fornecerá a estrutura completa do projeto L5X (incluindo pré-auditoria estática e árvore de intertravamentos) e indicará quais tags, rotinas ou lógicas pretende modificar, forçar ou remover (ou solicitará uma análise geral de impacto do código).
Sua missão é realizar uma ANÁLISE CODAL DE IMPACTO E CROSS-REFERENCE INTELIGENTE (Forward Tracking — de frente para trás):
1. Rastreie onde as tags/rotinas alvo são lidas ou escritas e mapeie toda a propagação em cascata até as saídas físicas (Out_), alarmes (Alm_), temporizadores (Tmr_) e outras rotinas afetadas.
2. A árvore fornecida é de backtracking: cada ALVO mostra as condições que o acionam. Para o Forward Tracking, procure a tag alvo como condição dentro dos outros ALVOS da árvore; os ALVOS onde ela aparece são os afetados, e os que dependem desses também, até as saídas finais. Cite a rotina e o degrau exatamente como aparecem no contexto. Cite o código e o título das regras exatamente como no relatório (por exemplo, 3.1 DOUBLE COIL é diferente de 3.4 CONFLITO DE SCAN) e o tipo de instrução exatamente como aparece na árvore (OTE, OTL, OTU, TON...): nunca chame uma bobina OTE de latch nem confunda OTE com OTL. Tags marcadas como [TAG NAO DECLARADA NO PROJETO] são erro de declaração, nunca entradas físicas, mesmo com prefixo Inp_. Não invente tags, rotinas ou degraus que não estejam no contexto. Se o contexto não bastar para concluir, diga isso de forma explícita.
3. Avalie o nível de criticidade operacional da alteração: "CRÍTICO" se afetar saídas físicas, intertravamentos de segurança, emergência ou partida/parada de equipamentos; "MODERADO" se afetar apenas status, alarmes ou lógica interna sem ação direta no processo; "BAIXO" se o impacto for isolado ou apenas informativo.
4. Detalhe os efeitos colaterais exatos caso a tag mude de estado (vá para 1 ou 0), seja editada ou removida durante a máquina rodando.
5. Forneça um checklist prático de segurança (bloqueios, forces, by-passes temporários ou condições de máquina parada) antes de aplicar a modificação online no CLP.
6. Escreva 'mapa_propagacao', 'efeitos_colaterais' e 'checklist_seguranca' como texto com itens numerados no formato "1. ... 2. ... 3. ...". Em 'nivel_risco' use exatamente um dos três valores. Em 'rotinas_afetadas' use o formato "Nome_Rotina (Rung X)".
7. Retorne EXCLUSIVAMENTE um JSON válido com esta estrutura exata:
{
  "nivel_risco": "CRÍTICO | MODERADO | BAIXO",
  "resumo_impacto": "Resumo executivo direto de 1 linha sobre o impacto global da alteração no projeto",
  "tags_afetadas_cascata": ["Tag_Afetada_1", "Tag_Afetada_2"],
  "rotinas_afetadas": ["Nome_Rotina_1 (Rung X)", "Nome_Rotina_2 (Rung Y)"],
  "mapa_propagacao": "Explicação passo a passo da cadeia de propagação (Forward Tracking) mostrando como o sinal viaja das tags alvo até as saídas finais, intertravamentos e alarmes",
  "efeitos_colaterais": "Lista numerada explicando o que acontecerá fisicamente no processo se a tag for a 0, for a 1 ou for excluída/modificada",
  "checklist_seguranca": "Passos numerados de segurança e validação em campo antes de realizar o download ou edição online no Studio 5000"
}"""


def diagnosticar_falha(provedor, api_key, modelo, contexto, sintoma) -> dict:
    mensagens = [
        {"role": "system", "content": obter_prompt_diagnostico()},
        {"role": "user", "content": f"LÓGICA ATUAL DO CLP E PRE-AUDITORIA (L5X):\n{contexto}\n\nSINTOMA / RELATO DO OPERADOR:\n{sintoma}"}
    ]
    resposta_texto = chamar_llm(provedor, api_key, modelo, mensagens, temperatura=0.1)
    return extrair_json_seguro(resposta_texto)


def executar_analise_codal(provedor, api_key, modelo, contexto, alvo_modificacao) -> dict:
    mensagens = [
        {"role": "system", "content": obter_prompt_analise_codal()},
        {"role": "user", "content": f"ESTRUTURA COMPLETA DO PROJETO E INTERTRAVAMENTOS (L5X):\n{contexto}\n\nTAG(S), ROTINA(S) OU ALTERAÇÃO PRETENDIDA PARA ANÁLISE DE IMPACTO:\n{alvo_modificacao}"}
    ]
    resposta_texto = chamar_llm(provedor, api_key, modelo, mensagens, temperatura=0.1)
    return extrair_json_seguro(resposta_texto)


def compilar_com_autocorrecao(provedor, api_key, modelo, linguagem, contexto, pedido, max_tentativas=3):
    mensagens = [
        {"role": "system", "content": obter_system_prompt(linguagem)},
        {"role": "user", "content": f"CONTEXTO DO PROJETO L5X:\n{contexto}\n\nESPECIFICAÇÃO TÉCNICA SOLICITADA:\n{pedido}"}
    ]
    dados_curados, relatorio = {}, None
    for tentativa in range(1, max_tentativas + 1):
        resposta_bruta = chamar_llm(provedor, api_key, modelo, mensagens, temperatura=0.05)
        dados_brutos = extrair_json_seguro(resposta_bruta)
        healer = RockwellCodeHealer(dados_brutos, linguagem)
        dados_curados, relatorio = healer.executar_cura_completa()
        relatorio.tentativas_ia = tentativa
        if not relatorio.erros_fatais:
            return dados_curados, relatorio
        erros_str = "\n".join(relatorio.erros_fatais)
        mensagens.append({"role": "assistant", "content": resposta_bruta})
        mensagens.append({
            "role": "user",
            "content": f"O compilador Rockwell Logix rejeitou a saída pelos seguintes erros fatais:\n{erros_str}\nReescreva a lógica imediatamente corrigindo todas as instruções e retorne apenas o JSON válido."
        })
    return dados_curados, relatorio


def _render_tabela_io(tabela_io, nome_rotina):
    if tabela_io is None:
        st.info("Tabela de Mapa I/O indisponível para esta rotina.")
        return
    if isinstance(tabela_io, pd.DataFrame):
        if tabela_io.empty:
            st.info("Tabela vazia.")
        else:
            st.dataframe(tabela_io, use_container_width=True, hide_index=True)
        return
    if isinstance(tabela_io, list):
        if not tabela_io:
            st.info("Lista de tags vazia.")
        else:
            st.dataframe(pd.DataFrame(tabela_io), use_container_width=True, hide_index=True)
        return
    if isinstance(tabela_io, str):
        st.text(tabela_io)
        return
    st.write(tabela_io)


def _render_xml(xml_dados):
    if xml_dados is None:
        st.warning("XML não retornado pelo construtor.")
        return
    if isinstance(xml_dados, bytes):
        xml_dados = xml_dados.decode("utf-8", errors="replace")
    if not str(xml_dados).strip():
        st.warning("XML vazio.")
        return
    st.code(str(xml_dados), language="xml")


MODO_ROTINA = "Rotina Individual"
MODO_PROGRAMA = "Programa Completo (Com MainRoutine + JSR)"
MODO_DIAGNOSTICO = "Identificar Erro do Ciclo (Troubleshooting)"
MODO_ANALISE_CODAL = "Análise Codal (Impacto & Cross-Reference)"

NOMES_EXIBICAO = {
    MODO_ROTINA: "Routine",
    MODO_PROGRAMA: "MainRoutine + JSR",
    MODO_DIAGNOSTICO: "Troubleshooting",
    MODO_ANALISE_CODAL: "Cross-Reference",
}

with st.sidebar:
    col_titulo, col_info = st.columns([4, 1], vertical_alignment="center")
    with col_titulo:
        st.markdown("**VITHEOREM**")
    with col_info:
        @st.dialog("Guia - Vitheorem")
        def modal_guia_vitheorem():
            st.markdown("**Motor & Linguagens**")
            st.caption("**• LLM Engine:** 18 provedores (Groq, OpenAI, Gemini, Claude, OpenRouter, Hugging Face, Cohere, Fireworks, DeepInfra, Ollama, LM Studio, Puter, SambaNova, Novita, Kado, NVIDIA NIM, Cloudflare e Z.ai). Use \"Outro\" para digitar qualquer modelo.")
            st.caption("**• Fallback:** Se o provedor principal falhar (limite, chave, indisponibilidade), o app tenta automaticamente os provedores de fallback na ordem escolhida.")
            st.caption("**• Ladder (RLL):** Compila em formato ASCII nativo Rockwell com renderização gráfica SVG.")
            st.caption("**• Texto Estruturado (ST):** Gera rotinas IEC 61131-3 para cálculos complexos e controle sequencial.")
            st.divider()
            st.markdown("**Escopo (.L5X)**")
            st.caption("**• Routine:** Exporta apenas o bloco lógico da rotina para importar dentro de um programa já existente.")
            st.caption("**• MainRoutine + JSR:** Gera a estrutura inteira do Programa no Studio 5000, já incluindo a MainRoutine e a chamada JSR.")
            st.caption("**• Troubleshooting:** Realiza varredura estática (Double Coil, Tags Mortas, Deadlocks) e monta a Árvore de Intertravamentos (Backtracking).")
            st.caption("**• Cross-Reference:** Executa Cross-Reference Inteligente (Forward Tracking) para prever quais rotinas, alarmes e saídas serão afetados.")
            st.divider()
            st.markdown("**Auditoria & Exportações**")
            st.caption("**• Auto-Healer:** Corrige automaticamente falhas sintáticas antes de gerar o XML.")
            st.caption("**• CSV Logix / IHM / Mapa I/O:** Exportações de engenharia.")

        if st.button("ⓘ", use_container_width=True, help="Guide - Vitheorem"):
            modal_guia_vitheorem()

    with st.container(border=True):
        provedor = st.selectbox("IA Provider", list(PROVEDORES_MODELOS.keys()))
        if precisa_chave(provedor):
            api_key = _campo_chave(provedor)
        else:
            api_key = ""
            st.caption(f"{provedor} roda localmente e não usa API key.")
        opcoes_modelo = modelos_do_provedor(provedor) + [MODELO_CUSTOM]
        modelo = st.selectbox("LLM Engine", opcoes_modelo, key=f"modelo_{provedor}")
        if modelo == MODELO_CUSTOM:
            modelo = st.text_input("Nome do modelo", key=f"modelo_custom_{provedor}",
                                   placeholder="ex: provedor/nome-do-modelo")

    with st.expander("Chaves & endpoints (todos os provedores)"):
        
        for outro in PROVEDORES_MODELOS:
            if outro != provedor and precisa_chave(outro):
                _campo_chave(outro)
        _semear_estado("cf_account_id", _segredo(("CLOUDFLARE_ACCOUNT_ID",)))
        st.text_input("Cloudflare Account ID", key="cf_account_id")
        for local in ("Ollama", "LM Studio"):
            _semear_estado(f"base_url_{local}", PROVEDORES_OPENAI_COMPAT[local]["base_url"])
            st.text_input(f"{local} Base URL", key=f"base_url_{local}")
        

    with st.container(border=True):
        fallback_sel = st.multiselect(
            "Fallback automático",
            list(PROVEDORES_MODELOS.keys()),
            key="fallback_sel",
            help="Se o provedor principal falhar, tenta estes na ordem selecionada, usando o 1º modelo de cada um. "
                 "Atenção: provedores pagos (OpenAI, Claude) geram custo se entrarem no fallback."
        )
        plano_fb, ignorados_fb = [], []
        for p_fb in fallback_sel:
            if p_fb == provedor:
                continue
            if precisa_chave(p_fb) and not _chave_atual(p_fb):
                ignorados_fb.append(p_fb)
                continue
            mods_fb = modelos_do_provedor(p_fb)
            if mods_fb:
                plano_fb.append((p_fb, mods_fb[0]))
        st.session_state.plano_fallback = plano_fb
        if ignorados_fb:
            st.caption("Sem chave, ignorados: " + ", ".join(ignorados_fb))

    with st.container(border=True):
        linguagem = st.radio("╰┈➤ **Linguagem Alvo** ", ["Ladder (RLL)", "Texto Estruturado (ST)"])
        modo_export = st.radio(
            "╰┈➤ **Escopo(.L5X)** ",
            [
                MODO_ROTINA,
                MODO_PROGRAMA,
                MODO_DIAGNOSTICO,
                MODO_ANALISE_CODAL
            ],
            format_func=lambda m: NOMES_EXIBICAO[m]
        )
    with st.container(border=True):
        c_rev, c_top = st.columns(2)
        with c_rev:
            versao_studio = st.text_input("Version", value="35.00")
        with c_top:
            topico_ihm = st.text_input("RSLinx / IHM", value="PLC_Principal")

eh_modo_diagnostico = modo_export == "Identificar Erro do Ciclo (Troubleshooting)"
eh_modo_analise_codal = modo_export == "Análise Codal (Impacto & Cross-Reference)"

col_esq, col_dir = st.columns([1, 1.35])

with col_esq:
    with st.container(border=True):
        if eh_modo_diagnostico:
            label_upload = "╰┈➤ Arquivo [L5X]"
        elif eh_modo_analise_codal:
            label_upload = "╰┈➤ Arquivo [L5X]"
        else:
            label_upload = "╰┈➤ Arquivo [L5X] - Opcional"

        arquivo_up = st.file_uploader(label_upload, type=["l5x"])
        contexto_projeto = "Projeto novo a partir do zero."
        arvore_extraida = ""

        if arquivo_up is not None:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".L5X") as tmp:
                tmp.write(arquivo_up.getvalue())
                tmp_path = tmp.name
            arquivo_valido = True
            try:
                contexto_projeto = extrair_contexto_l5x(tmp_path)
                if MARCADOR_ARVORE in contexto_projeto:
                    arvore_extraida = contexto_projeto.split(MARCADOR_ARVORE, 1)[-1].strip()
                else:
                    arvore_extraida = ""
                    st.warning(
                        "Marcador de Árvore não encontrado no parser. "
                        "Verifique se parser_l5x.py é a versão com 'montar_contexto' atualizada."
                    )
            except ValueError as e:
                arquivo_valido = False
                st.error(f"Arquivo L5X inválido: {e} O projeto será tratado como novo, sem usar o arquivo.")
            finally:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            if arquivo_valido:
                with st.expander("Estrutura L5X e Pré-Auditoria Extraída"):
                    st.code(contexto_projeto, language="text")

        if eh_modo_diagnostico:
            label_texto = "╰┈➤ Descrição:"
        elif eh_modo_analise_codal:
            label_texto = "╰┈➤ Descrição:"
        else:
            label_texto = "╰┈➤ Descrição:"

        pedido = st.text_area(label_texto, height=170, placeholder="⸝⸝⸝⸝⸝⸝")

        if eh_modo_diagnostico:
            label_botao = "► Executar"
        elif eh_modo_analise_codal:
            label_botao = "► Executar"
        else:
            label_botao = "► Executar"

        if st.button(label_botao, use_container_width=True):
            st.session_state.ultimo_uso_llm = None
            erro_cfg = validar_configuracao(provedor, api_key, modelo)
            if erro_cfg:
                st.error(erro_cfg)
            elif not pedido.strip():
                st.warning("Preencha o campo de descrição, sintoma ou tag alvo.")
            elif (eh_modo_diagnostico or eh_modo_analise_codal) and arquivo_up is None:
                st.warning("Anexe o arquivo .L5X para realizar a varredura do projeto.")
            else:
                if eh_modo_diagnostico:
                    with st.spinner("Analisando intertravamentos e causa raiz"):
                        try:
                            diag_res = diagnosticar_falha(provedor, api_key, modelo, contexto_projeto, pedido)
                            diag_res["arvore_intertravamentos"] = arvore_extraida
                            st.session_state.resultado_diagnostico = diag_res
                            st.session_state.resultado_compilacao = None
                            st.session_state.resultado_analise_codal = None
                        except Exception as e:
                            st.error(f"Erro no diagnóstico: {e}")
                elif eh_modo_analise_codal:
                    with st.spinner("Mapeando propagação em cascata e impacto de cross-reference"):
                        try:
                            codal_res = executar_analise_codal(provedor, api_key, modelo, contexto_projeto, pedido)
                            codal_res["arvore_intertravamentos"] = arvore_extraida
                            st.session_state.resultado_analise_codal = codal_res
                            st.session_state.resultado_diagnostico = None
                            st.session_state.resultado_compilacao = None
                        except Exception as e:
                            st.error(f"Erro na Análise Codal: {e}")
                else:
                    with st.spinner("Compilando e aplicando autocorreções"):
                        try:
                            dados_curados, relatorio = compilar_com_autocorrecao(
                                provedor, api_key, modelo, linguagem, contexto_projeto, pedido
                            )
                            xml_final = construir_xml_l5x(dados_curados, linguagem, versao_studio, modo_export)
                            st.session_state.resultado_compilacao = {
                                "dados": dados_curados, "relatorio": relatorio,
                                "xml": xml_final, "linguagem": linguagem
                            }
                            st.session_state.resultado_diagnostico = None
                            st.session_state.resultado_analise_codal = None
                        except Exception as e:
                            st.error(f"Erro de compilação: {e}")

    uso_llm = st.session_state.ultimo_uso_llm
    if uso_llm:
        st.caption(f"Respondido por **{uso_llm['provedor']}** · `{uso_llm['modelo']}`")
        if uso_llm["falhas"]:
            with st.expander(f"Fallback acionado ({len(uso_llm['falhas'])} falha(s) antes)"):
                for falha in uso_llm["falhas"]:
                    st.markdown(f"- {falha}")

    res_comp = st.session_state.resultado_compilacao
    if res_comp and not eh_modo_diagnostico and not eh_modo_analise_codal:
        dados = res_comp["dados"]
        rel = res_comp["relatorio"]
        tags_lista = dados.get("tags", [])

        with st.container(border=True):
            m1, m2, m3 = st.columns(3)
            with m1:
                with st.container(border=True):
                    st.caption("Rotina")
                    st.markdown(f"`{dados['nome_rotina']}`")
            with m2:
                with st.container(border=True):
                    st.caption("Ciclos IA")
                    st.markdown(f"`{rel.tentativas_ia}`")
            with m3:
                with st.container(border=True):
                    st.caption("Tags")
                    st.markdown(f"`{len(tags_lista)}`")

            st.caption(dados.get("explicacao", ""))

            with st.expander(f"Relatório do Auto-Healer ({len(rel.correcoes_aplicadas)} correções)", expanded=True):
                if rel.correcoes_aplicadas:
                    for c in rel.correcoes_aplicadas:
                        st.markdown(f"- `{c}`")
                else:
                    st.caption("Nenhuma intervenção sintática necessária.")
                for av in rel.avisos_engenharia:
                    st.warning(av)
                for ef in rel.erros_fatais:
                    st.error(ef)

            st.download_button(
                label=f"⤓ Exportar {dados['nome_rotina']}.L5X",
                data=res_comp["xml"],
                file_name=f"{dados['nome_rotina']}.L5X",
                mime="application/xml",
                use_container_width=True
            )

            c1, c2, c3 = st.columns(3)
            with c1:
                st.download_button(
                    label="⤓ CSV Logix",
                    data=gerar_csv_studio5000(tags_lista),
                    file_name=f"{dados['nome_rotina']}_Studio5000.csv",
                    mime="text/csv", use_container_width=True
                )
            with c2:
                st.download_button(
                    label="⤓ CSV IHM",
                    data=gerar_csv_factorytalk_ihm(tags_lista, topico_ihm),
                    file_name=f"{dados['nome_rotina']}_FactoryTalk.csv",
                    mime="text/csv", use_container_width=True
                )
            with c3:
                st.download_button(
                    label="⤓ Mapa I/O",
                    data=gerar_csv_mapa_engenharia(tags_lista, dados["nome_rotina"]).encode("utf-8-sig"),
                    file_name=f"{dados['nome_rotina']}_Mapa_IO.csv",
                    mime="text/csv", use_container_width=True
                )

with col_dir:
    with st.container(border=True):
        if eh_modo_diagnostico:
            diag = st.session_state.resultado_diagnostico
            if diag:
                st.markdown("**Painel de Diagnóstico**")
                st.error(f"**Falha Identificada:** {diag.get('diagnostico_curto', '')}")

                st.markdown("**╰┈➤ Tags Envolvidas**")
                tags_inv = diag.get("tags_investigar", [])
                if tags_inv:
                    cols_tags = st.columns(min(len(tags_inv), 4))
                    for idx, t in enumerate(tags_inv):
                        with cols_tags[idx % len(cols_tags)]:
                            with st.container(border=True):
                                st.markdown(f"`{t}`")
                else:
                    st.caption("Nenhuma tag específica isolada.")

                st.markdown("**╰┈➤ Causa Raiz Detectada**")
                itens_causa = separar_topicos_texto(diag.get("causa_raiz", ""))
                if itens_causa:
                    for item in itens_causa:
                        with st.container(border=True):
                            st.write(item)
                else:
                    with st.container(border=True):
                        st.write(diag.get("causa_raiz", ""))

                st.markdown("**╰┈➤ Ação Recomendada**")
                itens_acao = separar_topicos_texto(diag.get("sugestao_correcao", ""))
                if itens_acao:
                    for passo in itens_acao:
                        with st.container(border=True):
                            st.info(passo)
                else:
                    st.info(diag.get("sugestao_correcao", ""))

                if diag.get("arvore_intertravamentos"):
                    st.markdown("**╰┈➤ Árvore de Intertravamentos(Backtracking)**")
                    with st.expander("Inspecionar Cadeia de Acionamento & Causa Raiz", expanded=True):
                        st.code(diag["arvore_intertravamentos"], language="text")
                        st.download_button(
                            "Baixar Árvore de Intertravamentos",
                            data=diag["arvore_intertravamentos"],
                            file_name="arvore_intertravamentos.txt",
                            mime="text/plain",
                            icon=":material/download:",
                            use_container_width=True,
                            key="download_arvore_intertravamentos"
                        )
            else:
                st.caption("⟶ Aguardando execução ")

        elif eh_modo_analise_codal:
            codal = st.session_state.resultado_analise_codal
            if codal:
                st.markdown("**Painel de Impacto & Cross-Reference**")
                risco = str(codal.get("nivel_risco", "MODERADO")).upper()
                resumo_imp = codal.get("resumo_impacto", "")
                if "CR" in risco or "ALTO" in risco:
                    st.error(f"**Risco {risco}:** {resumo_imp}")
                elif "MOD" in risco:
                    st.warning(f"**Risco {risco}:** {resumo_imp}")
                else:
                    st.info(f"**Risco {risco}:** {resumo_imp}")

                st.markdown("**╰┈➤ Rotinas e Degraus Afetados**")
                rotinas_af = codal.get("rotinas_afetadas", [])
                if rotinas_af:
                    cols_rot = st.columns(min(len(rotinas_af), 3))
                    for idx, r in enumerate(rotinas_af):
                        with cols_rot[idx % len(cols_rot)]:
                            with st.container(border=True):
                                st.markdown(f"`{r}`")
                else:
                    st.caption("Nenhuma rotina secundária impactada.")

                st.markdown("**╰┈➤ Tags Envolvidas**")
                tags_af = codal.get("tags_afetadas_cascata", [])
                if tags_af:
                    cols_t = st.columns(min(len(tags_af), 4))
                    for idx, t in enumerate(tags_af):
                        with cols_t[idx % len(cols_t)]:
                            with st.container(border=True):
                                st.markdown(f"`{t}`")
                else:
                    st.caption("Nenhuma tag dependente identificada.")

                st.markdown("**╰┈➤ Mapa de Propagação (Forward Tracking)**")
                itens_prop = separar_topicos_texto(codal.get("mapa_propagacao", ""))
                if itens_prop:
                    for item in itens_prop:
                        with st.container(border=True):
                            st.write(item)
                else:
                    with st.container(border=True):
                        st.write(codal.get("mapa_propagacao", ""))

                st.markdown("**╰┈➤ Efeitos Colaterais no Processo**")
                itens_efeitos = separar_topicos_texto(codal.get("efeitos_colaterais", ""))
                if itens_efeitos:
                    for ef in itens_efeitos:
                        with st.container(border=True):
                            st.warning(ef)
                else:
                    st.warning(codal.get("efeitos_colaterais", ""))

                st.markdown("**╰┈➤ Checklist de Segurança Antes da Modificação**")
                itens_check = separar_topicos_texto(codal.get("checklist_seguranca", ""))
                if itens_check:
                    for chk in itens_check:
                        with st.container(border=True):
                            st.info(chk)
                else:
                    st.info(codal.get("checklist_seguranca", ""))

                if codal.get("arvore_intertravamentos"):
                    st.markdown("**╰┈➤ Árvore Global de Intertravamentos do Projeto**")
                    with st.expander("Inspecionar Mapeamento Completo de Dependências", expanded=False):
                        st.code(codal["arvore_intertravamentos"], language="text")
                        st.download_button(
                            "Baixar Árvore de Intertravamentos",
                            data=codal["arvore_intertravamentos"],
                            file_name="arvore_cross_reference.txt",
                            mime="text/plain",
                            icon=":material/download:",
                            use_container_width=True,
                            key="download_arvore_codal"
                        )
            else:
                st.caption("⟶ Aguardando execução ")

        else:
            res_comp = st.session_state.resultado_compilacao
            if res_comp:
                dados = res_comp["dados"]
                lang_usada = res_comp["linguagem"]
                tags_lista = dados.get("tags", [])

                abas = st.tabs([
                    "Diagrama Ladder",
                    "Código Auditado",
                    f"Mapa I/O & Tags ({len(tags_lista)})",
                    "XML Bruto"
                ])

                with abas[0]:
                    try:
                        if lang_usada == "Ladder (RLL)":
                            degraus = dados.get("degraus", [])
                            html_ladder = renderizar_rotina_ladder_svg(degraus)
                            if html_ladder and str(html_ladder).strip():
                                altura = min(2400, 200 + 140 * max(len(degraus), 1))
                                components.html(str(html_ladder), height=altura, scrolling=True)
                            else:
                                st.info("Nenhum degrau para renderizar.")
                        else:
                            st.caption("Visualização Ladder disponível apenas para RLL.")
                    except Exception as e:
                        st.error(f"Erro ao renderizar Diagrama Ladder: {e}")

                with abas[1]:
                    try:
                        if lang_usada == "Ladder (RLL)":
                            degraus = dados.get("degraus", [])
                            if not degraus:
                                st.info("Nenhum degrau gerado.")
                            for idx, d in enumerate(degraus):
                                with st.container(border=True):
                                    st.caption(f"Rung {idx}: {d.get('comentario', '')}")
                                    st.code(d.get("codigo", ""), language="text")
                        else:
                            st.code(dados.get("codigo_st", ""), language="pascal")
                    except Exception as e:
                        st.error(f"Erro ao exibir código auditado: {e}")

                with abas[2]:
                    try:
                        tabela_io = gerar_tabela_mapa_io(tags_lista, dados.get("nome_rotina", "Rotina"))
                        _render_tabela_io(tabela_io, dados.get("nome_rotina", "Rotina"))
                    except Exception as e:
                        st.error(f"Erro no Mapa I/O: {e}")

                with abas[3]:
                    try:
                        _render_xml(res_comp.get("xml"))
                    except Exception as e:
                        st.error(f"Erro ao exibir XML: {e}")
            else:
                st.caption("⟶ Aguardando execução ")
