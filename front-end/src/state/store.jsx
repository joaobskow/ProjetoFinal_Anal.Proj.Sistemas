import { useCallback, useEffect, useMemo, useReducer, useRef } from 'react';
import { todayIso } from '../domain/format.js';
import { buildModel } from '../domain/pcp.js';
import { pcpApi } from '../services/pcpApi.js';
import { initialState, reducer } from './reducer.js';
import { StoreContext } from './context.js';

const errorMessage = (error) => (error instanceof Error ? error.message : 'Erro inesperado ao comunicar com a API.');

export function StoreProvider({ children }) {
  const [state, dispatch] = useReducer(reducer, undefined, initialState);
  const model = useMemo(() => buildModel(state.db, state.referenceDate), [state.db, state.referenceDate]);
  const actionQueue = useRef(Promise.resolve());
  const hasSyncedToday = useRef(false);
  const lastAutoDate = useRef(null);

  const refresh = useCallback(async () => {
    dispatch({ type: 'loadStarted' });
    try {
      let db = await pcpApi.getData();
      if (!hasSyncedToday.current) {
        const today = todayIso();
        if (db.configuracao?.data_referencia !== today) {
          await pcpApi.updateReferenceDate(today);
          db = {
            ...db,
            configuracao: { ...db.configuracao, data_referencia: today },
          };
        }
        hasSyncedToday.current = true;
        lastAutoDate.current = today;
      }
      dispatch({ type: 'loaded', db });
      return { ok: true };
    } catch (error) {
      const message = errorMessage(error);
      dispatch({ type: 'loadFailed', error: message });
      return { ok: false, error: message };
    }
  }, []);

  const act = useCallback((type, payload = {}) => {
    const runAction = async () => {
      dispatch({ type: 'actionStarted' });
      let result;
      try {
        switch (type) {
          case 'setReferenceDate':
            result = await pcpApi.updateReferenceDate(payload.value);
            break;
          case 'reorder':
            result = await pcpApi.updateSchedule(payload.ids);
            break;
          case 'createRequest':
            result = await pcpApi.createRequest(payload.value);
            break;
          case 'createOrder':
            result = await pcpApi.createOrder(payload.value);
            break;
          case 'release':
            result = await pcpApi.releaseOrder(payload.id);
            break;
          case 'reschedule': {
            const { numero, ...value } = payload.value;
            result = await pcpApi.rescheduleOrder(numero, value);
            break;
          }
          case 'registerProduction': {
            const { numero, ...value } = payload.value;
            result = await pcpApi.registerProduction(numero, value);
            break;
          }
          case 'cancel':
            result = await pcpApi.cancelOrder(payload.id, payload.reason);
            break;
          default:
            throw new Error(`Ação não suportada: ${type}`);
        }
      } catch (error) {
        const message = errorMessage(error);
        dispatch({ type: 'actionFailed', error: message });
        return { ok: false, error: message };
      }

      try {
        const db = await pcpApi.getData();
        dispatch({ type: 'loaded', db });
      } catch (error) {
        const message = `A alteração foi enviada, mas não foi possível atualizar os dados: ${errorMessage(error)}`;
        dispatch({ type: 'actionFailed', error: message });
      }
      return { ok: true, value: result };
    };

    const queuedAction = actionQueue.current.then(runAction);
    actionQueue.current = queuedAction.then(() => undefined, () => undefined);
    return queuedAction;
  }, []);

  const clearError = useCallback(() => dispatch({ type: 'clearError' }), []);
  useEffect(() => {
    refresh();
  }, [refresh]);

  useEffect(() => {
    const checkDateRollover = () => {
      if (!hasSyncedToday.current) return;
      const today = todayIso();
      if (lastAutoDate.current && today !== lastAutoDate.current) {
        lastAutoDate.current = today;
        act('setReferenceDate', { value: today });
      }
    };
    const intervalId = window.setInterval(checkDateRollover, 60_000);
    const onFocusOrVisible = () => {
      if (!document.hidden) checkDateRollover();
    };
    window.addEventListener('focus', onFocusOrVisible);
    document.addEventListener('visibilitychange', onFocusOrVisible);
    return () => {
      window.clearInterval(intervalId);
      window.removeEventListener('focus', onFocusOrVisible);
      document.removeEventListener('visibilitychange', onFocusOrVisible);
    };
  }, [act]);

  const value = useMemo(
    () => ({ state, model, act, refresh, clearError }),
    [state, model, act, refresh, clearError],
  );
  return <StoreContext.Provider value={value}>{children}</StoreContext.Provider>;
}
