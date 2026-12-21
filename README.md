# Catccino — Cafeteria Temática de Gatos & Assistente de IA

Projeto full-stack desenvolvido para a 2ª unidade de **Tópicos Especiais em Inteligência Artificial (TEIA)**, unindo uma cafeteria temática de gatos e ponto de adoção responsável a uma assistente virtual inteligente com **RAG**, **memória de sessão**, **rastreabilidade** e **confirmação humana (Human-in-the-Loop)**.

---

## Principais Funcionalidades

### Assistente Virtual de IA (R1 a R4)
- **Laço de decisão (R1):** Agente construído com LangChain + Ollama (`llama3.2:3b`) que decide dinamicamente quando consultar o RAG (`consultar_base_catccino`), listar gatos (`listar_gatos_disponiveis`), checar status de adoção (`consultar_status_pre_adocao`) ou registrar pré-adoção (`registrar_pre_adocao`), com limite configurável de iterações (`AGENT_MAX_ITERATIONS`).
- **Memória de curto prazo (R2):** Histórico isolado por sessão (`session_id` gerado no frontend) para manter o contexto durante a conversa.
- **Rastreabilidade (R3):** Cada resposta da assistente exibe o botão **"Ver raciocínio"**, detalhando cada iteração, a ferramenta acionada, os argumentos enviados e o resultado obtido.
- **Segurança e Human-in-the-Loop (R4):**
  - A pré-adoção pelo chat é **restrita a usuários autenticados** (puxando automaticamente o nome do usuário logado via `customer` do `AuthContext`).
  - Ações de escrita no banco (`registrar_pre_adocao`) exigem **validação via Pydantic** e **confirmação explícita** do usuário através dos botões **Confirmar / Cancelar**, com `action_id` de uso único armazenado no servidor (`ACOES_PENDENTES`).
  - **Robustez para modelo local (`llama3.2:3b`):** Inclui RAG otimizado (`k=2`), atalho determinístico para perguntas de horário de funcionamento (mantendo a execução real e rastreável da ferramenta) e filtro anti-JSON na saída final.

### Aplicação Web & Sincronização
- **Vitrine de Adoção (`/adocao`):** Cards dos gatinhos (Mingau, Luna, Fred, Nina, Jack Sparrow, Felpudo) sincronizados dinamicamente com os status **Disponível**, **Aguardando retorno da ONG** e **Adotado(a)**.
- **Painel Administrativo (`/patinha-vip-42x9`):** Gestão de gatos, cardápio e solicitações de adoção, com edição direta de status.
- **Autenticação (`AuthContext`):** Sessão persistida em `localStorage` expondo `customer`, `token` e `isAuthenticated` para todo o frontend, incluindo o `ChatWidget`.

---

## Tecnologias Utilizadas

- **Backend:** Python, FastAPI, Uvicorn, LangChain, Ollama (`llama3.2:3b`), ChromaDB (`nomic-embed-text`), SQLite, Pydantic.
- **Frontend:** React, Vite, React Router, Tailwind CSS.

---

## Pré-requisitos

Antes de rodar o projeto, certifique-se de ter instalado:
- **Python 3.10+**
- **Node.js 18+** e **npm**
- **Ollama** instalado e rodando localmente

Baixe os modelos necessários no Ollama:

```bash
ollama pull llama3.2:3b
ollama pull nomic-embed-text

Como Rodar o Projeto
1. Clonar o repositório
git clone [https://github.com/thuhsf/catccino-ai.git](https://github.com/thuhsf/catccino-ai.git)
cd catccino-ai/catccino-web-project-main
2. Iniciar o Backend (FastAPI + Agente IA)
Abra um terminal na pasta do projeto (catccino-web-project-main):

Bash
# Criar e ativar o ambiente virtual (Windows PowerShell)
python -m venv venv
.\venv\Scripts\Activate.ps1

# Instalar as dependências
pip install -r requirements.txt

# Iniciar o servidor da API
uvicorn api:app --reload
O backend ficará disponível em: http://127.0.0.1:8000

3. Iniciar o Frontend (React + Vite)
Abra outro terminal e entre na pasta frontend:

cd frontend
npm install
npm run dev

Acesse a aplicação no endereço exibido pelo Vite (geralmente http://localhost:3000).

Estrutura Principalcatccino-web-project-main/
├── api.py                 # Endpoints FastAPI (/chat, /confirmar-acao, etc.)
├── agent.py               # Agente LangChain, atalho de horário, filtro anti-JSON e R4
├── tools.py               # Ferramentas do agente e RAG (ChromaDB, k=2)
├── database.py            # Conexão e operações com SQLite
├── requirements.txt       # Dependências Python
└── frontend/
    └── src/
        ├── components/
        │   └── ChatWidget.jsx     # Chat flutuante, rastreabilidade e botões Confirmar/Cancelar
        ├── context/
        │   └── AuthContext.jsx    # Autenticação e contexto (customer)
        └── pages/
            ├── Adocao.jsx         # Vitrine pública de adoção dos gatinhos
            ├── FormularioAdocao.jsx
            └── Admin.jsx          # Painel administrativo (/patinha-vip-42x9)
Rotas Principais/ — Página inicial/cardapio — Cardápio da cafeteria/adocao — Vitrine de adoção dos gatinhos/login — Login e cadastro de usuário/patinha-vip-42x9 — Painel administrativo
