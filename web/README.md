# Renewal view

A small private page for one person.
It shows the renewal answers from the Python API, one clock stop at a time.
It sits behind one shared password.

## What it shows

The page is one scroll under a fixed slim header with the product name, the pilot and rollout switch, a Ctrl+K task search button, the theme toggle, the Ask button and log out.
Under it a strip names the chosen task by lot, city, owner, due time and an outcome chip (reserved, not reserved, expired, closed late); the title and ID are secondary.
Ctrl+K opens a command palette that filters the tasks as you type and shows the first 50 matches with the count.
The timeline is the main view: a horizontal time axis, four lanes (supplier, approvals, follow-up, reminders) with one dot per record, dashed and solid lines for the promise due and the cut-off, and the clock stops as large buttons with time and asker.
Records after the selected stop are faded, records hidden for access look hatched, and a tooltip shows each record's summary; a click opens the record sheet.
The left and right arrow keys move between stops, and on a narrow screen the timeline scrolls sideways inside its own band.
Play steps through the stops every few seconds; a strip says what changed (owner, increase, HOLD receipt, state, next step), and with reduced motion the steps are instant.
Below it the answer has a large verdict, status chips, five cards that size to their content, a price waterfall from the original charge to year one, and the claims on a percentage axis against the real increase.
Evidence, rejected records and drafts are collapsed; drafts are marked "Simulation, never sent".
The chat slides in from the right with the Ask button and keeps its thread while closed.
The page prefetches every stop's answer, and the timeline of the chosen stop and its neighbours, so a task switch costs about a dozen API calls; the API's per-IP rate limit is 60 a minute.
The theme follows the system and the header button cycles system, light and dark.

## Stack

Next.js 16 with the app router, React 19, Tailwind CSS v4, shadcn/ui components copied into `components/ui` on Radix, lucide-react icons, next-themes, cmdk for the palette, plain HTML for the timeline and price charts, and assistant-ui for the chat thread.
The chat uses a local runtime with an adapter that posts to `/api/chat` without streaming and keeps the returned session in memory only.

## Run locally

Use Node 20.9 or later.

```sh
cd web
npm install
npm run dev
```

Put these four values in `web/.env.local` first.
Use `http://localhost:3000/login` to sign in.
The session cookie is marked secure, so some browsers drop it on plain http; `localhost` is allowed.

```sh
RENEWAL_API_URL=https://workelate-renewal-api.vercel.app
RENEWAL_CHAT_KEY=the chat key of the API
VIEW_PASSWORD=the password you will type on the login page
SESSION_SECRET=a long random string
```

## Set on Vercel

Create a separate Vercel project with the root directory `web/`.
Set these four environment variables there:

- `RENEWAL_API_URL`: the address of the Python API.
- `RENEWAL_CHAT_KEY`: the key the API expects in the `X-Renewal-Key` header for chat, record and timeline lookups.
- `VIEW_PASSWORD`: the password for the login page.
- `SESSION_SECRET`: a long random string that signs the login cookie.

## What stays on the server

The browser only talks to this app, under `/api/` (`questions`, `tasks`, `answer`, `timeline`, `record`, `chat`, `login`, `logout`).
The page also works against an older API: without `/tasks` it lists tasks by ID, and without `people` it learns names from the reminder drafts.
The route handlers call the Python API from the server.
The API address and the chat key never reach the browser, and no variable starts with `NEXT_PUBLIC_`.
The chat session is kept in the page only and is lost on reload.

## Login

The password is compared in constant time.
A correct password sets an httpOnly cookie that holds an HMAC of its expiry time, valid for 12 hours.
`proxy.ts` sends every other route to `/login` when the cookie is missing, wrong or expired.
The log out button clears the cookie.

## Checks

```sh
npm run typecheck
npm run test
npm run build
```

The tests use Vitest, React Testing Library and MSW, and make no network calls.
`npm run test` runs at most three workers.
