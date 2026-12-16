"""
O que é: extrator full load da camada Bronze.
Para que serve: copia as tabelas do PostgreSQL para o S3 em Parquet,
particionado por data de ingestão (sobrescreve o mesmo dia: idempotente).
Como usar:
    python src/bigdata/extrator_full.py              -> data de hoje (UTC)
    python src/bigdata/extrator_full.py 2026-12-15   -> backfill de um dia
"""
from datetime import datetime, timezone
import io
import sys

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


def gravar_parquet(s3, df: pd.DataFrame, tabela: str, data_ingestao: str) -> str:
    """Grava o DataFrame em Parquet no S3 e devolve a chave usada."""
    chave = f"bronze/{tabela}/data_ingestao={data_ingestao}/{tabela}.parquet"
    buffer = io.BytesIO()
    # Datas em milissegundos: o formato que Glue e Athena leem como timestamp
    df.to_parquet(buffer, index=False, coerce_timestamps="ms", allow_truncated_timestamps=True)
    s3.put_object(Bucket=S3_BUCKET, Key=chave, Body=buffer.getvalue())
    return chave


def main():
    # Data calculada uma única vez: argumento (backfill) ou hoje em UTC
    data_ingestao = sys.argv[1] if len(sys.argv) > 1 else f"{datetime.now(timezone.utc):%Y-%m-%d}"
    s3 = boto3.Session(profile_name=AWS_PROFILE).client("s3")
    with psycopg.connect(**DB_CONFIG) as conn:
        for tabela in TABELAS:
            df = ler_tabela(conn, tabela)
            chave = gravar_parquet(s3, df, tabela, data_ingestao)
            print(f"{tabela}: {len(df):,} linhas -> s3://{S3_BUCKET}/{chave}")


if __name__ == "__main__":
    main()