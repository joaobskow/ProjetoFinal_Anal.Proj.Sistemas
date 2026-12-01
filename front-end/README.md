# AgroPCP desktop

Aplicativo de planejamento e controle da produção feito em React e Electron, empacotado como instalador Windows. As telas ficam em `src/pages/`, os modais em `src/modals/` e os componentes compartilhados em `src/components/`.

## Dados

O front-end carrega os dados do endpoint `/api/pcp/dados`; a API lê e grava no PostgreSQL do Neon. O front-end não importa nem usa JSON como fallback. Os JSONs em `src/data/json/` e `AgroVale_JSON/` permanecem no repositório como fontes históricas, não como dados de execução.

`src/state/store.jsx` busca o estado inicial na API e atualiza os dados após cada operação. `src/domain/pcp.js` calcula necessidades, faltas, atrasos e carga a partir dos dados recebidos. Se a API estiver indisponível, o app mostra um erro em vez de carregar dados locais.

O código da API em `back-end/` também é versionado no Git. O banco e os dados
permanecem no Neon; mantenha a URL de conexão em `back-end/.env` e não a envie
ao repositório.

## Desenvolvimento e build

Inicie o aplicativo a partir da raiz do repositório com `npm run dev`. O
script instala as dependências npm e Python ausentes e cria o ambiente virtual
do back-end se necessário. Requer Node.js, npm, Python 3.10+ e
`DATABASE_URL` configurada em `back-end/.env`. Se os arquivos `.env` não
existirem, o script os cria a partir dos exemplos; preencha a URL do Neon no
arquivo do back-end antes de iniciar.

Para gerar o instalador Windows a partir da raiz, rode
`npm --prefix front-end run desktop:dist`; o instalador será salvo em
`front-end/release/`.

O backend usa a porta 3001 durante o desenvolvimento. O script cria
`front-end/.env.local` com `VITE_API_URL=http://localhost:3001/api` se o
arquivo não existir.
