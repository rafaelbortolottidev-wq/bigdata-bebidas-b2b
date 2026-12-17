# bigdata-bebidas-b2b

Pipeline de dados de um distribuidor de bebidas B2B na AWS: os pedidos dos pontos de venda (PDVs) saem de um banco transacional PostgreSQL e chegam a um data lake no Amazon S3, catalogados no AWS Glue e consultáveis via Amazon Athena.

> **Status:** 🟡 em construção. Camada **Bronze** pronta e validada. Silver e Gold são os próximos passos.

---

## 1. Problema de negócio

Um distribuidor de bebidas atende milhares de PDVs (bares, mercados, adegas) que fazem pedidos por um app B2B. O banco transacional existe para **registrar** pedidos, não para **analisar** pedidos. Perguntas como estas ficam difíceis ou caras de responder direto na origem:

- Quantos pedidos estão parados em cada status (criado, em rota, entregue)?
- Quais entregas estão atrasadas, e em qual centro de distribuição?
- Como o preço de um produto mudou ao longo do tempo?

O objetivo do projeto é tirar esses dados da origem sem pesar no sistema de pedidos e montar um lakehouse em camadas (Bronze → Silver → Gold) que responda a essas perguntas com histórico, qualidade e custo baixo.

**Fonte de dados:** sintética. Um gerador em Python cria cerca de 20 mil pedidos com PDVs, produtos, itens e entregas. Usei dado sintético de propósito: ele permite colocar "sujeira" controlada (duplicados, SKU inexistente, mudança de preço) para que as próximas camadas tenham problemas reais para resolver.

---

## 2. Arquitetura (até a Bronze)

```mermaid
flowchart LR
    subgraph Local["Máquina local (Docker)"]
        GEN[Gerador de dados<br/>Python] --> PG[(PostgreSQL<br/>pdv, produto, pedido,<br/>item_pedido, entrega)]
        PG --> EXT[extrator_full.py<br/>pandas + psycopg + boto3]
    end

    subgraph AWS["AWS"]
        S3[(S3 bronze/<br/>Parquet particionado<br/>por data_ingestao)]
        CR[Glue Crawler<br/>crawler-bebidas-bronze]
        CAT[(Glue Data Catalog<br/>bebidas_bronze)]
        ATH[Athena<br/>SQL serverless]
        RES[(S3 athena-results/)]
    end

    EXT -- "aws sso login<br/>(profile bebidas)" --> S3
    S3 --> CR --> CAT
    CAT --> ATH
    S3 --> ATH
    ATH --> RES
```

**Layout no S3:**

```text
s3://rafael-portfolio-bigdata-bebidas-aws/
├── bronze/
│   ├── pdv/data_ingestao=YYYY-MM-DD/pdv.parquet
│   ├── produto/data_ingestao=YYYY-MM-DD/produto.parquet
│   ├── pedido/data_ingestao=YYYY-MM-DD/pedido.parquet
│   ├── item_pedido/data_ingestao=YYYY-MM-DD/item_pedido.parquet
│   └── entrega/data_ingestao=YYYY-MM-DD/entrega.parquet
└── athena-results/
```

![Print: estrutura do bucket no console do S3](docs/img/s3-bronze.png)
<!-- TODO: substituir pelo print real do console do S3 mostrando as pastas da Bronze -->

---

## 3. Stack e por que cada escolha

| Camada | Ferramenta | Por que essa e não outra |
|---|---|---|
| Fonte | PostgreSQL em Docker (`docker compose`) | Simula o banco de outro time de forma reproduzível e com custo zero. Um RDS daria o mesmo resultado didático, mas cobraria por hora parado. |
| Dados | Gerador sintético em Python | Controle total sobre volume e sobre a sujeira que as camadas seguintes vão tratar. |
| Extração | Python (pandas + psycopg + boto3) | Volume pequeno (~20 mil pedidos) cabe em memória. Spark ou Glue Job aqui seria canhão para matar mosca. |
| Formato | Parquet | Colunar, comprimido e com schema embutido. O Athena lê só as colunas da query, o que reduz o custo por TB escaneado. |
| Storage | Amazon S3 | Storage barato, durável e desacoplado do compute. É a base de qualquer data lake na AWS. |
| Catálogo | AWS Glue Data Catalog + Crawler | Descobre o schema e as partições sozinho e registra as tabelas para o Athena (e, no futuro, para Spark/EMR/Redshift Spectrum). |
| Consulta | Amazon Athena | Serverless e cobrado por dado lido. Para consulta exploratória na Bronze, faz mais sentido do que manter um Redshift ligado. |
| Autenticação | AWS IAM Identity Center (`aws sso login`) | Credencial temporária em vez de access key fixa no disco. |

