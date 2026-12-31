"""Lightweight knowledge base: markdown ingest -> section chunking -> bigram index -> retrieval.

Storage is SQLite (single file, no external service), so the whole system can be
shipped as one FastAPI process. Chinese text is indexed by character bigrams plus
ASCII tokens, which avoids FTS5 tokenizer limitations for CJK.
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parent
DOCS_DIR = ROOT / "documents"
DEFAULT_DB = ROOT / "kb.sqlite3"

STOP_CHARS = set(" \t\r\n，。；：、（）()《》「」『』【】[]{}·-—_/\\|,.;:!?！？\"")


def _locked(fn):
    """Serialize SQLite access across FastAPI worker threads."""
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return fn(self, *args, **kwargs)
    return wrapper


def _tokens(text: str) -> List[str]:
    """Generate CJK bigrams + unigrams and ASCII word tokens."""
    text = text.lower()
    tokens: List[str] = []
    for word in re.findall(r"[a-z0-9_\-]+", text):
        if len(word) >= 2:
            tokens.append(word)
    han = "".join(ch for ch in text if ch not in STOP_CHARS)
    for i in range(len(han) - 1):
        tokens.append(han[i : i + 2])
    if len(han) == 1:
        tokens.append(han)
    return tokens


@dataclass
class Chunk:
    doc_id: str
    title: str
    category: str
    section: str
    content: str
    chunk_id: str = ""

    def __post_init__(self) -> None:
        if not self.chunk_id:
            self.chunk_id = f"{self.doc_id}::{self.section}"


class KnowledgeBase:
    """Ingest markdown docs into SQLite and retrieve grounded chunks with citations."""

    def __init__(self, db_path: Optional[Path] = None, docs_dir: Optional[Path] = None) -> None:
        self.db_path = Path(db_path or DEFAULT_DB)
        self.docs_dir = Path(docs_dir or DOCS_DIR)
        self._conn: Optional[sqlite3.Connection] = None
        self._lock = threading.RLock()
        self.ingest()

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
        return self._conn

    def _init_schema(self) -> None:
        cur = self.conn.cursor()
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS chunks (
                chunk_id TEXT PRIMARY KEY,
                doc_id TEXT NOT NULL,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                section TEXT NOT NULL,
                content TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS postings (
                token TEXT NOT NULL,
                chunk_id TEXT NOT NULL,
                tf INTEGER NOT NULL,
                PRIMARY KEY (token, chunk_id)
            );
            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )
        self.conn.commit()

    @staticmethod
    def parse_markdown(path: Path) -> Tuple[str, str, List[Tuple[str, str]]]:
        raw = path.read_text(encoding="utf-8")
        lines = raw.splitlines()
        title = path.stem
        category = "知识库"
        sections: List[Tuple[str, List[str]]] = []
        current = "概述"
        buffer: List[str] = []
        for line in lines:
            if line.startswith("# "):
                title = line[2:].strip()
                continue
            if line.startswith("## "):
                if buffer:
                    sections.append((current, buffer))
                current = line[3:].strip()
                buffer = []
                continue
            if line.startswith("> 分类："):
                category = line.split("：", 1)[1].strip()
                continue
            if line.strip():
                buffer.append(line.strip())
        if buffer:
            sections.append((current, buffer))
        return title, category, [(sec, "\n".join(body)) for sec, body in sections]

    @_locked
    def ingest(self) -> int:
        """(Re)build index from markdown documents. Returns number of chunks."""
        self._init_schema()
        cur = self.conn.cursor()
        cur.execute("DELETE FROM chunks")
        cur.execute("DELETE FROM postings")
        chunks: List[Chunk] = []
        for path in sorted(self.docs_dir.glob("*.md")):
            title, category, sections = self.parse_markdown(path)
            doc_id = path.stem
            for section, content in sections:
                chunks.append(Chunk(doc_id=doc_id, title=title, category=category,
                                    section=section, content=content))
        cur.executemany(
            "INSERT INTO chunks (chunk_id, doc_id, title, category, section, content) VALUES (?,?,?,?,?,?)",
            [(c.chunk_id, c.doc_id, c.title, c.category, c.section, c.content) for c in chunks],
        )
        df: Dict[str, int] = {}
        term_freqs: List[Tuple[str, str, int]] = []
        for c in chunks:
            toks = _tokens(f"{c.title} {c.section} {c.content}")
            counts: Dict[str, int] = {}
            for tok in toks:
                counts[tok] = counts.get(tok, 0) + 1
            for tok, tf in counts.items():
                df[tok] = df.get(tok, 0) + 1
                term_freqs.append((tok, c.chunk_id, tf))
        n = max(len(chunks), 1)
        rows = [
            (tok, cid, tf, math.log((n - df[tok] + 0.5) / (df[tok] + 0.5) + 1.0))
            for tok, cid, tf in term_freqs
        ]
        cur.executemany(
            "INSERT INTO postings (token, chunk_id, tf) VALUES (?,?,?)",
            [(tok, cid, tf) for tok, cid, tf, _ in rows],
        )
        cur.execute("CREATE INDEX IF NOT EXISTS idx_postings_token ON postings(token)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_postings_chunk ON postings(chunk_id)")
        cur.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('idf', ?)",
                    (json.dumps({k: round(v, 6) for k, v in
                                 {tok: math.log((n - df[tok] + 0.5) / (df[tok] + 0.5) + 1.0)
                                  for tok in df}.items()}, ensure_ascii=False),))
        cur.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('chunk_count', ?)", (str(len(chunks)),))
        self.conn.commit()
        return len(chunks)

    @_locked
    def documents(self) -> List[Dict[str, Any]]:
        cur = self.conn.cursor()
        cur.execute("SELECT DISTINCT doc_id, title, category FROM chunks ORDER BY doc_id")
        return [dict(r) for r in cur.fetchall()]

    @_locked
    def chunks(self) -> List[Dict[str, Any]]:
        cur = self.conn.cursor()
        cur.execute("SELECT chunk_id, doc_id, title, category, section, content FROM chunks ORDER BY chunk_id")
        return [dict(r) for r in cur.fetchall()]

    @_locked
    def search(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """BM25-like retrieval over bigram/token postings with citation ids."""
        q_tokens = _tokens(query)
        if not q_tokens:
            return []
        cur = self.conn.cursor()
        row = cur.execute("SELECT value FROM meta WHERE key='idf'").fetchone()
        idf: Dict[str, float] = json.loads(row["value"]) if row else {}
        avg_len = 120.0
        scores: Dict[str, float] = {}
        matched: Dict[str, set] = {}
        for tok in set(q_tokens):
            rows = cur.execute(
                "SELECT p.chunk_id, p.tf, c.content FROM postings p "
                "JOIN chunks c ON c.chunk_id = p.chunk_id WHERE p.token=?",
                (tok,),
            ).fetchall()
            weight = idf.get(tok, 1.0)
            for r in rows:
                cid = r["chunk_id"]
                dl = max(len(r["content"]), 1)
                norm_tf = (r["tf"] * (1.2 + 1)) / (r["tf"] + 1.2 * (1 - 0.75 + 0.75 * dl / avg_len))
                scores[cid] = scores.get(cid, 0.0) + weight * norm_tf
                matched.setdefault(cid, set()).add(tok)
        if not scores:
            return []
        top = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)[:top_k]
        results: List[Dict[str, Any]] = []
        for cid, score in top:
            c = cur.execute(
                "SELECT chunk_id, doc_id, title, category, section, content FROM chunks WHERE chunk_id=?",
                (cid,),
            ).fetchone()
            if not c:
                continue
            item = dict(c)
            item["score"] = round(score, 4)
            item["matched_terms"] = sorted(matched.get(cid, set()))[:12]
            item["citation"] = f"[{c['doc_id']}#{c['section']}]"
            results.append(item)
        return results

    def retrieve_for_agent(self, agent_id: str, sku: str = "", store: str = "", top_k: int = 2) -> List[Dict[str, Any]]:
        queries = {
            "A1": "销售速度 促销日剔除 口径",
            "A2": "现货 货架 后仓 需盘点 在途分离",
            "A3": "在途 预计到货 延迟风险 不计入现货",
            "A4": "邻店 可调 调拨规则 未查到",
            "A5": "汇合 人工决策 建议草稿 人工确认 治理",
        }
        query = f"{queries.get(agent_id, '')} {sku} {store}".strip()
        return self.search(query, top_k=top_k)


def get_kb() -> KnowledgeBase:
    """Singleton for the web app."""
    global _KB
    if _KB is None:
        _KB = KnowledgeBase()
    return _KB


_KB: Optional[KnowledgeBase] = None
