"""
O que é: configuração central do projeto.
Para que serve: lê o .env e monta os dados de conexão com o PostgreSQL,
para que nenhuma senha fique escrita no código.
"""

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

# Destino na AWS: bucket do Data Lake e perfil SSO do projeto
S3_BUCKET = os.getenv("S3_BUCKET")
AWS_PROFILE = os.getenv("AWS_PROFILE")