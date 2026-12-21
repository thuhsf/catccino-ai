import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "catccino.db"


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Cria as tabelas de gatos e pré-adoções e insere dados iniciais se o banco estiver vazio."""
    with get_connection() as conn:
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS gatos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL UNIQUE,
                idade TEXT NOT NULL,
                sexo TEXT NOT NULL,
                cor TEXT NOT NULL,
                temperamento TEXT NOT NULL,
                castrado INTEGER NOT NULL DEFAULT 1,
                vacinado INTEGER NOT NULL DEFAULT 1,
                ong_parceira TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'disponivel'
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS pre_adocoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                gato_id INTEGER NOT NULL,
                gato_nome TEXT NOT NULL,
                interessado_nome TEXT NOT NULL,
                interessado_telefone TEXT NOT NULL,
                tipo_moradia TEXT NOT NULL,
                observacoes TEXT,
                status TEXT NOT NULL DEFAULT 'pendente',
                criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (gato_id) REFERENCES gatos (id)
            )
        """)

        # Verifica se já existem gatos cadastrados
        cursor.execute("SELECT COUNT(*) FROM gatos")
        total = cursor.fetchone()[0]

        if total == 0:
            ong = "ONG Patinhas Carentes"
            gatos_iniciais = [
                ("Mingau", "1 ano", "Macho", "Laranja", "Muito brincalhão e energético. Adora subir nas prateleiras.", 1, 1, ong, "disponivel"),
                ("Luna", "2 anos", "Fêmea", "Preta", "Calma e independente. Ideal para apartamentos.", 1, 1, ong, "disponivel"),
                ("Fred", "3 anos", "Macho", "Tigrado", "Tímido no começo, mas muito carinhoso. Tem FIV (Vírus da Imunodeficiência Felina): precisa ser o único gato da casa ou conviver com outro gato FIV positivo.", 1, 1, ong, "disponivel"),
                ("Nina", "6 meses", "Fêmea", "Branca", "Muito dócil e adora brincar com bolinhas de papel.", 1, 1, ong, "disponivel"),
                ("Jack Sparrow", "2 anos", "Macho", "Marrom", "Curioso, cheio de energia e adora brincar com água.", 1, 1, ong, "disponivel"),
                ("Felpudo", "1 ano", "Macho", "Frajola", "Esperto e muito carinhoso. Adora brincar e dormir no colo.", 1, 1, ong, "disponivel"),
            ]
            cursor.executemany(
                """
                INSERT INTO gatos (nome, idade, sexo, cor, temperamento, castrado, vacinado, ong_parceira, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                gatos_iniciais,
            )

        conn.commit()


def atualizar_status_gato(nome_gato: str, status: str = "Aguardando retorno") -> bool:
    """Atualiza o status de um gato pelo nome (ex: 'Aguardando retorno' após pré-adoção)."""
    with get_connection() as conn:
        cursor = conn.execute(
            "UPDATE gatos SET status = ? WHERE LOWER(nome) = LOWER(?)",
            (status, nome_gato),
        )
        conn.commit()
        return cursor.rowcount > 0


if __name__ == "__main__":
    init_db()
    with get_connection() as conn:
        gatos = conn.execute("SELECT id, nome, status, ong_parceira FROM gatos").fetchall()
        print("Banco SQLite inicializado com sucesso! Gatos cadastrados:")
        for g in gatos:
            print(dict(g))