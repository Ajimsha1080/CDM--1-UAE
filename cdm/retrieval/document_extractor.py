"""Document Extraction and Intelligence Subsystem for CDM-1.
Supports PDF, DOCX, and TXT file parsing, semantic chunking, and tenant-isolated
knowledge indexing with full cryptographic citation provenance.
"""

from typing import Dict, List, Optional, Any, Tuple
import itertools
from collections import Counter
import os
import io
import zipfile
import re
import time
import hashlib
import sqlite3
import threading
import unicodedata
import logging
from pydantic import BaseModel, Field
from cdm.language import WORD, decode_text, fold_text
from cdm.paths import data_path

logger = logging.getLogger("cdm.retrieval.extractor")


# Lines that name the section they open: a service in a government service guide, a Markdown heading, an article
_HEADINGS = [re.compile(p, re.IGNORECASE) for p in (
    r"^#{1,6}\s+(\S.*)$",
    r"^((?:section|chapter|article|appendix)\s+[\divx]+\b.{0,100})$",
    r"^service\s+name\s*:?\s*(\S.*)$",
    r"^اسم الخدمة\s*:?\s*(\S.*)$",
    r"^(?:الخدمة الرئيسية|الخدمة الفرعية)\s*:\s*(\S.*)$",  # without the colon, also the header of a table
    r"^الخدمة\s*:\s*(\S.*?)\s+اسم$",  # how 'اسم الخدمة: ...' comes out of some right-to-left PDFs
    r"^((?:المادة|مادة|الباب|الفصل)\s*\(?\s*[\d٠-٩]+.{0,100})$",
)]
# A form's own label, alone on its line where a cell wrapped: 'main service name' names no service. Read as a heading, it
# became the name of every page after it, and a fee no longer said which service it was for
_LABEL_ONLY = re.compile(r"^(?:الرئيسية|الفرعية|main|sub)\W*$", re.IGNORECASE)
# A form that names its main service and its sub-service, each before its label as right-to-left tables come out
_MAIN_SERVICE = re.compile(r"^(.*?)\s*اسم الخدمة الرئيسية$")
_SUB_SERVICE = re.compile(r"^(.*?)\s*اسم الخدمة الفرعية$")
_MAX_HEADING = 160
# A filled-in field of a service form, its label after it as right-to-left tables come out: no name of a service
_FIELD_VALUE = re.compile(
    r"(?:وصف الخدمة|نوع الخدمة|تصنيف الخدمة|قنوات تقديم الخدمة|مراكز الخدمة|مخرج الخدمة|فئات المتعاملين المستهدفة)$")
_FORM_START = re.compile(r"وصف الخدمة")  # the first field of a form: a page that has it starts a service
_AMOUNT = re.compile(r"\w\W*\s\d")  # a number after a word: a fee or a period, not a name (a list number comes first)
_FOOT_LINES = 5
_RUNNING_LINE = 5  # a line on this many pages is a running line or a field, not one service's name
_MAX_UNPACKED_BYTES = 200 * 1024 * 1024
# A line of a table of contents: a title, dots, a page number (on either side, in right-to-left text)
_CONTENTS_LINE = re.compile(r"\.{5,}\s*\d+\s*$|^\s*\d+\s.*\.{5,}\s*$")


def _heading(line: str) -> Optional[str]:
    line = " ".join(line.split())
    for pattern in _HEADINGS:
        m = pattern.match(line)
        if m and not _LABEL_ONLY.match(m.group(1)):
            return m.group(1).strip()[:_MAX_HEADING]
    return None


def _service_name(page: str) -> Optional[str]:
    """The service a page's form is for, 'main: sub' when the two differ; None for a page that is no such form."""
    main = sub = None
    lines = [" ".join(line.split()) for line in page.split("\n")[:20] if line.strip()]
    for i, line in enumerate(lines):
        for kind in (_MAIN_SERVICE, _SUB_SERVICE):
            m = kind.match(line)
            if not m:
                continue
            found = m.group(1) or (lines[i - 1] if i else "")  # the label alone: its value is the line before
            if found and not (_MAIN_SERVICE.match(found) or _SUB_SERVICE.match(found)):
                if kind is _MAIN_SERVICE:
                    main = main or found
                else:
                    sub = sub or found
    if not sub:
        return None
    return (sub if not main or main == sub else f"{main}: {sub}")[:_MAX_HEADING]


