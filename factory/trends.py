"""Platform trend discovery with explicit source provenance and no unofficial scraping.

YouTube uses the public Data API when a key is configured. TikTok trends are
accepted through a user-reviewed Creative Center import; the Research API is
not assumed to be available to ordinary commercial applications.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import re
from typing import Any, Callable

import requests

YOUTUBE_API = "https://www.googleapis.com/youtube/v3"


def _number(value: Any) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def score_candidate(item: dict, now: datetime | None = None) -> float:
    """Return a transparent 0-100 opportunity score; missing signals stay neutral."""
    now = now or datetime.now(timezone.utc)
    published = item.get("published")
    age_hours = 72.0
    if published:
        try:
            dt = datetime.fromisoformat(str(published).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            age_hours = max(0.0, (now - dt.astimezone(timezone.utc)).total_seconds() / 3600)
        except (TypeError, ValueError):
            pass
    freshness = max(0.0, 25.0 * (1.0 - min(age_hours, 168.0) / 168.0))
    views = _number(item.get("views"))
    likes = _number(item.get("likes"))
    comments = _number(item.get("comments"))
    age_days = max(age_hours / 24.0, 0.25)
    velocity = min(25.0, (views / age_days) / 10000.0 * 5.0) if views else 0.0
    engagement = min(20.0, ((likes + comments * 2) / max(views, 1)) * 500.0) if views else 0.0
    relevance = 15.0 if item.get("niche") else 7.5
    source_quality = 15.0 if item.get("platform") in {"youtube", "tiktok"} else 10.0
    return round(min(100.0, freshness + velocity + engagement + relevance + source_quality), 2)


def normalize_tiktok_import(rows: Any, market: str = "DE") -> list[dict]:
    """Validate manually exported/entered Creative Center trend rows."""
    if not isinstance(rows, list) or len(rows) > 100:
        raise ValueError("Provide a list of at most 100 TikTok trend rows.")
    market = (market or "DE").upper()
    if not re.fullmatch(r"[A-Z]{2}", market):
        raise ValueError("market must be a two-letter country code.")
    result = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Each TikTok trend row must be an object.")
        title = str(row.get("hashtag") or row.get("title") or "").strip().lstrip("#")
        if not title or len(title) > 120:
            raise ValueError("Each row needs a hashtag/title of 1-120 characters.")
        posts = _number(row.get("posts"))
        views = _number(row.get("views"))
        result.append({
            "title": "#" + title, "link": "https://ads.tiktok.com/creative/creativeCenter/trends",
            "summary": f"TikTok Creative Center import · {posts:,} posts · {views:,} views · market {market}",
            "source": "tiktok_creative_center", "platform": "tiktok", "market": market,
            "niche": str(row.get("niche") or "general")[:80],
            "published": datetime.now(timezone.utc).isoformat(),
            "views": views, "likes": 0, "comments": 0, "posts": posts,
        })
    for item in result:
        item["score"] = score_candidate(item)
    return sorted(result, key=lambda x: x["score"], reverse=True)


class PlatformTrendDiscovery:
    def __init__(self, timeout: tuple[int, int] = (5, 15),
                 get: Callable = requests.get):
        self.timeout = timeout
        self.get = get

    def youtube(self, api_key: str, market: str, niches: list[str],
                max_niches: int = 3) -> list[dict]:
        """Discover recently published niche videos and enrich them with public stats.

        Search.list costs quota, so the default caps the scan at three niches.
        It is a discovery sample, not a claim to expose YouTube's private Trends tab.
        """
        if not api_key:
            return []
        market = (market or "DE").upper()
        if not re.fullmatch(r"[A-Z]{2}", market):
            raise ValueError("market must be a two-letter country code.")
        after = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat(
            timespec="seconds").replace("+00:00", "Z")
        found: dict[str, dict] = {}
        for niche in [str(n).strip() for n in niches if str(n).strip()][:max_niches]:
            try:
                response = self.get(
                    YOUTUBE_API + "/search",
                    params={"part": "snippet", "type": "video", "order": "date",
                            "publishedAfter": after, "q": niche, "regionCode": market,
                            "maxResults": 5, "key": api_key},
                    timeout=self.timeout,
                )
                response.raise_for_status()
                for row in response.json().get("items", []):
                    video_id = (row.get("id") or {}).get("videoId")
                    snippet = row.get("snippet") or {}
                    if not video_id:
                        continue
                    found[video_id] = {
                        "title": str(snippet.get("title") or "")[:250],
                        "link": "https://www.youtube.com/watch?v=" + video_id,
                        "summary": str(snippet.get("description") or "")[:900],
                        "source": "youtube_data_api", "platform": "youtube",
                        "market": market, "niche": niche,
                        "published": snippet.get("publishedAt", ""),
                        "views": 0, "likes": 0, "comments": 0,
                    }
            except Exception:
                # One niche/API failure must not discard the remaining sources.
                continue
        ids = list(found)
        for start in range(0, len(ids), 50):
            batch = ids[start:start + 50]
            try:
                response = self.get(
                    YOUTUBE_API + "/videos",
                    params={"part": "statistics", "id": ",".join(batch), "key": api_key},
                    timeout=self.timeout,
                )
                response.raise_for_status()
                for row in response.json().get("items", []):
                    item = found.get(row.get("id"))
                    if item is None:
                        continue
                    stats = row.get("statistics") or {}
                    item["views"] = _number(stats.get("viewCount"))
                    item["likes"] = _number(stats.get("likeCount"))
                    item["comments"] = _number(stats.get("commentCount"))
            except Exception:
                continue
        for item in found.values():
            item["score"] = score_candidate(item)
        return sorted(found.values(), key=lambda x: x["score"], reverse=True)
