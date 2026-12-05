"""Configured Bangladeshi news publishers for NewsLens BD.

Default catalog curated from verified live public RSS/Atom feeds listed in the
Bangladeshi newspaper directory (allbanglanewspaper.xyz). At runtime, sources
are stored in Cloudflare D1 (`sources` table) so new newspapers can be added,
toggled, or removed dynamically via `/api/sources` or the Android app without
redeploying the Worker.
"""

from __future__ import annotations

import re
import urllib.parse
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
    is_custom: bool = False
    last_checked_at: str | None = None
    last_status: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "NewsSource":
        return cls(
            id=str(row["id"]),
            name=str(row["name"]),
            native_name=str(row.get("native_name") or ""),
            language=str(row.get("language") or "bn"),
            category=str(row.get("category") or "National"),
            homepage_url=str(row.get("homepage_url") or ""),
            feed_url=str(row.get("feed_url") or ""),
            enabled=bool(row.get("enabled", 1)),
            is_custom=bool(row.get("is_custom", 0)),
            last_checked_at=row.get("last_checked_at"),
            last_status=row.get("last_status"),
        )


DEFAULT_SOURCES: tuple[NewsSource, ...] = (
    # --- National English ---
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
        id="the_dhaka_post",
        name="The Dhaka Post",
        native_name="দ্য ঢাকা পোস্ট",
        language="en",
        category="National",
        homepage_url="https://thedhakapost.com",
        feed_url="https://thedhakapost.com/rss.xml",
    ),
    NewsSource(
        id="bd24live",
        name="BD24Live",
        native_name="বিডি২৪লাইভ",
        language="en",
        category="Online",
        homepage_url="https://www.bd24live.com",
        feed_url="https://www.bd24live.com/feed/",
    ),
    # --- National Bangla ---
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
        id="ittefaq",
        name="Daily Ittefaq",
        native_name="দৈনিক ইত্তেফাক",
        language="bn",
        category="National",
        homepage_url="https://www.ittefaq.com.bd",
        feed_url="https://www.ittefaq.com.bd/feed/",
    ),
    NewsSource(
        id="desh_rupantor",
        name="Desh Rupantor",
        native_name="দেশ রূপান্তর",
        language="bn",
        category="National",
        homepage_url="https://www.deshrupantor.com",
        feed_url="https://www.deshrupantor.com/feed/",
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
        id="amar_desh",
        name="Amar Desh",
        native_name="আমার দেশ",
        language="bn",
        category="National",
        homepage_url="https://amar-desh24.com",
        feed_url="https://amar-desh24.com/rss.xml",
    ),
    NewsSource(
        id="daily_sangbad",
        name="The Daily Sangbad",
        native_name="দৈনিক সংবাদ",
        language="bn",
        category="National",
        homepage_url="https://sangbad.net",
        feed_url="https://sangbad.net/rss.xml",
    ),
    NewsSource(
        id="amar_sangbad",
        name="Amar Sangbad",
        native_name="আমার সংবাদ",
        language="bn",
        category="National",
        homepage_url="https://www.amarsangbad.com",
        feed_url="https://www.amarsangbad.com/rss/rss.xml",
    ),
    NewsSource(
        id="alokito_bd",
        name="Alokito Bangladesh",
        native_name="আলোকিত বাংলাদেশ",
        language="bn",
        category="National",
        homepage_url="https://alokitobangladesh.com",
        feed_url="https://alokitobangladesh.com/rss/rss.xml",
    ),
    NewsSource(
        id="khoborpatra",
        name="Khoborpatra BD",
        native_name="খবরপত্র",
        language="bn",
        category="National",
        homepage_url="https://khoborpatrabd.com",
        feed_url="https://khoborpatrabd.com/feed",
    ),
    NewsSource(
        id="bbc_bangla",
        name="BBC Bangla",
        native_name="বিবিসি বাংলা",
        language="bn",
        category="National",
        homepage_url="https://www.bbc.com/bengali",
        feed_url="https://feeds.bbci.co.uk/bengali/rss.xml",
    ),
    # --- Online News Portals ---
    NewsSource(
        id="dhaka_post",
        name="Dhaka Post",
        native_name="ঢাকা পোস্ট",
        language="bn",
        category="Online",
        homepage_url="https://dhakapost.com",
        feed_url="https://dhakapost.com/rss/rss.xml",
    ),
    NewsSource(
        id="bangla_tribune",
        name="Bangla Tribune",
        native_name="বাংলা ট্রিবিউন",
        language="bn",
        category="Online",
        homepage_url="https://www.banglatribune.com",
        feed_url="https://www.banglatribune.com/feed/",
    ),
    NewsSource(
        id="banglanews24",
        name="Banglanews24",
        native_name="বাংলানিউজ২৪",
        language="bn",
        category="Online",
        homepage_url="https://banglanews24.com",
        feed_url="https://banglanews24.com/rss.xml",
    ),
    NewsSource(
        id="barta24",
        name="Barta24",
        native_name="বার্তা২৪",
        language="bn",
        category="Online",
        homepage_url="https://barta24.com",
        feed_url="https://barta24.com/rss/rss.xml",
    ),
    NewsSource(
        id="sarabangla",
        name="Sarabangla",
        native_name="সারাবাংলা",
        language="bn",
        category="Online",
        homepage_url="https://sarabangla.net",
        feed_url="https://sarabangla.net/feed/",
    ),
    NewsSource(
        id="daily_bangladesh",
        name="Daily Bangladesh",
        native_name="ডেইলি বাংলাদেশ",
        language="bn",
        category="Online",
        homepage_url="https://daily-bangladesh.com",
        feed_url="https://daily-bangladesh.com/rss",
    ),
    NewsSource(
        id="thereport24",
        name="The Report 24",
        native_name="দ্য রিপোর্ট ২৪",
        language="bn",
        category="Online",
        homepage_url="https://www.thereport24.com",
        feed_url="https://www.thereport24.com/rss/rss.xml",
    ),
    NewsSource(
        id="somoyer_konthosor",
        name="Somoyer Konthosor",
        native_name="সময়ের কণ্ঠস্বর",
        language="bn",
        category="Online",
        homepage_url="https://somoyerkonthosor.com",
        feed_url="https://somoyerkonthosor.com/feed",
    ),
    NewsSource(
        id="dhaka_times",
        name="Dhaka Times",
        native_name="ঢাকা টাইমস",
        language="bn",
        category="Online",
        homepage_url="https://thedhakatimes.com",
        feed_url="https://thedhakatimes.com/feed/",
    ),
    NewsSource(
        id="dmp_news",
        name="DMP News",
        native_name="ডিএমপি নিউজ",
        language="bn",
        category="Online",
        homepage_url="https://dmpnews.org",
        feed_url="https://dmpnews.org/feed/",
    ),
    NewsSource(
        id="sangbad_konika",
        name="Sangbad Konika",
        native_name="সংবাদ কণিকা",
        language="bn",
        category="Online",
        homepage_url="https://www.sangbadkonika.com",
        feed_url="https://www.sangbadkonika.com/feed/",
    ),
    NewsSource(
        id="onenewsbd",
        name="1NewsBD",
        native_name="১নিউজবিডি",
        language="bn",
        category="Online",
        homepage_url="https://www.onenewsbd.com",
        feed_url="https://www.onenewsbd.com/feed",
    ),
    NewsSource(
        id="bartabazar",
        name="Barta Bazar",
        native_name="বার্তা বাজার",
        language="bn",
        category="Online",
        homepage_url="https://bartabazar.com",
        feed_url="https://bartabazar.com/feed/",
    ),
    # --- Business & Economy ---
    NewsSource(
        id="sharebiz",
        name="Share Biz",
        native_name="শেয়ার বিজ",
        language="bn",
        category="Business",
        homepage_url="https://www.sharebiz.net",
        feed_url="https://www.sharebiz.net/rss/rss.xml",
    ),
    NewsSource(
        id="sharenews24",
        name="ShareNews24",
        native_name="শেয়ারনিউজ২৪",
        language="bn",
        category="Business",
        homepage_url="https://sharenews24.com",
        feed_url="https://sharenews24.com/rss/rss.xml",
    ),
    NewsSource(
        id="arthosuchak",
        name="Arthosuchak",
        native_name="অর্থসূচক",
        language="bn",
        category="Business",
        homepage_url="https://www.arthosuchak.com",
        feed_url="https://www.arthosuchak.com/feed/",
    ),
    # --- TV News Online ---
    NewsSource(
        id="channel_i",
        name="Channel i Online",
        native_name="চ্যানেল আই অনলাইন",
        language="bn",
        category="TV News",
        homepage_url="https://www.channelionline.com",
        feed_url="https://www.channelionline.com/rss.xml",
    ),
    NewsSource(
        id="channel24",
        name="Channel 24",
        native_name="চ্যানেল ২৪",
        language="bn",
        category="TV News",
        homepage_url="https://www.channel24bd.tv",
        feed_url="https://www.channel24bd.tv/rss/rss.xml",
    ),
    NewsSource(
        id="ntv_online",
        name="NTV Online",
        native_name="এনটিভি অনলাইন",
        language="bn",
        category="TV News",
        homepage_url="https://www.ntvbd.com",
        feed_url="https://www.ntvbd.com/rss.xml",
    ),
    NewsSource(
        id="ekushey_tv",
        name="Ekushey TV",
        native_name="একুশে টিভি",
        language="bn",
        category="TV News",
        homepage_url="https://www.ekushey-tv.com",
        feed_url="https://www.ekushey-tv.com/rss/rss.xml",
    ),
    NewsSource(
        id="bvnews24",
        name="Banglavision News",
        native_name="বাংলাভিশন নিউজ",
        language="bn",
        category="TV News",
        homepage_url="https://www.bvnews24.com",
        feed_url="https://www.bvnews24.com/rss/rss.xml",
    ),
    NewsSource(
        id="satv",
        name="SA TV",
        native_name="এসএ টিভি",
        language="bn",
        category="TV News",
        homepage_url="https://www.satv.tv",
        feed_url="https://www.satv.tv/feed/",
    ),
    NewsSource(
        id="maasranga_tv",
        name="Maasranga TV",
        native_name="মাছরাঙা টিভি",
        language="bn",
        category="TV News",
        homepage_url="https://maasranga.tv",
        feed_url="https://maasranga.tv/feed/",
    ),
    NewsSource(
        id="mohona_tv",
        name="Mohona TV",
        native_name="মোহনা টিভি",
        language="bn",
        category="TV News",
        homepage_url="https://mohona.tv",
        feed_url="https://mohona.tv/feed/",
    ),
    # --- Sports ---
    NewsSource(
        id="bangladesher_khela",
        name="Bangladesher Khela",
        native_name="বাংলাদেশের খেলা",
        language="bn",
        category="Sports",
        homepage_url="https://bangladesherkhela.com",
        feed_url="https://bangladesherkhela.com/feed",
    ),
    # --- Regional Bangladesh Dailies ---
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
    NewsSource(
        id="suprobhat",
        name="Suprobhat Bangladesh",
        native_name="সুপ্রভাত বাংলাদেশ",
        language="bn",
        category="Regional",
        homepage_url="https://suprobhat.com",
        feed_url="https://suprobhat.com/feed/",
    ),
    NewsSource(
        id="dainik_purbanchal",
        name="Dainik Purbanchal",
        native_name="দৈনিক পূর্বাঞ্চল",
        language="bn",
        category="Regional",
        homepage_url="https://purbanchal.com",
        feed_url="https://purbanchal.com/feed/",
    ),
    NewsSource(
        id="mathabhanga",
        name="Mathabhanga",
        native_name="মাথাভাঙ্গা",
        language="bn",
        category="Regional",
        homepage_url="https://mathabhanga.com",
        feed_url="https://mathabhanga.com/rss.xml",
    ),
    NewsSource(
        id="daily_sylhet",
        name="Daily Sylhet",
        native_name="ডেইলি সিলেট",
        language="bn",
        category="Regional",
        homepage_url="https://dailysylhet.com",
        feed_url="https://dailysylhet.com/feed/",
    ),
    NewsSource(
        id="dainik_sylhet",
        name="Dainik Sylhet",
        native_name="দৈনিক সিলেট",
        language="bn",
        category="Regional",
        homepage_url="https://dainiksylhet.com",
        feed_url="https://dainiksylhet.com/feed/",
    ),
    NewsSource(
        id="amader_barisal",
        name="Amader Barisal",
        native_name="আমাদের বরিশাল",
        language="bn",
        category="Regional",
        homepage_url="https://www.amaderbarisal.com",
        feed_url="https://www.amaderbarisal.com/feed",
    ),
    NewsSource(
        id="bogra_sangbad",
        name="Bogra Sangbad",
        native_name="বগুড়া সংবাদ",
        language="bn",
        category="Regional",
        homepage_url="https://bograsangbad.com",
        feed_url="https://bograsangbad.com/feed",
    ),
    NewsSource(
        id="chandpur_times",
        name="Chandpur Times",
        native_name="চাঁদপুর টাইমস",
        language="bn",
        category="Regional",
        homepage_url="https://chandpurtimes.com",
        feed_url="https://chandpurtimes.com/feed/",
    ),
    NewsSource(
        id="lakshmipur24",
        name="Lakshmipur 24",
        native_name="লক্ষ্মীপুর ২৪",
        language="bn",
        category="Regional",
        homepage_url="https://lakshmipur24.com",
        feed_url="https://lakshmipur24.com/feed/",
    ),
    NewsSource(
        id="amar_noakhali",
        name="Amar Noakhali",
        native_name="আমার নোয়াখালী",
        language="bn",
        category="Regional",
        homepage_url="https://amarnoakhali.com",
        feed_url="https://amarnoakhali.com/feed",
    ),
    NewsSource(
        id="ajker_jamalpur",
        name="Ajker Jamalpur",
        native_name="আজকের জামালপুর",
        language="bn",
        category="Regional",
        homepage_url="https://ajkerjamalpur.com",
        feed_url="https://ajkerjamalpur.com/feed/",
    ),
    NewsSource(
        id="daily_khowai",
        name="Daily Khowai",
        native_name="দৈনিক খোয়াই",
        language="bn",
        category="Regional",
        homepage_url="https://dailykhowai.com",
        feed_url="https://dailykhowai.com/feed/",
    ),
    # --- Global News Wires & Outlets ---
    NewsSource(
        id="bbc_world",
        name="BBC World News",
        native_name="বিবিসি ওয়ার্ল্ড",
        language="en",
        category="Global",
        homepage_url="https://www.bbc.com/news/world",
        feed_url="https://feeds.bbci.co.uk/news/world/rss.xml",
    ),
    NewsSource(
        id="aljazeera",
        name="Al Jazeera",
        native_name="আল জাজিরা",
        language="en",
        category="Global",
        homepage_url="https://www.aljazeera.com",
        feed_url="https://www.aljazeera.com/xml/rss/all.xml",
    ),
    NewsSource(
        id="guardian_world",
        name="The Guardian World",
        native_name="দ্য গার্ডিয়ান",
        language="en",
        category="Global",
        homepage_url="https://www.theguardian.com/world",
        feed_url="https://www.theguardian.com/world/rss",
    ),
    NewsSource(
        id="france24_world",
        name="France 24",
        native_name="ফ্রান্স ২৪",
        language="en",
        category="Global",
        homepage_url="https://www.france24.com/en/",
        feed_url="https://www.france24.com/en/rss",
    ),
    NewsSource(
        id="un_news",
        name="UN News",
        native_name="জাতিসংঘ সংবাদ",
        language="en",
        category="Global",
        homepage_url="https://news.un.org",
        feed_url="https://news.un.org/feed/subscribe/en/news/all/rss.xml",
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


def slugify_source_id(name: str, homepage_url: str = "") -> str:
    """Create a clean URL-safe lowercase identifier for a newly added newspaper."""
    base = re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")
    if len(base) < 2 and homepage_url:
        host = urllib.parse.urlsplit(homepage_url).netloc.lower().removeprefix("www.")
        host_stem = host.split(".")[0] if host else "source"
        base = re.sub(r"[^a-z0-9]+", "_", host_stem).strip("_")
    return (base or "custom_source")[:40]
