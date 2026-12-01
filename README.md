# AgroPCP

Sistema de **Planejamento e Controle da Produção (PCP)** da empresa **AgroVale Implementos**, uma metalúrgica de implementos agrícolas. Projeto final da disciplina **Análise e Projeto de Sistemas** (UNISC), prof. Rafael Peiter.

O AgroPCP transforma pedidos de clientes em ordens de produção: calcula a necessidade de materiais, verifica o estoque disponível, programa as ordens nos recursos produtivos e acompanha o andamento da produção. É um aplicativo desktop (Windows) feito em React e Electron.

## Integrantes

- Augusto Bittencourt
- Dionatan Vaz Durigon
- João Vitor Beskow
- Natanael Zeminhani Lemos

## Funcionalidades

- **Visão geral:** indicadores, linha do tempo das ordens abertas, lista do que requer atenção (faltas, atrasos, prazos, recursos parados, estoque mínimo) e carga dos recursos.
- **Pedidos e detalhe do pedido:** necessidade de materiais com perdas e lote mínimo, verificação do saldo livre e geração de ordem de produção.
- **Produtos e detalhe do produto:** roteiro de produção e estrutura (lista de materiais).
- **Estoque:** disponível, reservado, saldo livre, nível em relação ao mínimo e alerta de estoque mínimo.
- **Recursos:** capacidade diária, horas de carga restante e carga separada por linha de produção.
- **Ordens de produção e detalhe da ordem:** andamento, liberação, registro de produção e refugo, reprogramação e cancelamento.
- **Programação:** sequência de execução (arrastar ou setas), reprogramação de datas, prioridade e posição, e linha do tempo com a entrega de cada pedido.
- **Linha de produção:** filtro global (Todas, Pesada, Leve) aplicado a todas as telas.
- **Data de referência:** data base configurável (padrão 03/11/2026, em `configuracao.json`), usada para calcular ordens atrasadas e manter a demonstração reproduzível.
- **Tema claro e escuro.**

## Regras de cálculo

| Item | Regra |
|---|---|
| Quantidade a produzir | `ceil(pedido / lote) × lote` |
| Necessário (material) | `qtd a produzir × qtd por unidade × (1 + perda%)` |
| Saldo livre | `disponível − reservado` |
| Horas necessárias | `qtd × minutos por unidade ÷ 60` |
| Reservas | ordens com situação liberada ou em produção |
| Atrasada | ordem aberta com `fim previsto < data de referência` (calculado, não gravado) |
| Após a entrega | ordem aberta com `fim previsto > entrega do pedido` |
| Abaixo do mínimo | `disponível < estoque mínimo` |
| Carga do recurso | soma de `restante × minutos da etapa` das ordens abertas |
| Progresso | `produzido ÷ planejado` |

## Tecnologias

| Camada | Tecnologia | Situação |
|---|---|---|
| Interface | React 19 + Vite | Implementada |
| Aplicativo desktop | Electron + electron-builder (instalador NSIS, Windows x64) | Implementado |
| Banco de dados | PostgreSQL hospedado no Neon, acessado pela API | Implementado |
| Backend / regras de negócio | Python + FastAPI | Implementado |
| Protótipo | Figma | Concluído |
| Gestão de tarefas | Trello | Em uso |

## Estrutura do repositório

```
.
├── front-end/
│   ├── desktop/             # Processo principal e preload do Electron
│   ├── src/
│   │   ├── pages/           # Telas (Dashboard, Requests, Orders, Schedule, ...)
│   │   ├── modals/          # Nova ordem, reprogramar, registrar produção, data de referência
│   │   ├── components/      # Componentes de interface, ícones e linha do tempo (Gantt)
│   │   ├── domain/          # Regras do PCP (pcp.js) e formatação (format.js)
│   │   ├── state/           # Estado da aplicação (store.jsx) e navegação (nav.jsx)
│   │   ├── data/json/       # Arquivos históricos, não carregados pelo front-end
│   │   └── services/        # cliente HTTP e métodos da API
│   ├── AgroVale_JSON/       # Dados-fonte originais do projeto
│   ├── .env.example
│   └── package.json
├── back-end/                # API FastAPI, regras do PCP e conexão com Neon
│   ├── .env.example
│   └── run_api.py
├── scripts/                 # Preparação e inicialização do ambiente de desenvolvimento
├── package.json             # Atalho npm para executar o desenvolvimento pela raiz
└── README.md
```

