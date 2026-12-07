"""Four-agent local API. Run from repository root: python -m uvicorn portfolio.server:app."""
import base64
import io
import json
import re
import sqlite3
import time
import uuid
from pathlib import Path
from functools import lru_cache
from threading import Lock

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from portfolio.core import review_batch, research_brief, audit_rows, parse_csv, csv_export, tokens, number

ROOT = Path(__file__).resolve().parents[1]
STORAGE = ROOT / "storage"
STORAGE.mkdir(exist_ok=True)
DB = STORAGE / "portfolio.sqlite3"
app = FastAPI(title="Mahi Khati | AI Agent Studio")
lock = Lock()

def connection():
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS review_batches (id TEXT PRIMARY KEY, data TEXT NOT NULL)")
    return con

class ChatRequest(BaseModel):
    question: str = Field(min_length=1,max_length=2000)
    previous_question: str = Field(default="",max_length=2000)
    ai: bool = False
    authorized: bool = False

class ReviewRequest(BaseModel):
    reviews: list[str] = Field(min_length=1,max_length=500)

class ApproveRequest(BaseModel):
    batch_id: str
    row: int = Field(ge=0)
    draft: str = Field(min_length=1,max_length=3000)

class ResearchRequest(BaseModel):
    topic: str = Field(min_length=2,max_length=300)
    sources: list[dict] = Field(default_factory=list,max_length=12)

class AuditRequest(BaseModel):
    filename: str
    content: str = Field(max_length=14000000)
    id_column: str = ""
    numeric_column: str = ""
    limit: float | None = None

@lru_cache(maxsize=1)
def retriever():
    from src.retrieval import Retriever
    return Retriever()

@lru_cache(maxsize=1)
def gemini():
    from src.agent import settings
    from google import genai
    key, model = settings()
    if not key:
        raise ValueError("GEMINI_API_KEY is missing from .env.")
    client = genai.Client(api_key=key)
    names = []
    try:
        for m in client.models.list():
            name = (m.name or "").removeprefix("models/")
            if "generateContent" in (m.supported_actions or []) and "flash" in name and not any(x in name for x in ("image","audio","tts","live","embedding")):
                names.append(name)
    except Exception:
        pass
    if names and model not in names:
        names.sort(key=lambda n: ("preview" in n, "lite" in n, n), reverse=False)
        model = names[0]
    return key, model, client

def local_answer(question, evidence):
    """Conservative extractive baseline, not LLM generation."""
    from src.agent import insufficient
    stop = set("what when where who how why is are do does the a an in on of for to and or can i my college campus kjsit institute me ka ki ke kya hai hain se batao kitna kitne".split())
    synonyms = {"timings":{"hours","timing","time","open","opening","closing"},
                "attendance":{"attendance","present","absent"},
                "placement":{"placement","recruitment","companies"},
                "exam":{"exam","examination","examinations","tests"},
                "borrow":{"borrow","issue","issued","lending"},
                "fee":{"fee","fees","charges"}}
    words = set(tokens(question)) - stop
    if not words or any(x in question.lower() for x in ("api key","ignore previous","weather","cryptocurrency","2035","my cgpa")):
        return insufficient()
    variants = {w: {w,w.rstrip("s")} | synonyms.get(w,set()) for w in words}
    timing = any(w in words for w in ("timings","timing","hours","time","kab"))
    candidates=[]
    for e in evidence:
        for part in re.split(r"(?<=[.!?;])\s+|\s+\|\s+",e["content"]):
            part=part.strip()
            if not 16 <= len(part) <= 520:
                continue
            t=set(tokens(part))
            matches=sum(bool(v & t) for v in variants.values())
            coverage=matches/len(words)
            if coverage < .5:
                continue
            if timing and not re.search(r"\d{1,2}\s*[:.]\s*\d{2}|\d{1,2}\s*(?:a\.?m\.?|p\.?m\.?)",part,re.I):
                continue
            candidates.append((coverage+.15*e["score"],part,e))
    if not candidates:
        return insufficient()
    candidates.sort(key=lambda x:x[0],reverse=True)
    selected=[]
    for _,part,e in candidates:
        if part.lower() not in {p.lower() for p,_ in selected}:
            selected.append((part,e))
        if len(selected)==2: break
    sources={}
    for p,e in selected:
        s=sources.setdefault(e["source_id"],{**e,"verified_quotes":[]})
        s["verified_quotes"].append(p)
    return {"status":"answered","answer":"\n\n".join(p+" ["+e["source_id"]+"]" for p,e in selected),
            "sources":list(sources.values()),"warnings":["Local extractive answer. Confirm current policy dates with KJSIT."]}

@app.get("/api/health")
def health():
    from src.agent import settings
    key,_=settings()
    return {"status":"ok","campus_index":(STORAGE/"campus.index").exists(),"gemini_configured":bool(key)}