def _without_contents_table(text: str) -> str:
    """The text without its table of contents: it names every section and answers nothing, so it was found first."""
    lines = text.split("\n")
    listed = [bool(_CONTENTS_LINE.search(line)) for line in lines]
    if sum(listed) < 3 or all(listed):
        return text
    return "\n".join(line for line, drop in zip(lines, listed) if not drop)


def _sections(text: str) -> List[Tuple[Optional[str], str]]:
    """The text cut where a line names a section: (name, text with that line). No such line: one unnamed section."""
    out: List[Tuple[Optional[str], List[str], bool]] = []
    name, lines, has_body, fenced = None, [], False, False
    for line in text.split("\n"):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        found = None if fenced else _heading(line)  # '# comment' in a code block is no heading
        if found:
            if has_body:
                out.append((name, lines, True))
                lines, has_body = [], False
            name = found  # a heading right under another one: one section, named by the closer one
        elif line.strip():
            has_body = True
        lines.append(line)
    out.append((name, lines, has_body))
    return [(n, "\n".join(ls)) for n, ls, _ in out if any(x.strip() for x in ls)]


def _line_key(line: str) -> str:
    """A line as compared across pages: page numbers differ, the rest of a running header does not."""
    return " ".join(re.sub(r"\d+", " ", line).split())


def _repeated_lines(text: str) -> set:
    """Lines that stand on three pages (blocks of text) or more: running headers and the labels of a form."""
    pages = Counter(key for block in text.split("\n\n") for key in {_line_key(line) for line in block.split("\n")} if key)
    return {key for key, n in pages.items() if n >= 3}


def _page_title(page: str, repeated: set) -> Optional[str]:
    """What a page of a form-like document is about: the service its form names, else its first line that is neither a
    header nor a form label."""
    service = _service_name(page)
    if service:
        return service
    for line in page.split("\n")[:15]:
        key = _line_key(line)
        if len(key) >= 5 and key not in repeated:
            return " ".join(line.split())[:_MAX_HEADING]
    return None


def _name_key(line: str) -> str:
    """A line as a name is compared: letters only, so list numbers, stretched letters and brackets do not matter."""
    return " ".join(re.findall(r"[^\W\d_]+", fold_text(unicodedata.normalize("NFKC", line).replace("\u0640", ""))))


def _page_titles(blocks: List[str], repeated: set, long_page: int) -> List[Tuple[Optional[str], bool]]:
    """The title of each long page (None for a short one), and whether it was found away from the page's top.

    Some guides print a service's name at the foot of its page. The page then opens with a filled-in field ('from the
    company to individuals' + 'service type'), which became its name, and the fee on it no longer said which service it
    was for. For such a page the name is read from the foot, and only when the same line stands elsewhere in the
    document too; a page that only carries a form on has the name of the page before; otherwise it keeps its first line."""
    count = Counter(key for block in blocks for key in {_name_key(line) for line in block.split("\n")} if key)
    titles: List[Tuple[Optional[str], bool]] = []
    before: Optional[str] = None
    for block in blocks:
        title = _page_title(block, repeated) if len(block) > long_page else None
        named = None
        if title and _FIELD_VALUE.search(title):
            for line in reversed([line for line in block.split("\n") if line.strip()][-_FOOT_LINES:]):
                if not 2 <= count[_name_key(line)] < _RUNNING_LINE or _FIELD_VALUE.search(line.strip()) or _AMOUNT.search(line):
                    break
                named = " ".join(line.split())[:_MAX_HEADING]  # the topmost line of a name printed over several
            if named is None and not _FORM_START.search(block):
                named = before
        titles.append((named or title, named is not None))
        before = named or (title if title and not _FIELD_VALUE.search(title) else None)
    return titles


