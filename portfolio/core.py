"""Independent local agents. Deterministic baselines are explicitly labelled."""
import re
import csv
import io
import statistics
from collections import Counter
from datetime import datetime, timezone
from urllib.parse import urlparse

POS = {"good","great","excellent","amazing","clean","friendly","helpful","delicious","comfortable","love","lovely","fast","perfect","beautiful","wonderful","recommend","nice","best","fresh","affordable"}
NEG = {"bad","dirty","rude","slow","cold","terrible","awful","poor","expensive","worst","noisy","disappointed","uncomfortable","late","broken","overpriced","stale","horrible","unhelpful"}
THEMES = {
    "Service": {"staff","service","waiter","manager","reception","rude","helpful","friendly"},
    "Food": {"food","meal","breakfast","dinner","taste","delicious","cold","menu"},
    "Cleanliness": {"clean","dirty","hygiene","bathroom","smell"},
    "Value": {"price","cost","expensive","cheap","value","overpriced","affordable"},
    "Comfort": {"bed","room","comfortable","noisy","noise","ac"},
    "Speed": {"slow","fast","wait","waiting","late","quick"},
    "Location": {"location","near","parking","distance","access"},
}
def tokens(text):
    return re.findall(r"[a-z]+(?:'[a-z]+)?", str(text).lower())

def analyze_review(text):
    words = tokens(text)
    score = 0
    for i, word in enumerate(words):
        value = int(word in POS) - int(word in NEG)
        if any(w in {"not","never","no","hardly","wasn't","isn't","didn't"} for w in words[max(0,i-3):i]):
            value *= -1
        score += value
    sentiment = "Positive" if score > 0 else "Negative" if score < 0 else "Neutral"
    themes = [name for name, vocab in THEMES.items() if vocab.intersection(words)] or ["Other"]
    draft = {
        "Positive": "Thank you for your kind feedback. We appreciate your visit and hope to welcome you again.",
        "Negative": "Thank you for sharing your experience. We are sorry it did not meet expectations and will review the concerns with our team.",
        "Neutral": "Thank you for taking the time to share your feedback. We appreciate your suggestions and will review them."
    }[sentiment]
    return {"review": text, "sentiment": sentiment, "themes": themes, "draft": draft}

def review_batch(reviews):
    rows = [analyze_review(str(x).strip()) for x in reviews if str(x).strip()]
    if not rows:
        raise ValueError("Provide at least one review.")
    if len(rows) > 500:
        raise ValueError("Maximum 500 reviews per batch.")
    return {"rows": rows, "total": len(rows),
            "sentiment": dict(Counter(r["sentiment"] for r in rows)),
            "themes": dict(Counter(t for r in rows for t in r["themes"])),
            "complaints": dict(Counter(t for r in rows if r["sentiment"] == "Negative" for t in r["themes"])),
            "praise": dict(Counter(t for r in rows if r["sentiment"] == "Positive" for t in r["themes"])),
            "method": "Local English lexicon baseline; not a trained sentiment classifier."}

def valid_url(url):
    p = urlparse(str(url))
    return p.scheme in ("http","https") and bool(p.hostname) and not p.username and not p.password

def research_brief(topic, results):
    """Extractive brief with explicit source provenance; snippets aren't fact-checked."""
    sources = []
    seen = set()
    for row in results:
        url = str(row.get("href") or row.get("url") or "")
        body = str(row.get("body") or row.get("snippet") or "").strip()
        if not valid_url(url) or not body or url in seen:
            continue
        seen.add(url)
        sources.append({"id": len(sources)+1, "title": str(row.get("title") or url),
                        "url": url, "snippet": body[:1200],
                        "published": str(row.get("published") or row.get("date") or "Not provided")})
    if not sources:
        raise ValueError("No usable search results. Try a more specific topic or supply sources.")
    return {"topic": topic, "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "findings": [{"text": s["snippet"], "source_id": s["id"]} for s in sources[:6]],
            "sources": sources[:6],
            "limitations": "Search snippets are evidence leads, not verified full articles. Figures and dates require checking against the linked originals. No independent fact-check is claimed."}

def number(value):
    try:
        n = float(str(value).replace(",","").strip())
        return n if n == n and abs(n) != float("inf") else None
    except (ValueError, TypeError):
        return None

def audit_rows(rows, id_column="", numeric_column="", limit=None):
    if not rows:
        raise ValueError("The spreadsheet has no records.")
    if len(rows) > 10000:
        raise ValueError("Maximum 10,000 rows.")
    cols = list(rows[0])
    for c in (id_column, numeric_column):
        if c and c not in cols:
            raise ValueError("Unknown column: " + c)
    if limit is not None and not numeric_column:
        raise ValueError("Choose a numeric column for the maximum rule.")
    flags = [[] for _ in rows]
    ids = Counter(str(r.get(id_column,"")).strip() for r in rows) if id_column else {}
    keys = [tuple(str(r.get(c,"")) for c in cols) for r in rows]
    repeats = Counter(keys)
    nums = [number(r.get(numeric_column)) for r in rows] if numeric_column else []
    valid = [n for n in nums if n is not None]
    bounds = None
    if len(valid) >= 4:
        q1, _, q3 = statistics.quantiles(valid, n=4, method="inclusive")
        iqr = q3-q1
        bounds = (q1-1.5*iqr,q3+1.5*iqr)
    for i, r in enumerate(rows):
        missing = [c for c in cols if not str(r.get(c,"") if r.get(c) is not None else "").strip()]
        if missing: flags[i].append("Missing: "+", ".join(missing))
        if repeats[keys[i]] > 1: flags[i].append("Duplicate row")
        if id_column and str(r.get(id_column,"")).strip() and ids[str(r.get(id_column,"")).strip()] > 1:
            flags[i].append("Duplicate ID")
        if numeric_column:
            n = nums[i]
            if n is None: flags[i].append("Invalid numeric value")
            else:
                if limit is not None and n > limit: flags[i].append("Above maximum")
                if bounds and (n < bounds[0] or n > bounds[1]): flags[i].append("IQR outlier")
    enriched = [{**r, "_row": i+1, "_flags": "; ".join(flags[i]), "_status": "Review" if flags[i] else "OK"} for i,r in enumerate(rows)]
    count = sum(bool(f) for f in flags)
    return {"total":len(rows),"flagged":count,"clean":len(rows)-count,"columns":cols,
            "issues":dict(Counter(x for group in flags for x in group)),"rows":enriched,
            "note":f"Reviewed {len(rows)} records. {count} require attention; {len(rows)-count} passed the selected checks. Flags are indicators, not proof of fraud or error."}

def safe_cell(value):
    text = "" if value is None else str(value)
    return "'"+text if text.lstrip().startswith(("=","+","-","@")) else text

def csv_export(rows):
    if not rows: return ""
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows({k:safe_cell(v) for k,v in r.items()} for r in rows)
    return stream.getvalue()

def parse_csv(text):
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    if not reader.fieldnames or any(not c for c in reader.fieldnames) or len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise ValueError("CSV must have unique nonempty column headers.")
    rows = list(reader)
    if any(None in r for r in rows):
        raise ValueError("CSV contains rows with too many values.")
    return rows
