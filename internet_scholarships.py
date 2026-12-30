"""
Live Internet Scholarship Discovery & Criteria Extraction Engine for ScholarConnect.

Enables searching for scholarships across the internet (NSP, Karnataka SSP,
Buddy4Study, Vidyasaarathi, MyScheme, international portals, etc.), parsing
eligibility criteria (income, marks, caste, state, education, gender) from
web snippets/pages, evaluating them with the ML engine, and optionally importing
them into the local database for ML retraining.
"""

from dataclasses import dataclass, field
import hashlib
import json
import re
from urllib.parse import parse_qs, unquote, urlparse

from bs4 import BeautifulSoup
import requests

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
REQUEST_TIMEOUT = 8

INDIAN_STATES = [
    "Karnataka", "Maharashtra", "Tamil Nadu", "Kerala", "Andhra Pradesh",
    "Telangana", "Delhi", "Gujarat", "Rajasthan", "Uttar Pradesh",
    "West Bengal", "Bihar", "Madhya Pradesh", "Odisha", "Punjab",
    "Haryana", "Assam", "Jharkhand", "Chhattisgarh", "Uttarakhand",
]


@dataclass
class DiscoveredScheme:
    """Lightweight scheme object compatible with evaluate_scheme() and templates."""

    id: int
    scheme_code: str
    scheme_name: str
    provider_name: str
    scheme_type: str
    short_description: str
    full_description: str
    benefits_summary: str
    benefits_details: str
    eligibility_summary: str
    eligibility_criteria: str
    max_annual_income: float | None
    min_percentage: float | None
    eligible_categories: str
    eligible_states: str
    eligible_education_levels: str
    eligible_gender: str
    requires_rural: bool
    requires_first_graduate: bool
    granular_rules: str
    source_portal: str
    required_documents: str
    application_process: str
    application_deadline: str
    official_url: str
    is_demo_data: bool = False
    status: str = "active"
    is_web_result: bool = True
    extra_meta: dict = field(default_factory=dict)

    def documents_list(self):
        return [x.strip() for x in self.required_documents.splitlines() if x.strip()]

    def steps_list(self):
        return [x.strip() for x in self.application_process.splitlines() if x.strip()]

    def criteria_list(self):
        return [x.strip() for x in self.eligibility_criteria.splitlines() if x.strip()]

    def get_granular_rules(self):
        try:
            return json.loads(self.granular_rules or "{}")
        except (ValueError, TypeError):
            return {}


def _clean_ddg_url(href):
    """Extract real target URL from DuckDuckGo redirect links."""
    if not href:
        return ""
    if "duckduckgo.com/l/?" in href:
        parsed = urlparse(href)
        qs = parse_qs(parsed.query)
        if "uddg" in qs and qs["uddg"]:
            return unquote(qs["uddg"][0])
    if href.startswith("//"):
        return "https:" + href
    return href


