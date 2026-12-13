'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { ListTree, LogOut, MessageSquare, PanelsTopLeft } from 'lucide-react';
import { AnswerView, NoAccess } from '@/components/answer-view';
import { PeopleProvider, Person } from '@/components/people';
import { ChatPane } from '@/components/chat-pane';
import { RecordProvider } from '@/components/record';
import { Rail } from '@/components/rail';
import { ThemeToggle } from '@/components/theme-toggle';
import { Button } from '@/components/ui/button';
import { Skeleton } from '@/components/ui/skeleton';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { diffRows, hasAccess, namesFrom, priorStop } from '@/lib/answer';
import { getJson, postJson } from '@/lib/client';
import { istStamp } from '@/lib/format';
import type { Answer, Question, TaskSummary } from '@/lib/types';

const DEFAULT_TASK = 'x79d7179279ab';
const PANE = 'min-h-0 flex-col data-[state=active]:flex data-[state=inactive]:hidden lg:data-[state=inactive]:flex!';

export default function Dashboard() {
  const [size, setSize] = useState('1000');
  const [questions, setQuestions] = useState<Question[] | null>(null);
  const [listError, setListError] = useState('');
  const [summaries, setSummaries] = useState<TaskSummary[] | null>(null);
  const [task, setTask] = useState('');
  const [qid, setQid] = useState('');
  const [answers, setAnswers] = useState<Map<string, Answer>>(new Map());
  const [failures, setFailures] = useState<Map<string, string>>(new Map());
  const [tab, setTab] = useState('rail');
  const asked = useRef(new Set<string>());

  useEffect(() => {
    const abort = new AbortController();
    setQuestions(null);
    setSummaries(null);
    setListError('');
    setTask('');
    setQid('');
    setAnswers(new Map());
    setFailures(new Map());
    asked.current.clear();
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
    return [...list].sort((a, b) => (a.title ?? '').localeCompare(b.title ?? '') || a.org.localeCompare(b.org) || a.id.localeCompare(b.id));
  }, [questions, summaries]);

  const stops = useMemo(
    () => (questions ?? []).filter((q) => q.task === task).sort((a, b) => Date.parse(a.at) - Date.parse(b.at)),
    [questions, task],
  );

  useEffect(() => {
    setQid(stops[0]?.id ?? '');
  }, [stops]);

  useEffect(() => {
    for (const s of stops) {
      if (asked.current.has(s.id)) continue;
      asked.current.add(s.id);
      postJson<Answer>('/api/answer', { size, question: s.id })
        .then((a) => setAnswers((m) => new Map(m).set(s.id, a)))
        .catch((e: Error) => setFailures((m) => new Map(m).set(s.id, e.message)));
    }
  }, [stops, size]);

  const names = useMemo(() => namesFrom(answers.values(), questions ?? []), [answers, questions]);
  const question = stops.find((s) => s.id === qid);
  const answer = answers.get(qid) ?? null;
  const prior = priorStop(stops, answers, qid);
  const before = prior ? answers.get(prior.id) ?? null : null;

  const { changed, denied } = useMemo(() => {
    const changed = new Map<string, boolean>();
    const denied = new Set<string>();
    for (const s of stops) {
      const now = answers.get(s.id);
      if (!now) continue;
      if (!hasAccess(now)) denied.add(s.id);
      const was = priorStop(stops, answers, s.id);
      const old = was ? answers.get(was.id) : undefined;
      changed.set(s.id, !!old && hasAccess(old) && hasAccess(now) && diffRows(old, now, names).length > 0);
    }
    return { changed, denied };
  }, [stops, answers, names]);

  function pickStop(id: string) {
    setQid(id);
    setTab((t) => (t === 'rail' ? 'answer' : t));
  }

  const failure = failures.get(qid);

  return (
    <div className="flex h-dvh min-w-0 flex-col">
      <header className="flex h-14 shrink-0 items-center justify-between gap-2 border-b bg-card px-4">
        <h1 className="m-0 flex items-center gap-2 text-base font-semibold">
          <PanelsTopLeft className="size-5 text-primary" aria-hidden="true" />
          Renewal view
        </h1>
        <div className="flex items-center gap-1">
          <ThemeToggle />
          <form method="post" action="/api/logout">
            <Button type="submit" variant="outline" size="sm">
              <LogOut aria-hidden="true" />
              Log out
            </Button>
          </form>
        </div>
      </header>

      <RecordProvider size={size} question={qid}>
        <PeopleProvider names={names}>
        <Tabs value={tab} onValueChange={setTab} className="flex min-h-0 min-w-0 flex-1 flex-col">
          <TabsList className="m-2 shrink-0 lg:hidden" aria-label="Panes">
            <TabsTrigger value="rail"><ListTree aria-hidden="true" />Tasks</TabsTrigger>
            <TabsTrigger value="answer"><PanelsTopLeft aria-hidden="true" />Answer</TabsTrigger>
            <TabsTrigger value="chat"><MessageSquare aria-hidden="true" />Chat</TabsTrigger>
          </TabsList>
          <div className="grid min-h-0 min-w-0 flex-1 grid-cols-1 grid-rows-[minmax(0,1fr)] lg:grid-cols-[18rem_minmax(0,1fr)_24rem]">
            <TabsContent value="rail" forceMount className={`${PANE} border-r bg-card/50`}>
              <Rail
                size={size}
                onSize={setSize}
                tasks={tasks}
                task={task}
                onTask={setTask}
                stops={stops}
                qid={qid}
                onStop={pickStop}
                changed={changed}
                denied={denied}
                names={names}
                error={listError}
              />
            </TabsContent>

            <TabsContent value="answer" forceMount className={`${PANE} overflow-y-auto`} aria-busy={!answer && !failure}>
              <div className="mx-auto flex w-full max-w-3xl flex-col gap-4 p-4">
                {question ? (
                  <div className="flex flex-col gap-1">
                    <h2 className="m-0 text-lg font-semibold leading-snug">{question.text}</h2>
                    <p className="m-0 text-sm text-muted-foreground">
                      Asked by <span className="text-foreground"><Person id={question.viewer} /></span> at {istStamp(question.at)}
                    </p>
                  </div>
                ) : (
                  <Skeleton className="h-12 w-full" />
                )}
                {failure ? <p role="alert" className="m-0 text-sm text-bad">Could not load the answer: {failure}</p> : null}
                {question && !answer && !failure ? <AnswerSkeleton /> : null}
                {answer && question ? (
                  hasAccess(answer) ? (
                    <AnswerView answer={answer} names={names} before={before} beforeLabel={prior ? istStamp(prior.at) : ''} />
                  ) : (
                    <NoAccess />
                  )
                ) : null}
                {!question && listError ? <NoAccess /> : null}
              </div>
            </TabsContent>

            <TabsContent value="chat" forceMount className={`${PANE} border-l bg-card/50`}>
              {question ? (
                <ChatPane key={`${size}:${task}`} size={size} question={question} names={names} />
              ) : (
                <div className="p-4"><Skeleton className="h-24 w-full" /></div>
              )}
            </TabsContent>
          </div>
        </Tabs>
        </PeopleProvider>
      </RecordProvider>
    </div>
  );
}

function AnswerSkeleton() {
  return (
    <div className="flex flex-col gap-3" role="status" aria-label="Loading the answer">
      <Skeleton className="h-6 w-2/3" />
      {[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-24 w-full" />)}
    </div>
  );
}

