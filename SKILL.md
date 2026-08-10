---
name: travel-caption-writer
description: Use when a user wants a ready-to-post social-media caption for a trip they took or planned, tailored to a specific platform's real style — not one generic caption reused everywhere. Supports wechat_moments (朋友圈 — short 1-4 sentence, casual, understated, sparse/no hashtags, minimal emoji) and xiaohongshu (小红书 — longer, catchy hook opening, short punchy line-broken paragraphs, liberal emoji as visual bullets, closing block of 3-6 #hashtags, marketing/algorithm-aware phrasing); also supports a plain generic fallback. Required input: platform + trip (destinations + total_days). Optional: trip.days[] shaped exactly like the sibling travel-itinerary-planner skill's real output (data.days[].city, .stops[].name/.category) — pipe that skill's output straight in to name-drop 2-4 real highlight stops; reflections (the user's own free-text feelings, woven in verbatim/near-verbatim); photos ({stop, description} text descriptions, no image analysis). Fully local: deterministic template-filling logic, NOT an external LLM call — no network, no API keys. Never fabricates a stop, reflection, or photo description that was not supplied.
---

# Travel Caption Writer (旅行文案生成器)

A self-contained, offline, zero-dependency FinChip Studio Skill that turns a
trip's real structured details into a caption that actually sounds like it
belongs on the platform you're posting to — not the same paragraph with a
couple of emoji added or removed.

This Skill is **template-based, deterministic composition**, exactly like
its sibling `xiaohongshu-copywriter`: it never calls an external AI/LLM,
never touches the network, and needs no API key. Phrasing variants (opening
hooks, stop-highlight phrases, closing lines, hashtag mix) are picked via a
**stable SHA-256 hash of the real input** — never Python's `random` — so
identical input always produces byte-identical output, while different real
content produces different phrasing.

## Grounding rule (never violated)

- A concrete attraction/stop name is **only ever** name-dropped if it came
  from `trip.days[].stops[].name`. If the caller supplies only
  `trip.destinations` + `trip.total_days` (no `days[]`), the caption stays
  at the city/trip level — it never invents "浅草寺" or any other specific
  place.
