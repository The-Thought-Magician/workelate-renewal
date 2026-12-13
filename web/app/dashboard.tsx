'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { AnswerView, NoAccess } from '@/components/answer-view';
import { ChangedStrip } from '@/components/changed-strip';
import { ChatPanel } from '@/components/chat-panel';
import { Header } from '@/components/header';
import { PeopleProvider, Person } from '@/components/people';
import { RecordProvider } from '@/components/record';
import { TaskPalette } from '@/components/task-palette';
import { TaskStrip } from '@/components/task-strip';
import { Timeline } from '@/components/timeline';
import { useReducedMotion } from '@/components/use-motion';
import { Skeleton } from '@/components/ui/skeleton';
import { rolesOf } from '@/lib/role';
import { defaultStop, hasAccess, namesFrom, priorStop, rejectedById } from '@/lib/answer';
import { getJson, postJson } from '@/lib/client';
import { istStamp } from '@/lib/format';
import { headlineChanges } from '@/lib/story';
import { ms } from '@/lib/timeline';
import type { Answer, Question, TaskSummary, Timeline as TimelineData, TimelineRecord, TimelineStop } from '@/lib/types';

const DEFAULT_TASK = 'x79d7179279ab';
const PLAY_MS = 3500;

const typing = (el: EventTarget | null): boolean => el instanceof HTMLElement && (el.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName));

