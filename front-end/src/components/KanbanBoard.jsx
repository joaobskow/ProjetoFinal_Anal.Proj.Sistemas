import { useState } from 'react';
import { useNav, useStore } from '../state/context.js';
import { Button, Code, Modal, OrderFlags, Priority, Progress } from './ui.jsx';
import { formatDate, formatNumber, labels } from '../domain/format.js';

const columns = [
  { status: 'planejada', tone: 'neutral', hint: 'Aguardando liberação' },
  { status: 'liberada', tone: 'info', hint: 'Pronta para produzir' },
  { status: 'em_producao', tone: 'primary', hint: 'Em andamento' },
  { status: 'concluida', tone: 'success', hint: 'Últimas concluídas' },
];

const rank = { planejada: 0, liberada: 1, em_producao: 2, concluida: 3 };
const FINISHED_LIMIT = 5;

const cardTone = (order) => {
  if (order.late) return 'danger';
  if (order.dueRisk || order.blockedStages.length) return 'warning';
  return 'neutral';
};

/**
 * Quadro kanban da programação.
 * - `orders`: ordens abertas (já filtradas pela linha).
 * - `finished`: ordens concluídas (já filtradas pela linha).
 * Arrastar entre colunas respeita as regras do PCP; cada cartão também tem botões
 * para quem não usa arrastar e soltar.
 */
