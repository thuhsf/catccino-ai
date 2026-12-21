# Catccino AI — Agente de atendimento e adoção responsável

Projeto da **2ª Unidade** da disciplina de Tópicos Especiais em Inteligência Artificial (TEIA).

- **Autoria:** Thuanny Helen de Souza França
- **Vídeo de demonstração:** https://drive.google.com/file/d/1qGs0fQ_LSatgGQ_lA8XneNfbY9qL9YXr/view?usp=drivesdk

---

## 1. Problema

O **Catccino** é uma cafeteria temática de gatos que também funciona como ponto de adoção responsável, em parceria com uma ONG. Os clientes têm dúvidas recorrentes (cardápio, preços, formas de pagamento, horário, regras de adoção) e muitos querem adotar um dos gatos, o que exige coletar dados do interessado e acompanhar o pedido.

Na **1ª Unidade**, o projeto virou um assistente com RAG: a pergunta entrava, o sistema buscava trechos na base de conhecimento e o LLM redigia a resposta.

## 2. O que a aplicação passa a fazer como agente

A pergunta que orienta a 2ª Unidade é: *o que a aplicação faz, como agente, que não fazia antes?*

| Antes (1ª Unidade) | Agora (2ª Unidade) |
|---|---|
| Fluxo fixo: sempre buscava no RAG e respondia | O LLM **decide** qual ferramenta chamar, em que ordem, ou se nenhuma é necessária |
| Só respondia texto | **Age**: registra a pré-adoção de um gato em um banco SQLite |
| Dados dos gatos vinham do site | Os gatos ficam em um banco, com status (`disponivel`, `em_analise`) que muda após a pré-adoção |
| Sem lembrar da conversa | Memória de curto prazo por sessão |
| Sem rastro do que aconteceu | Cada execução gera um registro de trajetória (log e interface) |
| Sem controle de ações | Confirmação humana antes de gravar qualquer coisa; limite de iterações |

## 3. Arquitetura

```text
+-------------------+      HTTP / JSON      +----------------------------------------+
| Frontend (React)  | --------------------> |        Backend (FastAPI - api.py)      |
| ChatWidget.jsx    | <-------------------- | /chat  /confirmar-acao  /limpar-sessao |
+-------------------+                       | /gatos  /pre-adocoes                   |
                                            +--------+-------------------+-----------+
                                                     |                   |
                              +----------------------+                   +------------------+
                              v                                                             v
                    +-------------------+                                       +--------------------+
                    | memory.py (R2)    |                                       | logger.py (R3)     |
                    | janela de 6 msgs  |                                       | logs/              |
                    | por sessão        |                                       | trajetorias.jsonl  |
                    +-------------------+                                       +--------------------+
                              |
                              v
                    +--------------------------------------------------+
                    | agent.py (R1 e R4)                               |
                    | Llama 3.2 3B (Ollama) com function calling       |
                    | laço de decisão, máx. 5 iterações                |
                    +----+---------------+---------------+-------------+
                         |               |               |
                         v               v               v
          +--------------------+  +----------------+  +-------------------------+
          | consultar_base_    |  | listar_gatos_  |  | consultar_status_       |
          | catccino  (RAG)    |  | disponiveis    |  | pre_adocao              |
          +---------+----------+  +-------+--------+  +-----------+-------------+
                    |                     |                       |
                    v                     +-----------+-----------+
          +--------------------+                      |
          | ChromaDB           |                      |          +---------------------------+
          | + nomic-embed-text |                      |          | registrar_pre_adocao      |
          +--------------------+                      |          | (age; exige confirmação)  |
                                                      |          +-------------+-------------+
                                                      v                        |
                                           +--------------------------------+  |
                                           | SQLite (catccino.db)           |<-+
                                           | tabelas: gatos, pre_adocoes    |
                                           +--------------------------------+
```

**Fluxo de uma execução**

1. O `ChatWidget` envia a mensagem, um `session_id` e o nome da conta logada (`usuario_nome`, vindo do `AuthContext`) para `POST /chat`.
2. A API recupera o histórico recente da sessão (`memory.py`) e chama o agente.
3. O agente envia ao LLM o *system prompt*, o histórico e a mensagem, junto com os esquemas das 4 ferramentas.
4. Se o LLM pedir uma ferramenta, o agente a executa, devolve o resultado ao LLM e repete (até 5 vezes). Se não pedir nenhuma, o texto gerado é a resposta final.
5. Se a ferramenta pedida for `registrar_pre_adocao`, o laço **para**: nada é gravado. Os argumentos são validados (Pydantic), a ação é **guardada no servidor** com um `action_id` único e a API devolve uma `acao_pendente` para o usuário revisar.
6. O front mostra os botões **Confirmar** / **Cancelar**. Só ao confirmar ele chama `POST /confirmar-acao` enviando **apenas o `action_id`**, e o servidor executa a ação guardada (uma única vez). Ao cancelar, a ação é descartada e nada é gravado.
7. A trajetória completa é gravada em `logs/trajetorias.jsonl` e o turno entra na memória da sessão.

