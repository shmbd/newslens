"""Configured Bangladeshi news publishers for NewsLens BD."""

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class NewsSource:
    id: str
    name: str
    native_name: str
    language: str  # "en" or "bn"
    category: str
    homepage_url: str
    feed_url: str
    enabled: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


DEFAULT_SOURCES: tuple[NewsSource, ...] = (
    NewsSource(
        id="daily_star",
        name="The Daily Star",
        native_name="দ্য ডেইলি স্টার",
        language="en",
        category="National",
        homepage_url="https://www.thedailystar.net",
        feed_url="https://www.thedailystar.net/top-news/rss.xml",
    ),
    NewsSource(
        id="dhaka_tribune",
        name="Dhaka Tribune",
        native_name="ঢাকা ট্রিবিউন",
        language="en",
        category="National",
        homepage_url="https://www.dhakatribune.com",
        feed_url="https://www.dhakatribune.com/feed/bangladesh",
    ),
    NewsSource(
        id="prothom_alo_en",
        name="Prothom Alo (English)",
        native_name="প্রথম আলো (ইংরেজি)",
        language="en",
        category="National",
        homepage_url="https://en.prothomalo.com",
        feed_url="https://en.prothomalo.com/feed",
    ),
    NewsSource(
        id="tbs_news",
        name="The Business Standard",
        native_name="দ্য বিজনেস স্ট্যান্ডার্ড",
        language="en",
        category="Business",
        homepage_url="https://www.tbsnews.net",
        feed_url="https://www.tbsnews.net/top-news/rss.xml",
    ),
    NewsSource(
        id="prothom_alo_bn",
        name="Prothom Alo",
        native_name="প্রথম আলো",
        language="bn",
        category="National",
        homepage_url="https://www.prothomalo.com",
        feed_url="https://www.prothomalo.com/feed",
    ),
    NewsSource(
        id="bangla_tribune",
        name="Bangla Tribune",
        native_name="বাংলা ট্রিবিউন",
        language="bn",
        category="National",
        homepage_url="https://www.banglatribune.com",
        feed_url="https://www.banglatribune.com/feed/",
    ),
    NewsSource(
        id="ajker_patrika",
        name="Ajker Patrika",
        native_name="আজকের পত্রিকা",
        language="bn",
        category="National",
        homepage_url="https://www.ajkerpatrika.com",
        feed_url="https://www.ajkerpatrika.com/feed",
    ),
    NewsSource(
        id="sarabangla",
        name="Sarabangla",
        native_name="সারাবাংলা",
        language="bn",
        category="National",
        homepage_url="https://sarabangla.net",
        feed_url="https://sarabangla.net/feed/",
    ),
    NewsSource(
        id="dainik_azadi",
        name="Dainik Azadi",
        native_name="দৈনিক আজাদী",
        language="bn",
        category="Regional",
        homepage_url="https://dainikazadi.net",
        feed_url="https://dainikazadi.net/feed/",
    ),
    NewsSource(
        id="dainik_purbokone",
        name="Dainik Purbokone",
        native_name="দৈনিক পূর্বকোণ",
        language="bn",
        category="Regional",
        homepage_url="https://dainikpurbokone.net",
        feed_url="https://dainikpurbokone.net/feed/",
    ),
)


def get_sources(enabled_only: bool = True) -> list[NewsSource]:
    if enabled_only:
        return [s for s in DEFAULT_SOURCES if s.enabled]
    return list(DEFAULT_SOURCES)


def get_source_by_id(source_id: str) -> NewsSource | None:
    for source in DEFAULT_SOURCES:
        if source.id == source_id:
            return source
    return None
