# travel-caption-writer (旅行文案生成器) Skill

A self-contained, offline, **zero-dependency** FinChip Studio Skill that
turns a trip's real structured details into a **ready-to-post social-media
caption**, tailored to the target platform's real conventions:

- **`wechat_moments`** (朋友圈) — short (1-4 sentences), casual, understated,
  personal tone, sparse/no hashtags, minimal emoji.
- **`xiaohongshu`** (小红书) — longer, catchy hook opening line, short punchy
  line-broken paragraphs, liberal emoji as visual bullets, a closing block
  of 3-6 `#hashtags`, marketing/algorithm-aware phrasing.
- **`generic`** — a plain neutral fallback, no platform conventions.

Like its sibling `xiaohongshu-copywriter`, this Skill composes text via
**deterministic template-filling**, never an external AI/LLM call: **no
network, no API keys, Python standard library only.** Phrasing variants are
picked via a stable SHA-256 hash of the real input, so identical input
always produces byte-identical output.

> It **never fabricates** a stop name, a reflection, or a photo description.
> A concrete attraction is only ever named if it came from
> `trip.days[].stops[].name`; a reflection is only ever the caller's own
> `reflections[]` text; a photo callout is only ever the caller's own
> `photos[].description`.

## Install

No installation and no `pip` are needed — the Skill uses only the Python
standard library (`json`, `argparse`, `hashlib`, `sys`).

```bash
python3 --version   # expect Python 3.9+
```

## Invocation

Pass a JSON file path, or pipe the JSON object on stdin:

```bash
python3 travel_caption_writer.py examples/tokyo_kyoto_wechat.json
python3 travel_caption_writer.py examples/tokyo_kyoto_xiaohongshu.json
```

```bash
echo '{"platform":"generic","trip":{"destinations":["清迈"],"total_days":4}}' | python3 travel_caption_writer.py
```

### Input shape

```jsonc
{
  "platform": "xiaohongshu",           // required: wechat_moments | xiaohongshu | generic
  "trip": {
    "destinations": ["东京", "京都"],    // required, non-empty
    "total_days": 5,                    // required, int >= 1
    "days": [                           // optional — same shape as travel-itinerary-planner's data.days[]
      {"city": "东京", "stops": [{"name": "浅草寺", "category": "landmark"}]}
    ]
  },
  "reflections": ["第一次看到富士山日出，整个人都安静了"],  // optional
  "photos": [{"stop": "浅草寺", "description": "红色灯笼下拍的人像，光线正好"}]  // optional
}
```

## The SAME trip, two platforms (real output)

Both runs below use the identical `trip` + `reflections` + `photos` — only
`platform` differs. This is the actual stdout of the two commands above.

### `wechat_moments` (`examples/tokyo_kyoto_wechat.json`)

```text
刚结束一场东京·京都5天的旅行。
第一次看到富士山日出，整个人都安静了
在岚山竹林里走的时候突然就不想说话了，风声比什么都好听
值得。
```

`used_stops: []` — the two reflections filled both optional "filler"
sentences (reflections are prioritized over stop name-drops on this
platform), `used_reflections` has both quotes, `hashtags: []`.

### `xiaohongshu` (`examples/tokyo_kyoto_xiaohongshu.json`)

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

`used_stops: ["浅草寺", "伏见稻荷大社", "筑地场外市场"]`,
`used_reflections`: both quotes, `used_photos`: both photo entries,
`hashtags`: the 5 tags shown above. Same trip, radically different shape —
sectioned, emoji-bulleted, hashtagged — not the same text with emoji
sprinkled differently.

## Output envelope

```jsonc
{
  "ok": true, "skill": "travel-caption-writer", "version": "0.1.0", "mode": "caption",
  "data": {
    "platform": "xiaohongshu",
    "text": "…the caption above…",
    "used_stops": ["浅草寺", "伏见稻荷大社", "筑地场外市场"],
    "used_reflections": ["第一次看到富士山日出，整个人都安静了", "在岚山竹林里走的时候突然就不想说话了，风声比什么都好听"],
    "used_photos": [
      {"stop": "浅草寺", "description": "红色灯笼下拍的人像，光线正好"},
      {"stop": "伏见稻荷大社", "description": "一路的红色鸟居，拍到没有人的一瞬间"}
    ],
    "hashtags": ["#东京", "#京都", "#旅行", "#旅行vlog", "#自由行"],
    "note": "模板化生成，非外部 AI 撰写；从不编造未提供的地点、感受或照片描述。"
  }
}
```

`used_stops` / `used_reflections` / `used_photos` are the audit trail:
exactly which supplied names/strings actually made it into `text`.

## Piping in `travel-itinerary-planner`'s output

`trip.days` accepts the sibling skill's real output shape verbatim:
`data.days[].city`, `.stops[].name`, `.stops[].category`. If you have that
skill's JSON output, put its `data.days` array straight into
`trip.days` — no reshaping needed.

## Required vs optional input

| Field | Required? |
|---|---|
| `platform` | **required** |
| `trip.destinations`, `trip.total_days` | **required** |
| `trip.days` | optional — enables real stop name-dropping |
| `reflections` | optional — the user's own words, woven in verbatim |
| `photos` | optional — `{stop, description}` text, no image analysis |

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

Success is `ok:true` + exit `0`; every error is `ok:false` + exit `1`.

## Examples

| File | What it is |
|---|---|
| `examples/tokyo_kyoto_wechat.json` | Full trip (5 real stops via `days[]`, 2 reflections, 2 photos), `platform: wechat_moments`. |
| `examples/tokyo_kyoto_xiaohongshu.json` | The exact same trip/reflections/photos, `platform: xiaohongshu` — the side-by-side pair. |
| `examples/dali_reflections_photos_xiaohongshu.json` | A different trip emphasizing `reflections` + `photos` on `xiaohongshu`. |
| `examples/required_only_generic.json` | Only the required fields (`destinations` + `total_days`), `platform: generic`. |
| `examples/required_only_wechat.json` | Only the required fields, `platform: wechat_moments` — confirms no attraction is invented when `days[]` is absent. |

## GitHub repo naming suggestion

`finchip-travel-caption-writer-skill`
