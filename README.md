# Catccino AI

Assistente virtual inteligente da cafeteria temática de gatos **Catccino**, desenvolvido para a disciplina de **Tópicos Especiais em Inteligência Artificial (TEIA)**.

O projeto evolui de um assistente com **RAG (1ª Unidade)** para um **Agente Autônomo (2ª Unidade)** capaz de decidir quais ferramentas usar, consultar e gravar dados em banco SQLite, manter memória de curto prazo por sessão, registrar trajetória de execução e solicitar confirmação humana antes de ações de escrita.

---

## Arquitetura do Sistema

```text
+-------------------+       HTTP / JSON       +-----------------------------------+
|  Frontend (React) | ----------------------> |      Backend (FastAPI - api.py)   |
|  ChatWidget.jsx   | <---------------------- |  /chat | /confirmar-acao | /gatos |
+-------------------+                         +-----------------+-----------------+
                                                                |
                                       +------------------------+------------------------+
                                       |                        |                        |
                                       v                        v                        v
                            +------------------+     +--------------------+   +------------------+
                            |  memory.py (R2)  |     |   agent.py (R1)    |   |  logger.py (R3)  |
                            | Janela Deslizante|     |  llama3.2:3b +     |   |  trajetorias.    |
                            | (6 msgs/sessão)  |     |  max_iterations=5  |   |  jsonl           |
                            +------------------+     +---------+----------+   +------------------+
                                                               |
                        +--------------------------------------+--------------------------------------+
                        |                                      |                                      |
                        v                                      v                                      v
           +-------------------------+           +--------------------------+          +--------------------------+
           | consultar_base_catccino |           | listar_gatos_disponiveis |          | registrar_pre_adocao     |
           | (ChromaDB + nomic-embed)|           | consultar_status_pre_... |          | (Human-in-the-Loop - R4) |
           +-------------------------+           +-------------+------------+          +-------------+------------+
                                                               |                                     |
                                                               +------------------+------------------+
                                                                                  |
                                                                                  v
                                                                       +---------------------+
                                                                       | SQLite (catccino.db)|
                                                                       | gatos | pre_adocoes |
                                                                       +---------------------+
