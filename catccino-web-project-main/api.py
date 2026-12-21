import os
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from agent import consumir_acao_pendente, executar_acao_confirmada, executar_agente
from database import atualizar_status_gato, get_connection, init_db
from logger import registrar_trajetoria
from memory import limpar_sessao, obter_historico, registrar_turno

# Inicializa a API e garante o banco SQLite
app = FastAPI(title="Catccino AI API - Unidade 2 (Agente)")
init_db()

# Permite que o React acesse essa API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def loja_aberta() -> bool:
    # Modo demonstração: ignora dia e horário (CATCCINO_FORCAR_ABERTO=1 no .env)
    if os.getenv("CATCCINO_FORCAR_ABERTO", "0") == "1":
        return True
    agora = datetime.now(ZoneInfo("America/Recife"))
    hora = int(os.getenv("CATCCINO_HORA_TESTE", agora.hour))
    return 7 <= hora < 17  # aberto todos os dias, incluindo segunda-feira


# ==========================================
# SCHEMAS DA API
# ==========================================

class Gato(BaseModel):
    nome: str
    idade: str = ""
    sexo: str = ""
    cor: str = ""
    desc: str = ""


class Pergunta(BaseModel):
    mensagem: str
    session_id: str = "default"
    qtd_gatos: int = 0
    gatos: list[Gato] = []
    usuario_nome: str | None = None


class ConfirmacaoAcao(BaseModel):
    session_id: str = "default"
    action_id: str
    confirmado: bool


PALAVRAS_CHAVE_BASE = [
    "catccino", "café", "cafe", "cardápio", "cardapio", "bebida", "comida",
    "gato", "gatinho", "adoção", "adocao", "adotar", "ong", "horário", "horario",
    "funcionamento", "latte", "cappuccino", "expresso", "pingado", "chocolate",
    "chá", "cha", "bolo", "cookie", "pão", "pao", "queijo", "croissant",
    "brownie", "misto", "empada", "sonho", "preço", "preco", "custa", "aberto",
    "fechado", "endereço", "endereco", "localização", "localizacao", "lactose",
    "leite", "vegetal", "oi", "olá", "ola", "bom", "dia", "tarde", "noite",
    "tchau", "até", "ate", "logo", "sair",
    "segunda", "terça", "terca", "quarta", "quinta", "sexta", "sábado", "sabado", "domingo",
    "sim", "não", "nao",
    "pix", "pagamento", "cartão", "cartao", "débito", "debito", "crédito", "credito",
    "pré-adoção", "pre-adocao", "protocolo", "status", "telefone", "whatsapp",
    "apartamento", "casa", "moradia", "ele", "ela", "dele", "dela",
]


def pergunta_e_sobre_catccino(texto: str, gatos: list[Gato] | None = None) -> bool:
    texto_lower = texto.lower()
    nomes_gatos = [g.nome.lower() for g in (gatos or []) if g.nome]
    palavras = PALAVRAS_CHAVE_BASE + nomes_gatos
    return any(re.search(rf"\b{re.escape(p)}", texto_lower) for p in palavras)


# ==========================================
# ROTAS
# ==========================================

