from typing import Any
from langchain_core.messages import AIMessage, HumanMessage

# Estratégia: Corte por Janela (Sliding Window)
# Mantém apenas as últimas MAX_MESSAGES mensagens por sessão (ex.: 6 = 3 turnos).
MAX_MESSAGES = 6

# Armazenamento em memória por session_id
_SESSOES: dict[str, list[Any]] = {}


def obter_historico(session_id: str) -> list[Any]:
    """Retorna o histórico recente (janela deslizante) da sessão."""
    return list(_SESSOES.get(session_id, []))


def registrar_turno(session_id: str, mensagem_usuario: str, resposta_agente: str) -> None:
    """Adiciona a troca usuário/agente na sessão e aplica o corte por janela."""
    historico = _SESSOES.setdefault(session_id, [])
    historico.append(HumanMessage(content=mensagem_usuario))
    historico.append(AIMessage(content=resposta_agente))

    if len(historico) > MAX_MESSAGES:
        _SESSOES[session_id] = historico[-MAX_MESSAGES:]


def limpar_sessao(session_id: str) -> None:
    """Remove o histórico de uma sessão específica."""
    _SESSOES.pop(session_id, None)