---

## 4. Como rodar

### Pré-requisitos
- Docker e Docker Compose
- Python 3.x
- AWS CLI v2 com um profile do IAM Identity Center chamado `bebidas`
- Um bucket S3 próprio (troque o nome em `config.py`)

### Passo a passo

```bash
# 1. Clonar e configurar segredos locais
git clone https://github.com/rafaelbortolottidev-wq/bigdata-bebidas-b2b.git
cd bigdata-bebidas-b2b
cp .env.example .env          # preencha a senha do PostgreSQL

# 2. Subir a fonte (PostgreSQL com as 5 tabelas)
docker compose up -d

# 3. Ambiente Python
python -m venv .venv
# Windows: .venv\Scripts\activate   |   Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt

# 4. Popular a origem com dados sintéticos
python src/bigdata/<gerador>.py   # TODO: ajustar para o nome real do script do gerador

# 5. Autenticar na AWS
aws sso login --profile bebidas

# 6. Extrair para a Bronze (data de hoje em UTC)
python src/bigdata/extrator_full.py

# 6b. Backfill de um dia específico (idempotente: sobrescreve a partição)
python src/bigdata/extrator_full.py 2026-12-15
```

Depois, no console da AWS:
1. Rode o crawler `crawler-bebidas-bronze`.
2. No Athena, selecione o database `bebidas_bronze` e rode a query de validação abaixo.

### Configuração
Os parâmetros ficam em `src/bigdata/config.py`:

| Variável | O que é |
|---|---|
| `DB_CONFIG` | Conexão com o PostgreSQL (lida do `.env`) |
| `S3_BUCKET` | Bucket de destino |
| `AWS_PROFILE` | Profile do AWS CLI (`bebidas`) |

Nenhuma credencial fica no código ou no Git: a senha do banco está no `.env` (no `.gitignore`) e a credencial da AWS é temporária, via SSO.

---

## 5. Validação no Athena

```sql
SELECT status, COUNT(*) AS pedidos
FROM bebidas_bronze.pedido
WHERE data_ingestao = '2026-12-15'   -- partition pruning: lê só a partição do dia
GROUP BY status
ORDER BY pedidos DESC;
```

| status | pedidos |
|---|---|
| entregue | 19.670 |
| criado | 167 |
| em_rota | 163 |

Tempo de execução: ~730 ms.

![Print: resultado da query no Athena](docs/img/athena-status.png)
<!-- TODO: substituir pelo print real do Athena com o resultado e o "Data scanned" -->

O filtro em `data_ingestao` é o que faz o Athena ler só a pasta daquele dia em vez do histórico inteiro. Com o tempo, isso é a diferença entre uma query de centavos e uma query cara.

---

## 6. Decisões e trade-offs

**Full load em vez de incremental (por enquanto).**
Cada execução lê as tabelas inteiras. Com ~20 mil pedidos isso é simples e barato, e deixa a Bronze como uma "foto" fiel da origem em cada dia. O custo é que o volume lido cresce junto com a base. A evolução natural é a carga incremental com watermark em `atualizado_em`.

**Partição por `data_ingestao` (não por data do pedido).**
A partição representa *quando o dado chegou*, não *quando o pedido aconteceu*. Isso torna a ingestão auditável (dá para ver exatamente o que a origem tinha em cada dia) e permite reprocessar um dia sem tocar nos outros.

**Idempotência por sobrescrita da partição.**
O extrator aceita a data como argumento e grava sempre no mesmo caminho `data_ingestao=YYYY-MM-DD/{tabela}.parquet`. Rodar duas vezes o mesmo dia produz o mesmo resultado, sem duplicar dados. Isso viabiliza backfill seguro.

**Datas em UTC.**
A data da partição é calculada em UTC para não depender do fuso de quem roda o script. Sem isso, uma execução às 22h em São Paulo cairia na partição do dia seguinte em outro ambiente.

**Crawler com role própria e guardrail.**
O crawler usa a role `GlueCrawlerBebidasRole`, com permissão só no que precisa (menor privilégio), e tem *Maximum table threshold = 10*. Se algo der errado no layout do S3 e o crawler começar a criar dezenas de tabelas, ele para em vez de poluir o catálogo.

