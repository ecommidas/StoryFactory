# Project AI model lock

## Behavior
- New projects snapshot the selected provider ID and model ID at creation.
- All writing-pipeline AI operations for a project use that project's locked provider/model: source analysis, Story Blueprint, outline generation, chapter writing, chapter summaries and Short-version generation.
- Changing the sidebar's default provider/model affects new projects only. It does not silently change existing projects.
- Changing an existing project's locked model requires an explicit confirmation in the project settings. Every initial lock and subsequent change is written to `project_model_history`.
- Legacy projects are migrated with an empty provider/model lock. The UI asks the user to select and lock a model before any AI generation; no historical model is guessed.
- Benchmark model selection remains independent because benchmark is intentionally a multi-model comparison workflow.

## Storage
- `projects.ai_provider_id`, `projects.ai_model_id`, and `projects.ai_model_locked_at` store the active project configuration.
- `project_model_history` stores previous and new provider/model identifiers with timestamps.
- Generation records continue to store the provider/model actually used for each AI call, plus provider-reported model version when available.

## Compatibility
- The schema migration is additive (SQLite user_version 10).
- Existing calls to `create_project(name, genre, premise)` remain supported for tests and legacy integrations; such projects are intentionally unlocked until the user chooses a model.
- No automatic provider fallback or model substitution is introduced.
