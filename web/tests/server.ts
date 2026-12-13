import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { ANSWERS, QUESTIONS, ROLLOUT_QUESTIONS, ROLLOUT_TASKS, TASKS, TIMELINES, timelineAt } from './fixtures';

const replies = [
  { text: 'The buses are not booked yet.', evidence: ['x79d7179279ab'], model_used: true, guard: [], blocked: null, session: { questions: ['Are the buses booked?'] } },
  { text: 'Facts only: no valid HOLD request reached the desk.', evidence: [], model_used: false, guard: ['figure not in the facts'], blocked: 'The increase is 12% and the buses are secured.', session: { questions: ['a', 'b'] } },
];

export const chatBodies: unknown[] = [];

export const handlers = [
  http.get('http://localhost:3000/api/questions', ({ request }) => HttpResponse.json(new URL(request.url).searchParams.get('size') === '10000' ? ROLLOUT_QUESTIONS : QUESTIONS)),
  http.get('http://localhost:3000/api/tasks', ({ request }) => HttpResponse.json(new URL(request.url).searchParams.get('size') === '10000' ? ROLLOUT_TASKS : TASKS)),
  http.post('http://localhost:3000/api/answer', async ({ request }) => {
    const body = (await request.json()) as { question: string };
    return HttpResponse.json(ANSWERS[body.question] ?? ANSWERS.x954aca84c401);
  }),
  http.post('http://localhost:3000/api/timeline', async ({ request }) => {
    const body = (await request.json()) as { question: string };
    return HttpResponse.json(TIMELINES[body.question] ?? timelineAt(body.question, '2026-12-14T16:12+05:30', true));
  }),
  http.post('http://localhost:3000/api/record', async ({ request }) => {
    const body = (await request.json()) as { id: string };
    if (body.id === 'x644f190f879f') {
      return HttpResponse.json({ ok: true, visible: true, table: 'mail', record: { id: body.id, sender: 'kavya.rao@copperleaf.example', subject: 'Night shift renewal', at: '2026-12-14T12:55+05:30', files: ['xd45d4a1e193d'] } });
    }
    return HttpResponse.json({ visible: false });
  }),
  http.post('http://localhost:3000/api/chat', async ({ request }) => {
    chatBodies.push(await request.json());
    return HttpResponse.json(replies[Math.min(chatBodies.length - 1, replies.length - 1)]);
  }),
];

export const server = setupServer(...handlers);
