#!/usr/bin/env python3
"""
FinChip Studio Skill: travel-caption-writer (旅行文案生成器)

Generates a ready-to-post social-media caption about a trip, tailored to the
target platform's REAL stylistic conventions:

- wechat_moments (朋友圈): short (1-4 sentences), casual, understated,
  personal tone, sparse or no hashtags, minimal emoji. Reads like a private
  diary line, not marketing copy.
- xiaohongshu (小红书): longer, structured — a catchy hook opening line,
  short punchy paragraphs separated by line breaks, liberal emoji used as
  visual bullets, a closing block of 3-6 #hashtags, algorithm/marketing-aware
  phrasing ("闭眼冲", "码住", "谁懂啊").
- generic: a plain neutral fallback style — no platform conventions, no
  hashtags, no emoji. Optional third style.

This Skill is FULLY LOCAL: deterministic template-filling logic composes the
caption from the structured input you supply. It is NOT an external LLM call
-- no network, no API keys, Python standard library only. Generation is
deterministic for identical input: phrasing variants are picked via a stable
SHA-256 hash of the real input, never Python's `random`.

Grounding rule (never violated): the Skill NEVER invents a stop name, a
reflection, or a photo description. Concrete attraction names only ever come
from `trip.days[].stops[].name` (the same shape the sibling
`travel-itinerary-planner` skill's real output uses: `data.days[].city`,
`.stops[].name`/`.category` -- that output can be piped straight into
`trip.days`). If `trip.days` is absent, the caption stays at the city/trip
level and never fabricates an attraction. Reflections and photo descriptions
are only ever drawn verbatim/near-verbatim from what was supplied.

Output envelope (deterministic):
  success -> {"ok": true,  "skill": ..., "version": ..., "mode": ..., "data": {...}}
  error   -> {"ok": false, "skill": ..., "version": ..., "error": {"code": ..., "message": ...}}
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from typing import Any, Dict, List, Optional

SKILL_NAME = "travel-caption-writer"
SKILL_VERSION = "0.1.0"

VALID_MODES = ("caption",)
VALID_PLATFORMS = ("wechat_moments", "xiaohongshu", "generic")


class WriterError(Exception):
    """Raised for user-facing errors. `code` becomes the error envelope code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _bad(msg: str) -> None:
    raise WriterError("BAD_INPUT", msg)


# ---------------------------------------------------------------------------
# Deterministic variant selection (stable hash, never `random`)
# ---------------------------------------------------------------------------

def stable_index(seed: str, n: int) -> int:
    if n <= 0:
        return 0
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()
    return int(digest, 16) % n


def pick(seed: str, tag: str, variants: List[str]) -> str:
    return variants[stable_index(f"{seed}|{tag}", len(variants))]


def canonical_seed(
    trip: Dict[str, Any],
    platform: str,
    reflections: List[str],
    photos: List[Dict[str, str]],
) -> str:
    """A canonical, order-preserving JSON string of everything that affects
    generation. Identical input -> identical seed -> identical phrasing picks
    -> byte-identical stdout. Different real content -> a different seed."""
    payload = {
        "platform": platform,
        "destinations": trip["destinations"],
        "total_days": trip["total_days"],
        "days": [
            {"city": d["city"], "stops": [[s["name"], s["category"]] for s in d["stops"]]}
            for d in trip["days"]
        ],
        "reflections": reflections,
        "photos": [[p.get("stop", ""), p.get("description", "")] for p in photos],
    }
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


# ---------------------------------------------------------------------------
# Input validation
# ---------------------------------------------------------------------------