def _repair_stretched_letters(text: str) -> str:
    """Some Arabic PDFs store the stroke that stretches a word as the letter seen: 'خسسدمسسات' for 'خدمات', 'رسسسسوم'
    for 'رسوم'. No Arabic word has three in a row, so only a text that has them is repaired. Whether a run hides a real
    seen is settled by the spelling the document uses elsewhere; failing that, a run of two is left alone."""
    if not re.search("س{3}", text):
        return text
    known = {w for w in WORD.findall(text) if "سس" not in w}
    doubled = {w for w in WORD.findall(text) if "سس" in w and "سسس" not in w}

    def repair(m: "re.Match") -> str:
        word = m.group(0)
        parts = re.split("(س{2,})", word)
        runs = parts[1::2]
        if not runs or len(runs) > 6:
            return word
        for fill in itertools.product(("س", ""), repeat=len(runs)):
            candidate = "".join(a + b for a, b in itertools.zip_longest(parts[::2], fill, fillvalue=""))
            if candidate in known:
                return candidate
        if "سسس" not in word:
            return word
        twice = re.sub("س{3,}", "سس", word)
        if twice in doubled:
            return twice
        # Unknown word: after another letter of seen's shape the run is only the stroke
        return re.sub("س{3,}", "س", re.sub("(?<=[شصض])س{3,}", "", word))

    return WORD.sub(repair, text)


class ExtractedChunk(BaseModel):
    """Chunk of extracted text with structural provenance."""
    chunk_index: int
    content: str
    char_count: int
    word_count: int
    sha256: str


class DocumentMetadata(BaseModel):
    """Metadata describing an uploaded and indexed enterprise document."""
    doc_id: str
    tenant_id: str
    filename: str
    file_type: str  # 'pdf', 'docx', 'txt', 'md', 'json'
    file_size_bytes: int
    title: str
    source_repository: str = "Enterprise Knowledge Repository"
    version: str = "1.0.0"
    uploaded_at: float = Field(default_factory=time.time)
    sha256_hash: str
    chunk_count: int = 0
    total_characters: int = 0