export default function KanbanBoard({ orders, finished }) {
  const { act } = useStore();
  const { go, openModal, notify } = useNav();
  const [dragging, setDragging] = useState(null);
  const [overColumn, setOverColumn] = useState(null);
  const [confirm, setConfirm] = useState(null);

  const release = async (order) => {
    const result = await act('release', { id: order.id });
    if (!result.ok) return false;
    notify(`Ordem ${order.id} liberada para a produção.`);
    return true;
  };

  const requestRelease = (order) => {
    const shortages = order.needs.filter((need) => need.shortage);
    if (shortages.length) setConfirm({ order, shortages });
    else void release(order);
  };

  const startProduction = (order) => {
    if (order.blockedStages.length) {
      const names = order.blockedStages.map((stage) => stage.resourceName.toLowerCase()).join(', ');
      notify(`${order.id} depende de ${names}, em manutenção. Reprograme a ordem ou aguarde o recurso.`);
      return;
    }
    openModal('register', { orderId: order.id });
  };

  const move = (order, target) => {
    if (!order || order.status === target) return;
    if (rank[target] < rank[order.status]) {
      notify('Não é possível voltar a situação de uma ordem. Para desfazer, cancele a ordem e gere outra.');
      return;
    }
    if (target === 'liberada') return requestRelease(order);
    if (order.status === 'planejada') {
      notify(`Libere a ordem ${order.id} antes de iniciar a produção.`);
      return;
    }
    // liberada/em produção -> em produção/concluída: o avanço acontece ao registrar a produção.
    if (order.status === 'liberada') return startProduction(order);
    openModal('register', { orderId: order.id });
  };

  const byStatus = (status) => {
    if (status === 'concluida') {
      return [...finished].sort((a, b) => (b.finishedAt ?? '').localeCompare(a.finishedAt ?? '')).slice(0, FINISHED_LIMIT);
    }
    return orders.filter((order) => order.status === status);
  };

  const dragOrder = dragging ? orders.find((order) => order.id === dragging) : null;

  return (
    <>
      <div className="kanban">
        {columns.map((column) => {
          const items = byStatus(column.status);
          const count = column.status === 'concluida' ? finished.length : items.length;
          const isOver = overColumn === column.status && dragOrder && dragOrder.status !== column.status;
          return (
            <section
              key={column.status}
              className={`kanban-col tone-${column.tone} ${isOver ? 'is-over' : ''}`}
              aria-label={labels.orderStatus[column.status]}
              onDragOver={(event) => {
                if (!dragOrder) return;
                event.preventDefault();
                setOverColumn(column.status);
              }}
              onDragLeave={(event) => {
                if (!event.currentTarget.contains(event.relatedTarget)) setOverColumn((current) => (current === column.status ? null : current));
              }}
              onDrop={(event) => {
                event.preventDefault();
                move(dragOrder, column.status);
                setDragging(null);
                setOverColumn(null);
              }}
            >
              <header className="kanban-col-head">
                <span className="kanban-col-title">
                  <i className="badge-dot" />
                  <strong>{labels.orderStatus[column.status]}</strong>
                </span>
                <span className="kanban-count">{count}</span>
              </header>

              {isOver && <div className="kanban-drop">{dropText(dragOrder, column.status)}</div>}

              {items.map((order) => (
                <article
                  key={order.id}
                  draggable={column.status !== 'concluida'}
                  onDragStart={(event) => {
                    setDragging(order.id);
                    event.dataTransfer.effectAllowed = 'move';
                  }}
                  onDragEnd={() => {
                    setDragging(null);
                    setOverColumn(null);
                  }}
                  className={`kanban-card tone-${cardTone(order)} ${order.late ? 'is-late' : ''} ${dragging === order.id ? 'is-dragging' : ''}`}
                >
                  <div className="kanban-card-top">
                    <button type="button" className="kanban-card-open" onClick={() => go('ordem', order.id)}>
                      <Code>{order.id}</Code>
                    </button>
                    {order.status !== 'concluida' && <Priority value={order.priority} />}
                  </div>
                  <button type="button" className="kanban-card-title" onClick={() => go('ordem', order.id)}>
                    {order.productName}
                  </button>
                  <small className="kanban-card-sub">
                    {order.requestId ? `${order.requestId} · ${order.client}` : 'Ordem para estoque'} · {labels.line[order.line]}
                  </small>

                  {order.status !== 'concluida' ? (
                    <>
                      <Progress value={order.progress} showLabel={false} size="sm" />
                      <div className="kanban-card-meta">
                        <span>
                          {order.produced} de {order.planned} un
                        </span>
                        <span className={order.late ? 'text-danger' : ''}>
                          {formatDate(order.startDate)} → {formatDate(order.endDate)}
                        </span>
                      </div>
                    </>
                  ) : (
                    <div className="kanban-card-meta">
                      <span>
                        {order.produced} de {order.planned} un
                      </span>
                      <span>Concluída em {formatDate(order.finishedAt)}</span>
                    </div>
                  )}

                  <OrderFlags order={order} />

                  {order.status !== 'concluida' && (
                    <div className="kanban-card-actions">
                      <Button size="sm" variant="ghost" onClick={() => openModal('reschedule', { orderId: order.id })}>
                        Reprogramar
                      </Button>
                      {order.status === 'planejada' && (
                        <Button size="sm" variant="primary" icon="play" onClick={() => requestRelease(order)}>
                          Liberar
                        </Button>
                      )}
                      {order.status === 'liberada' && (
                        <Button size="sm" variant="primary" icon="check" aria-label={`Registrar produção da ${order.id}`} onClick={() => startProduction(order)}>
                          Registrar
                        </Button>
                      )}
                      {order.status === 'em_producao' && (
                        <Button size="sm" variant="primary" icon="check" aria-label={`Registrar produção da ${order.id}`} onClick={() => openModal('register', { orderId: order.id })}>
                          Registrar
                        </Button>
                      )}
                    </div>
                  )}
                </article>
              ))}

              {!items.length && !isOver && <div className="kanban-empty">{emptyText(column.status)}</div>}

              {column.status === 'concluida' && finished.length > FINISHED_LIMIT && (
                <button type="button" className="kanban-more" onClick={() => go('ordens')}>
                  Ver todas as {finished.length} concluídas
                </button>
              )}
            </section>
          );
        })}
      </div>

      {confirm && (
        <Modal
          title="Liberar mesmo com falta de material?"
          description={`A ordem ${confirm.order.id} reserva material no estoque ao ser liberada.`}
          onClose={() => setConfirm(null)}
          onSubmit={async () => {
            const released = await release(confirm.order);
            if (released) setConfirm(null);
          }}
          footer={
            <>
              <Button onClick={() => setConfirm(null)}>Cancelar</Button>
              <Button variant="primary" type="submit" icon="play">
                Liberar mesmo assim
              </Button>
            </>
          }
        >
          <p className="kanban-confirm-text">Faltam estes materiais para {confirm.order.productName}:</p>
          <ul className="kanban-confirm-list">
            {confirm.shortages.map((need) => (
              <li key={need.materialId}>
                <strong>{need.name}</strong>: faltam {formatNumber(need.missing)} {need.unit}
              </li>
            ))}
          </ul>
        </Modal>
      )}
    </>
  );
}

function dropText(order, target) {
  if (!order) return '';
  if (rank[target] < rank[order.status]) return 'Não é possível voltar a situação';
  if (target === 'liberada') return 'Soltar para liberar a ordem';
  if (order.status === 'planejada') return 'Libere a ordem primeiro';
  if (order.status === 'liberada' && order.blockedStages.length) return 'Recurso parado: não é possível iniciar';
  return target === 'concluida' ? 'Soltar para registrar a produção e concluir' : 'Soltar para iniciar a produção';
}

function emptyText(status) {
  if (status === 'concluida') return 'Nenhuma ordem concluída. Use “Registrar produção” para concluir.';
  if (status === 'em_producao') return 'Nenhuma ordem em produção.';
  if (status === 'liberada') return 'Nenhuma ordem liberada.';
  return 'Nenhuma ordem planejada.';
}
