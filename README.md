# مغامرات نبيه YouTube Bridge API

A FastAPI bridge for the **مغامرات نبيه** YouTube channel using YouTube Data API v3. The expected channel ID is UC2UOsUrGu_gK6Zm-sm2A1zg.

| Resource | URL |
| --- | --- |
| API base | https://youtube-bridge-chjt7f3ooa-ew.a.run.app |
| Health | https://youtube-bridge-chjt7f3ooa-ew.a.run.app/health |
| Swagger UI | https://youtube-bridge-chjt7f3ooa-ew.a.run.app/docs |
| OpenAPI 3.1 | https://youtube-bridge-chjt7f3ooa-ew.a.run.app/openapi.json |
| ReDoc | https://youtube-bridge-chjt7f3ooa-ew.a.run.app/redoc |

## Authentication and quick start

Send the bridge credential on every protected request as shown below. One credential grants all protected operations, including writes on the configured YouTube channel. Store it in your client’s secret store. The server holds its own Google OAuth credentials and refreshes its Google access token as needed.

```http
Authorization: Bearer <API_AUTH_TOKEN>
```

These examples use curl from a POSIX shell with API_AUTH_TOKEN already loaded securely into the session. In PowerShell, use curl.exe and $env:API_AUTH_TOKEN for the token reference.

```sh
BASE='https://youtube-bridge-chjt7f3ooa-ew.a.run.app'

curl -fsS "$BASE/health"

curl -fsS "$BASE/channel/info" \
  -H "Authorization: Bearer $API_AUTH_TOKEN"
```

GET /health reports local OAuth configuration presence. A 200 response looks like this.

```json
{"status":"ok","youtubeConfigured":true}
```

GET /channel/info makes a YouTube request and confirms which channel the Google OAuth account authorized. An abbreviated response is shown below. YouTube provides the statistics and contentDetails objects when available.

```json
{
  "id": "UC2UOsUrGu_gK6Zm-sm2A1zg",
  "snippet": {"title": "مغامرات نبيه"}
}
```

## Endpoint reference

| Method | Path | Auth | Success | Purpose |
| --- | --- | --- | --- | --- |
| GET | `/health` | Public | `200` | Check whether OAuth settings are present |
| GET | `/channel/info` | Bearer | `200` | Get the authorized channel, including snippet, statistics and contentDetails |
| GET | `/channel/analytics-summary` | Bearer | `200` | Summarize recent uploads |
| POST | `/videos/metadata` | Bearer | `200` | Update video metadata or privacy |
| POST | `/videos/upload` | Bearer | `201` | Upload a video via multipart form data |
| GET | `/comments` | Bearer | `200` | List comment threads |
| POST | `/comments/reply` | Bearer | `201` | Reply to a top-level comment |
| POST | `/playlists` | Bearer | `201` | Create a playlist |
| GET | `/playlists/{playlistId}/videos` | Bearer | `200` | List playlist items |
| POST | `/playlists/{playlistId}/videos` | Bearer | `201` | Add a video to a playlist |
| PATCH | `/playlist-items/{playlistItemId}` | Bearer | `200` | Move a playlist item |
| DELETE | `/playlist-items/{playlistItemId}` | Bearer | `204` | Remove a playlist item |
| GET, HEAD | `/openapi.json` | Public | `200` | Read the OpenAPI schema |
| GET, HEAD | `/docs` | Public | `200` | Open Swagger UI |
| GET, HEAD | `/docs/oauth2-redirect` | Public | `200` | Swagger UI redirect helper |
| GET, HEAD | `/redoc` | Public | `200` | Open ReDoc |

### Channel analytics summary

Use GET /channel/analytics-summary?limit=10. The limit ranges from 1 to 50 and defaults to 10. The response contains the sampled video resources in uploads-playlist order and their cumulative views, likes and comments. The engagement rate is 100 × (likes + comments) ÷ views, rounded to two decimal places. Totals can be null when YouTube omits a required counter. The rate is null if its inputs are unavailable or views are zero. Watch time and date-range metrics require the separate YouTube Analytics API.

```json
{
  "channelId": "UC2UOsUrGu_gK6Zm-sm2A1zg",
  "channelStatistics": {"videoCount": "42"},
  "sampleSize": 1,
  "views": 500,
  "likes": 19,
  "comments": 6,
  "engagementRatePercent": 5.0,
  "videos": [{"id": "VIDEO_ID", "statistics": {"viewCount": "500", "likeCount": "19", "commentCount": "6"}}]
}
```

### Videos

For POST /videos/metadata, send videoId and at least one of title, description, tags or privacyStatus. Use an empty string to clear the description or an empty array to clear tags. Privacy accepts private, unlisted and public.

