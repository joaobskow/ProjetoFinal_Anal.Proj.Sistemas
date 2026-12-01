# AgroPCP

Sistema de **Planejamento e Controle da Produção (PCP)** que desenvolvemos para a empresa fictícia **AgroVale Implementos**, uma metalúrgica fabricante de implementos agrícolas.  
Este é o nosso projeto final da disciplina **Análise e Projeto de Sistemas** (UNISC), ministrada pelo prof. Rafael Peiter.

O **AgroPCP** transforma pedidos de clientes em ordens de produção: calcula a necessidade de materiais considerando perdas e lote mínimo, verifica o saldo livre em estoque, programa as ordens nos recursos produtivos e acompanha o apontamento da produção em um aplicativo desktop (Windows) construído com **React**, **Electron**, **FastAPI** e **PostgreSQL (Neon)**.

---

## Integrantes do grupo

- Augusto Bittencourt
- Dionatan Vaz Durigon
- João Vitor Beskow
- Natanael Zeminhani Lemos

---

## Pré-requisitos e versões utilizadas

Para executar o projeto em um computador sem o ambiente instalado, são necessários:

| Componente | Versão / Especificação | Observação |
|---|---|---|
| **Git** | Qualquer versão recente | Clonagem do repositório |
| **Node.js** | `20.19+` ou `22.12+` (testado com `22.16`) | Exigência do Vite 7 |
| **npm** | `10+` | Gerenciador de pacotes do front-end e execução do script raiz |
| **Python** | `3.10+` | Runtime do back-end e gerenciador `venv`/`pip` |

### Principais bibliotecas e frameworks do projeto

- **Front-end e Desktop:** React `^19.2.0`, Vite `^7.1.0`, Electron `^39.0.0`, `electron-builder` `^26.0.12`.
- **Back-end (API):** FastAPI `>=0.115,<1`, Uvicorn `>=0.34,<1`, `psycopg[binary]` `>=3.2,<4`, `python-dotenv` `>=1,<2`.
- **Testes automatizados (dev):** `unittest` (biblioteca padrão do Python), `httpx` e `httpx2` (`back-end/requirements-dev.txt`).

---

## Passo a passo para instalação e execução

### 1. Clonar o repositório

```bash
git clone https://github.com/joaobskow/ProjetoFinal_Anal.Proj.Sistemas.git
cd ProjetoFinal_Anal.Proj.Sistemas
```

### 2. Configurar variáveis e arquivos de ambiente

Antes de iniciar o sistema, configure os arquivos de ambiente do back-end e do front-end:

1. **Back-end (`back-end/.env`):** crie o arquivo `back-end/.env` com a string de conexão PostgreSQL do banco no **Neon** (mantenha esse arquivo fora do Git, pois ele contém credenciais):

   ```env
   DATABASE_URL=postgresql://usuario:senha@host-do-neon/nome-do-banco?sslmode=require
   ```

2. **Front-end (`front-end/.env.local`):** copie `front-end/.env.example` para `front-end/.env.local` (o comando `npm run dev` da raiz também cria esse arquivo automaticamente caso não exista):

   ```powershell
   Copy-Item front-end/.env.example front-end/.env.local
   ```

   Conteúdo esperado em `front-end/.env.local`:

   ```env
   VITE_API_URL=http://localhost:3001/api
   ```

### 3. Instalar dependências e iniciar o ambiente

#### Opção A — Inicialização automática (recomendada)

Na raiz do repositório, execute:

```bash
npm run dev
```

O script `scripts/dev.mjs` automatiza toda a preparação e inicialização do ambiente:
- verifica as versões de Node.js, npm e Python;
- cria o ambiente virtual Python em `back-end/.venv` (caso não exista) e instala as dependências de `back-end/requirements.txt`;
- instala as dependências Node.js em `front-end/` (caso ainda não estejam instaladas);
- cria `front-end/.env.local` a partir de `front-end/.env.example` (se ausente) e valida a existência de `DATABASE_URL` em `back-end/.env`;
- inicia simultaneamente a API FastAPI (`http://127.0.0.1:3001`), o servidor Vite (`http://127.0.0.1:5173`) e a janela desktop do Electron.

#### Opção B — Instalação manual por camada

Se preferir instalar e subir cada camada separadamente (em dois terminais):

**Terminal 1 — Back-end (`back-end/`):**

```powershell
cd back-end
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run_api.py
```

**Terminal 2 — Front-end (`front-end/`):**

```powershell
cd front-end
npm install
npm run dev
```

A documentação interativa da API (Swagger UI) fica disponível em `http://127.0.0.1:3001/docs` e a verificação de saúde em `GET /api/health`.

### 4. Banco de dados e carga dos JSONs

