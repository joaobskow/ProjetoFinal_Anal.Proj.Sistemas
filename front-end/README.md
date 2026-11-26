# AgroPCP desktop

Aplicativo de planejamento e controle da produção feito em React e Electron, empacotado como instalador Windows. As telas ficam em `src/pages/`, os modais em `src/modals/` e os componentes compartilhados em `src/components/`.

## Dados

O front-end carrega os dados do endpoint `/api/pcp/dados`; a API lê e grava no PostgreSQL do Neon. O front-end não importa nem usa JSON como fallback. Os JSONs em `src/data/json/` e `AgroVale_JSON/` permanecem no repositório como fontes históricas, não como dados de execução.

`src/state/store.jsx` busca o estado inicial na API e atualiza os dados após cada operação. `src/domain/pcp.js` calcula necessidades, faltas, atrasos e carga a partir dos dados recebidos. Se a API estiver indisponível, o app mostra um erro em vez de carregar dados locais.

## Desenvolvimento e build

Execute os comandos abaixo dentro desta pasta:

1. Prepare o ambiente e configure `back-end/.env` conforme o README do backend.
2. `npm install`
3. `npm run dev` inicia a API, Vite e a janela desktop. Ao fechar a janela, os processos de desenvolvimento também são encerrados.
4. `npm run desktop:dist` gera o instalador Windows em `release/`.

O backend usa a porta 3001 durante o desenvolvimento. Copie `.env.example` para `.env.local` e mantenha `VITE_API_URL=http://localhost:3001/api`.
