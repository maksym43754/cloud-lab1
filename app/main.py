import os
from contextlib import asynccontextmanager

import psycopg2
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_NAME = os.getenv("DB_NAME", "mydb")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")


def get_conn():
    return psycopg2.connect(
        host=DB_HOST, dbname=DB_NAME, user=DB_USER,
        password=DB_PASSWORD, connect_timeout=5,
    )


def init_db():
    conn = get_conn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                """CREATE TABLE IF NOT EXISTS notes (
                       id SERIAL PRIMARY KEY,
                       text TEXT NOT NULL,
                       created_at TIMESTAMPTZ DEFAULT now())"""
            )
    finally:
        conn.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        init_db()
    except Exception as e:
        print(f"DB init failed: {e}")
    yield


app = FastAPI(title="Lab 1 API", lifespan=lifespan)


class NoteIn(BaseModel):
    text: str


@app.get("/")
def read_root():
    try:
        conn = get_conn()
        conn.close()
        return {"status": "success", "message": "Connected to database successfully!"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@app.get("/health")
def health():
    return {"status": "healthy v2"}


@app.post("/notes", status_code=201)
def create_note(note: NoteIn):
    try:
        init_db()
        conn = get_conn()
        try:
            with conn, conn.cursor() as cur:
                cur.execute("INSERT INTO notes (text) VALUES (%s) RETURNING id", (note.text,))
                return {"id": cur.fetchone()[0], "text": note.text}
        finally:
            conn.close()
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))


@app.get("/notes")
def list_notes():
    try:
        init_db()
        conn = get_conn()
        try:
            with conn, conn.cursor() as cur:
                cur.execute("SELECT id, text, created_at FROM notes ORDER BY id")
                return [{"id": r[0], "text": r[1], "created_at": r[2].isoformat()} for r in cur.fetchall()]
        finally:
            conn.close()
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))