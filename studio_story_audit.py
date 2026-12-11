"""Local, evidence-linked comparisons of comparable video analytics exports."""
import csv
import io
import json
import re
from datetime import date
from statistics import median
from typing import Literal

from pydantic import Field, TypeAdapter, ValidationError, model_validator

import ollama_inference
import production
import studio
from studio_documents import Document


class Segment(Document):
    start: float = Field(ge=0, le=14400)
    end: float = Field(ge=0, le=14400)
    text: str = Field(min_length=1, max_length=1200)


class Video(Document):
    id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
    title: str = Field(default="", max_length=240)
    platform: str = Field(min_length=1, max_length=60)
    channel: str = Field(min_length=1, max_length=100)
    topic: str = Field(min_length=1, max_length=100)
    format: str = Field(min_length=1, max_length=60)
    published: date
    days_observed: int = Field(ge=1, le=730)
    seconds: float = Field(gt=0, le=14400)
    views: int | None = Field(default=None, ge=0, le=10**12)
    likes: int | None = Field(default=None, ge=0, le=10**12)
    comments: int | None = Field(default=None, ge=0, le=10**12)
    shares: int | None = Field(default=None, ge=0, le=10**12)
    saves: int | None = Field(default=None, ge=0, le=10**12)
    watch_minutes: float | None = Field(default=None, ge=0, le=10**14)
    average_seconds: float | None = Field(default=None, ge=0, le=14400)
    completion: float | None = Field(default=None, ge=0, le=1)
    transcript: str = Field(default="", max_length=12000)
    segments: list[Segment] = Field(default_factory=list, max_length=240)

    @model_validator(mode="after")
    def ranges(self):
        if self.published.toordinal() + self.days_observed > date.today().toordinal():
            raise ValueError("The observation period extends into the future")
        if not all(getattr(self, key).strip() for key in ("platform", "channel", "topic", "format")):
            raise ValueError("Fill in platform, channel, topic and format")
        previous = 0
        for row in self.segments:
            if not previous <= row.start < row.end <= self.seconds + .001:
                raise ValueError("Transcript segments must be ordered and within the video")
            previous = row.end
        return self


Metric = Literal["views", "likes_per_view", "average_seconds", "completion"]
COLUMNS = set(Video.model_fields) - {"segments"}
TEXT_COLUMNS = {"id", "title", "platform", "channel", "topic", "format", "published", "transcript"}
METRICS = ("views", "likes", "comments", "shares", "saves", "watch_minutes", "average_seconds", "completion")
VIDEOS = TypeAdapter(list[Video])


class AuditInput(Document):
    encoding: Literal["csv", "json"]
    dataset: str = Field(min_length=1, max_length=500000)
    provenance: Literal["authorized", "synthetic"]
    source_label: str = Field(min_length=1, max_length=200)
    channel: str = Field(default="", max_length=100)
    platform: str = Field(default="", max_length=60)
    topic: str = Field(default="", max_length=100)
    format: str = Field(default="", max_length=60)
    before: date | None = None
    after: date | None = None
    observation_days: int | None = Field(default=None, ge=1, le=730)
    length_min: float | None = Field(default=None, ge=0, le=14400)
    length_max: float | None = Field(default=None, gt=0, le=14400)
    metric: Metric = "views"
    cohort_size: int = Field(default=3, ge=2, le=30)

    @model_validator(mode="after")
    def ordered(self):
        if (not self.source_label.strip() or (self.before and self.after and self.before < self.after)
                or (self.length_min is not None and self.length_max is not None and self.length_min > self.length_max)):
            raise ValueError("Check the range and identify the export source")
        return self


class Edit(Document):
    revision: int = Field(ge=1)
    video_id: str = Field(min_length=1, max_length=80)
    text: str = Field(default="", max_length=12000)
    local_ai: bool = False


def parse(value):
    try:
        if value.encoding == "json":
            rows = json.loads(value.dataset)
        else:
            reader = csv.DictReader(io.StringIO(value.dataset.lstrip("\ufeff")), strict=True)
            headers = [column.strip().lower() for column in (reader.fieldnames or [])]
            if not headers or len(set(headers)) != len(headers) or set(headers) - COLUMNS:
                raise ValueError("Use the documented unique CSV headers and place timed transcripts in JSON.")
            reader.fieldnames = headers
            rows = []
            for row in reader:
                if None in row:
                    raise ValueError(f"CSV row {reader.line_num} has extra values.")
                rows.append({k: (v or "").strip() for k, v in row.items() if v or k in TEXT_COLUMNS})
        if not isinstance(rows, list) or not 4 <= len(rows) <= 250:
            raise ValueError("Import 4–250 video rows.")
        parsed = VIDEOS.validate_python(rows)
    except (json.JSONDecodeError, csv.Error) as error:
        raise ValueError(f"Check the {value.encoding.upper()} syntax: {error}") from None
    except ValidationError as error:
        issues = [f'Row {row["loc"][0]+1}, {".".join(map(str, row["loc"][1:]))}: {row["msg"]}'
                  for row in error.errors(include_input=False)[:8]]
        raise ValueError(" ".join(issues)) from None
    ids = [row.id.casefold() for row in parsed]
    if len(set(ids)) != len(ids):
        raise ValueError("Video IDs must be unique within the imported dataset.")
    return parsed


