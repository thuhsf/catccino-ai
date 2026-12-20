import os
from typing import Optional

from langchain_chroma import Chroma
from langchain_core.tools import tool
from langchain_ollama import OllamaEmbeddings
from pydantic import BaseModel, Field, field_validator

from database import get_connection, init_db

# Garante que o banco existe antes de qualquer chamada de ferramenta
init_db()

# Conecta ao ChromaDB (RAG da 1ª Unidade)
_embeddings = OllamaEmbeddings(
    model=os.getenv("EMBEDDING_MODEL", "nomic-embed-text")
)
_vectorstore = Chroma(
    persist_directory=os.getenv("CHROMA_PATH", "./chroma_db"),
    embedding_function=_embeddings,
)
_retriever = _vectorstore.as_retriever(search_kwargs={"k": 4})


# ==========================================
# 1. SCHEMAS PYDANTIC (R1 e R4)
# ==========================================

class BuscaBaseInput(BaseModel):
    consulta: str = Field(
        ...,
        min_length=2,
        description="Pergunta ou termos de busca sobre cardápio, bebidas, comidas, preços, horários, pagamentos ou regras gerais de adoção do Catccino.",
    )


class ListarGatosInput(BaseModel):
    nome_gato: Optional[str] = Field(
        default=None,
        description="Nome específico de um gato para consultar (ex: 'Mingau', 'Luna'). Deixe vazio para listar todos os gatos disponíveis.",
    )


class RegistrarPreAdocaoInput(BaseModel):
    gato_nome: str = Field(
        ...,
        min_length=2,
        description="Nome exato do gato que o cliente deseja adotar (ex: 'Mingau').",
    )
    interessado_nome: str = Field(
        ...,
        min_length=2,
        description="Nome completo do cliente interessado na adoção.",
    )
    interessado_telefone: str = Field(
        ...,
        min_length=8,
        description="Telefone ou WhatsApp de contato do interessado com DDD.",
    )
    tipo_moradia: str = Field(
        ...,
        min_length=3,
        description="Tipo de moradia do interessado (ex: 'Apartamento telado', 'Casa com quintal fechado').",
    )
    observacoes: Optional[str] = Field(
        default="",
        description="Informações extras, como se já possui outros animais ou experiência com gatos.",
    )
    @field_validator("gato_nome", "interessado_nome", "interessado_telefone", "tipo_moradia")
    @classmethod
    def bloquear_placeholders(cls, v: str) -> str:
        texto = v.strip().lower()
        termos_invalidos = ("inserir", "informar", "preencher", "seu nome", "nome completo", "exemplo", "xpto", "...")
        if any(t in texto for t in termos_invalidos) or ("(" in texto and ")" in texto and "81" not in texto) or ("[" in texto and "]" in texto):
            raise ValueError("Dados ainda não foram informados pelo usuário. Peça os dados reais antes de chamar a ferramenta.")
        return v.strip()


class ConsultarPreAdocaoInput(BaseModel):
    interessado_nome: str = Field(
        ...,
        min_length=2,
        description="Nome do cliente interessado para consultar o andamento da pré-adoção.",
    )


# ==========================================
# 2. FERRAMENTAS DO AGENTE (R1)
# ==========================================

@tool(args_schema=BuscaBaseInput)
def consultar_base_catccino(consulta: str) -> str:
    """Consulta a base de conhecimento oficial do Catccino (RAG) sobre cardápio, cafés, comidas, preços, horários de funcionamento, formas de pagamento, endereço e regras gerais de adoção."""
    docs = _retriever.invoke(consulta)
    if not docs:
        return "Nenhuma informação encontrada na base de conhecimento do Catccino."
    trechos = [doc.page_content.strip() for doc in docs]
    return "\n---\n".join(trechos)


