import json
import os
import threading
import time
from contextlib import asynccontextmanager, contextmanager

import psycopg2
from psycopg2 import pool as pgpool
from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, Field

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_NAME = os.getenv("DB_NAME", "mydb")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")

# Кеш списку нотаток (cache-aside, у пам'яті процесу). 0 = кеш вимкнено.
CACHE_TTL = float(os.getenv("CACHE_TTL_SECONDS", "0"))

SCHEMA_SQL = [
    """CREATE TABLE IF NOT EXISTS notes (
           id SERIAL PRIMARY KEY,
           text TEXT NOT NULL,
           created_at TIMESTAMPTZ DEFAULT now())""",
    "ALTER TABLE notes ADD COLUMN IF NOT EXISTS author TEXT NOT NULL DEFAULT 'anonymous'",
    "CREATE INDEX IF NOT EXISTS idx_notes_author ON notes (author)",
]

_schema_ready = False
_schema_lock = threading.Lock()
_cache = {}
_cache_lock = threading.Lock()

# Пул з'єднань: кожен екземпляр тримає не більше DB_POOL_MAX з'єднань до бази
# і не пускає до бази більше запитів одночасно, ніж є з'єднань.
POOL_MAX = int(os.getenv("DB_POOL_MAX", "8"))
_pool = None
_pool_lock = threading.Lock()
_pool_sem = threading.BoundedSemaphore(POOL_MAX)


def get_conn():
    return psycopg2.connect(
        host=DB_HOST, dbname=DB_NAME, user=DB_USER,
        password=DB_PASSWORD, connect_timeout=5,
    )


def ensure_schema():
    """Схема створюється один раз на процес. Advisory lock захищає від гонки між екземплярами."""
    global _schema_ready
    if _schema_ready:
        return
    with _schema_lock:
        if _schema_ready:
            return
        conn = get_conn()
        try:
            with conn, conn.cursor() as cur:
                cur.execute("SELECT pg_advisory_xact_lock(727)")
                for sql in SCHEMA_SQL:
                    cur.execute(sql)
        finally:
            conn.close()
        _schema_ready = True


def get_pool():
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                _pool = pgpool.ThreadedConnectionPool(
                    1, POOL_MAX, host=DB_HOST, dbname=DB_NAME, user=DB_USER,
                    password=DB_PASSWORD, connect_timeout=5,
                )
    return _pool


@contextmanager
def db_conn():
    """Бере з'єднання з пулу. Якщо всі зайняті, чекає до 10 секунд."""
    if not _pool_sem.acquire(timeout=10):
        raise RuntimeError("всі з'єднання до бази зайняті")
    conn = None
    try:
        conn = get_pool().getconn()
        yield conn
    finally:
        try:
            if conn is not None:
                get_pool().putconn(conn)
        finally:
            _pool_sem.release()


def run(request, sql, params=(), fetch="all"):
    """Один запит до бази. Лічильник запитів іде в журнал (поле q)."""
    request.state.dbq = getattr(request.state, "dbq", 0) + 1
    try:
        ensure_schema()
        with db_conn() as conn:
            with conn, conn.cursor() as cur:
                cur.execute(sql, params)
                if fetch == "all":
                    return cur.fetchall()
                if fetch == "one":
                    return cur.fetchone()
                return None
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))


def cache_get(key):
    if CACHE_TTL <= 0:
        return None
    with _cache_lock:
        item = _cache.get(key)
        if item and item[0] > time.monotonic():
            return item[1]
        _cache.pop(key, None)
    return None


def cache_put(key, value):
    if CACHE_TTL <= 0:
        return
    with _cache_lock:
        if len(_cache) > 1000:
            _cache.clear()
        _cache[key] = (time.monotonic() + CACHE_TTL, value)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        ensure_schema()
    except Exception as e:
        print(f"DB init failed: {e}", flush=True)
    yield


app = FastAPI(title="Lab 1-2 API", lifespan=lifespan)


@app.middleware("http")
async def access_log(request: Request, call_next):
    """Одна JSON-стрічка на запит у stdout. Звідси Log Analytics рахує p95 латентності і частку влучань у кеш."""
    start = time.perf_counter()
    response = await call_next(request)
    if request.url.path != "/health":
        route = request.scope.get("route")
        print(json.dumps({
            "evt": "req",
            "m": request.method,
            "p": getattr(route, "path", request.url.path),
            "s": response.status_code,
            "ms": round((time.perf_counter() - start) * 1000, 1),
            "c": getattr(request.state, "cache", "-"),
            "q": getattr(request.state, "dbq", 0),
        }), flush=True)
    return response


class NoteIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    author: str = Field(default="anonymous", min_length=1, max_length=50)


@app.get("/")
def read_root():
    try:
        conn = get_conn()
        conn.close()
        return {"status": "success", "message": "Connected to database successfully!"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@app.get("/health")
async def health():
    return {"status": "healthy v2"}


@app.post("/notes", status_code=201)
def create_note(note: NoteIn, request: Request):
    row = run(request, "INSERT INTO notes (text, author) VALUES (%s, %s) RETURNING id",
              (note.text, note.author), fetch="one")
    return {"id": row[0], "text": note.text, "author": note.author}


@app.get("/notes")
def list_notes(request: Request,
               limit: int = Query(20, ge=1, le=100),
               offset: int = Query(0, ge=0)):
    key = (limit, offset)
    cached = cache_get(key)
    if cached is not None:
        request.state.cache = "hit"
        return cached
    rows = run(request,
               "SELECT id, text, author, created_at FROM notes ORDER BY id DESC LIMIT %s OFFSET %s",
               (limit, offset))
    result = [{"id": r[0], "text": r[1], "author": r[2], "created_at": r[3].isoformat()} for r in rows]
    if CACHE_TTL > 0:
        request.state.cache = "miss"
        cache_put(key, result)
    return result


@app.get("/notes/{note_id}")
def get_note(note_id: int, request: Request):
    row = run(request, "SELECT id, text, author, created_at FROM notes WHERE id = %s",
              (note_id,), fetch="one")
    if row is None:
        raise HTTPException(status_code=404, detail="note not found")
    return {"id": row[0], "text": row[1], "author": row[2], "created_at": row[3].isoformat()}


@app.get("/authors/{author}")
def get_author(author: str, request: Request):
    row = run(request, "SELECT count(*), max(created_at) FROM notes WHERE author = %s",
              (author,), fetch="one")
    if row[0] == 0:
        raise HTTPException(status_code=404, detail="author not found")
    return {"author": author, "notes_count": row[0], "last_note_at": row[1].isoformat()}