def score(row, metric):
    if metric == "likes_per_view":
        return row.likes / row.views if row.views and row.likes is not None else None
    return getattr(row, metric)


def opening(row):
    for segment in row.segments:
        if segment.start <= 10:
            return {"video": row.id, "text": segment.text[:260], "at": segment.start}
    if row.transcript.strip():
        first = re.split(r"(?<=[.!?])\s|\n", row.transcript.strip(), maxsplit=1)[0]
        return {"video": row.id, "text": first[:260], "at": None}
    return None


def cohort(rows, metric):
    evidence = [item for row in rows if (item := opening(row))]
    values = [score(row, metric) for row in rows]
    return {"videos": [{"id": row.id, "title": row.title, "seconds": row.seconds, "published": str(row.published),
                        "value": score(row, metric), "views": row.views, "likes": row.likes}
                       for row in rows],
            "summary": {"minimum": min(values), "median": median(values), "maximum": max(values), "n": len(values)},
            "opening_evidence": evidence, "transcript_coverage": len(evidence),
            "question_openings": sum("?" in item["text"] for item in evidence)}


def analyze(value):
    rows = parse(value)
    criteria = ("platform", "channel", "topic", "format")
    matched = [row for row in rows
               if all(not getattr(value, key).strip() or getattr(row, key).strip().casefold() == getattr(value, key).strip().casefold() for key in criteria)
               and (value.observation_days is None or row.days_observed == value.observation_days)
               and (value.after is None or row.published >= value.after)
               and (value.before is None or row.published <= value.before)
               and (value.length_min is None or row.seconds >= value.length_min)
               and (value.length_max is None or row.seconds <= value.length_max)]
    groups = {tuple(getattr(row, key).strip().casefold() for key in criteria) + (row.days_observed,) for row in matched}
    if len(groups) != 1:
        raise ValueError("Filter to one platform, channel, topic, format and observation window before comparing rows.")
    ranked = sorted((row for row in matched if score(row, value.metric) is not None),
                    key=lambda row: (score(row, value.metric), row.id))
    count = min(value.cohort_size, len(ranked) // 2)
    if count < 2 or score(ranked[count-1], value.metric) >= score(ranked[-count], value.metric):
        raise ValueError("Choose a metric with at least two distinct comparable rows in each cohort.")
    lower, higher = cohort(ranked[:count], value.metric), cohort(ranked[-count:][::-1], value.metric)
    return {
        "provenance": value.provenance, "source": value.source_label, "metric": value.metric,
        "group": dict(zip((*criteria, "days_observed"), next(iter(groups)))),
        "imported": len(rows), "matched": len(matched), "ranked": len(ranked),
        "excluded_by_filter": len(rows)-len(matched), "middle": len(ranked)-2*count,
        "missing_rank_metric": len(matched)-len(ranked),
        "missing": {field: sum(getattr(row, field) is None for row in matched) for field in METRICS},
        "lower": lower, "higher": higher,
        "limitations": ["This cohort comparison describes associations. Promotion, distribution, audience and other unobserved factors may explain the difference.",
                        "An opening excerpt can reveal a pattern to test. Without measured retention it does not establish when viewers left.",
                        "Untimed transcripts identify wording only."],
        "videos": [row.model_dump(mode="json") for row in matched],
    }


def path(project):
    target = production.local_file(studio.existing(project), "story-audit-v101.json")
    if target.resolve() != target:
        raise ValueError("Linked audit data is unavailable")
    return target


def state(project):
    return production.read(path(project), {"revision": 0, "report": None, "edits": []})


def rewrite(project, data, body):
    item = next((row for row in data["report"]["videos"] if row["id"] == body.video_id), None)
    if not item:
        raise ValueError("Choose a video from the current audit.")
    original = item["transcript"] or "\n".join(segment["text"] for segment in item["segments"])
    if not original.strip():
        raise ValueError("Provide a transcript for this video before rewriting.")
    if not body.local_ai:
        if not body.text.strip():
            raise ValueError("Enter an edited script.")
        return {"video_id": body.video_id, "original": original, "text": body.text.strip(), "source": "editor"}
    evidence = [{"cohort": label, "examples": data["report"][label]["opening_evidence"][:4]} for label in ("higher", "lower")]
    config = ollama_inference.settings()
    result = ollama_inference.chat(
        config.writing_model, "refinement",
        "Rewrite the supplied script for clarity and a readable opening. Preserve facts and names. A comparison suggests ideas only. "
        "Do not claim a measured improvement or copy other creators' wording. Return the revised script only.\nEvidence: "
        + json.dumps(evidence, ensure_ascii=False) + "\nOriginal script:\n" + original,
        config=config, project=project,
    )
    return {"video_id": body.video_id, "original": original, "text": result["text"], "source": result["model"],
            "metrics": result["metrics"]}
