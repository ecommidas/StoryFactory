# Optional engines

External engines are installed here, each in its own runtime:

- `engines/storyforge/`
- `engines/storyteller/`
- `engines/tts-story/`

Do not copy third-party code into this repository until its license has been verified. StoryCraft and StoryForge are currently license-unverified in the audit. TTS-Story has an Apache-2.0 project license; optional TTS engines and model weights have their own terms and must be checked separately.

The base Story Factory portable build must remain lightweight and usable without any optional engine installed. Engine installers should create a `.storyfactory-engine.json` marker containing at least `engine_id`, `version`, `installed_at`, and `runtime_path`. The marker is metadata only; a healthy runtime requires a real adapter health check.

Never store API keys, access tokens, or other secrets in this directory.