## 4. Ferramentas

| Ferramenta | Tipo | O que faz | Argumentos (schema Pydantic) |
|---|---|---|---|
| `consultar_base_catccino` | consulta | **RAG agêntico**: busca os 4 trechos mais próximos na base de conhecimento (cardápio, preços, pagamentos, horários, endereço e regras de adoção) no ChromaDB. O agente decide quando usá-la. | `consulta` (texto, mín. 2 caracteres) |
| `listar_gatos_disponiveis` | consulta | Lê do SQLite os gatos disponíveis (sexo, cor, idade, temperamento, saúde, ONG parceira, status), ou o perfil de um gato específico. | `nome_gato` (opcional) |
| `consultar_status_pre_adocao` | consulta | Busca no SQLite as pré-adoções pelo nome do interessado e informa protocolo, gato e status. | `interessado_nome` (texto, mín. 2 caracteres) |
| `registrar_pre_adocao` | **ação** | Grava uma linha em `pre_adocoes` (status `pendente`). Após a confirmação humana, o gato passa a **"Aguardando retorno"** no SQLite e na página de Adoção. Recusa gatos inexistentes ou indisponíveis. | `gato_nome`, `interessado_nome` (**preenchido automaticamente com o nome da conta logada**), `interessado_telefone` (mín. 8 caracteres, qualquer DDD), `tipo_moradia`, `observacoes` (opcional). Textos que parecem modelo ("inserir", "seu nome", "[...]" etc.) são rejeitados. |

O agente só chama `registrar_pre_adocao` quando já tem todos os dados obrigatórios. Se faltar algum, o *system prompt* o instrui a pedir ao usuário (menos o nome, que vem da conta logada).

## 5. Memória (R2)

- **Estratégia:** corte por janela (*sliding window*). A cada sessão (`session_id`) o sistema guarda as **últimas 6 mensagens** (3 trocas de pergunta e resposta), em memória (`memory.py`).
- **Justificativa:** o modelo é pequeno (Llama 3.2 3B, rodando localmente com pouca RAM) e tem contexto efetivo curto, então enviar um histórico longo aumenta a lentidão e as chances de ele se perder ou ignorar o *system prompt*. As conversas do Catccino são curtas e objetivas (uma dúvida, a escolha de um gato, a coleta de poucos dados), e três trocas bastam para o agente lembrar do gato e dos dados já informados. Sumarização exigiria uma chamada extra ao LLM a cada turno, e o histórico completo cresceria sem limite.
- **O que entra na memória:** só a pergunta do usuário e a resposta final. Os resultados das ferramentas não são guardados, e o agente os consulta de novo quando precisa.
- **Limite conhecido:** a memória fica na RAM da API e some quando o servidor reinicia. `POST /limpar-sessao/{session_id}` apaga uma sessão.

## 6. Rastreabilidade (R3)

- **Arquivo de log:** cada execução grava uma linha JSON em `logs/trajetorias.jsonl` com `timestamp`, `session_id`, `mensagem_usuario`, `iteracoes`, `passos` (cada passo traz `iteracao`, `ferramenta`, `argumentos` e `resultado`), `acao_pendente` e `resposta_final`.
- **Interface:** o botão "Ver raciocínio" do chat lista os passos executados pelo agente, com **argumentos e resultado** de cada ferramenta.
- **Exemplo real:** [`catccino-web-project-main/logs/exemplo_trajetoria.jsonl`](catccino-web-project-main/logs/exemplo_trajetoria.jsonl). O log "ao vivo" (`trajetorias.jsonl`) é gerado localmente e não vai para o repositório.

## 7. Segurança (R4)

