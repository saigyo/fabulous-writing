# Scratch server

A second copy of the application, started from the current working tree
with its own database and its own ports. Use it to try a branch in the
browser, or to drive it from a script, without touching the regular
development servers.

## Rules

- The regular development servers use ports 8000 (backend) and 5173
  (frontend). Never start, stop or bind anything on these ports.
- Never read or write `backend/data/fabulous.db` or `backend/config.yaml`.
- The scratch server uses port 8011 (backend) and 4199 (frontend), and
  keeps all its files in one directory outside the repository.
- Stop it when the trial is over (see [Stop](#stop)).

## Start

Choose an empty directory outside the repository and run the following
from the repository root.

```sh
REPO="$(pwd)"
SCRATCH=/path/to/an/empty/directory
mkdir -p "$SCRATCH"

cat > "$SCRATCH/config.yaml" <<EOF
environment: dev
db_path: $SCRATCH/scratch.db
seed_terminology: false
cors:
  origins:
    - http://localhost:4199
EOF
```

Backend. The three `FW_*` variables are set for this one process only.
The account is created on the first start, while the database is empty;
on later starts with the same database the two `FW_ADMIN_*` variables are
ignored.

```sh
cd "$REPO/backend"
FW_CONFIG_FILE="$SCRATCH/config.yaml" \
FW_AUTH_SECRET="$(openssl rand -base64 32)" \
FW_ADMIN_EMAIL="trial@example.com" \
FW_ADMIN_PASSWORD="trial password 123" \
nohup uv run uvicorn app.main:app --host 127.0.0.1 --port 8011 \
  > "$SCRATCH/backend.log" 2>&1 &
echo $! > "$SCRATCH/backend.pid"
```

Frontend. The backend address is compiled into the build, so the build
goes to the scratch directory and leaves `frontend/dist` alone.

```sh
cd "$REPO/frontend"
VITE_API_URL=http://127.0.0.1:8011 npx vite build --outDir "$SCRATCH/dist" --emptyOutDir
grep -l 8011 "$SCRATCH"/dist/assets/*.js    # must list at least one file
nohup npx vite preview --outDir "$SCRATCH/dist" --port 4199 --strictPort \
  > "$SCRATCH/preview.log" 2>&1 &
echo $! > "$SCRATCH/preview.pid"
```

Check that both answer:

```sh
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8011/api/health   # 200
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:4199/             # 200
```

Open <http://localhost:4199> and sign in with the account above. Use
`localhost` for the frontend, not `127.0.0.1`: the preview server listens
on IPv6 only.

Notes:

- The backend runs without `--reload`. After a change to the backend,
  stop and start it again; after a change to the frontend, build again
  (the preview server serves the new files without a restart).
- A new `FW_AUTH_SECRET` on every start invalidates earlier sign-ins.
- To continue with earlier data, copy an existing scratch database to
  `$SCRATCH/scratch.db` before the first start.

## LLM features

Without an API key everything works except the features that call a
model (LLM checks, "Suggest fix"). To enable them, add the key to the
backend's start command, read from a file so that it never appears in
the shell history or in a log:

```sh
ANTHROPIC_API_KEY="$(cat /path/to/key-file)" \
FW_CONFIG_FILE=...        # rest of the backend command as above
```

Do not `export` the key and do not print it. The `routing:` section of
the configuration decides which provider and model each language uses;
`backend/config.example.yaml` documents it.

## Driving it from a script

The API can be called directly: `POST /api/auth/login` with the email
and password returns a `token`, which goes into the `Authorization:
Bearer` header of every other request.

For the browser, Playwright is available through the frontend's
dependencies. Import it by absolute path and point it at the installed
headless browser:

```js
import { chromium } from '<repo>/frontend/node_modules/playwright-core/index.mjs'
import { globSync } from 'node:fs'

const exe = globSync(process.env.HOME +
  '/Library/Caches/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-mac-arm64/chrome-headless-shell'
).sort().pop()
const browser = await chromium.launch({ executablePath: exe })
const page = await browser.newPage({ locale: 'en-US' })
page.on('dialog', d => d.accept())
await page.goto('http://localhost:4199/')
```

(The path is the one on macOS on Apple silicon.) Select elements by class
name, not by visible text, because the texts depend on the interface
language.

## Stop

```sh
kill "$(cat "$SCRATCH/backend.pid")" "$(cat "$SCRATCH/preview.pid")"
lsof -nP -iTCP:8011 -iTCP:4199 -sTCP:LISTEN    # must print nothing
```

`uv run` and `npx` may leave a child process behind; if the second
command still prints a line, kill the process it names. Then delete the
scratch directory.
