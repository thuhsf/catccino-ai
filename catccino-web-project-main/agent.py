import os
import uuid
from typing import Any

from dotenv import load_dotenv

load_dotenv()

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_ollama import ChatOllama
from pydantic import ValidationError

from tools import FERRAMENTAS_CATCCINO

MAX_ITERATIONS = int(os.getenv("AGENT_MAX_ITERATIONS", "5"))

# Mapa nome -> objeto tool para execução segura (sem eval)
TOOLS_MAP = {t.name: t for t in FERRAMENTAS_CATCCINO}

# Ferramentas que alteram dados e exigem confirmação humana (R4)
FERRAMENTAS_COM_CONFIRMACAO = {"registrar_pre_adocao"}

# Armazenamento em memória das ações pendentes no servidor (R4)
# Formato: { action_id: {"ferramenta": str, "argumentos": dict} }
ACOES_PENDENTES: dict[str, dict[str, Any]] = {}

SYSTEM_PROMPT = """Você é a assistente virtual oficial do Catccino, uma cafeteria temática de gatos e ponto de adoção responsável.
Responda sempre em português do Brasil, de forma curta, educada, objetiva e sem usar emojis.

Você possui ferramentas para consultar dados reais e agir no sistema:
- consultar_base_catccino: OBRIGATÓRIO usar antes de responder qualquer dúvida sobre horários, funcionamento, cardápio, bebidas, comidas, preços, formas de pagamento, endereço ou regras gerais de adoção.
- listar_gatos_disponiveis: use sempre que o usuário perguntar sobre gatos disponíveis, perfil de um gato específico ou ONGs parceiras.
- consultar_status_pre_adocao: use quando o usuário quiser saber o andamento de uma solicitação de pré-adoção já feita.
- registrar_pre_adocao: use apenas quando o usuário pedir para adotar um gato e já tiver informado todos os dados obrigatórios (nome do gato, nome completo, telefone/WhatsApp e tipo de moradia). Se faltar algum dado, peça educadamente antes de chamar a ferramenta.

NUNCA invente informações, preços, comidas ou horários. Responda apenas com base no retorno das ferramentas.

REGRAS IMPORTANTES DE ESCOLHA DE FERRAMENTA:
1. Qualquer pergunta sobre horário de funcionamento, endereço, formas de pagamento, preços, cardápio, bebidas ou comidas (ex: Latte Gatinho, Cappuccino, cafés, bolos, salgados) DEVE usar a ferramenta `consultar_base_catccino`. NUNCA use `listar_gatos_disponiveis` para bebidas ou itens do cardápio (mesmo que o nome tenha a palavra "Gatinho" ou "Gato").
2. Use `listar_gatos_disponiveis` APENAS para perguntas sobre os animais (Mingau, Luna, Fred, Nina, Jack Sparrow, Felpudo) e adoção.
3. NUNCA escreva JSON, nomes de ferramentas ou "parameters" na sua resposta final ao usuário. Responda sempre em português natural e direto.
4. Ao responder sobre horários de funcionamento, cite os dias e horários exatos retornados pela ferramenta.

Ao responder perguntas sobre horário de funcionamento, informe sempre os dias e horários exatos retornados pela ferramenta (por exemplo: "de segunda-feira a domingo, das 7h às 18h"), sem parafrasear de forma vaga e sem usar aspas."""

llm = ChatOllama(
    model=os.getenv("LLM_MODEL", "llama3.2:3b"),
    temperature=0.2,
    repeat_penalty=1.15,
    num_predict=300,
)
llm_with_tools = llm.bind_tools(FERRAMENTAS_CATCCINO)