- A reflection is **only ever** the caller's own text from `reflections[]`,
  used verbatim/near-verbatim (never paraphrased into something the user
  didn't say).
- A photo reference is **only ever** the caller's own `photos[].description`
  text — the Skill does no image analysis and never invents what's "in" a
  photo.
- `data.used_stops` / `data.used_reflections` / `data.used_photos` in the
  output are the audit trail: exactly which supplied names/strings actually
  made it into `data.text`.

## Fixed Flow

1. Build one JSON input object: `platform` (required) + `trip` (required:
   `destinations[]` + `total_days`; optionally `days[]`) + optionally
   `reflections[]` and/or `photos[]`.
2. If you already have `travel-itinerary-planner`'s output, pipe its
   `data.days` straight into `trip.days` — the shapes match exactly
   (`city`, `stops[].name`, `stops[].category`).
3. Call `travel_caption_writer.py` and read the single JSON object it prints
   on stdout.

## How to call

Pass a JSON file path, or pipe the JSON object on stdin:

```bash
python3 travel_caption_writer.py examples/tokyo_kyoto_wechat.json
python3 travel_caption_writer.py examples/tokyo_kyoto_xiaohongshu.json
```

```bash
echo '{"platform":"generic","trip":{"destinations":["清迈"],"total_days":4}}' | python3 travel_caption_writer.py
```

### Modes

| mode | what it does |
|---|---|
| `caption` | The only mode (also the default when `mode` is omitted). Validates `platform` + `trip` (+ optional `reflections`/`photos`), selects 2-4 real highlight stops when `trip.days[]` is present, and composes one platform-styled caption. |

Any other explicit `mode` value is `UNKNOWN_MODE`, exit `1`.

## Input

| Field | Required? | Type | Meaning |
|---|---|---|---|
| `mode` | optional | string | `"caption"` only (default). |
| `platform` | **required** | string | `wechat_moments` \| `xiaohongshu` \| `generic`. Unrecognized → `UNKNOWN_PLATFORM`. |
| `trip.destinations` | **required** | array\<string\> | Non-empty list of city names. |
| `trip.total_days` | **required** | int ≥ 1 | Trip length. |
| `trip.days` | optional | array | Same shape as `travel-itinerary-planner`'s `data.days[]`: `{city, stops:[{name, category}]}`. Only source of concrete stop names. |
| `reflections` | optional | array\<string\> | The user's own feelings/thoughts. 1-2 woven in verbatim/near-verbatim. |
| `photos` | optional | array\<object\> | `{"stop": "...", "description": "..."}`. 1-2 referenced in the caption. |

## Output

```jsonc
{
  "ok": true, "skill": "travel-caption-writer", "version": "0.1.0", "mode": "caption",
  "data": {
    "platform": "xiaohongshu",
    "text": "…the ready-to-post caption…",
    "used_stops": ["浅草寺", "伏见稻荷大社", "筑地场外市场"],
    "used_reflections": ["第一次看到富士山日出，整个人都安静了", "..."],
    "used_photos": [{"stop": "浅草寺", "description": "红色灯笼下拍的人像，光线正好"}],
    "hashtags": ["#东京", "#京都", "#旅行", "#旅行vlog", "#自由行"],
    "note": "模板化生成，非外部 AI 撰写；从不编造未提供的地点、感受或照片描述。"
  }
}
```

`used_stops` / `used_reflections` / `used_photos` are the auditable
breakdown of which real supplied pieces were actually woven into `text` —
nothing in `text` that names a place, quotes a feeling, or describes a photo
falls outside these lists' source data. `hashtags` is `[]` for
`wechat_moments` and `generic` (sparse-to-no hashtag platforms); for
`xiaohongshu` it is the same 3-6 tags appended to the end of `text`.

## Worked examples: the SAME trip, two platforms

Input `trip`: 东京 + 京都, 5 days, with `days[]` (5 real stops across both
cities) plus 2 `reflections` and 2 `photos`. Only `platform` differs.

**`wechat_moments`** (`examples/tokyo_kyoto_wechat.json`) →

```text
刚结束一场东京·京都5天的旅行。
第一次看到富士山日出，整个人都安静了
在岚山竹林里走的时候突然就不想说话了，风声比什么都好听
值得。
```

4 short lines, first person, no hashtags, no emoji, no attraction names
listed — the two supplied reflections filled both optional "filler"
sentences (reflections are prioritized over stop name-drops on this
platform, matching how people actually post to 朋友圈).

**`xiaohongshu`** (`examples/tokyo_kyoto_xiaohongshu.json`) — identical
`trip`/`reflections`/`photos`, only `platform` changed →

```text
🧳东京·京都5天，宝藏路线直接放送

📍浅草寺
人多但真的值得，建议早点去人少出片

📍伏见稻荷大社
拍照绝了，氛围感拉满

📍筑地场外市场
吃到停不下来，人均不贵但太满足了

💬「第一次看到富士山日出，整个人都安静了」
旅行结束很久了，还是会想起这一句

💬「在岚山竹林里走的时候突然就不想说话了，风声比什么都好听」

📸 红色灯笼下拍的人像，光线正好（📍浅草寺）
📸 一路的红色鸟居，拍到没有人的一瞬间（📍伏见稻荷大社）

旅行博主没有一个能拒绝这种松弛感。

#东京 #京都 #旅行 #旅行vlog #自由行
```

Same trip, same reflections, same photos — a hook line, 3 name-dropped
stops in their own emoji-bulleted sections, both quoted reflections, both
photo callouts, a closing CTA, and a 5-tag hashtag block. Genuinely
different structure and length from the `wechat_moments` version above, not
the same text with emoji sprinkled differently.

## Success

On success the runner prints one JSON object and exits `0`:

```text
result.ok == true
result.skill == "travel-caption-writer"
result.mode == "caption"
result.data.text is a non-empty string
result.data.platform == the requested platform
```

Machine-checkable:

```text
every name in data.used_stops came from the input's trip.days[].stops[].name
every string in data.used_reflections came from the input's reflections[]
every {stop,description} in data.used_photos came from the input's photos[]
platform=="xiaohongshu" => 3 <= len(data.hashtags) <= 6 and every tag starts with "#"
platform in ("wechat_moments","generic") => data.hashtags == []
identical input -> byte-identical stdout across repeated runs
```

## Error handling

The whole program is wrapped so a Python traceback is never printed. On any
failure the Skill prints a structured envelope and exits `1`:

```json
{
  "ok": false,
  "skill": "travel-caption-writer",
  "version": "0.1.0",
  "error": {"code": "UNKNOWN_PLATFORM", "message": "Unknown platform 'weibo'. Expected one of: wechat_moments, xiaohongshu, generic."}
}
```

Error codes:

- `BAD_INPUT` — input is not valid JSON, or `trip`/`trip.destinations`/
  `trip.total_days` is missing or the wrong type/shape, or `reflections`/
  `photos` is present but not the right type.
- `UNKNOWN_MODE` — `mode` is present and is not `"caption"`.
- `UNKNOWN_PLATFORM` — `platform` is present and is not one of
  `wechat_moments` / `xiaohongshu` / `generic`.
- `INTERNAL` — any unexpected failure (still returned as a clean envelope).

## Boundaries

- 全本地运行：不联网、不调用外部 AI/LLM、不读取任何 API key。
- Never invents a stop name beyond what `trip.days[].stops[].name` supplied.
- Never paraphrases a reflection into words the user didn't write.
- Never invents what's in a photo — `photos[].description` is the only
  source, and there is no image analysis of any kind.
- Never produces near-identical output for `wechat_moments` vs
  `xiaohongshu` on the same input — the two are structurally different by
  design (length, hashtag usage, emoji density, section structure).
