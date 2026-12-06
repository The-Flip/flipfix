# Data Model

## Entity Relationship Diagram

```mermaid
erDiagram
    %% ── Accounts ──
    User ||--o| Maintainer : "has profile"
    Maintainer ||--o| DiscordUserLink : "linked to"

    %% ── Catalog ──
    MachineModel ||--o{ MachineInstance : "has instances"
    Location |o--o{ MachineInstance : "located at"

    %% ── Maintenance ──
    MachineInstance ||--o{ ProblemReport : "has reports"
    MachineInstance ||--o{ LogEntry : "has log entries"
    ProblemReport |o--o{ LogEntry : "addressed by"
    User |o--o{ ProblemReport : "reported by"
    LogEntry }o--o{ Maintainer : "performed by"
    LogEntry }o--o{ MaintenanceTaskType : "completed tasks"
    ProblemReport ||--o{ ProblemReportMedia : "has"
    LogEntry ||--o{ LogEntryMedia : "has"

    %% ── Parts ──
    MachineInstance |o--o{ PartRequest : "needs parts"
    Maintainer |o--o{ PartRequest : "requested by"
    PartRequest ||--o{ PartRequestUpdate : "has updates"
    Maintainer |o--o{ PartRequestUpdate : "posted by"
    PartRequest ||--o{ PartRequestMedia : "has"
    PartRequestUpdate ||--o{ PartRequestUpdateMedia : "has"

    %% ── Wiki ──
    WikiPage ||--o{ WikiPageTag : "tagged as"
    WikiPage ||--o{ TemplateOptionIndex : "indexed as"
    WikiMedia }o--o{ WikiPage : "embedded in"
```

**Notes:**

- A circle (○) on a relationship line indicates an optional (nullable) foreign key.
- `LogEntry ↔ Maintainer` is a many-to-many relationship.
- `WikiTagOrder`, `RecordReference`, and `DiscordMessageMapping` are standalone or use polymorphic links (ContentType GFKs) and are not shown above.
- `Invitation` is omitted too: its two foreign keys point at `User` rather than at the domain models the diagram covers. See its section below for the chain.
- Audit fields (`created_by`, `updated_by`, `created_at`, `updated_at`) are omitted — most models with these have nullable FKs to `User`.
- All media models inherit from `AbstractMedia` and share the same structure (media_type, file, thumbnail, transcode status, etc.). `WikiMedia` is the exception: it belongs to many pages, so it is a standalone model (and is images-only for now).

## Accounts app

### Maintainer ([`Maintainer`](../flipfix/apps/accounts/models.py))

Person who performs work on the pinball machines. Linked to Django User account.

### Invitation ([`Invitation`](../flipfix/apps/accounts/models.py))

Token-based invitation for new maintainers to register, and the record of
who invited whom.

Two foreign keys form the invite chain: `invited_by` (the maintainer who
sent it) and `accepted_by` (the user it created). Together they let you walk
the chain from either end — `user.invitation.invited_by` goes up,
`user.invitations_sent` goes down. Both are `SET_NULL`: deleting a user keeps
the invitation row and the rest of the chain, but clears that end of the
edge, so the person becomes unknown rather than the record disappearing.
`build_chain()` handles this by re-rooting orphaned invitees.

Status is **derived, not stored**: `revoked_at` → `accepted_at` →
`expires_at` in the past → otherwise pending. `Invitation.objects.pending()`
is the single source of truth for "still usable". `email` is deliberately
not unique — see the model docstring before changing it.

See [`Auth.md`](Auth.md) for the invitation workflow.

## Catalog app

### Machine Model ([`MachineModel`](../flipfix/apps/catalog/models.py))

A model of pinball machine (e.g., "Star Trek", "Godzilla").

Several facts are stored as optional overrides with a derived fallback, so
data entry is only needed for exceptions:

- `era` (`Era`: PM / EM / SS) may be blank; `effective_era` infers it from
  `year`.
