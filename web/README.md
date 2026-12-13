# Renewal view

A small private page for one person.
It shows the renewal answers from the Python API, one clock stop at a time.
It sits behind one shared password.

## What it shows

The left rail has the size switch, a task search and the clock stops of the chosen task as a timeline.
Tasks are listed by title with org, owner, due time and question count, and the search matches title, org, owner name and ID.
The list shows the first 50 matches and says how many there are.
The timeline moves with the arrow keys, Home and End; a dot marks a stop that changed something.
The centre has a one-line verdict, status chips with a legend, five answer cards, a price chart, the change diff, rejected records and drafts.
Rejected records are grouped by reason, each with a one-line summary from the API.
The right pane is the chat.
On a phone the three panes are tabs.
Every record ID is a button that opens a side sheet with that record's fields.
The change diff compares a stop with the latest stop strictly earlier in time; when several stops share that time, one the viewer could see is preferred.
Drafts are marked "Simulation, never sent".
The theme follows the system and the header button cycles system, light and dark.

## Stack

Next.js 16 with the app router, React 19, Tailwind CSS v4, shadcn/ui components copied into `components/ui` on Radix, lucide-react icons, next-themes, shadcn-style charts on Recharts, and assistant-ui for the chat thread.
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
- `RENEWAL_CHAT_KEY`: the key the API expects in the `X-Renewal-Key` header for chat and record lookups.
- `VIEW_PASSWORD`: the password for the login page.
- `SESSION_SECRET`: a long random string that signs the login cookie.

## What stays on the server

The browser only talks to this app, under `/api/` (`questions`, `tasks`, `answer`, `record`, `chat`, `login`, `logout`).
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
