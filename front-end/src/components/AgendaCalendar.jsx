import { useEffect, useMemo, useState } from 'react';
import { Button, Card } from './ui.jsx';
import Icon from './Icon.jsx';
import { formatDate, plural } from '../domain/format.js';

// Datas ISO (AAAA-MM-DD) tratadas em horário local, sem deslocamento de fuso.
const pad = (value) => String(value).padStart(2, '0');
const toIso = (date) => `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
const parse = (iso) => {
  const [year, month, day] = iso.slice(0, 10).split('-').map(Number);
  return new Date(year, month - 1, day);
};
const shift = (iso, days) => {
  const date = parse(iso);
  date.setDate(date.getDate() + days);
  return toIso(date);
};
const diff = (fromIso, toIsoValue) => Math.round((parse(toIsoValue) - parse(fromIso)) / 86400000);
const monthStart = (iso) => `${iso.slice(0, 7)}-01`;
const shiftMonth = (iso, amount) => {
  const date = parse(monthStart(iso));
  date.setMonth(date.getMonth() + amount);
  return toIso(date);
};

const monthFormat = new Intl.DateTimeFormat('pt-BR', { month: 'long', year: 'numeric' });
const weekdayShort = new Intl.DateTimeFormat('pt-BR', { weekday: 'short' });
const WEEKDAYS = ['Dom', 'Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb'];
const UPCOMING_DAYS = 7;

const capitalize = (text) => text.charAt(0).toUpperCase() + text.slice(1);
const localToday = () => {
  const date = new Date();
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
};

const barTone = (order) => {
  if (order.late) return 'danger';
  if (order.dueRisk || order.blockedStages.length) return 'warning';
  if (order.status === 'em_producao') return 'primary';
  if (order.status === 'liberada') return 'info';
  return 'neutral';
};

function buildWeeks(monthIso) {
  const first = parse(monthStart(monthIso));
  const last = new Date(first.getFullYear(), first.getMonth() + 1, 0);
  const start = shift(toIso(first), -first.getDay());
  const end = shift(toIso(last), 6 - last.getDay());
  const weeks = [];
  for (let cursor = start; cursor <= end; cursor = shift(cursor, 7)) {
    weeks.push({ start: cursor, days: Array.from({ length: 7 }, (_, index) => shift(cursor, index)) });
  }
  return weeks;
}

// Distribui as barras de uma semana em faixas, sem sobreposição.
function layoutWeek(week, orders) {
  const weekEnd = week.days[6];
  const lanes = [];
  return orders
    .filter((order) => order.startDate <= weekEnd && order.endDate >= week.start)
    .sort((a, b) => a.startDate.localeCompare(b.startDate) || a.sequence - b.sequence)
    .map((order) => {
      const colStart = Math.max(0, diff(week.start, order.startDate));
      const colEnd = Math.min(6, diff(week.start, order.endDate));
      let lane = lanes.findIndex((lastEnd) => lastEnd < colStart);
      if (lane === -1) lane = lanes.length;
      lanes[lane] = colEnd;
      return {
        order,
        lane,
        colStart,
        colEnd,
        fromPrevious: order.startDate < week.start,
        toNext: order.endDate > weekEnd,
      };
    });
}

function buildUpcoming(orders, referenceDate) {
  const limit = shift(referenceDate, UPCOMING_DAYS);
  const inRange = (iso) => iso && iso >= referenceDate && iso <= limit;
  const items = [];
  orders.forEach((order) => {
    if (order.late) {
      items.push({ key: `late-${order.id}`, date: referenceDate, kind: 'late', order, title: `${order.id} atrasada`, text: `Fim previsto era ${formatDate(order.endDate)}.` });
    } else if (inRange(order.endDate)) {
      items.push({ key: `end-${order.id}`, date: order.endDate, kind: 'end', order, title: `Fim ${order.id}`, text: order.productName });
    }
    if (inRange(order.startDate) && order.status !== 'em_producao') {
      items.push({ key: `start-${order.id}`, date: order.startDate, kind: 'start', order, title: `Início ${order.id}`, text: order.blockedStages.length ? `${order.productName} · recurso parado` : order.productName });
    }
    if (inRange(order.deliveryDate)) {
      items.push({ key: `due-${order.id}`, date: order.deliveryDate, kind: 'due', order, title: `Entrega ${order.requestId}`, text: `${order.client} · ${order.productName}` });
    }
  });
  const weight = { late: 0, start: 1, end: 2, due: 3 };
  return items.sort((a, b) => a.date.localeCompare(b.date) || weight[a.kind] - weight[b.kind]);
}

/**
 * Agenda mensal com o cronograma das ordens abertas.
 * - `orders`: ordens abertas (já filtradas pela linha).
 */
export default function AgendaCalendar({ orders, referenceDate, onOpen, onReschedule, compact = false, heading, headingActions }) {
  const calendarDate = referenceDate ?? localToday();
  const [month, setMonth] = useState(() => monthStart(calendarDate));
  useEffect(() => {
    if (referenceDate) setMonth(monthStart(referenceDate));
  }, [referenceDate]);
  const weeks = useMemo(() => buildWeeks(month), [month]);
  const currentWeekIndex = Math.max(0, weeks.findIndex(({ start, days }) => calendarDate >= start && calendarDate <= days[6]));
  const visibleWeeks = compact
    ? weeks.slice(currentWeekIndex, currentWeekIndex + 3)
    : weeks;
  const upcoming = useMemo(() => buildUpcoming(orders, calendarDate), [orders, calendarDate]);
  const title = capitalize(monthFormat.format(parse(month)));

  return (
    <div className={`agenda-layout ${compact ? 'agenda-layout-compact' : ''}`}>
      <Card
        title={compact ? heading : title}
        description={plural(orders.length, 'ordem aberta', 'ordens abertas')}
        flush
        className="agenda-card"
        actions={
          <div className="agenda-nav">
            {headingActions}
            <button type="button" className="icon-btn" onClick={() => setMonth(shiftMonth(month, -1))} aria-label="Mês anterior">
              <Icon name="back" size={16} />
            </button>
            <Button size="sm" onClick={() => setMonth(monthStart(calendarDate))}>
              Hoje
            </Button>
            <button type="button" className="icon-btn" onClick={() => setMonth(shiftMonth(month, 1))} aria-label="Próximo mês">
              <Icon name="back" size={16} className="agenda-flip" />
            </button>
          </div>
        }
      >
        {compact && <div className="agenda-month-label">{title}</div>}
        <div className="agenda">
          <div className="agenda-dow" aria-hidden="true">
            {WEEKDAYS.map((name) => (
              <span key={name}>{name}</span>
            ))}
          </div>
          {visibleWeeks.map((week) => {
            const segments = layoutWeek(week, orders);
            return (
              <div className="agenda-week" key={week.start}>
                <div className="agenda-cells" aria-hidden="true">
                  {week.days.map((day) => {
                    const outside = day.slice(0, 7) !== month.slice(0, 7);
                    const deliveries = [...new Map(orders.filter((order) => order.deliveryDate === day).map((order) => [order.requestId, order])).values()];
                    return (
                      <div key={day} className={`agenda-cell ${outside ? 'is-outside' : ''} ${day === calendarDate ? 'is-today' : ''}`}>
                        <span className="agenda-day">{day.endsWith('-01') ? `1 ${monthLabel(day)}` : Number(day.slice(8))}</span>
                        {deliveries.map((order) => (
                          <span key={order.requestId} className="agenda-due" title={`Entrega do pedido ${order.requestId}`}>
                            ◆ {order.requestId}
                          </span>
                        ))}
                      </div>
                    );
                  })}
                </div>
                <div className="agenda-events">
                  {segments.map(({ order, lane, colStart, colEnd, fromPrevious, toNext }) => (
                    <button
                      type="button"
                      key={order.id}
                      className={`agenda-event tone-${barTone(order)} ${fromPrevious ? 'cont-left' : ''} ${toNext ? 'cont-right' : ''}`}
                      style={{ gridColumn: `${colStart + 1} / ${colEnd + 2}`, gridRow: lane + 1 }}
                      onClick={() => onOpen(order)}
                      title={`${order.id} · ${order.productName}: ${formatDate(order.startDate)} a ${formatDate(order.endDate)}`}
                    >
                      <span className="agenda-event-fill" style={{ width: `${order.progress * 100}%` }} />
                      <span className="agenda-event-text">
                        {fromPrevious ? '‹ ' : ''}
                        {order.id} · {order.productName}
                        {!fromPrevious && colEnd - colStart >= 4 ? ` · ${formatDate(order.startDate)} → ${formatDate(order.endDate)}` : ''}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
        <div className="agenda-legend">
          <span><i className="legend-swatch tone-primary" /> Em produção</span>
          <span><i className="legend-swatch tone-info" /> Liberada</span>
          <span><i className="legend-swatch tone-neutral" /> Planejada</span>
          <span><i className="legend-swatch tone-warning" /> Em risco</span>
          <span><i className="legend-swatch tone-danger" /> Atrasada</span>
          <span>◆ Entrega do pedido</span>
        </div>
      </Card>

      {!compact && <Card title="Próximos 7 dias" description={`A partir de ${referenceDate ? formatDate(referenceDate) : 'hoje'}`} className="agenda-side">
        {upcoming.length ? (
          <ul className="agenda-upcoming">
            {upcoming.map((item) => (
              <li key={item.key}>
                <div className={`agenda-upcoming-day ${item.date === referenceDate ? 'is-today' : ''}`}>
                  <strong>{item.date.slice(8)}</strong>
                  <small>{item.date === referenceDate ? 'hoje' : weekdayShort.format(parse(item.date)).replace('.', '')}</small>
                </div>
                <div className="agenda-upcoming-body">
                  <button type="button" onClick={() => onOpen(item.order)} className={item.kind === 'late' ? 'text-danger' : ''}>
                    {item.title}
                  </button>
                  <small>{item.text}</small>
                  {item.kind === 'late' && (
                    <Button size="sm" variant="ghost" onClick={() => onReschedule(item.order)}>
                      Reprogramar
                    </Button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="agenda-upcoming-empty">Nada previsto para os próximos {UPCOMING_DAYS} dias.</p>
        )}
      </Card>}
    </div>
  );
}

const monthShort = new Intl.DateTimeFormat('pt-BR', { month: 'short' });
function monthLabel(iso) {
  return monthShort.format(parse(iso)).replace('.', '');
}