def parse_scholarship_from_text(title, snippet, url, idx=1):
    """
    Use regex & domain heuristics to extract structured eligibility criteria
    from a web search result or scraped scholarship page.
    """
    combined = f"{title} {snippet}".strip()
    low = combined.lower()

    # 1. Income extraction (e.g., "2.5 lakh", "Rs 2,50,000", "8 LPA")
    max_income = None
    lakh_match = re.search(r"(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*(?:lakh|lakhs|lpa|lac)\b", low)
    if lakh_match:
        max_income = float(lakh_match.group(1)) * 100000.0
    else:
        num_match = re.search(r"(?:₹|rs\.?|inr)\s*([\d,]{5,9})", low)
        if num_match:
            try:
                val = float(num_match.group(1).replace(",", ""))
                if 25000 <= val <= 5000000:
                    max_income = val
            except ValueError:
                pass

    # 2. Percentage extraction
    min_pct = None
    pct_match = re.search(r"(\d{2}(?:\.\d+)?)\s*%", low)
    if pct_match:
        val = float(pct_match.group(1))
        if 35 <= val <= 99:
            min_pct = val

    # 3. State extraction
    matched_states = [st for st in INDIAN_STATES if st.lower() in low]
    eligible_states = ", ".join(matched_states) if matched_states else "All India"

    # 4. Category extraction
    cats = []
    for label, pattern in [
        ("SC", r"\bsc\b"),
        ("ST", r"\bst\b"),
        ("OBC", r"\bobc\b"),
        ("Cat-1", r"\bcat[\s-]?1\b"),
        ("2A", r"\b2a\b"),
        ("2B", r"\b2b\b"),
        ("3A", r"\b3a\b"),
        ("3B", r"\b3b\b"),
        ("EWS", r"\bews\b"),
        ("Minority", r"\bminorit(?:y|ies)\b"),
        ("General", r"\bgeneral\b"),
    ]:
        if re.search(pattern, low):
            cats.append(label)
    eligible_categories = ", ".join(cats) if cats else "General, OBC, SC, ST, EWS, Minority"

    # 5. Education level extraction
    edus = []
    if any(k in low for k in ["pre-matric", "class 8", "class 9", "class 10", "school"]):
        edus.append("Pre-Matric (Class 1–10)")
    if any(k in low for k in ["post-matric", "class 11", "class 12", "puc", "intermediate"]):
        edus.append("Post-Matric / PUC")
    if any(k in low for k in ["diploma", "iti", "polytechnic"]):
        edus.append("Diploma")
    if any(k in low for k in ["undergraduate", "b.tech", "b.e", "b.sc", "degree", "ug ", "bachelor"]):
        edus.append("Undergraduate")
    if any(k in low for k in ["postgraduate", "m.tech", "m.sc", "mba", "master", "pg "]):
        edus.append("Postgraduate")
    if any(k in low for k in ["phd", "doctorate", "research"]):
        edus.append("PhD")
    eligible_edus = ", ".join(edus) if edus else "Post-Matric / PUC, Diploma, Undergraduate, Postgraduate"

    # 6. Gender
    eligible_gender = "All"
    if any(k in low for k in ["only for girls", "girl students", "women scholarship", "female candidates", "single girl"]):
        eligible_gender = "Female"

    # 7. Scheme type & portal
    domain = urlparse(url).netloc.replace("www.", "") or "web"
    if any(k in low for k in ["abroad", "international", "uk ", "usa", "germany", "chevening", "fulbright", "daad"]):
        scheme_type = "International Scholarship"
    elif "ssp" in low or matched_states:
        scheme_type = "State Scholarship"
    elif any(k in low for k in ["nsp", "central", "ministry", "aicte", "ugc", "pm-usp"]):
        scheme_type = "Central Scholarship"
    else:
        scheme_type = "Online / Private Scholarship"

    # 8. Granular rules extracted from text
    rules = {}
    if "hostel" in low or "vidyasiri" in low:
        rules["requires_hosteller"] = True
    if "disability" in low or "differently abled" in low or "divyang" in low:
        rules["requires_disability"] = True
        rules["min_disability_pct"] = 40
    if "75% attendance" in low or "attendance" in low:
        rules["min_attendance"] = 75
    if "cet" in low or "government quota" in low:
        rules["requires_govt_quota"] = True

    code_hash = hashlib.md5(url.encode("utf-8")).hexdigest()[:8].upper()
    scheme_code = f"WEB-{code_hash}"

    inc_str = f"Income ≤ ₹{int(max_income):,}" if max_income else "Check portal for income slab"
    pct_str = f"Min {min_pct:g}% marks" if min_pct else "Merit / Pass criteria"

    return DiscoveredScheme(
        id=90000 + idx,
        scheme_code=scheme_code,
        scheme_name=title[:195] or "Online Scholarship",
        provider_name=f"Discovered via {domain}",
        scheme_type=scheme_type,
        short_description=snippet[:400] or "Live scholarship discovered from the internet.",
        full_description=snippet or "Fetched live from internet search.",
        benefits_summary="See official portal for exact scholarship amount & disbursement",
        benefits_details=snippet,
        eligibility_summary=f"{eligible_states} • {inc_str} • {pct_str}",
        eligibility_criteria="\n".join([
            f"Source: {url}",
            f"Detected States: {eligible_states}",
            f"Detected Categories: {eligible_categories}",
            f"Detected Education Levels: {eligible_edus}",
            snippet or "Refer to official website for complete rules.",
        ]),
        max_annual_income=max_income,
        min_percentage=min_pct,
        eligible_categories=eligible_categories,
        eligible_states=eligible_states,
        eligible_education_levels=eligible_edus,
        eligible_gender=eligible_gender,
        requires_rural=("rural" in low),
        requires_first_graduate=("first graduate" in low),
        granular_rules=json.dumps(rules),
        source_portal=domain,
        required_documents="Aadhaar Card\nPrevious Marks Card\nIncome & Caste Certificate\nBank Passbook",
        application_process=f"Visit official portal: {url}\nVerify latest notification & deadlines\nComplete online registration & upload documents",
        application_deadline="Check Official Portal",
        official_url=url,
        is_demo_data=False,
        status="active",
        is_web_result=True,
    )


def search_internet_scholarships(query="", state="", category="", education_level="", max_results=12):
    """
    Search the internet live for scholarships matching the query/filters.

    Returns (results: list[DiscoveredScheme], status_info: dict).
    """
    terms = [query.strip()] if query.strip() else []
    if state and state.lower() != "all india":
        terms.append(state)
    if category:
        terms.append(category)
    if education_level:
        terms.append(education_level)
    if not terms:
        terms = ["India scholarship portal NSP SSP"]
    elif "scholarship" not in " ".join(terms).lower():
        terms.append("scholarship")

    search_q = " ".join(terms)
    discovered = []
    seen_urls = set()

    try:
        resp = requests.post(
            "https://html.duckduckgo.com/html/",
            data={"q": search_q},
            headers={"User-Agent": USER_AGENT},
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        for idx, card in enumerate(soup.select(".result"), start=1):
            a_tag = card.select_one("a.result__a")
            if not a_tag:
                continue
            title = a_tag.get_text(" ", strip=True)
            url = _clean_ddg_url(a_tag.get("href", ""))
            if not url or not url.startswith(("http://", "https://")) or url in seen_urls:
                continue
            snippet_tag = card.select_one(".result__snippet")
            snippet = snippet_tag.get_text(" ", strip=True) if snippet_tag else ""

            seen_urls.add(url)
            discovered.append(parse_scholarship_from_text(title, snippet, url, idx=idx))
            if len(discovered) >= max_results:
                break

        return discovered, {
            "ok": True,
            "query": search_q,
            "count": len(discovered),
            "message": f"Fetched {len(discovered)} live scholarship result(s) from the internet.",
        }
    except Exception as exc:
        return [], {
            "ok": False,
            "query": search_q,
            "count": 0,
            "message": f"Live internet search unavailable ({exc.__class__.__name__}). Showing curated catalog.",
        }


def fetch_and_parse_scholarship_url(url):
    """Fetch a specific scholarship webpage and parse its title & eligibility text."""
    try:
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        title = soup.title.get_text(" ", strip=True) if soup.title else url
        paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all(["p", "li"])]
        snippet = " ".join(p for p in paragraphs if len(p) > 25)[:1000]
        return parse_scholarship_from_text(title, snippet, url, idx=1), None
    except Exception as exc:
        return None, str(exc)