@app.post("/chat")
def chat(p: Pergunta):
    if not loja_aberta():
        return {
            "resposta": "Desculpe, nosso horário de funcionamento já encerrou por hoje (funcionamos todos os dias, das 7h às 17h). Volte quando estivermos abertos!",
            "loja_fechada": True,
            "passos": [],
            "iteracoes": 0,
            "acao_pendente": None,
        }

    texto_lower = p.mensagem.lower().strip()
    historico = obter_historico(p.session_id)

    # Só aplica o filtro de palavras-chave se ainda não houver conversa em andamento na sessão
    if not historico and not pergunta_e_sobre_catccino(p.mensagem, p.gatos):
        return {
            "resposta": "Desculpe, não tenho informações sobre isso. Sou a assistente do Catccino e só posso ajudar com dúvidas sobre a nossa cafeteria, cardápio ou adoção de gatinhos.",
            "loja_fechada": False,
            "passos": [],
            "iteracoes": 0,
            "acao_pendente": None,
        }

    # REGRA: Saudação + pedido de café/comida
    if (
        ("bom dia" in texto_lower or "boa tarde" in texto_lower or "olá" in texto_lower or "ola" in texto_lower)
        and ("café" in texto_lower or "cafe" in texto_lower or "gostaria" in texto_lower or "comida" in texto_lower)
    ):
        return {
            "resposta": "Há uma porção de variedades de comidas e cafés no nosso cardápio, venha dar uma conferida!",
            "loja_fechada": False,
            "passos": [],
            "iteracoes": 0,
            "acao_pendente": None,
        }

    try:
        resultado = executar_agente(
            p.mensagem,
            historico=historico,
            usuario_nome=p.usuario_nome,
        )

        # R3: Grava trajetória em logs/trajetorias.jsonl
        registrar_trajetoria(p.session_id, p.mensagem, resultado)

        # R2: Atualiza memória de curto prazo (apenas se não estiver aguardando confirmação)
        if not resultado.get("acao_pendente"):
            registrar_turno(p.session_id, p.mensagem, resultado["resposta"])

        return {
            "resposta": resultado["resposta"],
            "loja_fechada": False,
            "passos": resultado["passos"],
            "iteracoes": resultado["iteracoes"],
            "acao_pendente": resultado["acao_pendente"],
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/confirmar-acao")
def confirmar_acao(payload: ConfirmacaoAcao):
    """R4: Human-in-the-loop — busca a ação salva no servidor pelo action_id e executa ou cancela."""
    acao = consumir_acao_pendente(payload.action_id)
    if not acao:
        raise HTTPException(
            status_code=404,
            detail="Ação pendente não encontrada, já utilizada ou expirada.",
        )

    if not payload.confirmado:
        msg = "Entendi! A solicitação de pré-adoção foi cancelada e nenhum dado foi salvo no sistema."
        registrar_turno(payload.session_id, "[Cancelou ação pendente]", msg)
        registrar_trajetoria(
            payload.session_id,
            "[CONFIRMAÇÃO HUMANA: CANCELADA]",
            {"iteracoes": 0, "passos": [], "acao_pendente": None, "resposta": msg},
        )
        return {"resposta": msg, "status": "cancelado"}

    try:
        ferramenta = acao["ferramenta"]
        argumentos = acao["argumentos"]
        resultado_execucao = executar_acao_confirmada(ferramenta, argumentos)

        if ferramenta == "registrar_pre_adocao" and argumentos.get("gato_nome"):
            atualizar_status_gato(argumentos["gato_nome"], "Aguardando retorno")

        registrar_turno(
            payload.session_id,
            "[Confirmou pré-adoção]",
            resultado_execucao,
        )
        registrar_trajetoria(
            payload.session_id,
            "[CONFIRMAÇÃO HUMANA: APROVADA]",
            {
                "iteracoes": 1,
                "passos": [
                    {
                        "iteracao": 1,
                        "ferramenta": ferramenta,
                        "argumentos": argumentos,
                        "resultado": resultado_execucao,
                    }
                ],
                "acao_pendente": None,
                "resposta": resultado_execucao,
            },
        )
        return {"resposta": resultado_execucao, "status": "confirmado"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/limpar-sessao/{session_id}")
def reset_sessao(session_id: str):
    limpar_sessao(session_id)
    return {"status": "ok", "mensagem": f"Sessão '{session_id}' limpa."}


@app.get("/gatos")
def listar_gatos_api():
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM gatos").fetchall()
        return [dict(r) for r in rows]


@app.get("/pre-adocoes")
def listar_pre_adocoes_api():
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM pre_adocoes ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]