import json
from datetime import datetime
from pathlib import Path
from typing import Any

LOG_DIR = Path(__file__).parent / "logs"
LOG_FILE = LOG_DIR / "trajetorias.jsonl"


def registrar_trajetoria(
    session_id: str,
    mensagem: str,
    resultado_agente: dict[str, Any],
) -> None:
    """Grava a trajetória completa de uma execução do agente em logs/trajetorias.jsonl (R3)."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    registro = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "session_id": session_id,
        "mensagem_usuario": mensagem,
        "iteracoes": resultado_agente.get("iteracoes", 0),
        "passos": resultado_agente.get("passos", []),
        "acao_pendente": resultado_agente.get("acao_pendente"),
        "resposta_final": resultado_agente.get("resposta", ""),
    }

    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(registro, ensure_ascii=False) + "\n")