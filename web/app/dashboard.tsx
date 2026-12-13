'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { GROUPS, type Answer, type ChatReply, type Claim, type Draft, type Group, type Question } from '@/lib/types';
import { flatten, ID_LIKE, inr, ISO, istClock, istStamp, percent } from '@/lib/format';

const DEFAULT_TASK = 'x79d7179279ab';
const SIZE_LABEL: Record<string, string> = { '1000': 'Pilot, 1,000 people', '10000': 'Rollout, 10,000 people' };
const GROUP_LABEL: Record<Group, string> = {
  agreement: 'Agreement',
  price: 'Price',
  approval: 'Approval',
  followup: 'Follow-up',
  next: 'Next step',
};
const FIELD_LABEL: Record<string, string> = {
  source: 'Signed contract', riders: 'Riders', lot: 'Lot', desk: 'Booking desk', cutoff: 'Cut-off',
  original: 'Original annual charge', current: 'Current annual charge',
  quote: 'Quote', letter: 'Supplier letter', annual: 'New annual charge', increase: 'Real increase',
  bps: 'Increase rate', year_one: 'Year-one total',
  instruction: 'Latest VP instruction', paused: 'Supplier contact paused', policy: 'Room policy',
  vp: 'VP sign-off', finance: 'Finance sign-off', over_limit: 'Over a limit', cleared: 'Cleared',
  owner: 'Owner', handoff: 'Accepted handoff', due: 'Promise due', state: 'State', receipt: 'HOLD receipt',
  action: 'Action', reminder: 'Reminder', ring: 'Reminder rings', ledger: 'Reminder record',
};
const ACTION_LABEL: Record<string, string> = {
  closed: 'Closed: the temporary reservation is complete',
  escalate: 'Escalate: the cut-off passed without a valid request',
  pause_contact: 'Pause contact: the VP paused supplier contact',
  review_price: 'Review price: both approvals are in, reservation still open',
  request_hold: 'Request hold: ask the booking desk for capacity only',
};
const AMOUNT = new Set(['original', 'current', 'annual', 'increase', 'year_one']);

function show(key: string, value: unknown): string {
  if (value === null || value === undefined) return 'none';
  if (typeof value === 'boolean') return value ? 'yes' : 'no';
  if (typeof value === 'number') {
    if (AMOUNT.has(key)) return inr(value);
    if (key === 'bps') return `${percent(value)} (${value} bps)`;
    return String(value);
  }
  if (Array.isArray(value)) return value.length ? value.join(', ') : 'none';
  if (typeof value === 'string') {
    if (ISO.test(value)) return istStamp(value);
    if (key === 'action') return ACTION_LABEL[value] ?? value;
    return value;
  }
  return JSON.stringify(value);
}

async function post<T>(url: string, body: unknown): Promise<T> {
  const res = await fetch(url, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) });
  if (res.status === 401) {
    window.location.href = '/login';
    throw new Error('signed out');
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data?.error ?? `request failed (${res.status})`);
  return data as T;
}

/** The last stop strictly earlier in time than the chosen one. */
function earlier(stops: Question[], id: string): Question | undefined {
  const now = stops.find((s) => s.id === id);
  if (!now) return undefined;
  return stops.filter((s) => Date.parse(s.at) < Date.parse(now.at)).at(-1);
}

