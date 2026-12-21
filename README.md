# Catccino — Cafeteria Temática de Gatos & Assistente de IA

Projeto full-stack desenvolvido para a 2ª unidade da disciplina **Tópicos Especiais em Inteligência Artificial (TEIA)**.

O Catccino une uma **cafeteria temática de gatos com ponto de adoção responsável** a uma **assistente virtual inteligente** que usa **RAG**, **memória de sessão**, **rastreabilidade** e **confirmação humana (Human-in-the-Loop)**.

## Sumário

- [Visão geral](#visão-geral)
- [Assistente virtual de IA](#assistente-virtual-de-ia)
- [Aplicação web](#aplicação-web)
- [Tecnologias](#tecnologias)
- [Pré-requisitos](#pré-requisitos)
- [Como rodar](#como-rodar)
- [Estrutura do projeto](#estrutura-do-projeto)
- [Rotas do frontend](#rotas-do-frontend)

---

## Visão geral

| Camada | O que faz |
|---|---|
| **Frontend** (React) | Site da cafeteria, vitrine de adoção, login, painel admin e chat flutuante com a assistente. |
| **Backend** (FastAPI) | API REST, banco SQLite e o agente de IA que roda localmente via Ollama. |
| **IA** (LangChain + Ollama) | Agente que decide sozinho qual ferramenta usar para responder cada pergunta. |

---

## Assistente virtual de IA

A assistente atende os requisitos **R1 a R4** da disciplina.

### R1 — Laço de decisão

O agente é construído com **LangChain + Ollama (`llama3.2:3b`)** e decide dinamicamente qual ferramenta acionar a cada mensagem:

| Ferramenta | Para que serve |
|---|---|
| `consultar_base_catccino` | Consulta a base de conhecimento (RAG) sobre a cafeteria: horários, regras, cardápio etc. |
| `listar_gatos_disponiveis` | Lista os gatos disponíveis para adoção. |
| `consultar_status_pre_adocao` | Verifica o status de uma pré-adoção. |
| `registrar_pre_adocao` | Registra uma pré-adoção (ação de escrita, exige confirmação). |

O número máximo de iterações do laço é configurável pela variável `AGENT_MAX_ITERATIONS`.

### R2 — Memória de curto prazo

O histórico da conversa é **isolado por sessão**. O frontend gera um `session_id`, e o agente usa esse identificador para manter o contexto durante a conversa.

### R3 — Rastreabilidade

Toda resposta da assistente traz o botão **"Ver raciocínio"**, que mostra:

- cada iteração do agente;
- a ferramenta acionada;
- os argumentos enviados;
- o resultado obtido.

### R4 — Segurança e Human-in-the-Loop

- **Apenas usuários autenticados** podem fazer pré-adoção pelo chat. O nome do usuário logado é obtido automaticamente do `customer` do `AuthContext`.
- **Validação com Pydantic** nos dados de qualquer ação de escrita no banco (`registrar_pre_adocao`).
- **Confirmação explícita:** antes de gravar, o usuário precisa clicar em **Confirmar** ou **Cancelar**. Cada ação pendente tem um `action_id` de uso único, guardado no servidor (`ACOES_PENDENTES`).

### Ajustes para o modelo local (`llama3.2:3b`)

Como o modelo é pequeno, foram feitas algumas adaptações para deixá-lo mais confiável:

- **RAG otimizado** com `k=2` (apenas os 2 trechos mais relevantes).
- **Atalho determinístico** para perguntas sobre horário de funcionamento. A ferramenta continua sendo executada de verdade e aparece no "Ver raciocínio".
- **Filtro anti-JSON** na resposta final, para que o usuário nunca veja JSON bruto do modelo.

---

## Aplicação web

- **Vitrine de adoção (`/adocao`):** cards dos gatinhos (Mingau, Luna, Fred, Nina, Jack Sparrow e Felpudo), sincronizados com o status de cada um: **Disponível**, **Aguardando retorno da ONG** ou **Adotado(a)**.
- **Painel administrativo (`/patinha-vip-42x9`):** gestão de gatos, cardápio e solicitações de adoção, com edição direta de status.
- **Autenticação (`AuthContext`):** a sessão fica salva no `localStorage` e expõe `customer`, `token` e `isAuthenticated` para todo o frontend, inclusive para o `ChatWidget`.

---

## Tecnologias

**Backend:** Python, FastAPI, Uvicorn, LangChain, Ollama (`llama3.2:3b`), ChromaDB (`nomic-embed-text`), SQLite, Pydantic.

**Frontend:** React, Vite, React Router, Tailwind CSS.

---

## Pré-requisitos

- **Python 3.10+**
- **Node.js 18+** e **npm**
- **[Ollama](https://ollama.com)** instalado e rodando localmente

Baixe os modelos necessários:

```bash
ollama pull llama3.2:3b
ollama pull nomic-embed-text
```

---

## Como rodar

### 1. Clonar o repositório

```bash
git clone https://github.com/thuhsf/catccino-ai.git
cd catccino-ai/catccino-web-project-main
```

### 2. Iniciar o backend (FastAPI + agente de IA)

Na pasta `catccino-web-project-main`:

```powershell
# Criar e ativar o ambiente virtual (Windows PowerShell)
python -m venv venv
.\venv\Scripts\Activate.ps1

# Instalar as dependências
pip install -r requirements.txt

# Iniciar o servidor da API
uvicorn api:app --reload
```

O backend ficará disponível em **http://127.0.0.1:8000**.

> No Linux/macOS, ative o ambiente com `source venv/bin/activate`.

### 3. Iniciar o frontend (React + Vite)

Em **outro terminal**:

```bash
cd frontend
npm install
npm run dev
```

Acesse o endereço exibido pelo Vite (geralmente **http://localhost:3000**).

---

## Estrutura do projeto

```text
catccino-web-project-main/
├── api.py               # Endpoints FastAPI (/chat, /confirmar-acao, etc.)
├── agent.py             # Agente LangChain, atalho de horário, filtro anti-JSON e R4
├── tools.py             # Ferramentas do agente e RAG (ChromaDB, k=2)
├── database.py          # Conexão e operações com SQLite
├── requirements.txt     # Dependências Python
└── frontend/
    └── src/
        ├── components/
        │   └── ChatWidget.jsx       # Chat flutuante, rastreabilidade e botões Confirmar/Cancelar
        ├── context/
        │   └── AuthContext.jsx      # Autenticação e contexto (customer)
        └── pages/
            ├── Adocao.jsx           # Vitrine pública de adoção
            ├── FormularioAdocao.jsx # Formulário de adoção
            └── Admin.jsx            # Painel administrativo
```

---

## Rotas do frontend

| Rota | Descrição |
|---|---|
| `/` | Página inicial |
| `/cardapio` | Cardápio da cafeteria |
| `/adocao` | Vitrine de adoção dos gatinhos |
| `/login` | Login e cadastro de usuário |
| `/patinha-vip-42x9` | Painel administrativo |