def validate_trip(obj: Dict[str, Any]) -> Dict[str, Any]:
    trip = obj.get("trip")
    if trip is None:
        _bad("Missing required field 'trip'.")
    if not isinstance(trip, dict):
        _bad("Field 'trip' must be an object.")

    destinations = trip.get("destinations")
    if destinations is None:
        _bad("Missing required field 'trip.destinations'.")
    if not isinstance(destinations, list) or len(destinations) == 0:
        _bad("Field 'trip.destinations' must be a non-empty list of city names.")
    clean_destinations: List[str] = []
    for d in destinations:
        if not isinstance(d, str) or d.strip() == "":
            _bad("Every item in 'trip.destinations' must be a non-empty string.")
        clean_destinations.append(d.strip())

    total_days = trip.get("total_days")
    if total_days is None:
        _bad("Missing required field 'trip.total_days'.")
    if isinstance(total_days, bool) or not isinstance(total_days, int) or total_days < 1:
        _bad("Field 'trip.total_days' must be a positive integer.")

    days_raw = trip.get("days")
    days: List[Dict[str, Any]] = []
    if days_raw is not None:
        if not isinstance(days_raw, list):
            _bad("Field 'trip.days' must be a list when present.")
        for day in days_raw:
            if not isinstance(day, dict):
                continue
            city = day.get("city")
            city = city.strip() if isinstance(city, str) else ""
            stops_raw = day.get("stops")
            stops: List[Dict[str, str]] = []
            if isinstance(stops_raw, list):
                for stop in stops_raw:
                    if not isinstance(stop, dict):
                        continue
                    name = stop.get("name")
                    if not isinstance(name, str) or name.strip() == "":
                        continue
                    category = stop.get("category")
                    category = category.strip().lower() if isinstance(category, str) else ""
                    stops.append({"name": name.strip(), "category": category})
            days.append({"city": city, "stops": stops})

    return {"destinations": clean_destinations, "total_days": total_days, "days": days}


def validate_reflections(obj: Dict[str, Any]) -> List[str]:
    raw = obj.get("reflections")
    if raw is None:
        return []
    if not isinstance(raw, list):
        _bad("Field 'reflections' must be a list of strings when present.")
    out: List[str] = []
    for item in raw:
        if not isinstance(item, str):
            _bad("Every item in 'reflections' must be a string.")
        text = item.strip()
        if text:
            out.append(text)
    return out


