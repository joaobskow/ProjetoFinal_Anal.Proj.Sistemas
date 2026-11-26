const emptyDatabase = () => ({
  pedidos: [],
  produtos: [],
  ordens: [],
  estoque: [],
  materiais: [],
  estrutura: [],
  recursos: [],
  configuracao: {},
});

export function reducer(state, action) {
  switch (action.type) {
    case 'loadStarted':
      return { ...state, loading: true, error: null };
    case 'loaded':
      return {
        ...state,
        db: action.db,
        referenceDate: action.db.configuracao.data_referencia ?? null,
        loading: false,
        loaded: true,
        saving: false,
        error: null,
      };
    case 'loadFailed':
      return { ...state, loading: false, loaded: false, error: action.error };
    case 'actionStarted':
      return { ...state, saving: true, error: null };
    case 'actionFailed':
      return { ...state, saving: false, error: action.error };
    case 'clearError':
      return { ...state, error: null };

    default:
      return state;
  }
}

export const initialState = () => ({
  db: emptyDatabase(),
  referenceDate: null,
  loading: true,
  loaded: false,
  saving: false,
  error: null,
});
