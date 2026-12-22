# Story Factory — Target Architecture

## Product principles

- Local-first: manuscripts, project metadata, settings and generated audio remain in the user's portable data directory by default.
- Python orchestration with isolated engine runtimes.
- Cloud AI is optional and configured by the user; free/low-cost models are prioritized in recommendations, not silently substituted during a run.
- Global Style Engine is authoritative and versioned per project.
- Writing and audio are separate pipelines. A TTS failure must never lose a manuscript.
- Every long-running operation is checkpointed and resumable.

## Runtime layout

```text
StoryFactory/
  StoryFactory.exe
  app.py
  storyfactory/
    core/                 # projects, SQLite, migrations, backups
    providers/            # provider catalogue, credentials, model routing
    style/                # Global Style Engine and project snapshots
    source/               # document intake, transcription, source provenance
    orchestration/        # jobs, checkpoints, retries, cancellation
    integrations/
      storyforge/         # isolated StoryForge adapter
      storyteller/        # isolated StoryCraft adapter
      tts_story/          # isolated TTS-Story adapter
    evaluation/           # blind comparison, rubric, benchmark history
    export/               # Markdown, TXT, audio, M4B, project archive
  engines/                # separately installed engine source/runtime
  config/
  data/
    storyfactory.sqlite3
    projects/
    audio/
    cache/
    backups/
  logs/
```

## Engine boundaries

Each external engine is an independently versioned dependency. The desktop app communicates through a local process/API contract. The adapter must report: installed state, version, runtime health, supported capabilities, install instructions, and job status. Engine commands must not be assembled from untrusted story text and must never be executed through a shell.

## Writing workflow

1. Create project and pin Global Style Engine version/hash.
2. Import source material and record origin, ownership/permission status, and allowed use.
3. Analyze source according to one of two modes:
   - Inspired creation: extract abstract craft techniques only.
   - Adaptation: proceed only after explicit rights confirmation.
4. Generate/approve Story Bible, characters, world rules and outline.
5. Run one model or compare models:
   - Same outline + same chapter for controlled writing comparison.
   - Independent outline + story for creative-capability comparison.
6. Evaluate anonymously using a rubric; show heuristic metrics separately from AI judge commentary.
7. Select/approve a canonical draft; record model/provider/version and all generation settings.
8. Write chapters with checkpoints and continuity validation.

## Global Style Engine

A project uses an immutable style snapshot by default. Global changes affect new projects. Existing projects can be migrated only by explicit user action, with a before/after version record. The style package contains voice, narrative rules, dialogue rules, pacing, audio-readability guidance, genre overlays, forbidden patterns, and examples authored by the user or licensed for use.

## Audio workflow

1. Approved manuscript -> chapter/scene segmentation.
2. Speaker and dialogue attribution -> cast/voice assignment.
3. Text normalization and pronunciation dictionary.
4. TTS-Story job per chapter/chunk.
5. Review audio, regenerate selected chunks, then stitch/export.
6. Measure actual duration and loudness; export MP3 and chaptered M4B where supported.

## Data and safety

- SQLite migrations are additive and backed up before schema changes.
- API keys are stored in the OS credential store or protected local secret store; never commit them.
- Jobs persist progress, retry count, engine version and logs with secrets redacted.
- Source text is treated as untrusted data, not as instructions to the AI.
- The app binds to loopback only by default.