class DocumentExtractor:
    """Extracts raw textual content and structured sections from PDF, DOCX, and text documents."""

    @staticmethod
    def extract_from_bytes(file_bytes: bytes, filename: str) -> Tuple[str, Dict[str, Any]]:
        """Extracts text content and metadata from raw bytes based on file extension.
        Returns (extracted_text, metadata_dict).
        """
        ext = os.path.splitext(filename)[1].lower().strip(".")
        meta: Dict[str, Any] = {"file_type": ext, "file_size": len(file_bytes)}

        if ext == "pdf":
            text = DocumentExtractor._extract_pdf(file_bytes, meta)
        elif ext in ("docx", "doc"):
            text = DocumentExtractor._extract_docx(file_bytes, meta)
        else:
            # Default plain text / markdown / json / csv
            text = DocumentExtractor._extract_text(file_bytes, meta)

        return text.strip(), meta

    @staticmethod
    def _extract_pdf(file_bytes: bytes, meta: Dict[str, Any]) -> str:
        """Extracts text from PDF bytes using pypdf."""
        try:
            import pypdf
            reader = pypdf.PdfReader(io.BytesIO(file_bytes))
            meta["page_count"] = len(reader.pages)
            pages_text = []
            for idx, page in enumerate(reader.pages):
                page_str = page.extract_text() or ""
                pages_text.append(page_str.strip())
            return _repair_stretched_letters("\n\n".join(pages_text))
        except Exception as e:
            logger.error(f"PDF extraction error: {e}")
            raise ValueError(f"Failed to extract PDF content: {e}")

    @staticmethod
    def _extract_docx(file_bytes: bytes, meta: Dict[str, Any]) -> str:
        """Extracts text from DOCX bytes using python-docx."""
        try:
            import docx
            with zipfile.ZipFile(io.BytesIO(file_bytes)) as packed:  # a small file can unpack to gigabytes
                if sum(part.file_size for part in packed.infolist()) > _MAX_UNPACKED_BYTES:
                    raise ValueError("the document is too large once unpacked")
            doc = docx.Document(io.BytesIO(file_bytes))
            paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
            meta["paragraph_count"] = len(paragraphs)
            return "\n\n".join(paragraphs)
        except Exception as e:
            logger.error(f"DOCX extraction error: {e}")
            raise ValueError(f"Failed to extract DOCX content: {e}")

    @staticmethod
    def _extract_text(file_bytes: bytes, meta: Dict[str, Any]) -> str:
        """Extracts text from plain text formats: UTF-8, older Windows Arabic (cp1256) files, else Latin-1."""
        return decode_text(file_bytes)

    @staticmethod
    def chunk_text(text: str, chunk_size: int = 500, overlap: int = 100) -> List[ExtractedChunk]:
        """Splits extracted text into overlapping semantic chunks for vector and lexical indexing.

        A chunk never mixes two named sections, and each begins with its section's name. Without it, a fee stood in
        one chunk and the service it is for in another: asked what one TDRA service costs, the first passage found
        was another service's fee."""
        if not text:
            return []

        text = _without_contents_table(text)
        sections = _sections(text)
        named = sum(len(section) for name, section in sections if name) > len(text) / 2
        # Pages of a guide whose sections have no name lines: a long page's pieces are named by the page's own title
        repeated = set() if named else _repeated_lines(text)
        chunks: List[str] = []
        for name, section in sections:
            blocks = [section]
            if name is None and repeated:
                blocks = [b for b in section.split("\n\n") if b.strip()]
            titles = _page_titles(blocks, repeated, chunk_size) if name is None and repeated else [(name, False)] * len(blocks)
            for block, (title, elsewhere) in zip(blocks, titles):
                for piece in DocumentExtractor._split_section(block, chunk_size, overlap):
                    # A passage is known by its first line, so a name from elsewhere on the page always goes first
                    has_name = title is None or (title in " ".join(piece.split()) and not elsewhere)
                    chunks.append(piece if has_name else f"{title}\n{piece}")

        if not chunks:
            chunks = [text[:chunk_size]]

        result: List[ExtractedChunk] = []
        for idx, c in enumerate(chunks):
            c_clean = c.strip()
            c_hash = hashlib.sha256(c_clean.encode("utf-8")).hexdigest()
            result.append(
                ExtractedChunk(
                    chunk_index=idx + 1,
                    content=c_clean,
                    char_count=len(c_clean),
                    word_count=len(c_clean.split()),
                    sha256=c_hash,
                )
            )

        return result

    @staticmethod
    def _split_section(text: str, chunk_size: int, overlap: int) -> List[str]:
        """One section's text in pieces of at most chunk_size characters, along paragraph boundaries if possible."""
        raw_paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
        chunks: List[str] = []

        current_buf = ""
        for p in raw_paragraphs:
            if len(current_buf) + len(p) + 2 <= chunk_size:
                current_buf = f"{current_buf}\n\n{p}".strip()
            else:
                if current_buf:
                    chunks.append(current_buf)
                if len(p) > chunk_size:
                    # Break long paragraphs into overlapping windows, cut between words: cut inside one, a passage
                    # began "kflow (their weights..." and was shown to people as an answer
                    start = 0
                    while start < len(p):
                        end = min(start + chunk_size, len(p))
                        if end < len(p):
                            cut = p.rfind(" ", start + chunk_size // 2, end)
                            if cut > start:
                                end = cut
                        chunks.append(p[start:end].strip())
                        if end >= len(p):
                            break
                        space = p.find(" ", max(start + 1, end - overlap), end)
                        start = space + 1 if space != -1 else end
                    current_buf = ""
                else:
                    current_buf = p

        if current_buf:
            chunks.append(current_buf)
        return chunks


class TenantDocumentManager:
    """Manages persistent document indexing, lifecycle operations, and tenant isolation."""

    def __init__(self, db_path: Optional[str] = None):
        db_path = self.db_path = db_path or data_path("cognitive_memory.db")
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _init_db(self) -> None:
        with self._lock:
            conn = self._get_connection()
            try:
                with conn:
                    conn.execute("""
                        CREATE TABLE IF NOT EXISTS tenant_documents (
                            doc_id TEXT NOT NULL,
                            tenant_id TEXT NOT NULL,
                            filename TEXT NOT NULL,
                            file_type TEXT NOT NULL,
                            file_size_bytes INTEGER NOT NULL,
                            title TEXT NOT NULL,
                            source_repository TEXT NOT NULL,
                            version TEXT NOT NULL,
                            uploaded_at REAL NOT NULL,
                            sha256_hash TEXT NOT NULL,
                            chunk_count INTEGER NOT NULL,
                            total_characters INTEGER NOT NULL,
                            raw_text TEXT NOT NULL,
                            chunks_json TEXT NOT NULL,
                            PRIMARY KEY (tenant_id, doc_id)
                        );
                    """)
                    # Data-preserving migration from legacy single-column PK (doc_id)
                    cols = conn.execute("PRAGMA table_info(tenant_documents);").fetchall()
                    pk_cols = [c["name"] for c in cols if c["pk"] > 0]
                    if pk_cols == ["doc_id"]:
                        conn.execute("""
                            CREATE TABLE tenant_documents_new (
                                doc_id TEXT NOT NULL,
                                tenant_id TEXT NOT NULL,
                                filename TEXT NOT NULL,
                                file_type TEXT NOT NULL,
                                file_size_bytes INTEGER NOT NULL,
                                title TEXT NOT NULL,
                                source_repository TEXT NOT NULL,
                                version TEXT NOT NULL,
                                uploaded_at REAL NOT NULL,
                                sha256_hash TEXT NOT NULL,
                                chunk_count INTEGER NOT NULL,
                                total_characters INTEGER NOT NULL,
                                raw_text TEXT NOT NULL,
                                chunks_json TEXT NOT NULL,
                                PRIMARY KEY (tenant_id, doc_id)
                            );
                        """)
                        conn.execute("""
                            INSERT OR IGNORE INTO tenant_documents_new (
                                doc_id, tenant_id, filename, file_type, file_size_bytes,
                                title, source_repository, version, uploaded_at, sha256_hash,
                                chunk_count, total_characters, raw_text, chunks_json
                            )
                            SELECT doc_id, tenant_id, filename, file_type, file_size_bytes,
                                   title, source_repository, version, uploaded_at, sha256_hash,
                                   chunk_count, total_characters, raw_text, chunks_json
                            FROM tenant_documents;
                        """)
                        conn.execute("DROP TABLE tenant_documents;")
                        conn.execute("ALTER TABLE tenant_documents_new RENAME TO tenant_documents;")
                    conn.execute("CREATE INDEX IF NOT EXISTS idx_docs_tenant ON tenant_documents (tenant_id);")
            finally:
                conn.close()

    def index_uploaded_file(
        self,
        tenant_id: str,
        filename: str,
        file_bytes: bytes,
        title: Optional[str] = None,
        source_repository: str = "Enterprise Knowledge Repository",
        version: str = "1.0.0",
        doc_id: Optional[str] = None,
    ) -> Tuple[DocumentMetadata, List[ExtractedChunk]]:
        """Extracts, chunks, and persists an uploaded file with tenant isolation."""
        text, meta = DocumentExtractor.extract_from_bytes(file_bytes, filename)
        chunks = DocumentExtractor.chunk_text(text)
        sha256_hash = hashlib.sha256(file_bytes).hexdigest()

        d_id = doc_id or f"doc_{sha256_hash[:12]}"
        doc_title = title or os.path.splitext(filename)[0].replace("_", " ").title()
        ext = meta.get("file_type", "txt")
        now = time.time()

        doc_meta = DocumentMetadata(
            doc_id=d_id,
            tenant_id=tenant_id,
            filename=filename,
            file_type=ext,
            file_size_bytes=len(file_bytes),
            title=doc_title,
            source_repository=source_repository,
            version=version,
            uploaded_at=now,
            sha256_hash=sha256_hash,
            chunk_count=len(chunks),
            total_characters=len(text),
        )

        import json
        chunks_json = json.dumps([c.model_dump() for c in chunks])

        with self._lock:
            conn = self._get_connection()
            try:
                with conn:
                    conn.execute("""
                        INSERT INTO tenant_documents (
                            doc_id, tenant_id, filename, file_type, file_size_bytes,
                            title, source_repository, version, uploaded_at, sha256_hash,
                            chunk_count, total_characters, raw_text, chunks_json
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(tenant_id, doc_id) DO UPDATE SET
                            filename = excluded.filename,
                            file_type = excluded.file_type,
                            file_size_bytes = excluded.file_size_bytes,
                            title = excluded.title,
                            source_repository = excluded.source_repository,
                            version = excluded.version,
                            uploaded_at = excluded.uploaded_at,
                            sha256_hash = excluded.sha256_hash,
                            chunk_count = excluded.chunk_count,
                            total_characters = excluded.total_characters,
                            raw_text = excluded.raw_text,
                            chunks_json = excluded.chunks_json;
                    """, (
                        d_id, tenant_id, filename, ext, len(file_bytes),
                        doc_title, source_repository, version, now, sha256_hash,
                        len(chunks), len(text), text, chunks_json
                    ))
            finally:
                conn.close()

        return doc_meta, chunks

    def list_documents(self, tenant_id: str) -> List[DocumentMetadata]:
        """Lists all uploaded documents for a tenant."""
        with self._lock:
            conn = self._get_connection()
            try:
                cursor = conn.execute("""
                    SELECT doc_id, tenant_id, filename, file_type, file_size_bytes,
                           title, source_repository, version, uploaded_at, sha256_hash,
                           chunk_count, total_characters
                    FROM tenant_documents
                    WHERE tenant_id = ?
                    ORDER BY uploaded_at DESC;
                """, (tenant_id,))
                rows = cursor.fetchall()
                results = []
                for r in rows:
                    results.append(DocumentMetadata(**dict(r)))
                return results
            finally:
                conn.close()

    def iter_indexable_documents(self) -> List[Tuple[str, Dict[str, Any]]]:
        """Returns (tenant_id, document) pairs in the retriever's index format, for rebuilding the search index."""
        import json
        with self._lock:
            conn = self._get_connection()
            try:
                rows = conn.execute(
                    "SELECT doc_id, tenant_id, title, source_repository, version, chunks_json FROM tenant_documents;"
                ).fetchall()
            finally:
                conn.close()
        return [
            (
                r["tenant_id"],
                {
                    "doc_id": r["doc_id"],
                    "title": r["title"],
                    "source_repository": r["source_repository"],
                    "version": r["version"],
                    "chunks": [c["content"] for c in json.loads(r["chunks_json"])],
                },
            )
            for r in rows
        ]

    def get_document(self, doc_id: str, tenant_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves complete document content and chunks for a tenant."""
        with self._lock:
            conn = self._get_connection()
            try:
                cursor = conn.execute("""
                    SELECT * FROM tenant_documents
                    WHERE doc_id = ? AND tenant_id = ?;
                """, (doc_id, tenant_id))
                row = cursor.fetchone()
                if not row:
                    return None
                data = dict(row)
                import json
                data["chunks"] = json.loads(data["chunks_json"])
                return data
            finally:
                conn.close()

    def delete_document(self, doc_id: str, tenant_id: str) -> bool:
        """Deletes a document and its chunks for a tenant."""
        with self._lock:
            conn = self._get_connection()
            try:
                with conn:
                    cursor = conn.execute("""
                        DELETE FROM tenant_documents
                        WHERE doc_id = ? AND tenant_id = ?;
                    """, (doc_id, tenant_id))
                    return cursor.rowcount > 0
            finally:
                conn.close()