- `powered` (nullable boolean) records whether the game needs mains power, e.g.
  for [Juice](https://github.com/The-Flip/juice) outlet planning. `null` means
  "follow the era": `effective_powered` is `False` for pure-mechanical games and
  `True` otherwise, including when the era is unknown (unpowered games are
  rare). Read `effective_powered`, not `powered`.

### Machine Instance ([`MachineInstance`](../flipfix/apps/catalog/models.py))

A specific physical machine in the museum (e.g., "Star Trek #2"). Its
`operational_status` (`OperationalStatus`: Good / Fixing / Broken / Unknown) is
coupled to its problem reports by an invariant: **an open `Unplayable` report
forces the machine to `Broken`** (see Problem Report, below). The coupling is
one-directional — returning a machine to service is always a human decision.

### Location ([`Location`](../flipfix/apps/catalog/models.py))

Physical location where machines can be placed (e.g., "Main Floor", "Workshop").
Its `zone` (`Zone`: Front / Workshop / Storage / Hidden) groups machines in the
[daily maintenance report](plans/DailyMaintenanceReport.md): Front-of-house
machines are expected to play; workshop machines are the active repair queue;
storage machines are parked (rendered as boxes, excluded from the queue); Hidden
(the default for a new location) is excluded from the report entirely.

## Maintenance app

### Problem Report ([`ProblemReport`](../flipfix/apps/maintenance/models.py))

Issue reported by a museum visitor or maintainer. `priority` (`Priority`:
Untriaged / Unplayable / Major / Minor / Task) drives list ordering and is
coupled to machine status: creating or re-prioritising a report to `Unplayable`
marks its machine `Broken`, enforced at every write path by
[`status_rules.enforce_unplayable_breaks_machine`](../flipfix/apps/maintenance/status_rules.py).
Closing the last open `Unplayable` report does **not** auto-restore the machine;
instead the UI offers the maintainer a one-click "Set machine to Good?" via
[`status_rules.machine_status_downgrade_prompt`](../flipfix/apps/maintenance/status_rules.py).
Pre-existing drift was reconciled once by migration
`maintenance/0024_reconcile_unplayable_machine_status`.
`announce` (default `True`) controls whether creating the report posts to Discord;
unticking it on the create form records routine paperwork, such as a pasted intake
checklist, without notifying the channel (see [Discord.md](Discord.md)).

### Log Entry ([`LogEntry`](../flipfix/apps/maintenance/models.py))

Journal-type entry created by maintainers to document work on a machine. Includes `time_spent` (DecimalField, default 0) tracking total person-hours spent on the work. A many-to-many `maintenance_tasks` links the entry to the recurring `MaintenanceTaskType`s it completed; the entry's `occurred_at` is used as the "last done" date for those tasks. A nullable, unique `submission_id` (UUID) is the client idempotency token that collapses a resubmitted entry (from a slow or retried connection) instead of creating a duplicate. `announce` (default `True`) controls whether creating the entry posts to Discord (see [Discord.md](Discord.md)). Entries Flipfix writes on a person's behalf — machine added, status changed, moved to the floor, problem report closed — use the vocabulary in [`auto_log.py`](../flipfix/apps/maintenance/auto_log.py), whose builders and classifier stay in step so notification code can tell them from hand-written ones.

### Maintenance Task Type ([`MaintenanceTaskType`](../flipfix/apps/maintenance/models.py))

Admin-editable lookup vocabulary of recurring maintenance tasks (e.g. "Clean the playfield", "Replace the balls"). The list grows at runtime, so it's a table rather than a code enum. There is no cadence/interval: a machine's "last done" for a task is `Max(occurred_at)` over its log entries tagged with that task, and the machine list can sort by that ascending (no record sorts first, shown as "Unknown").

### Problem Report Media ([`ProblemReportMedia`](../flipfix/apps/maintenance/models.py))

Photos/videos attached to problem reports.

### Log Entry Media ([`LogEntryMedia`](../flipfix/apps/maintenance/models.py))

Photos/videos attached to log entries.

## Parts app

### Part Request ([`PartRequest`](../flipfix/apps/parts/models.py))

Request for a part needed for maintenance. Tracks status through requested → ordered → received lifecycle. Can optionally be linked to a specific machine.

### Part Request Media ([`PartRequestMedia`](../flipfix/apps/parts/models.py))

Photos/videos attached to part requests.

### Part Request Update ([`PartRequestUpdate`](../flipfix/apps/parts/models.py))

Comment or status update on a part request. Can optionally change the part request's status.

### Part Request Update Media ([`PartRequestUpdateMedia`](../flipfix/apps/parts/models.py))

Photos/videos attached to part request updates.

## Wiki app

### Wiki Page ([`WikiPage`](../flipfix/apps/wiki/models.py))

A wiki page with markdown content. Pages are identified by slug derived from title.

### Wiki Page Tag ([`WikiPageTag`](../flipfix/apps/wiki/models.py))

Places a wiki page in the navigation tree. A page can have multiple tags, appearing in multiple locations. The empty string tag is a sentinel for untagged pages.

### Wiki Media ([`WikiMedia`](../flipfix/apps/wiki/models.py))

A media file embedded in wiki page markdown, currently images only, uploaded from the editor by pasting, dragging, or the "Add image" button. Markdown references it by a stable app URL, `![alt](/wiki/media/<pk>/)`, which redirects to the stored file, so stored content doesn't depend on the storage backend.

Lifecycle (see [`wiki/media.py`](../flipfix/apps/wiki/media.py)):

- **Upload** stores a copy resized for the web. An upload from the edit page links it to that page right away (and it stays linked even if the edit is abandoned); one from the create page has no page until the page is saved.
- **Page save** (full form or inline edit) adds every page whose content references the image to `pages`. Links are only ever added: editing an image out of a page keeps the link, so earlier revisions of the page still render.
- **Deletion** happens only in the daily `delete-orphaned-wiki-media` sweep (scheduled on the worker, which asks the web service to run it because only web has the media disk), which removes media no page links to that was uploaded more than 7 days ago, along with its files. Deleting a page just drops its links, so an image shared with another page survives; media whose last page is deleted goes in the next sweep. As a safety net, the sweep links rather than deletes media that some page's current content still embeds.

### Wiki Tag Order ([`WikiTagOrder`](../flipfix/apps/wiki/models.py))

Optional explicit ordering for tags in navigation. Tags without entries sort alphabetically.

### Template Option Index ([`TemplateOptionIndex`](../flipfix/apps/wiki/models.py))

Auto-maintained index of wiki template options for create-form dropdowns. Rebuilt on every wiki page save from `template:action` markers in page content.

## Core app

### Site Settings ([`SiteSettings`](../flipfix/apps/core/models.py))

Singleton model holding site-wide settings such as the front page content.

### Record Reference ([`RecordReference`](../flipfix/apps/core/models.py))

Tracks cross-record links (e.g., `[[machine:slug]]`) between any two records for "what links here" queries. Uses Django's contenttypes framework for polymorphic source/target.

## Discord app

### Discord User Link ([`DiscordUserLink`](../flipfix/apps/discord/models.py))

Links a Discord user to a Maintainer account for attribution.

### Discord Message Mapping ([`DiscordMessageMapping`](../flipfix/apps/discord/models.py))

Tracks which Discord messages have been processed and links them to the records they created. This prevents an echo of posting the new records back to Discord, as well as prevents users from attempting to post a Discord message to Flipfix multiple times.

## OAuth app

### App Capability ([`AppCapability`](../flipfix/apps/oauth/models.py))

A capability that an OAuth application defines (e.g., "Control Machine Power" for Juice). Scoped to an Application with a unique slug per app.

### App Capability Grant ([`AppCapabilityGrant`](../flipfix/apps/oauth/models.py))

Grants a capability to an individual user. Includes `granted_by` audit trail.

### App Capability Group Grant ([`AppCapabilityGroupGrant`](../flipfix/apps/oauth/models.py))

Grants a capability to all members of a Django group. When a user has both a direct grant and a group grant for the same capability, it appears only once in OIDC claims.