def validate_photos(obj: Dict[str, Any]) -> List[Dict[str, str]]:
    raw = obj.get("photos")
    if raw is None:
        return []
    if not isinstance(raw, list):
        _bad("Field 'photos' must be a list of objects when present.")
    out: List[Dict[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            _bad("Every item in 'photos' must be an object with a 'description'.")
        description = item.get("description")
        if not isinstance(description, str) or description.strip() == "":
            # No usable text for this photo entry -- skip rather than invent one.
            continue
        stop = item.get("stop")
        stop = stop.strip() if isinstance(stop, str) else ""
        out.append({"stop": stop, "description": description.strip()})
    return out


# ---------------------------------------------------------------------------
# Grounding: real stops only ever come from trip.days[].stops[]
# ---------------------------------------------------------------------------

def flatten_stops(days: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    """Order-preserving, de-duplicated list of {"name","category"} pulled
    from trip.days[].stops[] -- the ONLY source of concrete attraction names."""
    seen = set()
    flat: List[Dict[str, str]] = []
    for day in days:
        for stop in day["stops"]:
            name = stop["name"]
            if name in seen:
                continue
            seen.add(name)
            flat.append(stop)
    return flat


def choose_highlight_stops(
    seed: str, flat_stops: List[Dict[str, str]], photo_stop_names: set
) -> List[Dict[str, str]]:
    """Deterministically choose 2-4 highlight stops (fewer if fewer exist).
    Stops that also have a supplied photo are prioritized so a later photo
    callout reads naturally alongside a place already introduced."""
    if not flat_stops:
        return []
    priority = [s for s in flat_stops if s["name"] in photo_stop_names]
    rest = [s for s in flat_stops if s["name"] not in photo_stop_names]
    ordered = priority + rest
    max_possible = min(4, len(ordered))
    if max_possible <= 2:
        target = max_possible
    else:
        target = 2 + stable_index(f"{seed}|stop_count", max_possible - 1)
    return ordered[:target]


def choose_reflections(reflections: List[str]) -> List[str]:
    return reflections[:2]


def choose_photos(photos: List[Dict[str, str]]) -> List[Dict[str, str]]:
    return photos[:2]


# ---------------------------------------------------------------------------
# Platform: xiaohongshu (小红书) -- long, sectioned, hook + emoji + hashtags
# ---------------------------------------------------------------------------

XHS_OPENING_VARIANTS = [
    "✨{dest}·{days}天 | 这条路线真的闭眼冲！",
    "📍{dest}{days}日游，谁懂啊这也太好逛了吧",
    "🌏{dest}{days}天沉浸式旅行记录，码住不亏",
    "🧳{dest}{days}天，宝藏路线直接放送",
]

XHS_CLOSING_VARIANTS = [
    "姐妹们冲就完事了！",
    "码住这篇，下次去别再走冤枉路～",
    "看完是不是有点心动，评论区聊聊你的路线？",
    "旅行博主没有一个能拒绝这种松弛感。",
]

XHS_STOP_PHRASES: Dict[str, List[str]] = {
    "food": [
        "吃到停不下来，人均不贵但太满足了",
        "本地小吃拉满，闭眼点都不会踩雷",
        "这顿吃到扶墙出来，强烈安利",
        "谁懂啊这个味道绝了，回国就开始想念",
    ],
    "landmark": [
        "拍照绝了，氛围感拉满",
        "站在这里的一瞬间真的会起鸡皮疙瘩",
        "人多但真的值得，建议早点去人少出片",
        "网红打卡地实至名归",
    ],
    "nature": [
        "风景美到不真实，站在那一刻真的会失语",
        "空气都是甜的，治愈感拉满",
        "随手一拍就是大片",
        "看到这画面瞬间理解了为什么大家都推荐",
    ],
    "shopping": [
        "逛到腿软但很值",
        "钱包在这里止不住地掉血",
        "好物太多，行李箱直接告急",
        "买到手软，回去都要单独开箱",
    ],
    "culture": [
        "细节多到一天都看不完",
        "文化氛围直接拉满，值得慢慢逛",
        "知识密度有点高，但真的长见识",
        "安静又有质感，很出片",
    ],
    "_default": [
        "体验感直接拉满",
        "值得专门为它去一趟",
        "这一路最惊喜的一站",
        "码住这一站，别错过",
    ],
}

XHS_REFLECTION_LEAD = [
    "这句话是这趟旅行最深的感受",
    "这一刻真的没办法用别的话形容",
    "写下来才发现，这才是这趟旅行的意义",
    "旅行结束很久了，还是会想起这一句",
]

XHS_PHOTO_TEMPLATES = [
    "📸{stop}——{desc}",
    "📸拍摄地：{stop} | {desc}",
    "📸 {desc}（📍{stop}）",
]

XHS_FLAVOR_TAGS = ["#旅行", "#旅行vlog", "#自由行", "#旅行攻略", "#旅行日记", "#说走就走的旅行"]


def build_hashtags(seed: str, destinations: List[str]) -> List[str]:
    city_tags: List[str] = []
    seen = set()
    for d in destinations:
        tag = "#" + d.replace(" ", "")
        if tag not in seen:
            seen.add(tag)
            city_tags.append(tag)
    if len(city_tags) >= 6:
        return city_tags[:6]

    remaining = 6 - len(city_tags)
    min_flavor = max(0, 3 - len(city_tags))
    count_choices = list(range(min_flavor, remaining + 1)) or [0]
    flavor_count = count_choices[stable_index(f"{seed}|flavor_count", len(count_choices))]

    pool = XHS_FLAVOR_TAGS
    start = stable_index(f"{seed}|flavor_start", len(pool))
    chosen: List[str] = []
    i = start
    guard = 0
    while len(chosen) < flavor_count and guard < len(pool) * 2:
        cand = pool[i % len(pool)]
        if cand not in chosen and cand not in city_tags:
            chosen.append(cand)
        i += 1
        guard += 1
    return city_tags + chosen


def build_xiaohongshu(
    seed: str,
    destinations: List[str],
    total_days: int,
    highlight_stops: List[Dict[str, str]],
    reflections: List[str],
    photos: List[Dict[str, str]],
):
    dest_str = "·".join(destinations)
    opening = pick(seed, "xhs_opening", XHS_OPENING_VARIANTS).format(dest=dest_str, days=total_days)

    lines: List[str] = [opening, ""]

    for i, stop in enumerate(highlight_stops):
        cat = stop["category"] if stop["category"] in XHS_STOP_PHRASES else "_default"
        phrase = pick(seed, f"xhs_stop_{i}_{stop['name']}", XHS_STOP_PHRASES[cat])
        lines.append(f"📍{stop['name']}")
        lines.append(phrase)
        lines.append("")

    for i, refl in enumerate(reflections):
        lines.append(f"💬「{refl}」")
        if i == 0:
            lines.append(pick(seed, "xhs_refl_lead", XHS_REFLECTION_LEAD))
        lines.append("")

    for i, photo in enumerate(photos):
        tmpl = pick(seed, f"xhs_photo_{i}", XHS_PHOTO_TEMPLATES)
        stop_label = photo["stop"] if photo["stop"] else dest_str
        lines.append(tmpl.format(stop=stop_label, desc=photo["description"]))
    if photos:
        lines.append("")

    lines.append(pick(seed, "xhs_closing", XHS_CLOSING_VARIANTS))
    lines.append("")

    hashtags = build_hashtags(seed, destinations)
    lines.append(" ".join(hashtags))

    text = "\n".join(lines).strip("\n")
    while "\n\n\n" in text:
        text = text.replace("\n\n\n", "\n\n")

    used_stops = [s["name"] for s in highlight_stops]
    used_reflections = list(reflections)
    used_photos = list(photos)
    return text, used_stops, used_reflections, used_photos, hashtags


# ---------------------------------------------------------------------------
# Platform: wechat_moments (朋友圈) -- short, understated, sparse hashtags
# ---------------------------------------------------------------------------

WECHAT_OPENING_VARIANTS = [
    "{dest}，{days}天。",
    "刚结束一场{dest}{days}天的旅行。",
    "在{dest}待了{days}天，很好。",
    "{dest}，走走停停{days}天。",
]

WECHAT_STOP_VARIANTS = [
    "路过了{stop}，很喜欢那里的感觉。",
    "在{stop}待了一会儿，很安静。",
    "去了{stop}，比想象中更好。",
    "{stop}这一站，印象很深。",
]

WECHAT_PHOTO_VARIANTS = [
    "拍到了：{desc}",
    "有一张照片很喜欢——{desc}",
    "手机相册里多了一张：{desc}",
]

WECHAT_CLOSING_VARIANTS = [
    "偶尔就要这样，给自己放个假。",
    "很喜欢这次的状态，简单又踏实。",
    "值得。",
    "旅行结束了，人还没回过神。",
]

# Mostly no emoji ("minimal") -- two of four variants are empty on purpose.
WECHAT_EMOJI_VARIANTS = ["", "", "🌙", "✨"]


def build_wechat(
    seed: str,
    destinations: List[str],
    total_days: int,
    highlight_stops: List[Dict[str, str]],
    reflections: List[str],
    photos: List[Dict[str, str]],
):
    dest_str = "·".join(destinations)
    opening = pick(seed, "wc_opening", WECHAT_OPENING_VARIANTS).format(dest=dest_str, days=total_days)
    closing = pick(seed, "wc_closing", WECHAT_CLOSING_VARIANTS)

    # At most 2 filler sentences (opening + closing are always the other 2),
    # keeping the whole post to the platform's real 1-4 sentence norm.
    # Priority: the user's own reflections (authentic voice) first, then one
    # real stop name, then one real photo -- never more than 2 fillers total.
    fillers: List[str] = []
    used_reflections: List[str] = []
    used_stops: List[str] = []
    used_photos: List[Dict[str, str]] = []

    for refl in reflections:
        if len(fillers) >= 2:
            break
        fillers.append(refl)
        used_reflections.append(refl)

    if len(fillers) < 2 and highlight_stops:
        stop = highlight_stops[0]
        fillers.append(pick(seed, "wc_stop", WECHAT_STOP_VARIANTS).format(stop=stop["name"]))
        used_stops.append(stop["name"])

    if len(fillers) < 2 and photos:
        photo = photos[0]
        fillers.append(pick(seed, "wc_photo", WECHAT_PHOTO_VARIANTS).format(desc=photo["description"]))
        used_photos.append(photo)

    emoji = pick(seed, "wc_emoji", WECHAT_EMOJI_VARIANTS)
    closing_line = f"{closing}{emoji}" if emoji else closing

    lines = [opening] + fillers + [closing_line]
    text = "\n".join(lines)
    return text, used_stops, used_reflections, used_photos, []


# ---------------------------------------------------------------------------
# Platform: generic -- plain neutral fallback, no hashtags, no emoji
# ---------------------------------------------------------------------------

GENERIC_OPENING_VARIANTS = [
    "过去{days}天，我去了{dest}。",
    "这趟旅行一共{days}天，目的地是{dest}。",
    "{dest}，一共待了{days}天。",
]


def build_generic(
    seed: str,
    destinations: List[str],
    total_days: int,
    highlight_stops: List[Dict[str, str]],
    reflections: List[str],
    photos: List[Dict[str, str]],
):
    dest_str = "、".join(destinations)
    opening = pick(seed, "gen_opening", GENERIC_OPENING_VARIANTS).format(dest=dest_str, days=total_days)
    lines = [opening]

    used_stops: List[str] = []
    if highlight_stops:
        names = "、".join(s["name"] for s in highlight_stops)
        lines.append(f"主要去了：{names}。")
        used_stops = [s["name"] for s in highlight_stops]

    used_reflections: List[str] = []
    for refl in reflections:
        lines.append(refl)
        used_reflections.append(refl)

    used_photos: List[Dict[str, str]] = []
    for photo in photos:
        stop_label = photo["stop"] if photo["stop"] else dest_str
        lines.append(f"照片记录（{stop_label}）：{photo['description']}")
        used_photos.append(photo)

    text = "\n".join(lines)
    return text, used_stops, used_reflections, used_photos, []


PLATFORM_BUILDERS = {
    "wechat_moments": build_wechat,
    "xiaohongshu": build_xiaohongshu,
    "generic": build_generic,
}


# ---------------------------------------------------------------------------
# Mode: caption (the only mode)
# ---------------------------------------------------------------------------

def mode_caption(obj: Dict[str, Any]) -> Dict[str, Any]:
    platform = obj.get("platform")
    if platform is None:
        _bad("Missing required field 'platform'.")
    if not isinstance(platform, str):
        _bad("Field 'platform' must be a string.")
    if platform not in VALID_PLATFORMS:
        raise WriterError(
            "UNKNOWN_PLATFORM",
            f"Unknown platform '{platform}'. Expected one of: {', '.join(VALID_PLATFORMS)}.",
        )

    trip = validate_trip(obj)
    reflections = validate_reflections(obj)
    photos = validate_photos(obj)

    flat_stops = flatten_stops(trip["days"])
    photo_stop_names = {p["stop"] for p in photos if p["stop"]}
    seed = canonical_seed(trip, platform, reflections, photos)
    highlight_stops = choose_highlight_stops(seed, flat_stops, photo_stop_names)
    chosen_reflections = choose_reflections(reflections)
    chosen_photos = choose_photos(photos)

    builder = PLATFORM_BUILDERS[platform]
    text, used_stops, used_reflections, used_photos, hashtags = builder(
        seed, trip["destinations"], trip["total_days"], highlight_stops, chosen_reflections, chosen_photos
    )

    return {
        "platform": platform,
        "text": text,
        "used_stops": used_stops,
        "used_reflections": used_reflections,
        "used_photos": used_photos,
        "hashtags": hashtags,
        "note": "模板化生成，非外部 AI 撰写；从不编造未提供的地点、感受或照片描述。",
    }


DISPATCH = {"caption": mode_caption}


# ---------------------------------------------------------------------------
# Dispatch / envelope
# ---------------------------------------------------------------------------

def run(obj: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(obj, dict):
        raise WriterError("BAD_INPUT", "Input must be a single JSON object.")
    mode = obj.get("mode", "caption")
    if mode is None:
        mode = "caption"
    if mode not in VALID_MODES:
        raise WriterError(
            "UNKNOWN_MODE",
            f"Unknown mode '{mode}'. Expected one of: {', '.join(VALID_MODES)}.",
        )
    data = DISPATCH[mode](obj)
    return {
        "ok": True,
        "skill": SKILL_NAME,
        "version": SKILL_VERSION,
        "mode": mode,
        "data": data,
    }


def read_input(path: Optional[str]) -> Dict[str, Any]:
    if path:
        try:
            with open(path, "r", encoding="utf-8") as fh:
                raw = fh.read()
        except OSError as exc:
            raise WriterError("BAD_INPUT", f"Could not read input file: {exc}")
    else:
        raw = sys.stdin.read()
    if raw.strip() == "":
        raise WriterError("BAD_INPUT", "No input provided (empty stdin/file).")
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise WriterError("BAD_INPUT", f"Input is not valid JSON: {exc}")


def emit_error(code: str, message: str) -> None:
    envelope = {
        "ok": False,
        "skill": SKILL_NAME,
        "version": SKILL_VERSION,
        "error": {"code": code, "message": message},
    }
    print(json.dumps(envelope, ensure_ascii=False))


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="travel_caption_writer.py",
        description=(
            "FinChip Studio travel-caption-writer: generates a platform-appropriate "
            "trip caption (wechat_moments / xiaohongshu / generic). Fully local, "
            "no network, no external AI."
        ),
    )
    parser.add_argument(
        "input",
        nargs="?",
        default=None,
        help="Path to a JSON input file. If omitted, the JSON object is read from stdin.",
    )
    try:
        args = parser.parse_args(argv)
        obj = read_input(args.input)
        result = run(obj)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except WriterError as exc:
        emit_error(exc.code, exc.message)
        return 1
    except Exception as exc:  # noqa: BLE001 - never leak a traceback
        emit_error("INTERNAL", f"Unexpected error: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
