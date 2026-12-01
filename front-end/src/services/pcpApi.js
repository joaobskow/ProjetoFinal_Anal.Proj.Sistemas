import { apiRequest } from './api.js';

export const pcpApi = {
  getData: () => apiRequest('/pcp/dados'),
  getDashboard: () => apiRequest('/pcp/dashboard'),
  getRequests: () => apiRequest('/pcp/pedidos'),
  getRequest: (id) => apiRequest(`/pcp/pedidos/${encodeURIComponent(id)}`),
  createRequest: (value) => apiRequest('/pcp/pedidos', { method: 'POST', body: JSON.stringify(value) }),
  getProducts: () => apiRequest('/pcp/produtos'),
  getInventory: () => apiRequest('/pcp/estoque'),
  getResources: () => apiRequest('/pcp/recursos'),
  getOrders: () => apiRequest('/pcp/ordens'),
  getOrder: (id) => apiRequest(`/pcp/ordens/${encodeURIComponent(id)}`),
  getSchedule: () => apiRequest('/pcp/programacao'),
  createOrder: (value) => apiRequest('/pcp/ordens', { method: 'POST', body: JSON.stringify(value) }),
  releaseOrder: (id) => apiRequest(`/pcp/ordens/${encodeURIComponent(id)}/liberar`, { method: 'PATCH' }),
  rescheduleOrder: (id, value) =>
    apiRequest(`/pcp/ordens/${encodeURIComponent(id)}/reprogramar`, { method: 'PATCH', body: JSON.stringify(value) }),
  registerProduction: (id, value) =>
    apiRequest(`/pcp/ordens/${encodeURIComponent(id)}/producao`, { method: 'PATCH', body: JSON.stringify(value) }),
  cancelOrder: (id, motivo) =>
    apiRequest(`/pcp/ordens/${encodeURIComponent(id)}/cancelar`, { method: 'PATCH', body: JSON.stringify({ motivo }) }),
  updateSchedule: (ids) =>
    apiRequest('/pcp/programacao/sequencia', { method: 'PUT', body: JSON.stringify({ ids }) }),
  updateReferenceDate: (data) =>
    apiRequest('/pcp/configuracao/data-referencia', { method: 'PUT', body: JSON.stringify({ data }) }),
};
