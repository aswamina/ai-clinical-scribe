# MediNotes Pro – AI Clinical Scribe

MediNotes Pro turns a doctor's consultation notes into ready-to-use documentation. The doctor types or dictates notes from a patient visit, and the app streams back three things: a summary for the medical record, a list of next steps, and a draft email to the patient in plain, friendly language.

> For demonstration purposes only. Not intended for real patient data.

## Features

- **Sign-in and subscription:** authentication and billing are handled by [Clerk](https://clerk.com). The consultation tool at `/product` is only available on the `premium_subscription` plan. Other signed-in users see Clerk's pricing table instead.
- **Voice dictation:** a **Dictate notes** button records audio in the browser (Chrome and Safari), sends it to `/api/transcribe` and appends the transcript to the notes field. Transcription uses OpenAI `gpt-4o-mini-transcribe` with a medical-dictation hint. Recordings stop automatically at 15 minutes to stay under Vercel's 4.5 MB request limit.
- **Structured three-part summaries:** `/api` uses OpenAI structured outputs with a Pydantic model (`ConsultationOutput`) that defines the three sections. The response streams to the browser as it's generated and is rendered as markdown.
- **Authenticated API:** both Python endpoints check the user's Clerk JWT through `fastapi-clerk-auth`.

## Tech stack

| Layer | Technology |
| --- | --- |
| Frontend | Next.js 16 (Pages Router), React 19, TypeScript, Tailwind CSS 4 |
| Auth & billing | Clerk (`@clerk/nextjs` 7) |
| Backend | Python FastAPI as Vercel serverless functions (`api/index.py`, `api/transcribe.py`) |
| AI | OpenAI `gpt-5-nano` (summaries, structured outputs) and `gpt-4o-mini-transcribe` (speech to text) |
| Streaming | Server-sent events via `@microsoft/fetch-event-source`, rendered with `react-markdown` |

## Project structure

```
api/index.py                  POST /api            – streams the structured visit summary
api/transcribe.py             POST /api/transcribe – audio upload to text
components/VoiceRecorder.tsx  browser recording and transcription UI
pages/index.tsx               landing page with Clerk sign-in
pages/product.tsx             consultation form (premium plan only)
vercel.json                   pins the Vercel framework to Next.js
```

## Deployment (Vercel)

- `vercel.json` sets `"framework": "nextjs"`. Without it, Vercel can detect the project as FastAPI and route every path to the Python app, which makes `/` return `{"detail":"Not Found"}`.
- Each file in `api/` is deployed as a separate Python function. `api/index.py` is served at `/api` and `api/transcribe.py` at `/api/transcribe`. Python dependencies are listed in `requirements.txt`.
- Set these environment variables in the Vercel project (Settings → Environment Variables). `.env.local` is not uploaded.

  | Variable | Used by |
  | --- | --- |
  | `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` | Clerk in the browser |
  | `CLERK_SECRET_KEY` | Clerk on the server |
  | `CLERK_JWKS_URL` | Python API, to verify Clerk JWTs |
  | `OPENAI_API_KEY` | Python API, to call OpenAI |

- Deploy a preview with `vercel`, or deploy to production with `vercel --prod`. `npm run dev` only runs the Next.js frontend, so test the Python endpoints on a Vercel deployment or with `vercel dev`.

---

This is a [Next.js](https://nextjs.org) project bootstrapped with [`create-next-app`](https://nextjs.org/docs/pages/api-reference/create-next-app).

## Getting Started

First, run the development server:

```bash
npm run dev
# or
yarn dev
# or
pnpm dev
# or
bun dev
```

Open [http://localhost:3000](http://localhost:3000) with your browser to see the result.

You can start editing the page by modifying `pages/index.tsx`. The page auto-updates as you edit the file.

[API routes](https://nextjs.org/docs/pages/building-your-application/routing/api-routes) can be accessed on [http://localhost:3000/api/hello](http://localhost:3000/api/hello). This endpoint can be edited in `pages/api/hello.ts`.

The `pages/api` directory is mapped to `/api/*`. Files in this directory are treated as [API routes](https://nextjs.org/docs/pages/building-your-application/routing/api-routes) instead of React pages.

This project uses [`next/font`](https://nextjs.org/docs/pages/building-your-application/optimizing/fonts) to automatically optimize and load [Geist](https://vercel.com/font), a new font family for Vercel.

## Learn More

To learn more about Next.js, take a look at the following resources:

- [Next.js Documentation](https://nextjs.org/docs) - learn about Next.js features and API.
- [Learn Next.js](https://nextjs.org/learn-pages-router) - an interactive Next.js tutorial.

You can check out [the Next.js GitHub repository](https://github.com/vercel/next.js) - your feedback and contributions are welcome!

## Deploy on Vercel

The easiest way to deploy your Next.js app is to use the [Vercel Platform](https://vercel.com/new?utm_medium=default-template&filter=next.js&utm_source=create-next-app&utm_campaign=create-next-app-readme) from the creators of Next.js.

Check out our [Next.js deployment documentation](https://nextjs.org/docs/pages/building-your-application/deploying) for more details.