@tool(args_schema=ListarGatosInput)
def listar_gatos_disponiveis(nome_gato: Optional[str] = None) -> str:
    """Consulta no banco de dados SQLite os gatos disponíveis para adoção no Catccino. USE ESTA FERRAMENTA para qualquer pergunta sobre gatos específicos (ex: Mingau, Luna, Fred, Nina, Jack Sparrow, Felpudo), incluindo idade, sexo, cor, temperamento, saúde, FIV, se pode morar/conviver com outros gatos, ONG parceira e status."""
    with get_connection() as conn:
        if nome_gato:
            row = conn.execute(
                "SELECT id, nome, idade, sexo, cor, temperamento, castrado, vacinado, ong_parceira, status FROM gatos WHERE LOWER(nome) = LOWER(?)",
                (nome_gato.strip(),),
            ).fetchone()
            if not row:
                return f"Não encontrei nenhum gato chamado '{nome_gato}' cadastrado no sistema."
            gatos = [row]
        else:
            gatos = conn.execute(
                "SELECT id, nome, idade, sexo, cor, temperamento, castrado, vacinado, ong_parceira, status FROM gatos WHERE status = 'disponivel'"
            ).fetchall()

    if not gatos:
        return "No momento não há gatos com status 'disponivel' no banco de dados."

    linhas = []
    for g in gatos:
        castrado_txt = "Castrado" if g["castrado"] else "Não castrado"
        vacinado_txt = "Vacinado" if g["vacinado"] else "Não vacinado"
        linhas.append(
            f"- {g['nome']} (ID {g['id']}): {g['sexo']}, {g['cor']}, {g['idade']}. {g['temperamento']} "
            f"Saúde: {castrado_txt}, {vacinado_txt}. ONG parceira: {g['ong_parceira']}. Status: {g['status']}."
        )
    return "\n".join(linhas)


@tool(args_schema=RegistrarPreAdocaoInput)
def registrar_pre_adocao(
    gato_nome: str,
    interessado_nome: str,
    interessado_telefone: str,
    tipo_moradia: str,
    observacoes: Optional[str] = "",
) -> str:
    """Registra uma solicitação de pré-adoção no banco de dados SQLite e coloca o gato em status 'em_analise'. Só deve ser chamada quando todos os dados obrigatórios do interessado forem informados."""
    with get_connection() as conn:
        gato = conn.execute(
            "SELECT id, nome, status, ong_parceira FROM gatos WHERE LOWER(nome) = LOWER(?)",
            (gato_nome.strip(),),
        ).fetchone()

        if not gato:
            return f"Erro: O gato '{gato_nome}' não foi encontrado no cadastro."

        if gato["status"] != "disponivel":
            return f"Não foi possível registrar: o gato {gato['nome']} está atualmente com status '{gato['status']}'."

        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO pre_adocoes (gato_id, gato_nome, interessado_nome, interessado_telefone, tipo_moradia, observacoes, status)
            VALUES (?, ?, ?, ?, ?, ?, 'pendente')
            """,
            (
                gato["id"],
                gato["nome"],
                interessado_nome.strip(),
                interessado_telefone.strip(),
                tipo_moradia.strip(),
                (observacoes or "").strip(),
            ),
        )
        protocolo_id = cursor.lastrowid

        cursor.execute(
            "UPDATE gatos SET status = 'em_analise' WHERE id = ?",
            (gato["id"],),
        )
        conn.commit()

    return (
        f"Pré-adoção registrada com sucesso! Protocolo #{protocolo_id} para o gato {gato['nome']} "
        f"(parceria com {gato['ong_parceira']}). Interessado: {interessado_nome.strip()}. "
        f"Status do gato atualizado para 'em_analise'."
    )


@tool(args_schema=ConsultarPreAdocaoInput)
def consultar_status_pre_adocao(interessado_nome: str) -> str:
    """Consulta o status das solicitações de pré-adoção registradas no banco SQLite pelo nome do interessado."""
    with get_connection() as conn:
        registros = conn.execute(
            """
            SELECT id, gato_nome, interessado_nome, tipo_moradia, status, criado_em
            FROM pre_adocoes
            WHERE LOWER(interessado_nome) LIKE LOWER(?)
            ORDER BY id DESC
            """,
            (f"%{interessado_nome.strip()}%",),
        ).fetchall()

    if not registros:
        return f"Nenhuma solicitação de pré-adoção encontrada para '{interessado_nome}'."

    linhas = [
        f"- Protocolo #{r['id']}: Gato {r['gato_nome']} | Interessado: {r['interessado_nome']} | Moradia: {r['tipo_moradia']} | Status: {r['status']} (em {r['criado_em']})"
        for r in registros
    ]
    return "\n".join(linhas)


# Lista exportada para o agente usar nos próximos passos
FERRAMENTAS_CATCCINO = [
    consultar_base_catccino,
    listar_gatos_disponiveis,
    registrar_pre_adocao,
    consultar_status_pre_adocao,
]