export default function Dashboard() {
  const [size, setSize] = useState('1000');
  const [questions, setQuestions] = useState<Question[] | null>(null);
  const [listError, setListError] = useState('');
  const [summaries, setSummaries] = useState<TaskSummary[] | null>(null);
  const [task, setTask] = useState('');
  const [qid, setQid] = useState('');
  const [answers, setAnswers] = useState<Map<string, Answer>>(new Map());
  const [timelines, setTimelines] = useState<Map<string, TimelineData>>(new Map());
  const [failures, setFailures] = useState<Map<string, string>>(new Map());
  const [playing, setPlaying] = useState(false);
  const [chatOpen, setChatOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const asked = useRef(new Set<string>());
  const askedTimeline = useRef(new Set<string>());
  const reduced = useReducedMotion();

  useEffect(() => {
    const abort = new AbortController();
    setQuestions(null);
    setSummaries(null);
    setListError('');
    setTask('');
    setQid('');
    setPlaying(false);
    setAnswers(new Map());
    setTimelines(new Map());
    setFailures(new Map());
    asked.current.clear();
    askedTimeline.current.clear();
    getJson<TaskSummary[]>(`/api/tasks?size=${size}`, abort.signal)
      .then((list) => setSummaries(Array.isArray(list) ? list : []))
      .catch(() => !abort.signal.aborted && setSummaries([]));
    getJson<Question[]>(`/api/questions?size=${size}`, abort.signal)
      .then((list) => {
        if (!Array.isArray(list)) throw new Error('bad list');
        setQuestions(list);
        const ids = new Set(list.map((q) => q.task));
        setTask(ids.has(DEFAULT_TASK) ? DEFAULT_TASK : [...ids][0] ?? '');
      })
      .catch((e: Error) => !abort.signal.aborted && setListError(e.message));
    return () => abort.abort();
  }, [size]);

  const tasks = useMemo<TaskSummary[] | null>(() => {
    if (!questions || !summaries) return null;
    let list = summaries;
    if (!list.length) {
      const byTask = new Map<string, TaskSummary>();
      for (const q of questions) {
        const hit = byTask.get(q.task);
        if (hit) hit.questions += 1;
        else byTask.set(q.task, { id: q.task, org: q.org, title: q.task_title ?? null, owner_name: null, due: null, questions: 1 });
      }
      list = [...byTask.values()];
    }
    return [...list].sort(
      (a, b) => (a.city ?? '').localeCompare(b.city ?? '') || (a.lot ?? '').localeCompare(b.lot ?? '') || a.org.localeCompare(b.org) || a.id.localeCompare(b.id),
    );
  }, [questions, summaries]);

  const stopRows = useMemo(
    () => (questions ?? []).filter((q) => q.task === task).sort((a, b) => ms(a.at) - ms(b.at)),
    [questions, task],
  );

  const auto = useRef(true);
  useEffect(() => {
    auto.current = true;
    setQid(stopRows[0]?.id ?? '');
    setPlaying(false);
  }, [stopRows]);

  useEffect(() => {
    if (!auto.current) return;
    const id = defaultStop(stopRows, answers);
    if (id === undefined) return;
    auto.current = false;
    setQid(id);
  }, [stopRows, answers]);

  useEffect(() => {
    for (const s of stopRows) {
      if (asked.current.has(s.id)) continue;
      asked.current.add(s.id);
      postJson<Answer>('/api/answer', { size, question: s.id })
        .then((a) => setAnswers((m) => new Map(m).set(s.id, a)))
        .catch((e: Error) => setFailures((m) => new Map(m).set(s.id, e.message)));
    }
  }, [stopRows, size]);

  useEffect(() => {
    const at = stopRows.findIndex((s) => s.id === qid);
    for (const s of [stopRows[at], stopRows[at - 1], stopRows[at + 1]]) {
      if (!s || askedTimeline.current.has(s.id)) continue;
      askedTimeline.current.add(s.id);
      postJson<TimelineData>('/api/timeline', { size, question: s.id })
        .then((t) => setTimelines((m) => new Map(m).set(s.id, t)))
        .catch(() => askedTimeline.current.delete(s.id));
    }
  }, [stopRows, qid, size]);

  const names = useMemo(() => namesFrom(answers.values(), questions ?? []), [answers, questions]);
  const question = stopRows.find((s) => s.id === qid);
  const answer = answers.get(qid) ?? null;
  const prior = priorStop(stopRows, answers, qid);
  const before = prior ? answers.get(prior.id) ?? null : null;
  const failure = failures.get(qid);
  const rejected = useMemo(() => rejectedById(answer), [answer]);
  const roles = useMemo(() => rolesOf(answer, timelines.get(qid)?.records), [answer, timelines, qid]);

  const stops = useMemo<TimelineStop[]>(
    () => stopRows.map((s) => ({ id: s.id, at: s.at, viewer: s.viewer, name: names.get(s.viewer) ?? s.asker_name ?? null, allowed: !answers.has(s.id) || hasAccess(answers.get(s.id)) })),
    [stopRows, names, answers],
  );
  const timeline = timelines.get(qid) ?? stopRows.map((s) => timelines.get(s.id)).find((t) => t !== undefined);
  const viewed = useMemo(() => {
    const t = timelines.get(qid);
    return t ? new Map<string, TimelineRecord>(t.records.map((r) => [r.id, r])) : undefined;
  }, [timelines, qid]);
  const fresh = useMemo(() => {
    const t = timelines.get(qid);
    const p = prior ? timelines.get(prior.id) : undefined;
    if (!t || !p) return new Set<string>();
    const was = new Set(p.records.filter((r) => r.visible).map((r) => r.id));
    return new Set(t.records.filter((r) => r.visible && !was.has(r.id)).map((r) => r.id));
  }, [timelines, qid, prior]);
  const changes = useMemo(() => (answer && hasAccess(answer) ? headlineChanges(before, answer, names) : []), [answer, before, names]);
  const stop = stops.find((s) => s.id === qid);
  const previous = prior ? stops.find((s) => s.id === prior.id) : undefined;

  const move = useCallback(
    (by: -1 | 1) =>
      setQid((current) => {
        const at = stopRows.findIndex((s) => s.id === current);
        return stopRows[Math.min(Math.max(at + by, 0), stopRows.length - 1)]?.id ?? current;
      }),
    [stopRows],
  );

  const step = (by: -1 | 1) => {
    auto.current = false;
    setPlaying(false);
    move(by);
  };

  useEffect(() => {
    if (!playing) return;
    const timer = setInterval(() => move(1), PLAY_MS);
    return () => clearInterval(timer);
  }, [playing, move]);

  useEffect(() => {
    if (playing && stopRows.length && qid === stopRows[stopRows.length - 1].id) setPlaying(false);
  }, [playing, qid, stopRows]);

  const togglePlay = () => {
    if (playing) return setPlaying(false);
    auto.current = false;
    if (stopRows.length && qid === stopRows[stopRows.length - 1].id) setQid(stopRows[0].id);
    setPlaying(true);
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPaletteOpen((o) => !o);
      } else if (!e.ctrlKey && !e.metaKey && !e.altKey && (e.key === 'ArrowLeft' || e.key === 'ArrowRight') && !typing(e.target) && !document.querySelector('[role="dialog"]')) {
        e.preventDefault();
        auto.current = false;
        setPlaying(false);
        move(e.key === 'ArrowLeft' ? -1 : 1);
      } else if (e.key === 'Escape') {
        setChatOpen(false);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [move]);

  const chosen = tasks?.find((t) => t.id === task);

  return (
    <div className="min-h-dvh bg-background">
      <Header size={size} onSize={setSize} onSearch={() => setPaletteOpen(true)} chatOpen={chatOpen} onAsk={() => setChatOpen((o) => !o)} />
      <RecordProvider size={size} question={qid} rejected={rejected} roles={roles}>
        <PeopleProvider names={names}>
          <main className="mx-auto flex w-full min-w-0 max-w-[1800px] flex-col gap-5 px-3 py-5 sm:px-6 lg:px-8">
            <TaskStrip task={chosen} count={tasks?.length ?? 0} onPick={() => setPaletteOpen(true)} />
            {stops.length ? (
              <Timeline
                records={timeline?.records ?? []}
                viewed={viewed}
                fresh={fresh}
                roles={roles}
                stops={stops}
                selected={qid}
                promise={timeline?.markers.promise_due ?? chosen?.due ?? null}
                cutoff={timeline?.markers.cutoff ?? null}
                names={names}
                count={timeline?.count ?? 0}
                playing={playing}
                onSelect={(id) => {
                  auto.current = false;
                  setPlaying(false);
                  setQid(id);
                }}
                onStep={step}
                onPlay={togglePlay}
              />
            ) : (
              <Skeleton className="h-72 w-full" />
            )}
            <ChangedStrip stop={stop} previous={previous} changes={changes} noAccess={!!answer && !hasAccess(answer)} animate={!reduced && playing} />

            <section aria-busy={!answer && !failure} className="flex min-w-0 flex-col gap-5">
              {question ? (
                <div className="flex flex-col gap-1">
                  <h2 className="m-0 text-xl font-semibold leading-snug">{question.text}</h2>
                  <p className="m-0 text-base text-muted-foreground">
                    Asked by <span className="text-foreground"><Person id={question.viewer} /></span> at {istStamp(question.at)}
                  </p>
                </div>
              ) : (
                <Skeleton className="h-12 w-full" />
              )}
              {failure ? <p role="alert" className="m-0 text-bad">Could not load the answer: {failure}</p> : null}
              {question && !answer && !failure ? <AnswerSkeleton /> : null}
              {answer && question ? (
                hasAccess(answer) ? (
                  <AnswerView answer={answer} names={names} before={before} beforeLabel={prior ? istStamp(prior.at) : ''} />
                ) : (
                  <NoAccess />
                )
              ) : null}
              {!question && listError ? <NoAccess /> : null}
            </section>
          </main>
          {question ? <ChatPanel open={chatOpen} onClose={() => setChatOpen(false)} size={size} task={task} question={question} names={names} reduced={reduced} /> : null}
          <TaskPalette open={paletteOpen} onOpenChange={setPaletteOpen} tasks={tasks ?? []} onPick={setTask} />
        </PeopleProvider>
      </RecordProvider>
    </div>
  );
}

function AnswerSkeleton() {
  return (
    <div className="flex flex-col gap-3" role="status" aria-label="Loading the answer">
      <Skeleton className="h-20 w-full" />
      <Skeleton className="h-40 w-full" />
    </div>
  );
}
