# MediNotes Pro – AI Clinical Scribe

MediNotes Pro turns a doctor's consultation notes into ready-to-use documentation. The doctor types or dictates notes from a patient visit, and the app streams back three things: a summary for the medical record, a list of next steps, and a draft email to the patient in plain, friendly language.

The same codebase deploys to either **Vercel** or **AWS Lambda** (as a container image). See [Deployment](#deployment).

> For demonstration purposes only. Not intended for real patient data.

## Features

- **Sign-in and subscription:** authentication and billing are handled by [Clerk](https://clerk.com). The consultation tool at `/product` is only available on the `premium_subscription` plan. Other signed-in users see Clerk's pricing table instead.
- **Voice dictation:** a **Dictate notes** button records audio in the browser (Chrome and Safari), sends it to `/api/transcribe` and appends the transcript to the notes field. Transcription uses OpenAI `gpt-4o-mini-transcribe` with a medical-dictation hint. Uploads are capped at about 4.4 MB (recordings stop automatically at 15 minutes) to stay under Vercel's 4.5 MB and Lambda's 6 MB request limits.
- **Structured three-part summaries:** `/api/consultation` uses OpenAI structured outputs with a Pydantic model (`ConsultationOutput`) that defines the three sections. The response streams to the browser as it's generated and is rendered as markdown.
- **Authenticated API:** both endpoints check the user's Clerk JWT through `fastapi-clerk-auth`.

## Tech stack

| Layer | Technology |
| --- | --- |
| Frontend | Next.js 16 (Pages Router), React 19, TypeScript, Tailwind CSS 4 |
| Auth & billing | Clerk (`@clerk/nextjs` 7) |
| Backend | Python FastAPI (`api/server.py`), run as a Vercel Python function or in a Lambda container |
| AI | OpenAI `gpt-5-nano` (summaries, structured outputs) and `gpt-4o-mini-transcribe` (speech to text) |
| Streaming | Server-sent events via `@microsoft/fetch-event-source`, rendered with `react-markdown` |

## Project structure

```
api/server.py                 all backend routes (shared by Vercel and AWS)
                                POST /api/consultation – streams the structured visit summary
                                POST /api/transcribe   – audio upload to text
                                GET  /health           – health check
                                also serves the static frontend when a static/ folder exists (AWS only)
api/index.py                  Vercel entry point; imports the app from server.py
components/VoiceRecorder.tsx  browser recording and transcription UI
pages/index.tsx               landing page with Clerk sign-in
pages/product.tsx             consultation form (premium plan only)
next.config.ts                static export only when DEPLOY_TARGET=aws
vercel.json                   Next.js framework + rewrites /api/* to the Python function
.vercelignore                 keeps Docker files out of Vercel uploads
Dockerfile                    AWS image: builds the static frontend, runs FastAPI with uvicorn
.dockerignore                 keeps node_modules, .env files and .vercel out of the image
```

## Deployment

The frontend always calls the same paths (`/api/consultation`, `/api/transcribe`), so no code changes are needed to switch hosts. The only switch is the `DEPLOY_TARGET` build variable:

| | Vercel | AWS Lambda |
| --- | --- | --- |
| Frontend | Next.js build hosted by Vercel | Static export (`out/`) copied into the image and served by FastAPI |
| Backend | `api/index.py` as a Python function | `api/server.py` under uvicorn, via the [AWS Lambda Web Adapter](https://github.com/awslabs/aws-lambda-web-adapter) |
| `DEPLOY_TARGET` | leave unset | `aws` (set in the Dockerfile) |
| Config files | `vercel.json`, `.vercelignore` | `Dockerfile`, `.dockerignore` |

### Vercel

- `vercel.json` sets `"framework": "nextjs"` (without it, Vercel can detect the project as FastAPI and route every path to Python, so `/` returns `{"detail":"Not Found"}`). It also rewrites `/api/*` and `/health` to `api/index.py`, which serves every backend route. Python dependencies come from `requirements.txt`.
- Do **not** set `DEPLOY_TARGET` in Vercel; a static export would drop the server features Vercel uses.
- Set these environment variables in the Vercel project (Settings → Environment Variables). `.env.local` is not uploaded.

  | Variable | Used by |
  | --- | --- |
  | `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` | Clerk in the browser |
  | `CLERK_SECRET_KEY` | Clerk on the server |
  | `CLERK_JWKS_URL` | Python API, to verify Clerk JWTs |
  | `OPENAI_API_KEY` | Python API, to call OpenAI |

- Deploy a preview with `vercel`, or deploy to production with `vercel --prod` (pushes to `main` also deploy if the Git integration is on).

### AWS Lambda

The Dockerfile is a two-stage build: Node builds the static frontend with `DEPLOY_TARGET=aws`, then a Python image installs `requirements.txt`, copies `api/server.py` and the export into `static/`, and starts uvicorn on port 8000. The Lambda Web Adapter extension forwards Lambda invocations to that server, with `AWS_LWA_INVOKE_MODE=response_stream` so the summary streams.

1. Build the image, passing the Clerk publishable key (it's baked into the frontend at build time):

   ```bash
   docker build --platform linux/amd64 \
     --build-arg NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY=pk_... \
     -t ai-clinical-scribe .
   ```

   Use `linux/arm64` instead if your Lambda function runs on Graviton.

2. Test locally (optional): `docker run -p 8000:8000 --env-file .env ai-clinical-scribe`, then open http://localhost:8000.

3. Push to Amazon ECR and update the function:

   ```bash
   aws ecr get-login-password --region <region> | docker login --username AWS --password-stdin <account>.dkr.ecr.<region>.amazonaws.com
   docker tag ai-clinical-scribe:latest <account>.dkr.ecr.<region>.amazonaws.com/<repo>:latest
   docker push <account>.dkr.ecr.<region>.amazonaws.com/<repo>:latest
   aws lambda update-function-code --function-name <function> \
     --image-uri <account>.dkr.ecr.<region>.amazonaws.com/<repo>:latest
   ```

4. Set these environment variables on the Lambda function:

   | Variable | Used by |
   | --- | --- |
   | `CLERK_JWKS_URL` | Python API, to verify Clerk JWTs |
   | `OPENAI_API_KEY` | Python API, to call OpenAI |

5. Expose the function through a Lambda Function URL with invoke mode `RESPONSE_STREAM`, so streaming responses reach the browser. Add the Function URL's domain to your Clerk application's allowed origins.

### Local development

`npm run dev` only runs the Next.js frontend. To test the Python endpoints, use `vercel dev`, or run the Docker image as in step 2 above.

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
