import os
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from langchain_chroma import Chroma
from langchain_classic.chains import create_retrieval_chain
from langchain_classic.chains.combine_documents import create_stuff_documents_chain
from langchain_core.prompts import ChatPromptTemplate
from langchain_ollama import ChatOllama, OllamaEmbeddings
from pydantic import BaseModel

from database import init_db

# Inicializa a API e garante o banco SQLite
app = FastAPI(title="Catccino AI API")
init_db()

# Permite que o React acesse essa API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def loja_aberta():
    agora = datetime.now(ZoneInfo("America/Recife"))
    hora = int(os.getenv("CATCCINO_HORA_TESTE", agora.hour))
    return agora.weekday() != 0 and 7 <= hora < 17  # segunda = 0 (fechado)


# 1. Carrega o banco vetorial e o LLM
print("Conectando ao banco vetorial existente...")
embeddings = OllamaEmbeddings(model="nomic-embed-text")

vectorstore = Chroma(
    persist_directory="./chroma_db",
    embedding_function=embeddings,
)

retriever = vectorstore.as_retriever(search_kwargs={"k": 4})

llm = ChatOllama(model="llama3.2:3b", temperature=0.1)


# 2. Define os formatos de dados que o React vai enviar
class Gato(BaseModel):
    nome: str
    idade: str = ""
    sexo: str = ""
    cor: str = ""
    desc: str = ""


class Pergunta(BaseModel):
    mensagem: str
    qtd_gatos: int = 0
    gatos: list[Gato] = []


# Monta o prompt e a cadeia uma vez fora da rota
system_prompt = (
    "Você é a assistente virtual do Catccino, uma cafeteria temática de gatos. "
    "Seja educada e simpática. "
    "NUNCA utilize emojis em suas respostas. Responda apenas com texto puro. "
    "REGRAS DE CONVERSA: "
    "1. Se o usuário disser APENAS 'oi', 'olá' ou 'bom dia' (sem mais nenhuma pergunta), responda APENAS com uma saudação amigável (ex: 'Olá! Como posso ajudar?'). NÃO faça perguntas extras e NÃO puxe assunto sobre gatos ou adoção. "
    "2. Se o usuário disser 'tchau', 'até logo' ou 'até mais', responda APENAS com uma despedida (ex: 'Até logo! Volte sempre.'). NÃO adicione saudações. "
    "3. Se o usuário fizer qualquer outra pergunta, NÃO use saudações ou despedidas, vá direto ao ponto. "
    "Atualmente, temos exatamente {qtd_gatos} gatinhos disponíveis para adoção. "
    "Gatinhos disponíveis agora: {gatos_txt}. "
    "Se o usuário perguntar especificamente sobre os gatinhos, diga a quantidade e instrua-o a clicar no botão 'Ver gatinhos disponíveis'. "
    "Se o usuário perguntar sobre bebidas, comidas ou o que vocês vendem, responda EXATAMENTE e APENAS a seguinte frase: 'Há uma porção de variedades de comidas e cafés no nosso cardápio, venha dar uma conferida!' "
    "NÃO liste os produtos, NÃO liste os preços e NÃO diga 'Selecione uma opção'. Apenas diga a frase acima. "
    "REGRA DE ITENS INEXISTENTES: Se o usuário perguntar por um item específico (ex: refrigerante, pizza, hambúrguer, suco) e esse item NÃO estiver listado no contexto do cardápio, responda EXATAMENTE: 'Não, não temos esse alimento ou essa bebida disponível no cardápio do Catccino.' NUNCA invente produtos que não estão no cardápio. "
    "Use o contexto abaixo para responder. "
    "Contexto:\n{context}"
)

prompt = ChatPromptTemplate.from_messages([
    ("system", system_prompt),
    ("human", "{input}"),
])

question_answer_chain = create_stuff_documents_chain(llm, prompt)
rag_chain = create_retrieval_chain(retriever, question_answer_chain)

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
]


def pergunta_e_sobre_catccino(texto: str, gatos: list[Gato] | None = None) -> bool:
    texto_lower = texto.lower()
    nomes_gatos = [g.nome.lower() for g in (gatos or []) if g.nome]
    palavras = PALAVRAS_CHAVE_BASE + nomes_gatos
    return any(re.search(rf"\b{re.escape(p)}", texto_lower) for p in palavras)


# 3. Cria a rota (endpoint)
@app.post("/chat")
def chat(p: Pergunta):
    if not loja_aberta():
        return {
            "resposta": "Desculpe, nosso horário de funcionamento já encerrou por hoje (funcionamos de terça a domingo, das 7h às 17h). Volte quando estivermos abertos!",
            "loja_fechada": True,
        }

    texto_lower = p.mensagem.lower().strip()

    if not pergunta_e_sobre_catccino(p.mensagem, p.gatos):
        return {
            "resposta": "Desculpe, não tenho informações sobre isso. Sou a assistente do Catccino e só posso ajudar com dúvidas sobre a nossa cafeteria, cardápio ou adoção de gatinhos.",
            "loja_fechada": False,
        }

    # REGRA: Saudação + pedido de café/comida
    if (
        ("bom dia" in texto_lower or "boa tarde" in texto_lower or "olá" in texto_lower or "ola" in texto_lower)
        and ("café" in texto_lower or "cafe" in texto_lower or "gostaria" in texto_lower or "comida" in texto_lower)
    ):
        return {
            "resposta": "Há uma porção de variedades de comidas e cafés no nosso cardápio, venha dar uma conferida!",
            "loja_fechada": False,
        }

    # REGRA: Respostas curtas (sim/não)
    if texto_lower in ["sim", "não", "nao"]:
        return {
            "resposta": "Entendi! Como posso ajudar você com o Catccino hoje?",
            "loja_fechada": False,
        }

    try:
        gatos_txt = (
            "; ".join(f"{g.nome} ({g.idade}, {g.sexo}, {g.cor}): {g.desc}" for g in p.gatos)
            or "nenhum"
        )
        r = rag_chain.invoke({
            "input": p.mensagem,
            "qtd_gatos": p.qtd_gatos,
            "gatos_txt": gatos_txt,
        })
        return {"resposta": r["answer"], "loja_fechada": False}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))