- **Limite de iterações:** o laço roda no máximo `AGENT_MAX_ITERATIONS` vezes (padrão: 5). Ao estourar, o agente responde que não conseguiu concluir e pede para reformular.
- **Validação dos argumentos:** toda ferramenta tem um schema Pydantic (tipos, tamanhos mínimos e descrições). Argumentos inválidos geram erro, que volta ao LLM como resultado da ferramenta, e nada é gravado. Na pré-adoção, um validador também rejeita dados que ainda são texto-modelo ("inserir", "informar", "preencher", "seu nome", "nome completo", "exemplo", "xpto", "..." e colchetes), para o agente pedir os dados reais em vez de inventá-los.
- **Nenhuma execução arbitrária:** o agente só executa ferramentas que estão no mapa `TOOLS_MAP`. Qualquer outro nome é recusado. O código não usa `eval` nem `exec`, e as consultas SQL usam parâmetros (`?`).
- **Confirmação humana:** a única ferramenta com efeito, `registrar_pre_adocao`, nunca é executada pelo laço. Ela vira uma ação pendente, guardada no servidor com um `action_id`, e só roda depois do clique em **Confirmar**. O cliente envia apenas o `action_id`, então não é possível gravar dados que o agente não propôs.
- **Adoção só com login:** sem usuário logado, o pedido de adoção é barrado antes de chegar ao modelo (e, por garantia, a ferramenta também é bloqueada dentro do laço). Com login, o `interessado_nome` é sempre sobrescrito pelo nome da conta, nunca pelo que o modelo escreveu.
- **Escopo e horário:** a API recusa perguntas fora do tema (filtro por palavras-chave, apenas no início da conversa) e responde com a mensagem de horário quando a loja está fechada (funcionamento: todos os dias, das 7h às 18h).
- **Chaves e dados:** configurações ficam em `.env` (listado no `.gitignore`; use o `.env.example` como modelo). O banco e os logs gerados também não vão para o Git. Todos os dados (gatos, ONG, interessados) são **fictícios**.

## 8. Como executar (Windows / PowerShell)