```sh
curl -fsS "$BASE/videos/metadata" \
  -H "Authorization: Bearer $API_AUTH_TOKEN" \
  -H 'Content-Type: application/json' \
  --data '{"videoId":"VIDEO_ID","title":"Episode 1","tags":["adventure"]}'
```

For POST /videos/upload, send file and title as multipart fields. Optional fields are description, tags as a JSON array string, categoryId (defaults to 22), and privacyStatus (defaults to private). Let curl generate the multipart Content-Type and boundary. The bridge uses a resumable upload to YouTube during the request.

```sh
curl -fsS "$BASE/videos/upload" \
  -H "Authorization: Bearer $API_AUTH_TOKEN" \
  -F 'file=@episode.mp4;type=video/mp4' \
  -F 'title=Episode 1' \
  -F 'tags=["adventure"]' \
  -F 'privacyStatus=private'
```

Both routes return a YouTube video resource. The fields returned depend on the parts requested upstream. This is an abbreviated upload response.

```json
{"id":"VIDEO_ID","snippet":{"title":"Episode 1"},"status":{"privacyStatus":"private"}}
```

### Comments and playlists

The following examples use the same Bearer header. For JSON requests, also send Content-Type: application/json. Resource IDs and response data are illustrative.

| Request | Example input | Example response |
| --- | --- | --- |
| GET /comments | ?videoId=VIDEO_ID&pageSize=20 | {"items":[{"id":"THREAD_ID","snippet":{"topLevelComment":{"id":"COMMENT_ID"}}}],"nextPageToken":"NEXT_PAGE"} |
| POST /comments/reply | {"parentId":"COMMENT_ID","text":"Thanks for watching!"} | {"id":"REPLY_ID","snippet":{"parentId":"COMMENT_ID"}} |
| POST /playlists | {"title":"Season 1","description":"Episodes","privacyStatus":"private"} | {"id":"PLAYLIST_ID","snippet":{"title":"Season 1"},"status":{"privacyStatus":"private"}} |
| GET /playlists/PLAYLIST_ID/videos | ?pageSize=20 | {"items":[{"id":"PLAYLIST_ITEM_ID","contentDetails":{"videoId":"VIDEO_ID"}}],"nextPageToken":null} |
| POST /playlists/PLAYLIST_ID/videos | {"videoId":"VIDEO_ID","position":0} | {"id":"PLAYLIST_ITEM_ID","snippet":{"position":0}} |
| PATCH /playlist-items/PLAYLIST_ITEM_ID | {"position":1} | {"id":"PLAYLIST_ITEM_ID","snippet":{"position":1}} |
| DELETE /playlist-items/PLAYLIST_ITEM_ID | No body | 204 with an empty body |

- Comments accept either videoId or channelId. Omit both to list threads for the authorized channel. pageSize ranges from 1 to 100 and defaults to 20. A thread can include a subset of its replies. Use snippet.topLevelComment.id as parentId when replying.
- Playlist listing accepts pageSize from 1 to 50 and defaults to 20. Both listing routes accept pageToken from the previous nextPageToken. A null token marks the last page.
- Playlist creation requires title and defaults to private. Positions are zero-based. The position on insert is optional, and playlist ordering settings govern whether items can be moved. Use items[].id as the playlist item ID for moves and removals.

### Errors

Bridge errors generally use a JSON error field. The 401 response also includes WWW-Authenticate: Bearer.

```json
{"error":"Provide a valid Bearer token."}
```

| Status | Meaning |
| --- | --- |
| 400 | Invalid input or a request rejected by YouTube |
| 401 | Missing or invalid bridge token |
| 403 | YouTube denied access or the requested operation is disabled |
| 404 | Channel or requested resource was unavailable |
| 413 | Upload exceeds the applicable size limit |
| 429 | YouTube quota or rate limit reached |
| 500 | Bridge, upstream connection or OAuth failure |
| 503 | Server token missing on a protected route. On /health, missing OAuth settings return {"status":"degraded","youtubeConfigured":false}. |

Cloud Run can generate its own error responses. Before retrying a timed-out write, check whether YouTube already applied it.

## YouTube API access and quota