Criamos manualmente o esquema relacional do PostgreSQL no **Neon** (`customers`, `customer_orders`, `products`, `product_route_steps`, `product_components`, `materials`, `inventory`, `resources`, `production_orders`, `production_entries`, `system_configuration` e `schema_migrations`). A API **não** cria nem altera o esquema do PostgreSQL durante a execução — ela se conecta diretamente às tabelas existentes via `DATABASE_URL`. *(A inicialização automática em `initialize_database()` é executada apenas nos bancos SQLite temporários da suíte de testes.)*

- **Banco já populado (o nosso Neon):** ao configurar a `DATABASE_URL`, a aplicação já lê e grava os dados diretamente no PostgreSQL, sem carregar os JSONs locais em tempo de execução.
- **Carga inicial a partir dos JSONs (caso utilize outro banco já com as tabelas criadas e vazias):** os arquivos de carga estão versionados em `front-end/src/data/json/` (`recursos.json`, `materiais.json`, `produtos.json`, `pedidos.json`, `estrutura_produtos.json`, `estoque.json`, `ordens_producao.json` e `configuracao.json`). Para popular um banco vazio usando os helpers do próprio projeto, execute o código abaixo no Python dentro de `back-end/` (com o `.venv` ativado):

  ```python
  import json
  from dotenv import load_dotenv
  from app.database import SEED_DIRECTORY, SEED_FILES, transaction, write_record

  load_dotenv()

  with transaction() as connection:
      for collection in ("recursos", "materiais", "produtos", "pedidos", "estrutura", "estoque", "ordens"):
          records = json.loads((SEED_DIRECTORY / SEED_FILES[collection]).read_text(encoding="utf-8"))
          for record in records:
              write_record(collection, record, connection)
      config = json.loads((SEED_DIRECTORY / SEED_FILES["configuracao"]).read_text(encoding="utf-8"))
      write_record("configuracao", {**config, "id": "configuracao"}, connection)
  ```

### 5. Testes automatizados e geração do instalador

**Executar os testes do back-end** (usam banco SQLite temporário isolado, a partir de `back-end/`):

