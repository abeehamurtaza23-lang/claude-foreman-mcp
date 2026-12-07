"""Tests for the optional search by meaning. They use a FAKE embedder (no model is downloaded),
except the one test that starts a local HTTP server to exercise the real HTTP embedder.
Needs numpy; skipped without it."""
import io
import json
import os
import tempfile
import threading
import unittest
import zipfile
import zlib
from http.server import BaseHTTPRequestHandler, HTTPServer

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

from puente.config import Config, ConfigError, Project, Semantic, validate
from puente.search import SearchError, parse_site

if np is not None:
    from puente import semantic as M

POSIX = os.name == "posix"
DIM = 256


def words(text):
    import re
    from puente.search import normalize
    return re.findall(r"[a-z0-9]+", normalize(text))


class FakeEmbedder:
    """Bag of words hashed into 256 numbers: texts that share words are close. Records every text."""
    model_id = "fake:v1"

    def __init__(self):
        self.seen = []

    def embed(self, texts, query=False):
        out = []
        for t in texts:
            if not query:
                self.seen.append(t)
            v = [0.0] * DIM
            for w in words(t):
                v[zlib.crc32(w.encode()) % DIM] += 1.0
            out.append(v)
        return out


def make_docx(text):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", "<w:document><w:body>" + "".join(
            f"<w:p><w:r><w:t>{line}</w:t></w:r></w:p>" for line in text.split("\n")) + "</w:body></w:document>")
    return buf.getvalue()


def make_xlsx(*strings):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/sharedStrings.xml", "<sst>" + "".join(f"<si><t>{s}</t></si>" for s in strings) + "</sst>")
    return buf.getvalue()


def make_pptx(*slides):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for i, s in enumerate(slides, 1):
            z.writestr(f"ppt/slides/slide{i}.xml", f"<p:sld><a:p><a:r><a:t>{s}</a:t></a:r></a:p></p:sld>")
    return buf.getvalue()


def make_odt(text):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("content.xml", f"<office:text><text:p>{text}</text:p></office:text>")
    return buf.getvalue()


