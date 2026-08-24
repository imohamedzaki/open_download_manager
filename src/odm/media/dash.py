from __future__ import annotations

from dataclasses import dataclass, field
import math
import re
import xml.etree.ElementTree as ET
from urllib.parse import urljoin

from .models import MediaTrack, MediaVariant


class DASHParseError(ValueError):
    pass


class DASHProtectedError(DASHParseError):
    pass


@dataclass(slots=True)
class DASHRepresentation:
    id: str
    kind: str
    label: str
    bandwidth: int
    width: int = 0
    height: int = 0
    codecs: str = ""
    mime_type: str = ""
    base_url: str = ""
    init_url: str = ""
    segment_urls: list[str] = field(default_factory=list)
    language: str = ""


def is_dash(text: str, url: str = "") -> bool:
    sample = text.lstrip()[:500].lower()
    return "<mpd" in sample or url.lower().split("?", 1)[0].endswith(".mpd")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _children(node, name):
    return [child for child in list(node) if _local(child.tag) == name]


def _child(node, name):
    for child in list(node):
        if _local(child.tag) == name:
            return child
    return None


def _duration_seconds(value: str | None) -> float | None:
    if not value:
        return None
    match = re.fullmatch(
        r"P(?:(?P<days>[0-9.]+)D)?(?:T(?:(?P<hours>[0-9.]+)H)?(?:(?P<minutes>[0-9.]+)M)?(?:(?P<seconds>[0-9.]+)S)?)?",
        value,
    )
    if not match:
        return None
    days = float(match.group("days") or 0)
    hours = float(match.group("hours") or 0)
    minutes = float(match.group("minutes") or 0)
    seconds = float(match.group("seconds") or 0)
    return days * 86400 + hours * 3600 + minutes * 60 + seconds


def _base(parent_url: str, node) -> str:
    base_node = _child(node, "BaseURL")
    if base_node is not None and (base_node.text or "").strip():
        return urljoin(parent_url, (base_node.text or "").strip())
    return parent_url


def _template_value(template: str, *, rep_id: str, bandwidth: int, number: int | None = None, time: int | None = None) -> str:
    result = template.replace("$RepresentationID$", rep_id).replace("$Bandwidth$", str(bandwidth))

    def replace_number(match):
        fmt = match.group(1)
        value = number if number is not None else 0
        if fmt:
            width = int(fmt[2:-1])
            return f"{value:0{width}d}"
        return str(value)

    result = re.sub(r"\$Number(%0\d+d)?\$", replace_number, result)
    result = result.replace("$Time$", str(time if time is not None else 0))
    return result.replace("$$", "$")


def _segment_template(adaptation, representation):
    rep_template = _child(representation, "SegmentTemplate")
    adap_template = _child(adaptation, "SegmentTemplate")
    selected = rep_template or adap_template
    if selected is None:
        return None, None

    attrs = dict(adap_template.attrib) if adap_template is not None else {}
    if rep_template is not None:
        attrs.update(rep_template.attrib)

    timeline = _child(rep_template, "SegmentTimeline") if rep_template is not None else None
    if timeline is None and adap_template is not None:
        timeline = _child(adap_template, "SegmentTimeline")
    return attrs, timeline


def _timeline_points(timeline, max_segments=100000):
    points = []
    current = 0
    for s in _children(timeline, "S"):
        d = int(s.attrib.get("d", "0") or 0)
        if d <= 0:
            continue
        if "t" in s.attrib:
            current = int(s.attrib["t"])
        repeat = int(s.attrib.get("r", "0") or 0)
        if repeat < 0:
            raise DASHParseError("Open-ended DASH SegmentTimeline repeats are not supported in Phase 8.")
        for _ in range(repeat + 1):
            points.append(current)
            current += d
            if len(points) >= max_segments:
                raise DASHParseError("DASH manifest contains too many segments.")
    return points


