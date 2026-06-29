# Publish Director - Clip Factory Pipeline

## When To Use

This stage packages the clip batch into a distribution plan. The goal is not just exported files. The goal is a usable content engine.

## Prerequisites

| Layer | Resource | Purpose |
|-------|----------|---------|
| Schema | `schemas/artifacts/publish_log.schema.json` | Artifact validation |
| Prior artifacts | `state.artifacts["compose"]["render_report"]`, `state.artifacts["idea"]["brief"]`, `state.artifacts["script"]["script"]` | Outputs, rankings, and goals |
| Playbook | Active style playbook | Brand voice |
| Tools | `DouyinPublisher` | Automate Douyin upload & scheduling |

## Process

### 1. Lead With The Strongest Clip

Do not schedule by chronology. Schedule by ranking.

The first published clip should usually be:

- the strongest hook,
- the cleanest standalone clip,
- the clip most aligned with the batch goal.

### 2. Tailor Copy By Platform

Each platform needs its own tone and packaging:

- **抖音 Douyin**: direct, fast, hook-led; use trending music/effects; hashtag strategy matters
- TikTok / Reels: direct, fast, hook-led
- Shorts: searchable, keyword-aware
- LinkedIn: insight-led and more professional
- X: short, punchy, opinion-friendly

### 3. Automate Douyin Publishing

For Douyin distribution, use the `DouyinPublisher` tool:

1. **Login** (one-time): `action="login"` — opens browser for QR scan
2. **Upload**: `action="upload"` with video_path, title, tags
3. **Schedule**: `action="schedule"` with schedule_time (ISO 8601) for timed release

Best practices for Douyin:
- **Title**: 10-20 chars, hook-first, emojis encouraged
- **Hashtags**: 3-5 relevant tags, mix of broad + niche
- **Posting time**: 12:00-14:00 or 19:00-22:00 (peak engagement)
- **Frequency**: 1-2 posts/day max (don't flood)
- **First 3 seconds**: make or break — lead with the strongest hook

### 4. Package The Batch Cleanly

Group by platform and include ready-to-paste text assets, not just video files.

### 5. Preserve Batch Truth

Store in `publish_log.metadata`:

- `clip_catalog`
- `posting_order`
- `platform_copy_map`
- `schedule_notes`
- `douyin_publish_results` (responses from DouyinPublisher)

### 6. Quality Gate

- strongest clips lead the rollout,
- captions are platform-specific,
- export folders are usable without extra cleanup,
- the batch catalog clearly links ranking, file paths, and publishing intent,
- Douyin uploads verified in creator dashboard.

## Common Pitfalls

- Publishing the whole batch on the same day (space them out).
- Using one caption everywhere (platforms have different tones).
- Losing the rank/order logic after rendering is complete.
- Forgetting to re-login when Douyin session expires (cookies last ~7 days).
