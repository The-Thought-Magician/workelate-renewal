# Renewal view

This is a small private page for one person.
It shows the renewal answers from the Python API, one clock stop at a time.
It sits behind one shared password.

## What it shows

The page is one scroll under a fixed slim header.
The header holds the product name, the pilot and rollout switch, a Ctrl+K task search button, the theme toggle, the Ask button and log out.
Under it a strip names the chosen task by lot, city, owner, due time and an outcome chip (reserved, not reserved, expired or closed late).
The title and ID are secondary.
Ctrl+K opens a command palette that filters the tasks as you type and shows the first 50 matches with the count.

The timeline is the main view.
It has a horizontal time axis and four lanes (supplier, approvals, follow-up and reminders) with one dot per record.
Dashed and solid lines mark the promise due and the cut-off, and the clock stops are large buttons with time and asker.
Records after the selected stop are faded and records hidden for access look hatched.
A tooltip shows each record's summary, and a click opens the record sheet.
The left and right arrow keys move between stops.
On a narrow screen the timeline scrolls sideways inside its own band.
Play steps through the stops every few seconds, and a strip says what changed (owner, increase, HOLD receipt, state, next step).
With reduced motion the steps are instant.

Below it the answer has a large verdict, status chips and five cards that size to their content.
It also has a price waterfall from the original charge to year one, and the claims on a percentage axis against the real increase.
Evidence, rejected records and drafts are collapsed. Drafts are marked "Simulation, never sent".
The chat slides in from the right with the Ask button and keeps its thread while closed.

The page prefetches every stop's answer, and the timeline of the chosen stop and its neighbours.
A task switch costs about a dozen API calls, and the API's per-IP rate limit is 60 a minute.
The theme follows the system, and the header button cycles system, light and dark.

## Stack

I used Next.js 16 with the app router, React 19 and Tailwind CSS v4.
The components are shadcn/ui copied into `components/ui` on Radix, with lucide-react icons, next-themes and cmdk for the palette.
The timeline and price charts are plain HTML, and the chat thread uses assistant-ui.
The chat uses a local runtime with an adapter that posts to `/api/chat` without streaming and keeps the returned session in memory only.

## Run locally

Use Node 20.9 or later.

```sh
cd web
npm install
npm run dev
```

Put these four values in `web/.env.local` first.
Then use `http://localhost:3000/login` to sign in.
The session cookie is marked secure, so some browsers drop it on plain http. `localhost` is allowed.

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
The route handlers call the Python API from the server.
The API address and the chat key never reach the browser, and no variable starts with `NEXT_PUBLIC_`.
The chat session is kept in the page only and is lost on reload.
The page also works against an older API. Without `/tasks` it lists tasks by ID, and without `people` it learns names from the reminder drafts.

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
