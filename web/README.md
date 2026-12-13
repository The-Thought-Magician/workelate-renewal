# Renewal view

A small private page for one person.
It shows the renewal answers from the Python API, one clock stop at a time.
It sits behind one shared password.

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
- `RENEWAL_CHAT_KEY`: the key the API expects in the `X-Renewal-Key` header for chat.
- `VIEW_PASSWORD`: the password for the login page.
- `SESSION_SECRET`: a long random string that signs the login cookie.

## What stays on the server

The browser only talks to this app, under `/api/`.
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
npm run build
```
