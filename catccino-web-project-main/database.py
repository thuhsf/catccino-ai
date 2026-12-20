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
            gatos_iniciais = [
                ("Mingau", "1 ano", "Carinhoso, calmo e adora colo", 1, 1, "ONG Felino Feliz", "disponivel"),
                ("Luna", "8 meses", "Brincalhona, curiosa e sociável com outros gatos", 1, 1, "ONG AbriGato", "disponivel"),
                ("Fred", "2 anos", "Tranquilo, observador e ideal para apartamento", 1, 1, "ONG Felino Feliz", "disponivel"),
                ("Nina", "6 meses", "Muito dócil, energética e ama bolinhas", 1, 1, "Instituto Bigodes", "disponivel"),
                ("Kofu", "3 anos", "Companheiro, silencioso e gosta de sonecas ao sol", 1, 1, "ONG AbriGato", "disponivel"),
                ("Felpudo", "1 ano e meio", "Extrovertido, ronrona alto e adora visitas", 1, 1, "Instituto Bigodes", "disponivel"),
            ]
            cursor.executemany(
                """
                INSERT INTO gatos (nome, idade, temperamento, castrado, vacinado, ong_parceira, status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                gatos_iniciais,
            )

        conn.commit()


if __name__ == "__main__":
    init_db()
    with get_connection() as conn:
        gatos = conn.execute("SELECT id, nome, status, ong_parceira FROM gatos").fetchall()
        print("Banco SQLite inicializado com sucesso! Gatos cadastrados:")
        for g in gatos:
            print(dict(g))