# Architecture

This document describes:

- The [Django apps](#apps) that organize the codebase
- The [Railway services](#services) that run in production.

## Apps

### `core`

Shared helpers that don't belong to a single domain app: decorators, custom admin mixins, base templates, date utilities, etc. As well as cross-domain composition, like global feed/home/dashboard orchestration.

### `accounts`

Wraps Django's `AUTH_USER_MODEL` with the Maintainer profile.

### `catalog`

The catalog of pinball machines: Machine Models and Machine Instances.

### `maintenance`

Problem Reports and Log Entries.

Anonymous problem reports can be checked by Cloudflare Turnstile, an optional external service (see [`core/turnstile.py`](../flipfix/apps/core/turnstile.py) and [`docs/Operations.md`](Operations.md#spam-in-public-problem-reports)).

### `parts`

Requests for replacement parts.

### `wiki`

Wiki for maintainer documentation. Supports templates that pre-fill create forms for problems, logs, and part requests.

### `discord`

Discord integration with two main features:

- **Outbound webhooks**: Posts notifications to Discord when events occur (problem reports, log entries, parts requests). Optionally coalesced — a maintainer's burst of activity is debounced into one combined message (see [`docs/Discord.md`](Discord.md))
- **Inbound bot**: Listens to a configured Discord channel and creates tickets from employee messages

### `oauth`

OAuth2/OIDC provider for SSO across theflip.museum apps. Uses django-oauth-toolkit. Defines app-scoped capabilities (not Django permissions) that control what users can do in external apps.

## App Dependencies

We try to keep apps separated at all layers, including views and forms. Cross-app imports are sometimes necessary for pragmatic reasons, but should not be the default. The "Model dependencies" column is strict — `models.py` must only contain relational references to the listed apps. The "Also used in views" column lists additional apps referenced at the view/form/template layer where full separation wasn't practical.

| App             | Model dependencies      | Also used in views          |
| --------------- | ----------------------- | --------------------------- |
| **core**        | -                       |                             |
| **accounts**    | core                    |                             |
| **wiki**        | core                    |                             |
| **catalog**     | core                    | maintenance                 |
| **maintenance** | core, accounts, catalog |                             |
| **parts**       | core, accounts, catalog | maintenance                 |
| **discord**     | core, accounts          | catalog, maintenance, parts |
| **oauth**       | core                    |                             |

## Services

Railway runs these services:

### Web Application

- Serves the website and handles user requests
- **Static files** (CSS, JS, app images): Served by [WhiteNoise](https://whitenoise.readthedocs.io/), which indexes files at startup and serves them with caching headers
- **Media files** (user-uploaded photos and videos): Served by a custom Django view (`serve_media`) that reads from `MEDIA_ROOT`. WhiteNoise can't serve these because WhiteNoise only indexes files at startup, not dynamically uploaded content.

### Background Worker

- Handles async tasks, like video transcoding and webhook delivery, plus django-q schedules (registered at deploy by `ensure_scheduled_tasks`)
- _In prod_ it runs as a separate service **without** the media disk. Anything that reads, writes or deletes uploaded files goes through the web service's internal API instead (see [`core/web_service.py`](../flipfix/apps/core/web_service.py)): the worker POSTs with a Bearer token, `TRANSCODING_UPLOAD_TOKEN`, which the web service checks with `api_auth.validate_worker_token`. Both services need `DJANGO_WEB_SERVICE_URL` and `TRANSCODING_UPLOAD_TOKEN` set; the URL must be `https` (plain `http` is only accepted to localhost), so the token never travels in cleartext, and redirects are not followed. Examples: transcoding downloads/uploads, and the daily wiki media sweep (`/api/wiki/media/sweep/`).

### Persistent File Storage

- Store uploaded photos and videos
- _In prod_: a persistent disk attached to the web application only (not the worker)
- _In dev_: the local project directory

### Database

- Stores all application data
- _In prod_: PostgreSQL
- _In dev_: SQLite
