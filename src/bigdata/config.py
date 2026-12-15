import os
from dotenv import load_dotenv

# Lê o arquivo .env e coloca as variáveis na memória
load_dotenv()

# Monta o "endereço" de conexão com o PostgreSQL
DB_CONFIG = {
    "host": "localhost",
    "port": os.getenv("POSTGRES_PORT"),
    "dbname": os.getenv("POSTGRES_DB"),
    "user": os.getenv("POSTGRES_USER"),
    "password": os.getenv("POSTGRES_PASSWORD"),
}