**Trade-off consciente: execução com usuário admin.**
A infraestrutura foi criada e o extrator foi executado com um usuário administrador do IAM Identity Center. Foi uma escolha para ganhar velocidade na fase de construção, e é a primeira coisa que muda: o próximo passo é um permission set específico do projeto e a infraestrutura em código (Terraform).

---

## 7. O bug do timestamp: nanossegundos que viraram `bigint`

O problema mais interessante da Bronze não foi de código novo, foi de **contrato de tipos entre ferramentas**.

**Sintoma.** Depois do crawler, as colunas de data (como `criado_em` e `atualizado_em`) apareciam no Glue Catalog como `bigint`. No Athena, em vez de datas, vinham números enormes.

**Diagnóstico em 3 camadas.** Em vez de mexer no catálogo direto, conferi o tipo em cada etapa do caminho:

| Camada | Tipo encontrado | Conclusão |
|---|---|---|
| PostgreSQL | `timestamp` | A origem estava certa. |
| Arquivo Parquet no S3 | `timestamp[ns]` (nanossegundos) | O pandas grava em nanossegundos por padrão, e o catálogo não interpretou como timestamp. **Causa raiz.** |
| Glue Catalog | `bigint` | Sintoma: o crawler registrou o que leu. |

**Correção.**
1. No extrator, gravar o Parquet com precisão de milissegundos:
   ```python
   df.to_parquet(
       buffer,
       engine="pyarrow",
       coerce_timestamps="ms",
       allow_truncated_timestamps=True,
   )
   ```
   `allow_truncated_timestamps=True` aceita perder a parte de micro/nanossegundos, que não tem significado de negócio para um pedido.
2. **Backfill** da partição `data_ingestao=2026-12-15` com o extrator corrigido. Como a gravação é idempotente, bastou rodar de novo o mesmo dia. Depois disso, o arquivo no S3 passou a mostrar `timestamp[ms]`.
3. O catálogo **continuou** `bigint`, porque o crawler não reescreveu o tipo de colunas que já existiam. Apaguei as tabelas do Glue Catalog (isso apaga só o metadado, os arquivos no S3 ficam intactos) e rodei o crawler de novo. As colunas voltaram como `timestamp`.

**Lição.** Corrigir o arquivo não corrige o catálogo. Em um lake, o tipo de uma coluna existe em dois lugares (no arquivo e no metadado), e os dois precisam ser validados.

**Pendência:** revisar a opção de *schema change* do crawler (como ele trata mudança de tipo em tabela existente) para que a próxima correção não exija apagar tabela.

---

## 8. Custos

Tudo é serverless ou on-demand, sem nada cobrando parado:

| Serviço | Como cobra | Custo observado |
|---|---|---|
| S3 | Por GB armazenado e por requisição | Centavos |
| Glue Crawler | Por DPU-hora enquanto roda | Centavos |
| Glue Data Catalog | Gratuito até o limite de objetos | US$ 0 |
| Athena | Por dado escaneado (Parquet + partição reduzem) | Centavos |
| PostgreSQL | Local, em Docker | US$ 0 |

Total da Bronze até aqui: **centavos de dólar**.
<!-- TODO: se o alerta do AWS Budgets estiver ativo na conta, diga isso aqui. -->

---

## 9. Próximos passos

- [ ] **Silver:** limpeza, deduplicação, tipos e chaves. `MERGE` (upsert) para status de pedido, SCD tipo 2 para preço de produto e endereço de PDV, quarentena para SKU inexistente.
- [ ] **Data quality na Silver:** regras como "pedido `em_rota` há mais de X dias gera alerta".
- [ ] **Gold:** modelo dimensional e métricas de negócio (pedidos por status, entregas atrasadas por centro de distribuição).
- [ ] **Carga incremental** com watermark em `atualizado_em`.
- [ ] **Testes** (pytest) do extrator: caminho da partição, idempotência, tipos do Parquet.
- [ ] **CI** com GitHub Actions (lint + testes) e OIDC para a AWS.
- [ ] **Terraform** para bucket, database, crawler e roles.
- [ ] **Permissões:** trocar o usuário admin por um permission set do projeto.
- [ ] **Orquestração** da extração + crawler (Step Functions ou Airflow).
- [ ] Revisar a configuração de *schema change* do crawler.

---