## Dados

Os arquivos JSON abaixo permanecem em `front-end/src/data/json/` como fontes históricas do projeto. A interface em execução não os carrega: os dados vêm da API e do banco Neon.

| Arquivo | Conteúdo |
|---|---|
| `produtos.json` | 12 produtos com roteiro de produção |
| `materiais.json` | 17 materiais |
| `estrutura_produtos.json` | Estrutura de produto (lista de materiais) |
| `estoque.json` | Saldos, reservas e estoque mínimo |
| `recursos.json` | 5 recursos produtivos e capacidade |
| `pedidos.json` | Pedidos de clientes |
| `ordens_producao.json` | Ordens de produção |

Os arquivos em `AgroVale_JSON/` guardam os dados-fonte originais.

## Como executar

### Pré-requisitos

- [Node.js](https://nodejs.org/) 20.19+ ou 22.12+ (testado com 22.16, exigência do Vite 7)
- npm 10 ou superior (com npm 11, os scripts de instalação do Electron e do esbuild estão liberados em `front-end/package.json`)
- Python 3.10 ou superior
- Git

### Desenvolvimento

```bash
git clone https://github.com/joaobskow/ProjetoFinal_Anal.Proj.Sistemas.git
cd ProjetoFinal_Anal.Proj.Sistemas
npm run dev
```

O comando abre a janela do Electron com a interface React em modo de desenvolvimento.
O script da raiz cria o ambiente virtual Python do back-end se necessário,
instala dependências ausentes do Python e do front-end e inicia o aplicativo.
Requer Node.js, npm, Python 3.10 ou superior e `DATABASE_URL` configurada em
`back-end/.env`. Se os arquivos de ambiente não existirem, o script os cria a
partir dos exemplos. Preencha a URL do Neon em `back-end/.env` antes de iniciar.

### Gerar o instalador (Windows)

```bash
npm --prefix front-end run desktop:dist
```

O instalador é gerado em `front-end/release/`. Para apenas testar o
empacotamento sem instalador, use `npm --prefix front-end run desktop:dir`.

### API e banco de dados

O código da API FastAPI em `back-end/` faz parte deste repositório e pode ser
versionado no Git. O PostgreSQL e os dados ficam no Neon, fora do repositório.
A URL de conexão é uma credencial: mantenha-a em `back-end/.env`, que é
ignorado pelo Git; não publique esse arquivo nem cole a URL em código ou
documentação. O arquivo `back-end/.env.example` é apenas um modelo sem segredo.

```powershell
cd back-end
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Preencha `DATABASE_URL` em `back-end/.env` com a connection string PostgreSQL
do Neon. A API cria o esquema na primeira execução e lê somente os dados
presentes no banco; não importa automaticamente os JSON. A documentação fica
em `http://127.0.0.1:3001/docs`.

O banco usa tabelas relacionais para clientes, pedidos, produtos, roteiros,
materiais, estoque, recursos e ordens. Na migração de um banco legado, os
registros existentes em `records` são convertidos para o novo esquema e
preservados em `records_legacy`.

Para iniciar somente a API manualmente, a partir de `back-end/`:

```powershell
python run_api.py
```

No uso normal, `npm run dev` na raiz inicia a API junto com o Vite e o
Electron. A interface carrega os dados pela API e não usa os JSON locais como
fallback.


## Links do projeto

- Protótipo (Figma): [Projeto Final Anál. Proj. Sistemas](https://www.figma.com/design/vMEFhY4YRPuULu6EoY3RVu/Projeto-Final-Anál.-Proj.-Sistemas?t=uvsYldlGcNwQHk16-1)
- Gestão de tarefas (Trello): [Trello](https://trello.com/invite/b/6adf57f8c927a350614db426/ATTI5f5de082e38fe67dc719c7086c6662cfE865FED1/projeto-anal-proj-sistemas)
- Documentação (Google Docs): [Projeto Final - Docs ](https://docs.google.com/document/d/1U2CdJ5d7HSKThf1hgOce_oOHP-b2E2a9MM8U5CLR6kU/edit?usp=sharing)

## Cronograma da disciplina

| Data | Entrega |
|---|---|
| 10/11/2026 | Estudo de caso |
| 17/11/2026 | Protótipos |
| 01/12/2026 | Sistema funcionando, repositório e Trello |