export default function Dashboard() {
  const [size, setSize] = useState('1000');
  const [questions, setQuestions] = useState<Question[] | null>(null);
  const [listError, setListError] = useState('');
  const [task, setTask] = useState('');
  const [qid, setQid] = useState('');
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [previous, setPrevious] = useState<Answer | null>(null);
  const [answerError, setAnswerError] = useState('');
  const [loading, setLoading] = useState(false);
  const cache = useRef(new Map<string, Answer>());

  useEffect(() => {
    let live = true;
    setQuestions(null);
    setListError('');
    setTask('');
    setQid('');
    cache.current.clear();
    fetch(`/api/questions?size=${size}`)
      .then(async (res) => {
        if (res.status === 401) window.location.href = '/login';
        const data = await res.json().catch(() => null);
        if (!res.ok || !Array.isArray(data)) throw new Error(data?.error ?? `request failed (${res.status})`);
        return data as Question[];
      })
      .then((list) => {
        if (!live) return;
        setQuestions(list);
        const tasks = new Set(list.map((q) => q.task));
        setTask(tasks.has(DEFAULT_TASK) ? DEFAULT_TASK : [...tasks][0] ?? '');
      })
      .catch((e: Error) => live && setListError(e.message));
    return () => {
      live = false;
    };
  }, [size]);

  const tasks = useMemo(() => {
    const counts = new Map<string, number>();
    for (const q of questions ?? []) counts.set(q.task, (counts.get(q.task) ?? 0) + 1);
    return [...counts].sort(([a], [b]) => a.localeCompare(b));
  }, [questions]);

  const stops = useMemo(
    () => (questions ?? []).filter((q) => q.task === task).sort((a, b) => Date.parse(a.at) - Date.parse(b.at)),
    [questions, task],
  );

  useEffect(() => {
    setQid(stops[0]?.id ?? '');
  }, [stops]);

  const fetchAnswer = useCallback(
    async (id: string): Promise<Answer> => {
      const hit = cache.current.get(id);
      if (hit) return hit;
      const data = await post<Answer>('/api/answer', { size, question: id });
      cache.current.set(id, data);
      return data;
    },
    [size],
  );

  useEffect(() => {
    if (!qid) {
      setAnswer(null);
      setPrevious(null);
      return;
    }
    let live = true;
    const prior = earlier(stops, qid);
    setLoading(true);
    setAnswerError('');
    Promise.all([fetchAnswer(qid), prior ? fetchAnswer(prior.id) : Promise.resolve(null)])
      .then(([now, before]) => {
        if (!live) return;
        setAnswer(now);
        setPrevious(before);
      })
      .catch((e: Error) => live && setAnswerError(e.message))
      .finally(() => live && setLoading(false));
    return () => {
      live = false;
    };
  }, [qid, stops, fetchAnswer]);

  const question = stops.find((s) => s.id === qid);
  const before = earlier(stops, qid);

  return (
    <main>
      <header className="top">
        <h1>Renewal view</h1>
        <form method="post" action="/api/logout">
          <button type="submit">Log out</button>
        </form>
      </header>

      <section aria-labelledby="pick">
        <h2 id="pick">Company and task</h2>
        <div className="row" role="group" aria-label="Company size">
          {Object.entries(SIZE_LABEL).map(([value, label]) => (
            <button key={value} type="button" aria-pressed={size === value} onClick={() => setSize(value)}>
              {label}
            </button>
          ))}
        </div>
        <div className="stack" style={{ marginTop: '.75rem' }}>
          <label htmlFor="task">Task</label>
          <select id="task" value={task} onChange={(e) => setTask(e.target.value)} disabled={!tasks.length}>
            {tasks.map(([id, count]) => (
              <option key={id} value={id}>
                {id} ({count} questions)
              </option>
            ))}
          </select>
          {listError ? <p role="alert" className="bad">Could not load questions: {listError}</p> : null}
          {!questions && !listError ? <p className="muted">Loading questions.</p> : null}
        </div>
      </section>

      <section aria-labelledby="stops">
        <h2 id="stops">Clock stops</h2>
        <div className="row" role="group" aria-label="Questions of this task in time order">
          {stops.map((s) => (
            <button key={s.id} type="button" aria-pressed={qid === s.id} onClick={() => setQid(s.id)} title={s.text}>
              {istClock(s.at)} IST, {s.viewer}
            </button>
          ))}
        </div>
        {question ? (
          <p className="muted">
            Asked {istStamp(question.at)} by <code>{question.viewer}</code>: {question.text}
          </p>
        ) : null}
      </section>

      <section aria-labelledby="answer" aria-live="polite" aria-busy={loading}>
        <h2 id="answer">Answer</h2>
        {answerError ? <p role="alert" className="bad">Could not load the answer: {answerError}</p> : null}
        {loading && !answer ? <p className="muted">Loading.</p> : null}
        {answer ? <AnswerView answer={answer} /> : null}
      </section>

      {answer && answer.agreement ? (
        <section aria-labelledby="changed">
          <h2 id="changed">What changed</h2>
          <Changes now={answer} before={previous} beforeAt={before?.at} />
        </section>
      ) : null}

      {question ? (
        <section aria-labelledby="chat">
          <h2 id="chat">Chat</h2>
          <Chat key={`${size}:${task}`} size={size} question={question} />
        </section>
      ) : null}
    </main>
  );
}

