"""Creative ideas grounded in observed, timestamped engagement evidence."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from code.temporal_filter import TemporalEvidence


class CreativeAnalyzer:
    """Suggest a video-opening test only when segment evidence is traceable and cleared."""

    def analyze(self, evidence: TemporalEvidence, request: Any | None = None) -> tuple[dict[str, Any], ...]:
        ads = {row["ad_id"]: row for row in evidence.ads}
        deliveries = {row["delivery_id"]: row for row in evidence.deliveries}
        limits = self._latest_limits(getattr(evidence, "ad_limits", ()))
        question = str(getattr(request, "question", "")).lower()
        # This analyzer only proposes video-opening edits. A wording/copy request
        # needs a text proposal grounded in approved copy, which it cannot derive.
        if re.search(
            r"\b(?:suggest|propose|recommend)\b.{0,50}\b(?:wording|copy|caption)\b"
            r"|\b(?:change|revise|rewrite|edit)\b.{0,35}\b(?:wording|copy|caption)\b",
            question,
        ):
            return ()
        candidates = []
        for segment in getattr(evidence, "video_segments", ()):
            delivery = deliveries.get(segment["delivery_id"])
            ad = ads.get(delivery["ad_id"]) if delivery else None
            if not ad or not str(ad.get("media_path", "")).lower().endswith((".mp4", ".mov", ".m4v")):
                continue
            active = limits.get((delivery.get("scope_id"), delivery.get("ad_id")))
            if active and self._conflicts_with_video_edit(active.get("reason", ""), segment):
                continue
            starts, clicks = segment["playbacks_at_start"], segment["cta_clicks"]
            if starts is None or clicks is None or starts <= 0:
                continue
            candidates.append((Decimal(clicks) / Decimal(starts), segment, ad))
        if not candidates:
            return ()
        # A single high-engagement segment is an idea to test, not proof of outcome lift.
        _, segment, ad = sorted(candidates, key=lambda item: (-item[0], item[1]["segment_report_id"]))[0]
        start = self._timestamp(segment["segment_start_ms"])
        end = self._timestamp(segment["segment_end_ms"])
        return ({
            "ad_variant_id": ad["ad_id"],
            "element": "video opening",
            "reference": f"{start}–{end}",
            "proposed_change": f"Test opening with the scene from {start}–{end}; keep the remaining video, copy, offer, audience, and placement fixed.",
            "reason": (f"This segment recorded {segment['cta_clicks']} CTA clicks from "
                       f"{segment['playbacks_at_start']} playbacks at segment start. That is engagement evidence only; "
                       "compare completed campaign outcomes and the secondary metric before reallocating spend."),
            "source_id": segment["segment_report_id"],
        },)

    @classmethod
    def restriction_citations(cls, evidence: TemporalEvidence) -> tuple[str, ...]:
        """Latest cutoff-valid creative restrictions applicable to video evidence."""
        latest = cls._latest_limits(getattr(evidence, "ad_limits", ()))
        deliveries = {row["delivery_id"]: row for row in evidence.deliveries}
        applicable = set()
        for segment in getattr(evidence, "video_segments", ()):
            delivery = deliveries.get(segment["delivery_id"])
            if not delivery:
                continue
            limit = latest.get((delivery.get("scope_id"), delivery.get("ad_id")))
            if limit and cls._is_creative_restriction(str(limit.get("reason") or "")):
                applicable.add(str(limit["limit_id"]))
        return tuple(sorted(applicable))

    @staticmethod
    def _latest_limits(rows: Any) -> dict[tuple[str, str], dict[str, Any]]:
        latest: dict[tuple[str, str], dict[str, Any]] = {}
        for row in rows:
            key = (str(row["scope_id"]), str(row["ad_id"]))
            ordering = (str(row.get("effective_on", "")), str(row.get("reported_on", "")), str(row.get("limit_id", "")))
            previous = latest.get(key)
            previous_ordering = ((str(previous.get("effective_on", "")), str(previous.get("reported_on", "")), str(previous.get("limit_id", ""))) if previous else None)
            if previous is None or ordering > previous_ordering:
                latest[key] = dict(row)
        return latest

    @staticmethod
    def _is_creative_restriction(reason: str) -> bool:
        text = reason.lower()
        return any(token in text for token in (
            "caption-only", "caption only", "no attached image", "no video",
            "text-only", "text only", "motion inventory", "video slot",
            "show the ", "must show", "must stay", "keep the ",
            "only approved", "only cleared", "only for", "requires the",
            "requires ", "asset", "creative", "caption", "wording",
        ))

    @classmethod
    def _conflicts_with_video_edit(cls, reason: str, segment: dict[str, Any]) -> bool:
        text = reason.lower()
        if any(token in text for token in (
            "caption-only", "caption only", "no attached image", "no video",
            "motion inventory is paused", "temporary text placement",
            "text-only", "text only", "graphic-only", "image-only",
            "still image", "static image", "accepts exactly one image",
            "exactly one image", "no motion", "video is not allowed",
            "video is not permitted", "does not allow video",
        )):
            return True
        duration = re.search(r"(?:maximum|max)\s+(\d+(?:\.\d+)?)\s*[- ]?second video slot", text)
        if duration and int(segment["segment_end_ms"]) > int(float(duration.group(1)) * 1000):
            return True
        # The output proposes moving an observed segment into the opening. If a
        # signed clearance requires a particular visual to appear, this data has
        # no verified frame description to prove the proposed segment complies.
        if any(token in text for token in (
            "must show", "must visibly show", "show a working", "show the ",
            "only approved presentation", "only cleared render", "requires the",
            "requires a ", "keep the visible", "opening second", "first second",
            "played portion must", "keep both", "only if viewers can see",
            "needs the ", "must be visible", "must stay visible",
        )):
            return True
        visual_requirement = any(token in text for token in (
            "visible", "visibly", "on screen", "footage", "shot", "scene",
            "render", "frame", "playback window", "opening", "wrapper",
            "title card", "selector", "dialog", "schedule", "message",
            "image", "show",
        ))
        mandatory_language = any(token in text for token in (
            "must ", "requires ", "require ", "needs ", "only approved",
            "only cleared", "cleared only", "placement requires",
            "reserved for", "reserve only", "cannot be used", "cannot substitute",
        ))
        return visual_requirement and mandatory_language

    @staticmethod
    def _timestamp(milliseconds: int) -> str:
        seconds, millis = divmod(milliseconds, 1000)
        minutes, seconds = divmod(seconds, 60)
        return f"{minutes:02d}:{seconds:02d}" + (f".{millis // 100}" if millis else "")
