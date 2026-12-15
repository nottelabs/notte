---
title: YouTube
description: Get a YouTube video's metadata and captions, or a channel's videos, as markdown and structured JSON.
type: guide
reviewed: 2026-12-08
readFirst:
  - data
related:
  - data/raw-fetch
  - reference/api/data
---

`POST /data/youtube/extract` takes a YouTube video or channel URL and returns a markdown summary plus structured metadata. For a video you also get captions when they exist. For a channel you get its listed videos. Try it in the [Console playground](https://console.notte.cc/data-apis/youtube).

## Before you begin

Put your API key in `NOTTE_API_KEY`. Results are cached for 24 hours by default. YouTube takes no `timeoutOpts`, `zdr` or `tags`.

## Extract a video

```bash
curl -X POST https://api.notte.cc/data/youtube/extract \
  -H "Authorization: Bearer $NOTTE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}'
```

```json
{
  "markdown": "# Rick Astley - Never Gonna Give You Up (Official Video) (4K Remaster)\n\nChannel: Rick Astley\nDuration: 03:33\n...",
  "metadata": {
    "kind": "video",
    "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    "video_id": "dQw4w9WgXcQ",
    "title": "Rick Astley - Never Gonna Give You Up (Official Video) (4K Remaster)",
    "channel": "Rick Astley",
    "duration_seconds": 213,
    "views": "1836132776",
    "published": "2009-10-24T23:57:33-07:00"
  },
  "captions_status": "unavailable",
  "captions": [],
  "videos": []
}
```

| Parameter | Type | Default | Description |
| - | - | - | - |
| `url` | string, required | | A video or channel URL |
| `includeImages` | boolean | `false` | Include images in the markdown |

To list a channel's videos, pass the channel URL instead.

## Response fields

| Field | Description |
| - | - |
| `markdown` | Title, channel, description and, when available, the transcript |
| `metadata` | `kind` is `video` or `channel`. Videos have `video_id`, `title`, `channel`, `channel_url`, `description`, `duration_seconds`, `views`, `published` and `image_url`. Channels have `subscribers` and `video_count` |
| `captions_status` | `available`, `unavailable`, `disabled` or `not_applicable` (channels) |
| `captions` | When available, `start`, `duration` and `text` for each caption line |
| `captions_language` | The captions' language, when available |
| `captions_automatic` | Whether the captions were generated automatically, when available |
| `videos` | For channels, `id`, `url`, `title`, `duration`, `views` and `published` of the listed videos |

## Check that it worked

`metadata.kind` is `video` or `channel`, and `markdown` starts with the title.

## Troubleshooting

### `captions` is empty

Check `captions_status`. `unavailable` means the video has no captions, `disabled` means the owner turned them off, and `not_applicable` means you passed a channel URL.

### `videos` is empty

`videos` is filled only for channel URLs. Pass the channel URL, not a video URL.