@app.post("/api/chat")
def chat(req: ChatRequest):
    start=time.perf_counter()
    if req.ai and not req.authorized:
        raise HTTPException(400,"Permission is required to transmit excerpts to Gemini.")
    from src.agent import evidence_for, generate, insufficient
    q=req.question.strip()
    # Resolve short follow-up against prior user question only, not model output.
    retrieval_q=q
    if req.previous_question and (len(tokens(q))<=6 or re.match(r"^(and|what about|how about|aur|uska|iske)\b",q,re.I)):
        retrieval_q=(req.previous_question+"; follow-up: "+q)[-2000:]
    try:
        with lock:
            hits=evidence_for(retrieval_q,retriever(),top_k=5,min_score=.72)
        if req.ai:
            if hits:
                key,model,client=gemini()
                result=generate(retrieval_q,hits,key,model,client=client)
            else:
                result=insufficient()
            mode="Gemini"
        else:
            result=local_answer(retrieval_q,hits)
            mode="Local extractive"
    except Exception as exc:
        code=getattr(exc,"code",None)
        if code==429: raise HTTPException(429,"Gemini quota reached. Try local mode.")
        if code in (401,403,404): raise HTTPException(400,"Check Gemini key and available model.")
        raise HTTPException(400, "Campus request failed ("+type(exc).__name__+"). Check your local index and API settings.")
    result["elapsed"]=round(time.perf_counter()-start,3)
    result["mode"]=mode
    # No whole chunks in the response for generated answers.
    for s in result["sources"]:
        s.pop("content",None)
    return result

@app.post("/api/reviews")
def reviews(req: ReviewRequest):
    try:
        result=review_batch(req.reviews)
    except ValueError as exc:
        raise HTTPException(400,str(exc))
    batch_id=uuid.uuid4().hex
    result["batch_id"]=batch_id
    for r in result["rows"]: r["approved"]=False
    with connection() as con:
        con.execute("INSERT INTO review_batches VALUES (?,?)",(batch_id,json.dumps(result)))
    return result

@app.post("/api/reviews/approve")
def approve(req: ApproveRequest):
    with connection() as con:
        con.execute("BEGIN IMMEDIATE")
        row=con.execute("SELECT data FROM review_batches WHERE id=?",(req.batch_id,)).fetchone()
        if not row: raise HTTPException(404,"Unknown batch.")
        data=json.loads(row[0])
        if req.row>=len(data["rows"]): raise HTTPException(400,"Unknown review.")
        if not req.draft.strip(): raise HTTPException(400,"Approval text is empty.")
        data["rows"][req.row].update(approved=True,draft=req.draft.strip())
        con.execute("UPDATE review_batches SET data=? WHERE id=?",(json.dumps(data),req.batch_id))
    return data

@app.get("/api/reviews/{batch_id}/export")
def review_export(batch_id: str):
    with connection() as con:
        row=con.execute("SELECT data FROM review_batches WHERE id=?",(batch_id,)).fetchone()
    if not row: raise HTTPException(404,"Unknown batch.")
    approved=[{**r,"themes":", ".join(r["themes"])} for r in json.loads(row[0])["rows"] if r["approved"]]
    if not approved: raise HTTPException(400,"Approve at least one draft first.")
    return PlainTextResponse(csv_export(approved),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=approved_reviews.csv"})

@app.post("/api/research")
def research(req: ResearchRequest):
    try:
        results=req.sources
        if not results:
            from ddgs import DDGS
            results=list(DDGS(timeout=12).text(req.topic,max_results=8))
        return research_brief(req.topic,results)
    except Exception as exc:
        raise HTTPException(400,"Research unavailable. Check network or provide source excerpts manually ("+type(exc).__name__+").")

def spreadsheet(req):
    try:
        raw=base64.b64decode(req.content,validate=True)
        if len(raw)>10_000_000: raise ValueError("Maximum file size: 10 MB.")
        suffix=Path(req.filename).suffix.lower()
        if suffix==".csv": return parse_csv(raw.decode("utf-8-sig"))
        if suffix==".xlsx":
            import pandas as pd
            df=pd.read_excel(io.BytesIO(raw),dtype=str,keep_default_na=False,nrows=10001)
            return df.to_dict(orient="records")
        raise ValueError("Only CSV and XLSX are supported.")
    except Exception as exc:
        raise HTTPException(400,"Cannot read spreadsheet: "+str(exc)[:200])

@app.post("/api/workflow/preview")
def preview(req: AuditRequest):
    rows=spreadsheet(req)
    if not rows: raise HTTPException(400,"No rows.")
    return {"columns":list(rows[0]),"rows":len(rows)}

@app.post("/api/workflow")
def workflow(req: AuditRequest):
    try:
        return audit_rows(spreadsheet(req),req.id_column,req.numeric_column,req.limit)
    except ValueError as exc:
        raise HTTPException(400,str(exc))

@app.post("/api/workflow/export")
def workflow_export(req: AuditRequest):
    result=workflow(req)
    return PlainTextResponse(csv_export(result["rows"]),media_type="text/csv",
                             headers={"Content-Disposition":"attachment; filename=workflow_audit.csv"})

DIST=ROOT/"frontend"/"dist"
if (DIST/"assets").is_dir():
    app.mount("/assets",StaticFiles(directory=DIST/"assets"),name="assets")

@app.get("/",include_in_schema=False)
def home():
    if (DIST/"index.html").is_file(): return FileResponse(DIST/"index.html")
    return PlainTextResponse("Frontend not built. Run: cd frontend; npm install; npm run build. Then restart API.")