@unittest.skipIf(np is None, "numpy not installed")
class SemanticBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = os.path.realpath(self.tmp.name)
        self.root = os.path.join(self.base, "docs")
        os.makedirs(self.root)
        self.data = os.path.join(self.base, "data")
        self.emb = FakeEmbedder()

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, rel, content, root=None):
        path = os.path.join(root or self.root, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(content if isinstance(content, bytes) else content.encode("utf-8"))
        return path

    def index(self, site_extra=None, sem=None, **kw):
        item = {"name": "docs", "kind": "local", "path": self.root, "semantic": True}
        item.update(site_extra or {})
        site = parse_site(item)
        cfg = Config(api_key="x" * 40, data_dir=self.data, search_sites={"docs": site},
                     semantic=sem or Semantic(enabled=True), **kw)
        self.cfg = cfg
        self.idx = M.SemanticIndex(cfg, self.emb)
        return self.idx

    def build(self, **kw):
        idx = self.index(**kw)
        return idx.build(idx.sites()[0], progress=lambda *_: None)


def make_pdf(text):
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    nl = b"\n"
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
            b"/Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length " + str(len(stream)).encode() + b" >>" + nl + b"stream" + nl + stream + nl + b"endstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = bytearray(b"%PDF-1.4" + nl), []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj".encode() + nl + o + nl + b"endobj" + nl
    xref = len(out)
    out += f"xref{chr(10)}0 {len(objs) + 1}{chr(10)}0000000000 65535 f {chr(10)}".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n {chr(10)}".encode()
    out += (f"trailer{chr(10)}<< /Size {len(objs) + 1} /Root 1 0 R >>{chr(10)}startxref{chr(10)}{xref}{chr(10)}%%EOF{chr(10)}").encode()
    return bytes(out)


class MeaningTest(SemanticBase):
    def test_pdf(self):
        try:
            import pypdf  # noqa: F401
        except ImportError:
            self.skipTest("pypdf not installed")
        self.put("escaneo_001.pdf", make_pdf("Factura del servidor de hosting enero"))
        self.put("otro.txt", "recetas de cocina")
        self.build()
        top = [ln for ln in self.idx.search("factura servidor hosting").splitlines() if ln.startswith("- [")][0]
        self.assertIn("escaneo_001.pdf", top)

    def test_finds_by_content_not_by_name(self):
        self.put("doc_final_v3.docx", make_docx("Presupuesto de accesorios para Elecnor\noctubre tapicerías y alfombrillas"))
        self.put("doc_final_v4.docx", make_docx("Acta de la reunión de vecinos sobre el ascensor"))
        self.put("notas.txt", "Lista de la compra: leche, pan y café")
        info = self.build()
        self.assertEqual(info["files"], 3)
        out = self.idx.search("presupuesto accesorios octubre")
        first = [ln for ln in out.splitlines() if ln.startswith("- [")][0]
        self.assertIn("doc_final_v3.docx", first)

    def test_all_supported_formats(self):
        self.put("a.docx", make_docx("zanahoria uno"))
        self.put("b.xlsx", make_xlsx("zanahoria", "dos"))
        self.put("c.pptx", make_pptx("zanahoria tres"))
        self.put("d.odt", make_odt("zanahoria cuatro"))
        self.put("e.md", "# zanahoria cinco")
        self.put("f.csv", "zanahoria;seis")
        self.put("g.txt", "zanahoria siete")
        info = self.build()
        self.assertEqual(info["files"], 7)
        out = self.idx.search("zanahoria")
        self.assertEqual(len([ln for ln in out.splitlines() if ln.startswith("- [")]), 7)

    def test_output_has_names_only_never_the_text(self):
        self.put("a.txt", "contenido muy particular sobre pingüinos del polo")
        self.build()
        out = self.idx.search("pinguinos polo")
        self.assertIn("a.txt", out)
        self.assertNotIn("particular", out)
        self.assertIn("DATA", out)
        data = open(os.path.join(self.data, "semantic", "docs", "meta.json"), encoding="utf-8").read()
        self.assertNotIn("particular", data)
        self.assertNotIn("pingüinos", data)

    def test_incremental_update(self):
        p = self.put("a.txt", "primera version del texto sobre manzanas")
        self.put("b.txt", "otro texto sobre peras")
        self.build()
        n = len(self.emb.seen)
        info = self.build()
        self.assertEqual((info["reused"], info["new_or_changed"]), (2, 0))
        self.assertEqual(len(self.emb.seen), n)               # nothing was embedded again
        with open(p, "w") as fh:
            fh.write("segunda version del texto sobre naranjas y mandarinas")
        os.utime(p, (1_900_000_000, 1_900_000_000))
        info = self.build()
        self.assertEqual((info["reused"], info["new_or_changed"]), (1, 1))
        top = [ln for ln in self.idx.search("naranjas mandarinas").splitlines() if ln.startswith("- [")][0]
        self.assertIn("a.txt", top)
        os.unlink(p)
        info = self.build()
        self.assertEqual(info["files"], 1)
        self.assertNotIn("a.txt", self.idx.search("naranjas"))

    def test_model_change_forces_a_new_index(self):
        self.put("a.txt", "texto sobre manzanas")
        self.build()
        idx = self.idx
        idx._embedder = type("Other", (FakeEmbedder,), {"model_id": "fake:v2"})()
        self.assertIn("no semantic index yet", idx.search("manzanas"))

    def test_limit_and_min_score(self):
        for i in range(10):
            self.put(f"d{i}.txt", f"texto numero {i} sobre manzanas")
        self.put("zz.txt", "nada que ver: astronomía y galaxias lejanas")
        idx = self.index(sem=Semantic(enabled=True, min_score=0.2), search_max_results=3)
        idx.build(idx.sites()[0], progress=lambda *_: None)
        out = idx.search("manzanas", limit=100)
        lines = [ln for ln in out.splitlines() if ln.startswith("- [")]
        self.assertEqual(len(lines), 3)
        self.assertNotIn("zz.txt", out)


class SafetyTest(SemanticBase):
    def test_env_keys_hidden_and_excluded_are_never_read(self):
        self.put(".env", "DB_PASSWORD=supersecreto123 manzanas")
        self.put("app/.env.production", "TOKEN=abc manzanas")
        self.put("keys/id_rsa", "manzanas -----BEGIN OPENSSH PRIVATE KEY-----")
        self.put("keys/server.pem", "manzanas")
        self.put("credentials.txt", "manzanas user admin")
        self.put(".oculta/notas.txt", "manzanas ocultas")
        self.put("node_modules/x/readme.md", "manzanas modulo")
        self.put("privado/notas.txt", "manzanas privadas")
        self.put("claves/notas.txt", "manzanas de claves")
        self.put("ok.txt", "manzanas normales")
        self.build(site_extra={"exclude_dirs": ["privado"], "types": ["all"]},
                   secret_paths=[os.path.join(self.root, "claves")])
        joined = " ".join(self.emb.seen)
        self.assertIn("manzanas normales", joined)
        for bad in ["supersecreto", "TOKEN", "PRIVATE KEY", "ocultas", "modulo", "privadas", "de claves", "admin"]:
            self.assertNotIn(bad, joined)
        out = self.idx.search("manzanas")
        self.assertEqual(len([ln for ln in out.splitlines() if ln.startswith("- [")]), 1)

    def test_chunks_that_look_like_secrets_are_never_embedded(self):
        self.put("notas.txt", "Reunión de hoy sobre el proyecto. " + "x" * 10 + "\n"
                 "Mi clave de acceso: password = Xk39dkslqPz!77 \n" + "y" * 600 +
                 "\nclave api sk-ant-api03-ABCDEFGHIJKLMNOPQRSTUV123456 fin del texto largo " + "z" * 600)
        info = self.build(sem=Semantic(enabled=True, chunk_chars=200, overlap_chars=20))
        joined = " ".join(self.emb.seen)
        self.assertNotIn("Xk39dkslqPz", joined)
        self.assertNotIn("sk-ant-api03", joined)
        self.assertGreaterEqual(info["secret_chunks_skipped"], 2)

    @unittest.skipUnless(POSIX, "symlinks")
    def test_symlinks_are_not_followed(self):
        outside = os.path.join(self.base, "fuera")
        self.put("secreto.txt", "manzanas secretas de fuera", root=outside)
        self.put("a/real.txt", "manzanas reales")
        os.symlink(os.path.join(outside, "secreto.txt"), os.path.join(self.root, "a", "enlace.txt"))
        os.symlink(outside, os.path.join(self.root, "dirlink"))
        self.build()
        self.assertNotIn("secretas", " ".join(self.emb.seen))

    @unittest.skipUnless(POSIX, "symlinks")
    def test_a_file_swapped_for_a_link_after_the_scan_is_not_read(self):
        outside = os.path.join(self.base, "fuera")
        secret = self.put("secreto.txt", "contenido privado de fuera", root=outside)
        victim = self.put("a/doc.txt", "manzanas normales")
        os.unlink(victim)
        os.symlink(secret, victim)
        self.assertIsNone(M.open_regular_file(os.path.realpath(self.root), "a/doc.txt", 10_000))
        self.assertIsNone(M.open_regular_file(os.path.realpath(self.root), "../fuera/secreto.txt", 10_000))

    def test_big_files_and_zip_bombs_are_skipped(self):
        self.put("grande.txt", "a" * (2 * 1024 * 1024))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("word/document.xml", b"<w:p>" + b"0" * (60 * 1024 * 1024) + b"</w:p>")
        self.put("bomba.docx", buf.getvalue())
        self.put("rota.docx", b"esto no es un zip")
        self.put("ok.txt", "manzanas normales")
        info = self.build(sem=Semantic(enabled=True, max_file_mb=1))
        self.assertEqual(info["files"], 1)
        self.assertGreaterEqual(info["unreadable"], 2)

    def test_chunk_cap(self):
        self.put("largo.txt", "palabra " * 20000)
        self.build(sem=Semantic(enabled=True, max_chunks_per_file=7))
        meta = json.load(open(os.path.join(self.data, "semantic", "docs", "meta.json"), encoding="utf-8"))
        self.assertEqual(meta["files"][0]["count"], 7)

    def test_hostile_queries(self):
        self.put("a.txt", "manzanas")
        self.build()
        marker = os.path.join(self.base, "PWNED")
        for q in ["$(touch " + marker + ")", "'; touch " + marker, "../../etc/passwd", "*", "(a+)+$", "x" * 300, ""]:
            try:
                out = self.idx.search(q)
                self.assertIsInstance(out, str)
            except SearchError:
                pass
            self.assertFalse(os.path.exists(marker))

    def test_index_files_are_private_and_hold_no_text(self):
        self.put("a.txt", "texto sobre frambuesas silvestres")
        self.build()
        folder = os.path.join(self.data, "semantic", "docs")
        raw = b""
        for f in os.listdir(folder):
            with open(os.path.join(folder, f), "rb") as fh:
                raw += fh.read()
        self.assertNotIn(b"frambuesas", raw)
        if POSIX:
            for f in os.listdir(folder):
                self.assertEqual(os.stat(os.path.join(folder, f)).st_mode & 0o077, 0, f)

    def test_off_by_default(self):
        cfg = Config(api_key="x" * 40, data_dir=self.data)
        with self.assertRaises(SearchError):
            M.SemanticIndex(cfg)

    def test_hostile_xml_does_not_hang(self):
        # millions of "<" made the old tag remover take days
        import time
        started = time.time()
        M._strip_xml("<" * 3_000_000, "w:p")
        self.assertLess(time.time() - started, 5)
        self.assertEqual(M._strip_xml("<w:p>hola</w:p><w:p>adi&#243;s</w:p>", "w:p"), "hola\nadiós\n")

    def test_many_big_slides_are_not_all_unpacked(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for i in range(1, 201):
                z.writestr(f"ppt/slides/slide{i}.xml", b"<a:p>" + b"<a:t/>" * (4 * 1024 * 1024) + b"</a:p>")
        self.assertLess(len(buf.getvalue()), 20 * 1024 * 1024)   # a small file on disk
        with self.assertRaises(ValueError):                      # 200 x 24 MB when unpacked
            M.extract_text(buf.getvalue(), "pptx")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for i in range(1, 201):
                z.writestr(f"ppt/slides/slide{i}.xml", b"<a:p>" + b"a" * (1024 * 1024) + b"</a:p>")
        self.assertLessEqual(len(M.extract_text(buf.getvalue(), "pptx")), M.MAX_EXTRACT_CHARS)

    def test_a_document_that_takes_too_long_is_skipped_and_the_reader_restarts(self):
        self.put("a.txt", "manzanas normales")
        root = os.path.realpath(self.root)
        slow = M.Extractor(timeout=0)       # nothing can be read in zero seconds
        try:
            self.assertIsNone(slow.extract(root, "a.txt", 10_000))
            slow.timeout = 60               # the reader was killed: the next file starts a new one
            self.assertEqual(slow.extract(root, "a.txt", 10_000), "manzanas normales")
            self.assertIsNone(slow.extract(root, "../a.txt", 10_000))
        finally:
            slow.close()


class ConfigTest(unittest.TestCase):
    def setUp(self):
        try:
            import zoneinfo
            zoneinfo.ZoneInfo("UTC")
        except Exception:
            self.skipTest("no time zone database (pip install tzdata on Windows)")

    def cfg(self, sem, site=None):
        site = parse_site(site or {"name": "d", "kind": "local", "path": os.path.abspath("x"), "semantic": True})
        return Config(api_key="x" * 40, search_sites={"d": site}, semantic=sem,
                      projects={"p": Project("p", os.path.abspath("proj"))})

    def test_valid(self):
        validate(self.cfg(Semantic(enabled=True)))

    def test_invalid(self):
        for sem in [Semantic(enabled=True, provider="magic"),
                    Semantic(enabled=True, chunk_chars=10),
                    Semantic(enabled=True, chunk_chars=500, overlap_chars=400),
                    Semantic(enabled=True, max_file_mb=0),
                    Semantic(enabled=True, provider="http", url="http://example.org/v1/embeddings"),
                    Semantic(enabled=True, provider="http", url="ftp://localhost/x"),
                    Semantic(enabled=True, provider="http", url="https://x.org/v1", api_key_env="A;B")]:
            with self.assertRaises(ConfigError, msg=str(sem)):
                validate(self.cfg(sem))

    def test_http_localhost_and_https_ok(self):
        validate(self.cfg(Semantic(enabled=True, provider="http", url="http://localhost:11434/v1/embeddings")))
        validate(self.cfg(Semantic(enabled=True, provider="http", url="https://api.example.org/v1/embeddings")))

    def test_semantic_only_for_local_sites(self):
        site = {"name": "d", "kind": "rclone", "remote": "g:", "semantic": True}
        with self.assertRaises(ConfigError):
            parse_site({**site, "semantic": True}) and validate(self.cfg(Semantic(enabled=True), site))

    def test_keys_of_the_search_are_protected_from_claude_code(self):
        from puente.config import load
        with tempfile.TemporaryDirectory() as tmp:
            tmp = os.path.realpath(tmp).replace("\\", "/")
            with open(f"{tmp}/config.toml", "w", encoding="utf-8") as fh:
                fh.write(f'''
[[projects]]
name = "p"
path = "{tmp}/proj"
[[search.sites]]
name = "docs"
kind = "local"
path = "{tmp}/docs"
semantic = true
[[search.sites]]
name = "nas"
kind = "ssh"
host = "nas.example.org"
user = "reader"
key_file = "{tmp}/keys/nas_key"
path = "/volume1/docs"
[[search.sites]]
name = "drive"
kind = "rclone"
remote = "g:"
rclone_config = "{tmp}/rc/rclone.conf"
[semantic]
enabled = true
provider = "http"
url = "https://api.example.org/v1/embeddings"
api_key_env = "PUENTE_TEST_EMBED_KEY"
''')
            old = dict(os.environ)
            os.environ.update(PUENTE_API_KEY="k" * 40, PUENTE_TEST_EMBED_KEY="embed-key-value")
            try:
                cfg = load(f"{tmp}/config.toml")
                self.assertNotIn("PUENTE_TEST_EMBED_KEY", os.environ)   # Claude Code cannot print it
            finally:
                os.environ.clear()
                os.environ.update(old)
            self.assertEqual(cfg.semantic.api_key, "embed-key-value")
            self.assertNotIn("embed-key-value", repr(cfg))
            secret = [p.replace("\\", "/") for p in cfg.secret_paths]
            self.assertIn(f"{tmp}/keys/nas_key", secret)
            self.assertIn(f"{tmp}/rc/rclone.conf", secret)
            from puente.guard import touches_secret
            for cmd in [f"cat {tmp}/keys/nas_key", f"cat {tmp}/rc/rclone.conf"]:
                self.assertTrue(touches_secret("Bash", {"command": cmd}, f"{tmp}/proj", cfg.secret_paths), cmd)
            self.assertTrue(touches_secret("Read", {"file_path": f"{tmp}/keys/nas_key"}, f"{tmp}/proj",
                                           cfg.secret_paths))

    def test_semantic_site_without_enabled(self):
        with self.assertRaises(ConfigError):
            validate(self.cfg(Semantic(enabled=False)))

    def test_enabled_without_sites(self):
        cfg = Config(api_key="x" * 40, semantic=Semantic(enabled=True),
                     projects={"p": Project("p", os.path.abspath("proj"))},
                     search_sites={"d": parse_site({"name": "d", "kind": "local", "path": os.path.abspath("x")})})
        with self.assertRaises(ConfigError):
            validate(cfg)


@unittest.skipIf(np is None, "numpy not installed")
class HttpEmbedderTest(unittest.TestCase):
    def test_openai_compatible_endpoint(self):
        got = {}
        fake = FakeEmbedder()

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                got["auth"] = self.headers.get("Authorization")
                got["model"] = body["model"]
                data = [{"index": i, "embedding": v} for i, v in enumerate(fake.embed(body["input"], query=True))]
                data.reverse()  # out of order on purpose
                payload = json.dumps({"data": data}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *a):
                pass

        srv = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            os.environ["TEST_EMB_KEY"] = "clave-de-prueba"
            sem = Semantic(enabled=True, provider="http", model="m1", api_key_env="TEST_EMB_KEY",
                           url=f"http://127.0.0.1:{srv.server_address[1]}/v1/embeddings")
            emb = M.make_embedder(sem)
            vecs = emb.embed(["manzanas verdes", "peras"] * 20)
            self.assertEqual(len(vecs), 40)
            self.assertEqual(vecs[0], fake.embed(["manzanas verdes"], query=True)[0])
            self.assertEqual(got["auth"], "Bearer clave-de-prueba")
            self.assertEqual(got["model"], "m1")
        finally:
            srv.shutdown()
            os.environ.pop("TEST_EMB_KEY", None)

    def test_a_redirect_is_refused(self):
        # the text and the key must not follow a redirect to an address the owner did not write
        seen = []

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                seen.append(self.path)
                if self.path == "/v1/embeddings":
                    self.send_response(307)
                    self.send_header("Location", f"http://127.0.0.1:{self.server.server_address[1]}/otro")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                else:
                    payload = json.dumps({"data": [{"index": 0, "embedding": [1.0, 0.0]}]}).encode()
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)

            do_GET = do_POST

            def log_message(self, *a):
                pass

        srv = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            sem = Semantic(enabled=True, provider="http", model="m1", api_key="clave",
                           url=f"http://127.0.0.1:{srv.server_address[1]}/v1/embeddings")
            with self.assertRaises(SearchError):
                M.make_embedder(sem).embed(["texto privado"])
            self.assertEqual(seen, ["/v1/embeddings"])
        finally:
            srv.shutdown()

    def test_endpoint_down_gives_a_clean_error(self):
        sem = Semantic(enabled=True, provider="http", url="http://127.0.0.1:9/v1/embeddings")
        with self.assertRaises(SearchError):
            M.make_embedder(sem).embed(["x"])


if __name__ == "__main__":
    unittest.main()
