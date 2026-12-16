"""
O que é: extrator full load da camada Bronze.
Para que serve: copia as tabelas do PostgreSQL para o S3 em Parquet,
particionado por data de ingestão (sobrescreve o mesmo dia: idempotente).
Como usar: python src/bigdata/extrator_full.py
"""
from datetime import datetime, timezone
import io

import boto3
import pandas as pd
import psycopg

from config import DB_CONFIG, S3_BUCKET, AWS_PROFILE

TABELAS = ["pdv", "produto", "pedido", "item_pedido", "entrega"]


def ler_tabela(conn, tabela: str) -> pd.DataFrame:
    """Lê a tabela inteira do PostgreSQL e devolve um DataFrame."""
    with conn.cursor() as cur:
        cur.execute(f"SELECT * FROM {tabela}")
        linhas = cur.fetchall()
        colunas = [c.name for c in cur.description]
    return pd.DataFrame(linhas, columns=colunas)


def gravar_parquet(s3, df: pd.DataFrame, tabela: str) -> str:
    """Grava o DataFrame em Parquet no S3 e devolve a chave usada."""
    chave = f"bronze/{tabela}/data_ingestao={datetime.now(timezone.utc):%Y-%m-%d}/{tabela}.parquet"
    buffer = io.BytesIO()
    df.to_parquet(buffer, index=False)
    s3.put_object(Bucket=S3_BUCKET, Key=chave, Body=buffer.getvalue())
    return chave


def main():
    s3 = boto3.Session(profile_name=AWS_PROFILE).client("s3")
    with psycopg.connect(**DB_CONFIG) as conn:
        for tabela in TABELAS:
            df = ler_tabela(conn, tabela)
            chave = gravar_parquet(s3, df, tabela)
            print(f"{tabela}: {len(df):,} linhas -> s3://{S3_BUCKET}/{chave}")


if __name__ == "__main__":
    main()