import html, io, json, re, sqlite3
from pathlib import Path
from string.templatelib import Interpolation, Template, convert
from typing import Any
from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, Response
from xhtml2pdf import pisa
from xhtml2pdf.files import pisaFileObject

if _gnf := getattr(pisaFileObject, "getNamedFile", None):
    pisaFileObject.getNamedFile = lambda s: s.uri if s.uri in (REG_FONT, BOLD_FONT) else _gnf(s)
try:
    from xhtml2pdf.config.resources import PERMISSIVE_POLICY, ResourceAccessPolicy
    try: POLICY = ResourceAccessPolicy(allow_local_outside_base=True)
    except TypeError: POLICY = PERMISSIVE_POLICY
except ImportError: POLICY = None

DB, RX = "templates.db", re.compile(r"\{([a-zA-Z_]\w*)(?:!([ars]))?(?::([^};\s]+))?\}")
FDIRS = [".", "fonts", "C:/Windows/Fonts", "/System/Library/Fonts", "/Library/Fonts", "/usr/share/fonts"]
FKEYS = ("dejavusans.", "arial.", "liberationsans-regular", "freesans.", "noto", "tahoma.", "segoeui.")

def find_fonts() -> tuple[str, str]:
    exact = ["DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/TTF/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/freefont/FreeSans.ttf"]
    reg = next((str(Path(p).resolve()) for p in exact if Path(p).is_file()), "")
    if not reg:
        ttfs = [p for d in FDIRS if Path(d).exists() for p in Path(d).rglob("*.ttf")]
        reg = next((str(p.resolve()) for k in FKEYS for p in ttfs if k in p.name.lower()), "")
    bold = next((str(p.resolve()) for p in [Path(reg).with_name(n) for n in ("DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf", "LiberationSans-Bold.ttf", "FreeSansBold.ttf", "segoeuib.ttf")] if reg and p.is_file()), reg)
    if not reg: print("WARNING: Cyrillic TTF font not found; place DejaVuSans.ttf next to pdf_server.py")
    return reg, bold

REG_FONT, BOLD_FONT = find_fonts()
with sqlite3.connect(DB) as _c:
    _c.execute("CREATE TABLE IF NOT EXISTS templates (id INTEGER PRIMARY KEY, name TEXT NOT NULL, html TEXT NOT NULL)")
    if not _c.execute("SELECT 1 FROM templates LIMIT 1").fetchone():
        _c.execute("INSERT INTO templates (name, html) VALUES (?, ?)", ("Пример счета", "<h1>Счет №{num}</h1><p>Клиент: <b>{client}</b></p><p>Сумма: {amount:.2f} руб.</p>"))

def q(sql: str, args: tuple = (), one: bool = False) -> Any:
    with sqlite3.connect(DB) as c:
        cur = c.execute(sql, args)
        return cur.lastrowid if sql.lstrip().startswith("INSERT") else (cur.fetchone() if one else cur.fetchall())

def get_row(tid: int) -> tuple[int, str, str]:
    if row := q("SELECT id, name, html FROM templates WHERE id=?", (tid,), one=True): return row
    raise HTTPException(404, "Template not found")

def to_dict(r: tuple[int, str, str]) -> dict[str, Any]:
    return {"id": r[0], "name": r[1], "html": r[2], "fields": list(dict.fromkeys(m.group(1) for m in RX.finditer(r[2])))}

def fmt(i: Interpolation) -> str:
    v = convert(i.value, i.conversion)
    try: s = format(v, i.format_spec)
    except (ValueError, TypeError):
        try: s = format(float(v), i.format_spec)
        except (ValueError, TypeError): s = str(v)
    return html.escape(s)

def render_t(tpl: Template) -> str:
    return "".join(p if isinstance(p, str) else (render_t(p.value) if isinstance(p.value, Template) else fmt(p)) for p in tpl)

def render_html(raw: str, params: dict[str, Any]) -> str:
    parts, pos = [], 0
    for m in RX.finditer(raw):
        parts.extend([raw[pos:m.start()], Interpolation(params.get(m.group(1), f"{{{m.group(1)}}}"), m.group(1), m.group(2), m.group(3) or "")])
        pos = m.end()
    body = Template(*parts, raw[pos:])
    fcss = "@font-face{font-family:Doc;src:url('doc.ttf');}@font-face{font-family:Doc;font-weight:bold;src:url('doc_b.ttf');}html,body,*,h1,h2,h3,p,b,strong,i,em,div,span,li,td,th{font-family:Doc;}" if REG_FONT else ""
    css = Template(f"<style>{fcss}.ql-align-center{{text-align:center;}}.ql-align-right{{text-align:right;}}</style>")
    return render_t(t"<!DOCTYPE html><html><head><meta charset='utf-8'>{css}</head><body>{body}</body></html>")

def link_cb(uri: str, _rel: str) -> str:
    return REG_FONT if uri.endswith("doc.ttf") else (BOLD_FONT if uri.endswith("doc_b.ttf") else uri)

app = FastAPI(title="PDF Template Service")
@app.get("/")
def index() -> FileResponse: return FileResponse("index.html")
@app.get("/templates")
def list_templates() -> list[dict[str, Any]]: return [to_dict(r) for r in q("SELECT id, name, html FROM templates ORDER BY id DESC")]
@app.post("/templates", status_code=201)
def create_template(p: dict[str, str] = Body(...)) -> dict[str, Any]: return to_dict(get_row(q("INSERT INTO templates (name, html) VALUES (?, ?)", (p.get("name", "Untitled"), p.get("html", "")))))
@app.get("/templates/{tid}")
def read_template(tid: int) -> dict[str, Any]: return to_dict(get_row(tid))
@app.put("/templates/{tid}")
def update_template(tid: int, p: dict[str, str] = Body(...)) -> dict[str, Any]:
    r = get_row(tid)
    q("UPDATE templates SET name=?, html=? WHERE id=?", (p.get("name", r[1]), p.get("html", r[2]), tid))
    return to_dict(get_row(tid))
@app.delete("/templates/{tid}")
def delete_template(tid: int) -> dict[str, int]:
    get_row(tid)
    q("DELETE FROM templates WHERE id=?", (tid,))
    return {"deleted": tid}
@app.post("/render/{tid}")
def render_pdf(tid: int, params: dict[str, Any] = Body(default={})) -> Response:
    buf, kw = io.BytesIO(), {"encoding": "utf-8", "link_callback": link_cb} | ({"resource_policy": POLICY} if POLICY else {})
    if pisa.CreatePDF(render_html(get_row(tid)[2], params), dest=buf, **kw).err: raise HTTPException(500, "PDF generation error")
    return Response(buf.getvalue(), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="doc_{tid}.pdf"'})
@app.get("/preview/{tid}", response_class=HTMLResponse)
async def preview_html(tid: int, request: Request) -> HTMLResponse:
    raw, params = await request.body(), dict(request.query_params)
    if raw.strip(): params.update(json.loads(raw))
    return HTMLResponse(render_html(get_row(tid)[2], params))