def parse_mpd(text: str, manifest_url: str) -> tuple[list[DASHRepresentation], float | None]:
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise DASHParseError(f"Invalid DASH MPD XML: {exc}") from exc

    if _local(root.tag) != "MPD":
        raise DASHParseError("XML document is not a DASH MPD.")

    for node in root.iter():
        if _local(node.tag) == "ContentProtection":
            raise DASHProtectedError(
                "This DASH manifest declares ContentProtection. Protected/DRM media is not supported."
            )

    if root.attrib.get("type", "static").lower() == "dynamic":
        raise DASHParseError("Live/dynamic DASH MPDs are not supported in Phase 8.")

    mpd_duration = _duration_seconds(root.attrib.get("mediaPresentationDuration"))
    root_base = _base(manifest_url, root)
    representations: list[DASHRepresentation] = []

    periods = _children(root, "Period")
    if not periods:
        raise DASHParseError("DASH MPD contains no Period.")

    period = periods[0]
    period_base = _base(root_base, period)
    period_duration = _duration_seconds(period.attrib.get("duration")) or mpd_duration

    for adaptation in _children(period, "AdaptationSet"):
        adaptation_base = _base(period_base, adaptation)
        content_type = adaptation.attrib.get("contentType", "").lower()
        mime_type = adaptation.attrib.get("mimeType", "")
        language = adaptation.attrib.get("lang", "")
        if not content_type:
            if mime_type.startswith("video/"):
                content_type = "video"
            elif mime_type.startswith("audio/"):
                content_type = "audio"

        for rep in _children(adaptation, "Representation"):
            rep_id = rep.attrib.get("id", str(len(representations)))
            rep_mime = rep.attrib.get("mimeType", mime_type)
            kind = content_type
            if not kind:
                if rep_mime.startswith("video/"):
                    kind = "video"
                elif rep_mime.startswith("audio/"):
                    kind = "audio"
                else:
                    continue

            rep_base = _base(adaptation_base, rep)
            bandwidth = int(rep.attrib.get("bandwidth", adaptation.attrib.get("bandwidth", "0")) or 0)
            width = int(rep.attrib.get("width", adaptation.attrib.get("width", "0")) or 0)
            height = int(rep.attrib.get("height", adaptation.attrib.get("height", "0")) or 0)
            codecs = rep.attrib.get("codecs", adaptation.attrib.get("codecs", ""))

            template, timeline = _segment_template(adaptation, rep)
            init_url = ""
            segment_urls: list[str] = []

            if template:
                media = template.get("media", "")
                initialization = template.get("initialization", "")
                timescale = int(template.get("timescale", "1") or 1)
                start_number = int(template.get("startNumber", "1") or 1)

                if initialization:
                    init_url = urljoin(
                        rep_base,
                        _template_value(
                            initialization,
                            rep_id=rep_id,
                            bandwidth=bandwidth,
                            number=start_number,
                        ),
                    )

                if media:
                    if timeline is not None:
                        points = _timeline_points(timeline)
                        for index, point in enumerate(points):
                            segment_urls.append(
                                urljoin(
                                    rep_base,
                                    _template_value(
                                        media,
                                        rep_id=rep_id,
                                        bandwidth=bandwidth,
                                        number=start_number + index,
                                        time=point,
                                    ),
                                )
                            )
                    else:
                        duration_units = int(template.get("duration", "0") or 0)
                        if duration_units <= 0 or not period_duration:
                            raise DASHParseError(
                                f"Representation {rep_id} needs SegmentTimeline or a known duration."
                            )
                        segment_duration = duration_units / max(timescale, 1)
                        count = max(1, int(math.ceil(period_duration / segment_duration)))
                        for index in range(count):
                            number = start_number + index
                            segment_urls.append(
                                urljoin(
                                    rep_base,
                                    _template_value(
                                        media,
                                        rep_id=rep_id,
                                        bandwidth=bandwidth,
                                        number=number,
                                    ),
                                )
                            )
            else:
                segment_list = _child(rep, "SegmentList") or _child(adaptation, "SegmentList")
                if segment_list is not None:
                    init = _child(segment_list, "Initialization")
                    if init is not None and init.attrib.get("sourceURL"):
                        init_url = urljoin(rep_base, init.attrib["sourceURL"])
                    for item in _children(segment_list, "SegmentURL"):
                        if item.attrib.get("media"):
                            segment_urls.append(urljoin(rep_base, item.attrib["media"]))
                else:
                    base_node = _child(rep, "BaseURL")
                    if base_node is not None and (base_node.text or "").strip():
                        segment_urls = [rep_base]
                    else:
                        raise DASHParseError(
                            f"Representation {rep_id} uses an unsupported DASH segment layout."
                        )

            label_parts = []
            if kind == "video" and height:
                label_parts.append(f"{height}p")
            if language:
                label_parts.append(language)
            if bandwidth:
                label_parts.append(f"{bandwidth / 1_000_000:.2f} Mbps")
            label = " • ".join(label_parts) or f"{kind.title()} {rep_id}"

            representations.append(
                DASHRepresentation(
                    id=rep_id,
                    kind=kind,
                    label=label,
                    bandwidth=bandwidth,
                    width=width,
                    height=height,
                    codecs=codecs,
                    mime_type=rep_mime,
                    base_url=rep_base,
                    init_url=init_url,
                    segment_urls=segment_urls,
                    language=language,
                )
            )

    if not representations:
        raise DASHParseError("No downloadable DASH representations were found.")

    return representations, period_duration


def to_variants(representations: list[DASHRepresentation]):
    variants = []
    audio = []
    for rep in representations:
        if rep.kind == "video":
            variants.append(
                MediaVariant(
                    id=rep.id,
                    uri=rep.base_url,
                    label=rep.label,
                    bandwidth=rep.bandwidth,
                    width=rep.width,
                    height=rep.height,
                    codecs=rep.codecs,
                    mime_type=rep.mime_type,
                    kind="video",
                    extra={
                        "init_url": rep.init_url,
                        "segment_urls": rep.segment_urls,
                    },
                )
            )
        elif rep.kind == "audio":
            audio.append(
                MediaTrack(
                    id=rep.id,
                    uri=rep.base_url,
                    label=rep.label,
                    language=rep.language,
                    bandwidth=rep.bandwidth,
                    codecs=rep.codecs,
                    mime_type=rep.mime_type,
                    kind="audio",
                    extra={
                        "init_url": rep.init_url,
                        "segment_urls": rep.segment_urls,
                    },
                )
            )
    return variants, audio
