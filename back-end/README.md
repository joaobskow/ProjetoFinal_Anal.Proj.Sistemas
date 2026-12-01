# Backend AgroPCP

API construída com FastAPI e PostgreSQL hospedado no Neon. O banco é a fonte
de verdade: a API lê e grava nele, sem carregar dados de demonstração dos JSON
do front-end.

O código da API é versionado neste repositório. O banco e seus dados ficam no
Neon, e a URL de conexão deve permanecer em `back-end/.env`, ignorado pelo Git.
Não envie credenciais ao repositório; `back-end/.env.example` contém apenas um
modelo sem segredo.

## Executar

Requer Python 3.10 ou superior e um banco criado no Neon.

Para executar o aplicativo completo, use `npm run dev` na raiz do repositório.
O script cria o ambiente virtual se necessário, instala dependências ausentes
e inicia a API, o Vite e o Electron. Se `back-end/.env` não existir, ele será
criado a partir de `.env.example`; preencha `DATABASE_URL` para continuar.

Para instalar e iniciar somente a API manualmente:

```powershell
cd back-end
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

No painel do Neon, copie a connection string PostgreSQL do projeto e cole o
valor em `DATABASE_URL` dentro de `back-end/.env` (não compartilhe nem faça
commit desse arquivo). Use a URL SSL fornecida pelo Neon; para aplicações web,
prefira a URL pooled. A API usa a porta 3001 no desenvolvimento. Inicie-a
manualmente:

```powershell
python run_api.py
```

Na primeira execução, a API cria o esquema relacional e registra a migração,
mas não insere dados. Um banco novo ou vazio continua vazio; as consultas
retornam coleções vazias e a data de referência fica sem configuração até ser
gravada pela API.

Se encontrar a tabela legada `records` ainda não migrada, a API migra somente
os registros que já estão nela. Após validar a cópia, renomeia a tabela para
`records_legacy`. A documentação interativa fica em
`http://127.0.0.1:3001/docs`.

## Modelo de dados

| Tabela | Conteúdo |
|---|---|
| `customers` | Clientes |
| `customer_orders` | Pedidos, ligados a cliente e produto |
| `products` | Cadastro de produtos |
| `product_route_steps` | Etapas dos roteiros, ligadas a produtos e recursos |
| `product_components` | Estrutura/BOM, ligada a produtos e materiais |
| `materials` | Cadastro de materiais |
| `inventory` | Quantidade disponível, reservada e mínimo por material |
| `resources` | Recursos produtivos e capacidade |
| `production_orders` | Ordens ligadas a produtos e, opcionalmente, pedidos |
| `production_entries` | Apontamentos de produção e refugo feitos após a migração |
| `system_configuration` | Data de referência |
| `schema_migrations` | Versões aplicadas do esquema |

As tabelas de operação usam chaves estrangeiras. `records_legacy` é o arquivo
de segurança criado durante a migração de dados legados; a API lê e grava nas
tabelas relacionais. Como os dados antigos só continham totais por ordem, não
há apontamentos históricos individuais: os registros de produção feitos pela
API são gravados em `production_entries`.

## Front-end

O front-end carrega o estado inicial de `GET /api/pcp/dados` e envia as
operações de ordens e configuração à API. Após cada gravação, busca novamente
os dados do banco. Configure `VITE_API_URL=http://localhost:3001/api` em
`front-end/.env.local`; em desenvolvimento, esse endereço também é o padrão.

Para iniciar a API e o aplicativo Electron juntos, configure `back-end/.env` e
execute `npm run dev` na raiz. Fechar a janela do aplicativo encerra a API e o
Vite.

## Testes

Os testes usam um SQLite temporário isolado. Para executá-los, instale as
dependências de desenvolvimento e rode os comandos dentro de `back-end/`:

```powershell
pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

## Endpoints

Todos os recursos do PCP usam o prefixo `/api/pcp`:

| Método | Rota | Operação |
|---|---|---|
| GET | `/dados` | Coleções persistidas no banco para hidratar o front-end |
| GET | `/dashboard` | Indicadores e dados calculados do PCP |
| GET | `/pedidos`, `/pedidos/{id}` | Pedidos com cálculo de lote, materiais e estoque |
| GET | `/produtos` | Produtos, roteiros e estruturas |
| GET | `/estoque` | Saldos livres, mínimos e utilização por produto |
| GET | `/recursos` | Capacidade e carga de produção |
| GET | `/ordens`, `/ordens/{id}` | Ordens e progresso calculado |
| GET | `/programacao` | Ordens abertas e concluídas |
| POST | `/ordens` | Cria uma ordem planejada |
| PATCH | `/ordens/{id}/liberar` | Libera uma ordem planejada |
| PATCH | `/ordens/{id}/reprogramar` | Atualiza datas, prioridade e posição |
| PATCH | `/ordens/{id}/producao` | Registra produção e refugo |
| PATCH | `/ordens/{id}/cancelar` | Cancela uma ordem aberta |
| PUT | `/programacao/sequencia` | Atualiza a sequência das ordens abertas |
| PUT | `/configuracao/data-referencia` | Atualiza a data de referência |

O endpoint `GET /api/health` verifica se a API está disponível. Os endpoints
do PCP usam o prefixo `/api/pcp`; por exemplo, `GET /api/pcp/dados`.
