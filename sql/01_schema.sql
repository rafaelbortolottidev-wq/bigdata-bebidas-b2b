-- O que é: criação das 5 tabelas de origem do sistema de pedidos.
-- Para que serve: roda sozinho na primeira vez que o banco sobe no Docker.

-- Pontos de venda (bares e mercados que compram da distribuidora)
CREATE TABLE pdv (
    id_pdv         SERIAL PRIMARY KEY,
    nome           TEXT NOT NULL,
    cidade         TEXT NOT NULL,
    endereco       TEXT NOT NULL,
    telefone_dono  TEXT,
    criado_em      TIMESTAMP NOT NULL DEFAULT now(),
    atualizado_em  TIMESTAMP NOT NULL DEFAULT now()
);

-- Catálogo de bebidas
CREATE TABLE produto (
    sku            TEXT PRIMARY KEY,
    nome           TEXT NOT NULL,
    categoria      TEXT NOT NULL,
    preco          NUMERIC(10,2) NOT NULL,
    criado_em      TIMESTAMP NOT NULL DEFAULT now(),
    atualizado_em  TIMESTAMP NOT NULL DEFAULT now()
);

-- Pedidos feitos pelo app
CREATE TABLE pedido (
    id_pedido      SERIAL PRIMARY KEY,
    id_pdv         INT NOT NULL REFERENCES pdv(id_pdv),
    status         TEXT NOT NULL,
    data_pedido    TIMESTAMP NOT NULL,
    criado_em      TIMESTAMP NOT NULL DEFAULT now(),
    atualizado_em  TIMESTAMP NOT NULL DEFAULT now()
);

-- Itens de cada pedido (sem ligação com produto, de propósito)
CREATE TABLE item_pedido (
    id_pedido      INT NOT NULL REFERENCES pedido(id_pedido),
    sku            TEXT NOT NULL,
    quantidade     INT NOT NULL,
    preco_unitario NUMERIC(10,2) NOT NULL,
    atualizado_em  TIMESTAMP NOT NULL DEFAULT now(),
    PRIMARY KEY (id_pedido, sku)
);

-- Entregas
CREATE TABLE entrega (
    id_entrega          SERIAL PRIMARY KEY,
    id_pedido           INT NOT NULL REFERENCES pedido(id_pedido),
    centro_distribuicao TEXT NOT NULL,
    prevista_em         TIMESTAMP NOT NULL,
    entregue_em         TIMESTAMP,
    completa            BOOLEAN,
    atualizado_em       TIMESTAMP NOT NULL DEFAULT now()
);

-- Índices para a carga incremental achar rápido o que mudou
CREATE INDEX idx_pedido_atualizado ON pedido (atualizado_em);
CREATE INDEX idx_item_atualizado   ON item_pedido (atualizado_em);