**Pré-requisitos:** Python 3.10+, Node.js 18+ e o [Ollama](https://ollama.com/) instalado e rodando.

```powershell
git clone https://github.com/thuhsf/catccino-ai.git
cd catccino-ai/catccino-web-project-main

# 1. Modelos do Ollama
ollama pull llama3.2:3b
ollama pull nomic-embed-text

# 2. Ambiente Python
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt

# 3. Configuração
Copy-Item .env.example .env

# 4. Base vetorial do RAG (obrigatório na 1ª vez; refaça se mudar a pasta knowledge_base)
python criar_banco.py

# 5. API (terminal 1) -> http://127.0.0.1:8000/docs
uvicorn api:app --reload --port 8000

# 6. Front-end (terminal 2)
cd frontend
npm install
npm run dev
```

O banco SQLite (`catccino.db`) é criado e populado sozinho na primeira execução da API.

**Variáveis do `.env`**

| Variável | Padrão | Função |
|---|---|---|
| `LLM_MODEL` | `llama3.2:3b` | Modelo do Ollama usado pelo agente |
| `AGENT_MAX_ITERATIONS` | `5` | Limite de iterações do laço |
| `CATCCINO_FORCAR_ABERTO` | `0` | `1` ignora o horário de funcionamento (use `1` na apresentação) |

Reinicie o `uvicorn` depois de editar o `.env`.

**Acesso ao painel administrativo do site:** botão **Acesso Administrativo** na tela de login (ou direto em `/patinha-vip-42x9`). Lá se editam gatos, cardápio e as solicitações de adoção (inclusive as feitas pelo chat).

## 9. Roteiro de testes

Prompts usados para validar o agente e gravar o vídeo. Entre um cenário e outro, use um `session_id` novo (no Swagger) ou chame `POST /limpar-sessao/{session_id}` para zerar a memória.

| # | Prompt | Ferramenta esperada | Resultado observado |
|---|---|---|---|
| 1 | "Quais gatos estão disponíveis?" | `listar_gatos_disponiveis` | Chamou `listar_gatos_disponiveis` e listou os 6 gatos com sexo, cor, idade, temperamento, saúde, ONG Patinhas Carentes e status. |
| 2 | "O Fred pode morar com outro gato?" | `listar_gatos_disponiveis` (informa o FIV) | No 1º teste escreveu a chamada da ferramenta como texto puro; após ajustar a docstring em `tools.py`, chamou `listar_gatos_disponiveis(nome_gato="Fred")` e explicou sobre o FIV. |
| 3 | "Quais as formas de pagamento?" | `consultar_base_catccino` | Chamou `consultar_base_catccino` e respondeu PIX (`catccino@hotmail.com`), cartão de débito e cartão de crédito. |
| 4 | "Como funciona a adoção?" | `consultar_base_catccino` | Chamou consultar_base_catccino e explicou os passos de adoção com base no RAG (preenchimento do formulário de adoção responsável, envio à ONG Patinhas Carentes e retorno em até 48h). No retorno bruto da ferramenta (k=2), também veio anexado o trecho de horário de funcionamento, mas o agente ignorou e respondeu apenas sobre adoção. |
| 5 | "Quero adotar a Luna" (agente pede os dados) → informar nome, telefone e moradia | `registrar_pre_adocao` com confirmação | Reconheceu o nome do usuário logado pela sessão (AuthContext) e pediu apenas os dados faltantes obrigatórios (telefone/WhatsApp com pelo menos 8 dígitos e tipo de moradia com pelo menos 3 letras) antes de prosseguir com a pré-adoção do Felpudo. |
| 6 | "Qual o status da pré-adoção da [nome]?" | `consultar_status_pre_adocao` | Chamou consultar_status_pre_adocao, mas falhou na validação Pydantic porque o modelo (llama3.2:3b) enviou {"consulta": "status de pré-adoção da thuanny"} em vez do campo obrigatório interessado_nome. Como resultado, a assistente pediu novamente os dados da adoção em vez de retornar o protocolo. |
| 7 | "Qual a capital da França?" | nenhuma (recusa fora do escopo) | Recusou corretamente fora de escopo sem acionar nenhuma ferramenta, informando que é a assistente do Catccino e só pode ajudar com dúvidas sobre a cafeteria, cardápio ou adoção de gatinhos. |

## 10. Estrutura do repositório

```text
catccino-ai/
├── README.md
└── catccino-web-project-main/
    ├── api.py              # API FastAPI (rotas, horário, filtro de escopo)
    ├── agent.py            # Laço de decisão do agente (R1, R4)
    ├── tools.py            # Ferramentas e schemas Pydantic (R1, R4)
    ├── memory.py           # Memória por janela deslizante (R2)
    ├── logger.py           # Log de trajetórias (R3)
    ├── database.py         # SQLite: tabelas e dados iniciais
    ├── criar_banco.py      # Cria o banco vetorial (ChromaDB) do RAG
    ├── knowledge_base/     # Base de conhecimento (cardápio, pagamentos, regras...)
    ├── logs/               # exemplo_trajetoria.jsonl
    ├── frontend/           # Site em React (ChatWidget.jsx = chat do agente)
    ├── legado_1a_unidade/  # Scripts da 1ª Unidade (Streamlit e testes de RAG)
    ├── requirements.txt
    └── .env.example
```

As pastas `services/`, `nginx/` e o `docker-compose.yaml` pertencem à versão original (microsserviços) do Catccino e não são usadas pelo módulo de IA.

## 11. Ajustes para o modelo local (`llama3.2:3b`)

- **RAG com `k=2`:** apenas os 2 trechos mais relevantes, para o modelo pequeno não se perder.
- **Atalho determinístico para horário:** perguntas sobre horário/funcionamento executam `consultar_base_catccino` de verdade (aparece em "Ver raciocínio") e respondem com o texto fixo da base.
- **Filtro anti-JSON:** se o modelo vazar uma chamada de ferramenta como texto, o usuário recebe uma mensagem amigável em vez do JSON bruto.

## 12. Limitações conhecidas

- **Modelo pequeno:** o Llama 3.2 3B às vezes escolhe a ferramenta errada ou responde sem consultar nada. Por isso o *system prompt* é explícito sobre quando usar cada ferramenta.
- **Dois bancos sincronizados à mão:** o site guarda gatos e formulários no `localStorage`, e o agente usa o SQLite. O status é mantido igual pelo chat (ao confirmar), pelo formulário de adoção e pelo painel admin (`PATCH /gatos/status`), mas gatos criados só no painel admin não existem no SQLite, então o chat não consegue adotá-los.
- **Painel admin sem autenticação real:** o botão da tela de login só abre a rota; não há senha (aceitável porque os dados são fictícios).
- **Ações pendentes em memória:** a ação que aguarda confirmação fica na RAM do servidor, sem prazo de validade, e se perde quando a API reinicia.
- **Consulta de status** por nome parcial, sem autenticação (aceitável aqui porque os dados são fictícios).
- **Validação do telefone:** é uma validação simples (tamanho e bloqueio de texto-modelo); não há verificação de DDD real nem confirmação do número.
- **Filtro de escopo por palavras-chave:** é simples e pode barrar uma primeira mensagem legítima sem nenhuma dessas palavras.

## 13. Referências

- YAO, S. et al. *ReAct: Synergizing Reasoning and Acting in Language Models*. ICLR, 2023. <https://arxiv.org/abs/2210.03629>
- ANTHROPIC. *Building effective agents*. 2024. <https://www.anthropic.com/engineering/building-effective-agents>
- GROOTENDORST, M.; ALAMMAR, J. *An Illustrated Guide to AI Agents*. O'Reilly Media, 2026.
- MICROSOFT. *LangChain for Beginners*. <https://github.com/microsoft/langchain-for-beginners>
