# youtube-cli

A CLI client for YouTube Data API v3:
- browse new videos from subscriptions,
- manage playlists,
- manage subscriptions.

> Note: the system "Watch Later" playlist is not supported by YouTube Data API v3.
> This CLI does not provide a dedicated `watch-later` command.

## Quick Start

```bash
# Run without installation
uvx --from . youtube-cli feed

# Or install as a tool
uv tool install .
youtube-cli feed
```

## One-Time Setup

1. Open Google Cloud Console
2. Enable `YouTube Data API v3`
3. Create OAuth credentials of type **Desktop app**
4. On first CLI run, enter:
   - `Google OAuth Client ID`
   - `Google OAuth Client Secret`

Config is stored in `~/.config/youtube-cli/config.json`.
Feed uploads-playlist cache is stored in `~/.config/youtube-cli/cache.json`.
Cache keeps both resolved `channel_id -> uploads_playlist_id` mappings and a
separate list of playlist IDs that returned `404` (missing).

## Commands

### Subscription Feed

```bash
# latest 25 videos
youtube-cli feed

# only recent videos (for example, last 3 days)
youtube-cli feed --limit 50 --days 3

# latest videos from a specific channel
youtube-cli subscriptions videos @GoogleDevelopers --limit 20 --days 7
```

### Watch Later Limitation

YouTube Data API v3 does not provide reliable access to the system-generated
`Watch Later` playlist. Because of that, this CLI does not support direct
operations on `Watch Later`.

If you need the same workflow, create your own private queue playlist and use
regular `playlists` commands as a replacement.

```bash
# create a personal queue playlist
youtube-cli playlists create "My Watch Queue" --privacy private

# add videos to it
youtube-cli playlists add "My Watch Queue" https://youtu.be/dQw4w9WgXcQ

# list queue items
youtube-cli playlists videos "My Watch Queue" --limit 30
```

### Playlists

```bash
# list playlists
youtube-cli playlists list

# find playlists by title substring
youtube-cli playlists find ai

# create playlist
youtube-cli playlists create "AI Links" --description "to watch" --privacy private

# update playlist
youtube-cli playlists update "AI Links" --title "AI Queue" --privacy unlisted

# delete playlist (by ID or title)
youtube-cli playlists delete "AI Links"

# list playlist videos (ID/title)
youtube-cli playlists videos "AI Links" --limit 50

# add one video to playlist (ID/title)
youtube-cli playlists add "AI Links" https://youtu.be/dQw4w9WgXcQ

# add videos in bulk
youtube-cli playlists add "AI Links" --file videos.txt

# remove by item id
youtube-cli playlists remove "AI Links" --item UEx4...

# remove by video id/url (inside given playlist)
youtube-cli playlists remove "AI Links" --video dQw4w9WgXcQ

# remove videos in bulk
youtube-cli playlists remove "AI Links" --video-file videos.txt

# remove playlist items in bulk by item id
youtube-cli playlists remove "AI Links" --item-file item_ids.txt
```

### Subscriptions

```bash
# list all subscriptions
youtube-cli subscriptions list

# list first N subscriptions
youtube-cli subscriptions list --limit 200

# find channels
youtube-cli subscriptions find "google developers" --limit 10

# subscribe (channel id/url/@handle/query)
youtube-cli subscriptions add @GoogleDevelopers

# subscribe in bulk
youtube-cli subscriptions add --file channels.txt

# unsubscribe
youtube-cli subscriptions remove https://www.youtube.com/channel/UC_x5XG1OV2P6uZZ5FSM9Ttw

# unsubscribe in bulk
youtube-cli subscriptions remove --file channels.txt
```

## Useful Global Flags

```bash
# JSON output for any command
youtube-cli --json feed

# print YouTube API requests (to stderr)
youtube-cli --verbose feed

# reset OAuth tokens only (re-login)
youtube-cli --reset-auth feed

# reset all saved keys and tokens
youtube-cli --reset-keys feed
```

## Optional Environment Variables

You can avoid manual client id/secret input by setting:

```bash
export YOUTUBE_CLIENT_ID="..."
export YOUTUBE_CLIENT_SECRET="..."
```

## Tests

```bash
uv run pytest -v
```