- Enable YouTube Data API v3 in the Google Cloud project that owns the OAuth client. The bridge uses the youtube.force-ssl OAuth scope. Authorize with the account that can manage **مغامرات نبيه**. YouTube enforces resource-level permissions, comment availability and upload restrictions.
- Each bridge operation can make several YouTube calls. For example, a summary fetches the channel, its uploads playlist and, when there are videos, a batch of video resources. A metadata update and a playlist move each read the current resource before writing it.
- Google’s quota calculator lists a default daily allocation of 10,000 units shared by most methods and a separate default allocation of 100 videos.insert calls. Typical list calls cost 1 unit and the comment, playlist and metadata writes used here generally cost 50 units each. Additional pages and invalid requests consume quota. Check the project’s actual limits in Google Cloud Console. [Quota calculator](https://developers.google.com/youtube/data/determine_quota_cost)
- An External OAuth app in Testing can issue refresh tokens that expire after seven days. Review the publishing and verification requirements for a long-running deployment. Uploads from applicable unverified API projects are restricted to private visibility until the project passes a YouTube API compliance audit. [Google OAuth token expiration](https://developers.google.com/identity/protocols/oauth2#expiration) · [YouTube upload restrictions](https://developers.google.com/youtube/v3/docs/videos/insert)

## Local setup and Cloud Run

1. Enable the YouTube Data API, configure the OAuth consent screen, and create a Web application OAuth client. Register http://localhost:8765/ as an authorized redirect URI, including the trailing slash. Add your account as a test user if the OAuth app is in Testing. [Google OAuth web-server flow](https://developers.google.com/identity/protocols/oauth2/web-server)
2. Run the commands below from the project directory. After copying the template, set YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET and a strong API_AUTH_TOKEN in .env before running authorization. Choose the channel’s managing account in the browser. The --save-env option writes the refresh token to .env. If .env already exists, skip the copy and edit the existing file.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# Set the required credentials in .env before continuing.
.\.venv\Scripts\python.exe -m app.oauth --save-env
.\.venv\Scripts\python.exe -m app
```

3. Test http://localhost:8000 with the health and channel commands above. The app listens on 0.0.0.0 and reads PORT. Cloud Run injects PORT and terminates HTTPS.
4. Deploy the existing Dockerfile from this directory. For the initial deployment, keep Cloud Run access restricted while attaching the configuration below. Select the project and region for the intended service. [Deploy from source](https://docs.cloud.google.com/run/docs/deploying-source-code)

```sh
gcloud run deploy youtube-bridge \
  --source . \
  --project PROJECT_ID \
  --region REGION \
  --no-allow-unauthenticated
```

| Setting | Cloud Run configuration |
| --- | --- |
| YOUTUBE_CLIENT_ID | OAuth client ID as an environment variable |
| YOUTUBE_CLIENT_SECRET | Secret Manager reference |
| YOUTUBE_REFRESH_TOKEN | Secret Manager reference |
| API_AUTH_TOKEN | Secret Manager reference using a dedicated production credential |
| YOUTUBE_REDIRECT_URI | Local OAuth setup only. Default is http://localhost:8765/ |
| MAX_UPLOAD_BYTES | Optional bridge file limit. Default is 104857600 bytes (100 MiB) |
| CORS_ORIGINS | Optional comma-separated list of allowed browser origins. Server-to-server calls do not need CORS. |

5. Grant the Cloud Run runtime service account Secret Manager access to the referenced secrets and apply the service configuration. Keep .env out of Git and the build context. If Muse will call without Google IAM credentials, enable public Cloud Run ingress and invocation once the application token is configured. Verify the HTTPS /health response, the 401 response for /channel/info without a token, and the expected channel with an authorized request on a fresh revision. [Cloud Run secrets](https://docs.cloud.google.com/run/docs/configuring/services/secrets) · [Public invocation](https://docs.cloud.google.com/run/docs/authenticating/public)
6. For uploads, allow for multipart overhead, request timeouts and client limits. Cloud Run caps HTTP/1 requests at 32 MiB, even with a larger application file limit. [Cloud Run quotas and limits](https://docs.cloud.google.com/run/quotas)

## Muse Technical specs

| Field | Value |
| --- | --- |
| Connection type | Raw API |
| API URL | https://youtube-bridge-chjt7f3ooa-ew.a.run.app |
| OpenAPI URL | https://youtube-bridge-chjt7f3ooa-ew.a.run.app/openapi.json |
| API or MCP documentation | The public GitHub README URL after pushing, such as https://github.com/OWNER/REPO/blob/main/README.md |
| Auth | Bridge API credential sent as an Authorization Bearer header through Muse’s credential configuration |

The bridge exposes REST and OpenAPI. In Muse, use the Raw API option. Enter the actual token only in the credential interface. Test with “What YouTube channel is connected?” before enabling write actions. [Muse Connector Platform](https://platform.muse.ai/)

## Publish the repository to GitHub

Create an empty GitHub repository, then add it as the remote and push the local main branch. Replace OWNER and REPO with the actual names.

```sh
git remote add origin https://github.com/OWNER/REPO.git
git push -u origin main
```

Open the README URL in a signed-out browser to confirm Muse reviewers can reach it. If the GitHub repository is private, use the public Swagger UI URL as the documentation link, provided it is reachable without signing in. Keep the bridge token and Google OAuth credentials in their respective secret stores.