function Ids({ ids }: { ids: string[] | undefined }) {
  if (!ids?.length) return <p className="ids">No supporting records.</p>;
  return (
    <p className="ids">
      Records: {ids.map((id, i) => (
        <span key={id}>
          {i ? ', ' : ''}
          <code>{id}</code>
        </span>
      ))}
    </p>
  );
}

function Fields({ group, data }: { group: Group; data: Record<string, unknown> }) {
  return (
    <dl>
      {Object.entries(data).map(([key, value]) => {
        if (group === 'next' && key === 'ledger') return null;
        return (
          <FieldRow key={key} k={key} value={value} />
        );
      })}
    </dl>
  );
}

function FieldRow({ k, value }: { k: string; value: unknown }) {
  const text = show(k, value);
  const tone = k === 'paused' || k === 'over_limit' ? (value ? 'warn' : '') : k === 'cleared' ? (value ? 'good' : 'warn') : '';
  return (
    <>
      <dt>{FIELD_LABEL[k] ?? k}</dt>
      <dd className={tone}>{ID_LIKE.test(text) ? <code>{text}</code> : text}</dd>
    </>
  );
}

function AnswerView({ answer }: { answer: Answer }) {
  if (!answer.agreement && !answer.price && !answer.approval && !answer.followup && !answer.next) {
    return <p className="panel">No access: nothing is shown.</p>;
  }
  const support = answer.evidence?.support ?? {};
  const rejected = answer.evidence?.rejected ?? {};
  return (
    <>
      <div className="cards">
        {GROUPS.map((g) => {
          const data = answer[g];
          return (
            <article className="card" key={g}>
              <h3>{GROUP_LABEL[g]}</h3>
              {data ? (
                <Fields group={g} data={data} />
              ) : (
                <p className="muted">
                  {g === 'price' ? 'No eligible quote.' : g === 'followup' ? 'Cannot say: the agreement gives no desk or cut-off.' : 'Nothing on record.'}
                </p>
              )}
              <Ids ids={support[g]} />
            </article>
          );
        })}
      </div>

      <h3 style={{ marginTop: '1rem' }}>Rejected records</h3>
      {GROUPS.map((g) => {
        const rows = rejected[g] ?? [];
        return (
          <details key={g}>
            <summary>
              {GROUP_LABEL[g]} ({rows.length})
            </summary>
            {rows.length ? (
              <ul className="plain">
                {rows.map((r) => (
                  <li key={r.id}>
                    <code>{r.id}</code> <span className="muted">({r.table})</span>: {r.reason}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="muted">None.</p>
            )}
          </details>
        );
      })}

      <h3 style={{ marginTop: '1rem' }}>Price claims against the real rate</h3>
      <Claims claims={answer.evidence?.claims ?? []} price={answer.price} />

      <h3 style={{ marginTop: '1rem' }}>Drafts</h3>
      <p>
        <span className="badge">Simulation, never sent</span>
      </p>
      <div className="cards">
        <DraftView title="Internal reminder" draft={answer.drafts?.reminder ?? null} />
        <DraftView title="Supplier HOLD request" draft={answer.drafts?.supplier_hold ?? null} />
      </div>
      {answer.drafts?.note ? <p className="muted">{answer.drafts.note}</p> : null}
    </>
  );
}

function DraftView({ title, draft }: { title: string; draft: Draft | null }) {
  return (
    <article className="card">
      <h3>{title}</h3>
      {draft ? (
        <>
          <p className="muted">
            To {draft.to}. Subject: {draft.subject}
            {draft.leak_check ? (draft.leak_check.clean ? '. Leak check: clean.' : `. Leak check found: ${draft.leak_check.found.join(', ')}.`) : ''}
          </p>
          <pre>{draft.text}</pre>
        </>
      ) : (
        <p className="muted">No draft for this stop.</p>
      )}
    </article>
  );
}

function Claims({ claims, price }: { claims: Claim[]; price: Record<string, unknown> | null }) {
  if (!claims.length) return <p className="muted">No claimed percentages.</p>;
  const real = typeof price?.bps === 'number' ? percent(price.bps) : 'n/a';
  return (
    <>
      <p className="muted">Real rate from the chosen quote: {real}.</p>
      <ul className="plain">
        {claims.map((c) => (
          <li key={c.id}>
            <strong>{c.percent}%</strong> in {c.table} <code>{c.id}</code> from {c.by}
            {c.from_supplier ? ' (the supplier in the agreement)' : ' (not the supplier in the agreement)'}:{' '}
            <span className={c.relation === 'same' ? 'good' : 'bad'}>
              {c.relation === 'same'
                ? 'matches'
                : `${Math.abs(c.percent - c.computed_percent).toFixed(1)} points ${c.relation} than`}{' '}
              the real {c.computed_percent}%
            </span>
          </li>
        ))}
      </ul>
    </>
  );
}

function Changes({ now, before, beforeAt }: { now: Answer; before: Answer | null; beforeAt?: string }) {
  if (!before || !beforeAt) return <p className="muted">This is the first clock stop of the task, so there is nothing to compare.</p>;
  const rows: { label: string; from: string; to: string }[] = [];
  for (const g of GROUPS) {
    const a = flatten(before[g] ?? null);
    const b = flatten(now[g] ?? null);
    for (const key of new Set([...Object.keys(a), ...Object.keys(b)])) {
      if (JSON.stringify(a[key]) === JSON.stringify(b[key])) continue;
      const leaf = key.split('.').pop() ?? key;
      rows.push({ label: `${GROUP_LABEL[g]}: ${FIELD_LABEL[leaf] ?? (key || 'all')}`, from: show(leaf, a[key]), to: show(leaf, b[key]) });
    }
  }
  return (
    <>
      <p className="muted">Compared with the stop at {istStamp(beforeAt)}.</p>
      {rows.length ? (
        <ul className="plain">
          {rows.map((r) => (
            <li key={r.label}>
              <strong>{r.label}</strong>: {r.from} to {r.to}
            </li>
          ))}
        </ul>
      ) : (
        <p>Nothing changed.</p>
      )}
    </>
  );
}

type Turn = { who: 'me' | 'reply'; text: string; reply?: ChatReply };

function Chat({ size, question }: { size: string; question: Question }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [session, setSession] = useState<Record<string, unknown>>({});
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function send(e: React.FormEvent) {
    e.preventDefault();
    const text = message.trim();
    if (!text || busy) return;
    setBusy(true);
    setError('');
    try {
      const reply = await post<ChatReply>('/api/chat', { size, question: question.id, message: text, session });
      setSession(reply.session ?? {});
      setTurns((t) => [...t, { who: 'me', text }, { who: 'reply', text: reply.text, reply }]);
      setMessage('');
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <p className="muted">
        Asking as <code>{question.viewer}</code> at {istStamp(question.at)}. The conversation lives in this page only.
      </p>
      <div className="chat-log" aria-live="polite">
        {turns.map((t, i) => (
          <div key={i} className={`msg ${t.who}`}>
            {t.text}
            {t.reply ? (
              <p className="muted" style={{ margin: '.4rem 0 0' }}>
                {t.reply.model_used ? 'Written by the model.' : 'Model not used: plain template.'}{' '}
                {t.reply.guard.length ? `Guard: ${t.reply.guard.join('; ')}.` : 'No guard reasons.'}
              </p>
            ) : null}
            {t.reply?.blocked ? (
              <details>
                <summary>Blocked model reply</summary>
                <p className="muted">Unchecked text the guard stopped: {t.reply.guard.join('; ')}.</p>
                <p>{t.reply.blocked}</p>
              </details>
            ) : null}
          </div>
        ))}
      </div>
      <form onSubmit={send} className="stack">
        <label htmlFor="message">Your message</label>
        <textarea id="message" value={message} maxLength={2000} onChange={(e) => setMessage(e.target.value)} />
        <div className="row">
          <button type="submit" className="primary" disabled={busy || !message.trim()}>
            {busy ? 'Sending.' : 'Send'}
          </button>
        </div>
        {error ? <p role="alert" className="bad">{error}</p> : null}
      </form>
    </>
  );
}