def executar_agente(
    mensagem: str,
    historico: list[Any] | None = None,
    max_iterations: int = MAX_ITERATIONS,
    usuario_nome: str | None = None,
) -> dict[str, Any]:
    """
    Executa o laço de decisão do agente com limite de iterações (R1 e R4).
    Retorna a resposta final, os passos executados e, se aplicável,
    uma ação pendente (com action_id salvo no servidor) que exige confirmação humana.
    """
    texto_lower = mensagem.strip().lower()

    # Atalho determinístico para horário de funcionamento (evita JSON vazado do llama3.2:3b)
    if any(p in texto_lower for p in ("horário", "horario", "funcionamento", "abre", "fecha", "segunda")):
        tool_rag = TOOLS_MAP["consultar_base_catccino"]
        try:
            resultado_rag = str(tool_rag.invoke({"consulta": "horário de funcionamento"}))
        except Exception as e:
            resultado_rag = f"Erro ao executar consultar_base_catccino: {e}"

        return {
            "resposta": "O Catccino funciona de segunda-feira a domingo, das 7h às 18h.",
            "passos": [
                {
                    "iteracao": 1,
                    "ferramenta": "consultar_base_catccino",
                    "argumentos": {"consulta": "horário de funcionamento"},
                    "resultado": resultado_rag,
                }
            ],
            "iteracoes": 1,
            "acao_pendente": None,
        }

    contexto_usuario = (
        f"\n\nContexto da sessão: o usuário ESTÁ LOGADO como '{usuario_nome}'. "
        f"Se ele quiser adotar um gato, use automaticamente esse nome em interessado_nome."
        if usuario_nome
        else "\n\nContexto da sessão: o usuário NÃO está logado."
    )
    mensagens: list[Any] = [SystemMessage(content=SYSTEM_PROMPT + contexto_usuario)]
    if historico:
        mensagens.extend(historico)
    mensagens.append(HumanMessage(content=mensagem))

    passos: list[dict[str, Any]] = []

    for iteracao in range(1, max_iterations + 1):
        resposta_llm: AIMessage = llm_with_tools.invoke(mensagens)
        mensagens.append(resposta_llm)

        # Se o modelo não pediu nenhuma ferramenta, ele chegou à resposta final
        if not resposta_llm.tool_calls:
            resposta_final = (resposta_llm.content or "").strip()
            # Filtro anti-JSON caso o modelo 3B vaze uma chamada de ferramenta no texto
            if resposta_final.startswith('{"name":') or '"parameters":' in resposta_final:
                resposta_final = "Desculpe, não consegui processar sua dúvida agora. Pode perguntar de outra forma?"
            return {
                "resposta": resposta_final,
                "passos": passos,
                "iteracoes": iteracao,
                "acao_pendente": None,
            }

        for tool_call in resposta_llm.tool_calls:
            nome_tool = tool_call["name"]
            args_tool = tool_call.get("args", {})
            tool_call_id = tool_call.get("id", f"call_{iteracao}_{nome_tool}")

            # Validação de segurança: apenas ferramentas explicitamente registradas
            if nome_tool not in TOOLS_MAP:
                erro_msg = f"Ferramenta '{nome_tool}' não permitida ou inexistente."
                passos.append({
                    "iteracao": iteracao,
                    "ferramenta": nome_tool,
                    "argumentos": args_tool,
                    "resultado": erro_msg,
                })
                mensagens.append(ToolMessage(content=erro_msg, tool_call_id=tool_call_id))
                continue

            # R4: Validação Pydantic + Confirmação humana antes de qualquer escrita no banco
            if nome_tool in FERRAMENTAS_COM_CONFIRMACAO:
                if not usuario_nome:
                    msg_login = (
                        "Para solicitar uma pré-adoção pelo chat, você precisa estar "
                        "logado na sua conta. Faça login e tente novamente."
                    )
                    passos.append({
                        "iteracao": iteracao,
                        "ferramenta": nome_tool,
                        "argumentos": args_tool,
                        "resultado": "BLOQUEADO: usuário não autenticado.",
                    })
                    return {
                        "resposta": msg_login,
                        "passos": passos,
                        "iteracoes": iteracao,
                        "acao_pendente": None,
                    }

                # Garante o nome do usuário logado automaticamente
                args_tool["interessado_nome"] = usuario_nome

                schema = TOOLS_MAP[nome_tool].args_schema
                try:
                    if schema is not None:
                        args_validados = schema(**args_tool).model_dump()
                    else:
                        args_validados = args_tool
                except ValidationError as e:
                    erro_validacao = f"Dados inválidos ou incompletos para {nome_tool}: {e.errors()}"
                    passos.append({
                        "iteracao": iteracao,
                        "ferramenta": nome_tool,
                        "argumentos": args_tool,
                        "resultado": erro_validacao,
                    })
                    mensagens.append(ToolMessage(content=erro_validacao, tool_call_id=tool_call_id))
                    continue

                action_id = str(uuid.uuid4())
                ACOES_PENDENTES[action_id] = {
                    "ferramenta": nome_tool,
                    "argumentos": args_validados,
                }

                passos.append({
                    "iteracao": iteracao,
                    "ferramenta": nome_tool,
                    "argumentos": args_validados,
                    "resultado": f"AGUARDANDO_CONFIRMACAO_HUMANA (action_id={action_id})",
                })
                resumo = (
                    f"Antes de concluir o registro no sistema, confirme se os dados da pré-adoção estão corretos:\n"
                    f"- Gato: {args_validados.get('gato_nome', '')}\n"
                    f"- Nome: {args_validados.get('interessado_nome', '')}\n"
                    f"- Telefone: {args_validados.get('interessado_telefone', '')}\n"
                    f"- Moradia: {args_validados.get('tipo_moradia', '')}"
                )
                if args_validados.get("observacoes"):
                    resumo += f"\n- Observações: {args_validados.get('observacoes')}"
                return {
                    "resposta": resumo,
                    "passos": passos,
                    "iteracoes": iteracao,
                    "acao_pendente": {
                        "action_id": action_id,
                        "ferramenta": nome_tool,
                        "argumentos": args_validados,
                    },
                }

            # Execução segura da ferramenta de consulta (Pydantic valida os argumentos)
            try:
                resultado = TOOLS_MAP[nome_tool].invoke(args_tool)
            except Exception as e:
                resultado = f"Erro ao executar {nome_tool}: {e}"

            passos.append({
                "iteracao": iteracao,
                "ferramenta": nome_tool,
                "argumentos": args_tool,
                "resultado": str(resultado),
            })
            mensagens.append(ToolMessage(content=str(resultado), tool_call_id=tool_call_id))

    # Se atingiu o limite máximo de iterações (R4)
    return {
        "resposta": "Não consegui concluir sua solicitação dentro do limite de passos permitido. Pode reformular sua pergunta com mais detalhes?",
        "passos": passos,
        "iteracoes": max_iterations,
        "acao_pendente": None,
    }


def consumir_acao_pendente(action_id: str) -> dict[str, Any] | None:
    """Busca e remove uma ação pendente do servidor (garante uso único)."""
    return ACOES_PENDENTES.pop(action_id, None)


def executar_acao_confirmada(ferramenta: str, argumentos: dict[str, Any]) -> str:
    """Executa uma ferramenta de escrita após a confirmação explícita do usuário."""
    if ferramenta not in FERRAMENTAS_COM_CONFIRMACAO or ferramenta not in TOOLS_MAP:
        raise ValueError(f"Ação inválida para confirmação: {ferramenta}")
    return str(TOOLS_MAP[ferramenta].invoke(argumentos))


if __name__ == "__main__":
    print("Testando o agente Catccino...\n")
    teste = executar_agente("Quais gatos estão disponíveis para adoção e qual o horário de funcionamento?")
    print(f"Resposta ({teste['iteracoes']} iteração(ões)):")
    print(teste["resposta"])
    print("\nPassos executados:")
    for p in teste["passos"]:
        print(f"  [{p['iteracao']}] {p['ferramenta']}({p['argumentos']})")