```powershell
pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

**Gerar o build de produção e o instalador Windows (NSIS)** a partir da raiz:

```bash
npm --prefix front-end run desktop:dist
```

O instalador será gerado em `front-end/release/`. Para testar o empacotamento sem gerar o instalador, execute `npm --prefix front-end run desktop:dir`.

---

## Estrutura de pastas do projeto

```text
.
├── back-end/                    # API REST em FastAPI, regras do PCP e persistência no PostgreSQL (Neon).
│   ├── app/                     # Módulos principais da API, modelo de domínio e acesso ao banco de dados.
│   └── tests/                   # Suíte de testes automatizados dos endpoints e da migração do banco.
├── front-end/                   # Aplicação desktop construída com React, Vite e Electron.
│   ├── AgroVale_JSON/           # Arquivos JSON originais de levantamento do caso de estudo.
│   ├── desktop/                 # Processo principal (main.cjs) e script de preload da janela Electron.
│   └── src/                     # Código-fonte da interface web/desktop em React.
│       ├── components/          # Componentes reutilizáveis de UI, ícones, tabela, calendário e Gantt.
│       ├── data/json/           # Arquivos JSON usados como base de carga inicial e referência histórica.
│       ├── domain/              # Regras de cálculo do PCP no cliente e utilitários de formatação.
│       ├── modals/              # Modais de operação (novo pedido, nova ordem, produção, reprogramação e data).
│       ├── pages/               # Telas do sistema (visão geral, pedidos, ordens, programação, produtos, estoque e recursos).
│       ├── services/            # Cliente HTTP e funções de comunicação com os endpoints da API.
│       └── state/               # Gerenciamento de estado global, fila de ações e navegação entre telas.
├── scripts/                     # Script de preparação do ambiente e inicialização conjunta do projeto.
├── package.json                 # Atalho na raiz para iniciar o ambiente completo via `npm run dev`.
└── README.md                    # Documentação principal com instruções de instalação, arquitetura e uso de IA.
```

---

## Funcionalidades do sistema

- **Visão geral:** indicadores gerenciais, linha do tempo das ordens abertas, alertas de atenção (falta de material, atrasos, risco de entrega, recursos em manutenção e estoque abaixo do mínimo) e carga por recurso.
- **Pedidos e detalhe do pedido:** cadastro de novos pedidos de clientes (`+ Novo pedido`), listagem com filtros de situação/prioridade/busca, cálculo da necessidade de materiais com perdas e lote mínimo, verificação do saldo livre e geração de ordem de produção.
- **Produtos e detalhe do produto:** catálogo de produtos ativos com roteiro de produção e estrutura de materiais (BOM).
- **Estoque:** controle de quantidade disponível, reservada, saldo livre, estoque mínimo e alertas de reposição.
- **Recursos:** capacidade diária em horas, carga restante em aberto e distribuição por linha de produção.
- **Ordens de produção e detalhe da ordem:** criação, liberação, apontamento de produção e refugo, reprogramação e cancelamento.
- **Programação:** três visões das ordens abertas. **Quadro:** arrastar a ordem entre as situações (planejada, liberada, em produção). **Agenda:** ordens por data com a entrega de cada pedido. **Sequência:** ordem de execução, alterada arrastando ou pelas setas. Datas, prioridade e posição mudam em `Reprogramar`.
- **Linha de produção:** filtro global (`Todas`, `Pesada`, `Leve`) aplicado em todas as telas.
- **Data de referência:** sincronizada automaticamente com o dia atual ao abrir o sistema (e na virada de dia), mantendo a opção manual para simular outras datas.
- **Tema claro e escuro:** alternância persistida localmente na interface.

---

## Regras de cálculo do PCP

| Item | Regra |
|---|---|
| Quantidade a produzir | `ceil(pedido / lote_minimo) × lote_minimo` |
| Necessário (material) | `qtd_a_produzir × qtd_por_unidade × (1 + perda%)` |
| Saldo livre | `disponível − reservado` |
| Horas necessárias | `qtd × minutos_por_unidade ÷ 60` |
| Ordens abertas | Ordens com situação `planejada`, `liberada` ou `em_producao` |
| Atrasada | Ordem aberta com `fim_previsto < data_referencia` |
| Após a entrega | Ordem aberta com `fim_previsto > data_entrega_do_pedido` |
| Abaixo do mínimo | `disponível < estoque_minimo` |
| Carga do recurso | Soma de `restante × minutos_da_etapa` das ordens abertas |
| Progresso da ordem | `produzido ÷ planejado` |

---

## Uso de IA

Seguindo as diretrizes da disciplina, usamos ferramentas de Inteligência Artificial como apoio ao desenvolvimento, de forma crítica e transparente:

- **Ferramentas e modelos que usamos:**
  - **Google Antigravity** (com modelo **Gemini**), direto no ambiente de desenvolvimento do repositório.
  - **Claude Code** (Anthropic), com o modelo **Claude Opus 5.5**: redesenho da interface, testes de cenários, correções e revisão deste README.
  - **OpenAI Codex:** apoio na geração e revisão de código.
- **Finalidades de uso:**
  - Estruturação e geração inicial de massa de dados em JSON (`AgroVale_JSON` / `src/data/json/`) coerentes com o domínio metalúrgico/agrícola.
  - Apoio na escrita e refatoração de código no front-end (componentes React, modais e integração Electron) e no back-end (rotas FastAPI, modelo de domínio e persistência SQL no PostgreSQL/SQLite).
  - Implementação de novas funcionalidades e ajustes (cadastro de novos pedidos integrado ao banco e atualização automática da data de referência).
  - Apoio na escrita de testes automatizados (`back-end/tests/`) e na formatação desta documentação (`README.md`).
- **Como revisamos, validamos e corrigimos o que foi gerado:**
  - **Revisão manual das regras de negócio:** conferimos à mão todas as fórmulas do PCP (arredondamento por lote mínimo, cálculo de perda na estrutura de produtos, saldo livre e sinalização de atraso/risco de entrega) com os requisitos da empresa fictícia.
  - **Validação prática do sistema:** testamos os fluxos ponta a ponta no aplicativo Electron conectado à API local (`http://127.0.0.1:3001/docs`) e ao banco PostgreSQL no Neon, e rodamos os testes automatizados com SQLite isolado.
  - **Correções que fizemos:** depois de revisar o código gerado, separamos a estrutura entre front-end e back-end, corrigimos o empacotamento e a execução no Electron, tratamos a camada de banco para reutilizar clientes existentes sem violar a restrição `UNIQUE(name)` ao cadastrar novos pedidos e ajustamos a sincronização automática da data de referência para usar o fuso horário local sem sobrescrever simulações manuais feitas na sessão.

---

## Links do projeto

- **Protótipo (Figma):** [Projeto Final Anál. Proj. Sistemas](https://www.figma.com/design/vMEFhY4YRPuULu6EoY3RVu/Projeto-Final-Anál.-Proj.-Sistemas?t=uvsYldlGcNwQHk16-1)
- **Gestão de tarefas (Trello):** [Quadro no Trello](https://trello.com/invite/b/6adf57f8c927a350614db426/ATTI5f5de082e38fe67dc719c7086c6662cfE865FED1/projeto-anal-proj-sistemas)
- **Documentação (Google Docs):** [Projeto Final - Docs](https://docs.google.com/document/d/1U2CdJ5d7HSKThf1hgOce_oOHP-b2E2a9MM8U5CLR6kU/edit?usp=sharing)

---

## Cronograma da disciplina

| Data | Entrega |
|---|---|
| 10/11/2026 | Estudo de caso |
| 17/11/2026 | Protótipos |
| 01/12/2026 | Sistema funcionando, repositório e Trello |
