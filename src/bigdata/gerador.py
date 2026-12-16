"""
O que é: gerador de dados sintéticos da distribuidora.
Para que serve: popula o PostgreSQL com 6 meses de PDVs, produtos, pedidos,
itens e entregas, incluindo "sujeira" de propósito para as camadas
Silver/Gold tratarem depois (SKU inexistente, mudança de preço e endereço).
Como usar: python src/bigdata/gerador.py
"""
import random
from datetime import datetime, timedelta

import psycopg
from faker import Faker

from config import DB_CONFIG

# Sementes fixas: toda execução gera os mesmos dados (reprodutível)
random.seed(42)
Faker.seed(42)
fake = Faker("pt_BR")

N_PDV = 200
N_PEDIDOS = 20_000
DIAS_HISTORICO = 180
AGORA = datetime.now().replace(microsecond=0)
INICIO = AGORA - timedelta(days=DIAS_HISTORICO)

CIDADES = ["Campinas", "São Paulo", "Jundiaí", "Sorocaba", "Ribeirão Preto"]
CENTROS = ["CD Campinas", "CD São Paulo", "CD Ribeirão Preto"]
CATEGORIAS = {
    "cerveja": (3.50, 9.00),
    "refrigerante": (3.00, 8.00),
    "agua": (1.50, 4.00),
    "energetico": (6.00, 12.00),
}


def limpar_tabelas(cur):
    """Apaga tudo para o gerador poder rodar de novo sem duplicar."""
    cur.execute(
        "TRUNCATE entrega, item_pedido, pedido, produto, pdv "
        "RESTART IDENTITY CASCADE"
    )


def gerar_produtos(cur):
    produtos = []
    for categoria, (minimo, maximo) in CATEGORIAS.items():
        for i in range(1, 13):
            sku = f"{categoria[:3].upper()}-{i:03d}"
            nome = f"{categoria.capitalize()} {fake.word().capitalize()} {random.choice([350, 473, 600, 1000])}ml"
            preco = round(random.uniform(minimo, maximo), 2)
            produtos.append((sku, nome, categoria, preco, INICIO, INICIO))
    cur.executemany(
        "INSERT INTO produto (sku, nome, categoria, preco, criado_em, atualizado_em) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        produtos,
    )
    return {p[0]: p[3] for p in produtos}  # sku -> preço


def gerar_pdvs(cur):
    pdvs = []
    for _ in range(N_PDV):
        pdvs.append((
            f"Bar {fake.last_name()}",
            random.choice(CIDADES),
            fake.street_address(),
            fake.cellphone_number(),
            INICIO,
            INICIO,
        ))
    cur.executemany(
        "INSERT INTO pdv (nome, cidade, endereco, telefone_dono, criado_em, atualizado_em) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        pdvs,
    )


def gerar_pedidos(cur, precos):
    skus = list(precos)
    for _ in range(N_PEDIDOS):
        data_pedido = INICIO + timedelta(seconds=random.randint(0, DIAS_HISTORICO * 86400))
        idade = AGORA - data_pedido

        # Pedidos antigos já foram entregues; os recentes ainda estão em andamento
        if idade > timedelta(days=3):
            status = "entregue"
            entregue_em = data_pedido + timedelta(hours=random.randint(12, 72))
        else:
            status = random.choice(["criado", "em_rota"])
            entregue_em = None
        atualizado_em = entregue_em or data_pedido

        cur.execute(
            "INSERT INTO pedido (id_pdv, status, data_pedido, criado_em, atualizado_em) "
            "VALUES (%s, %s, %s, %s, %s) RETURNING id_pedido",
            (random.randint(1, N_PDV), status, data_pedido, data_pedido, atualizado_em),
        )
        id_pedido = cur.fetchone()[0]

        # Itens: 1 a 5 produtos diferentes; 1% de chance de um SKU que não existe
        itens = []
        for sku in random.sample(skus, random.randint(1, 5)):
            if random.random() < 0.01:
                sku = f"XXX-{random.randint(900, 999)}"
            preco = precos.get(sku, 5.00)
            itens.append((id_pedido, sku, random.randint(1, 48), preco, data_pedido))
        cur.executemany(
            "INSERT INTO item_pedido (id_pedido, sku, quantidade, preco_unitario, atualizado_em) "
            "VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
            itens,
        )

        cur.execute(
            "INSERT INTO entrega (id_pedido, centro_distribuicao, prevista_em, entregue_em, completa, atualizado_em) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (
                id_pedido,
                random.choice(CENTROS),
                data_pedido + timedelta(days=2),
                entregue_em,
                (random.random() < 0.95) if entregue_em else None,
                atualizado_em,
            ),
        )


def aplicar_mudancas(cur):
    """Simula o mundo real: preços sobem e bares mudam de endereço."""
    cur.execute(
        "UPDATE produto SET preco = round(preco * 1.10, 2), atualizado_em = %s "
        "WHERE random() < 0.10",
        (AGORA,),
    )
    cur.execute(
        "UPDATE pdv SET endereco = endereco || ' (novo endereço)', atualizado_em = %s "
        "WHERE random() < 0.05",
        (AGORA,),
    )


def main():
    with psycopg.connect(**DB_CONFIG) as conn, conn.cursor() as cur:
        limpar_tabelas(cur)
        precos = gerar_produtos(cur)
        gerar_pdvs(cur)
        gerar_pedidos(cur, precos)
        aplicar_mudancas(cur)
    # Ao sair do "with", o psycopg confirma tudo (commit) de uma vez
    print("Dados gerados com sucesso!")


if __name__ == "__main__":
    main()