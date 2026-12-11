"""Conservative offline renderer. No network, file I/O, or reload."""
from dataclasses import dataclass
from hashlib import sha256
import re

LIVE_SHA="1203fa79e312f6da3906430eec75d89fa90d59e1bef7e7544c27a5c135ea325f"
HEX=r"[0-9a-f]{64}"
TOKEN=r"[0-9a-f]{24}"
NAME=r"(?:imt(?:egrale)?|botnote)[.-][a-z0-9-]+(?:\.[a-z0-9-]+)*"
PATH_PREFIX="/run/imt-0033-maintenance-"
SOURCE_LIMIT=131072

class Refused(ValueError):
    """Fixed diagnostic only; do not surface the source."""

@dataclass(frozen=True)
class Proof:
    old_sha256:str
    new_sha256:str

# Parse a subset sufficient for a sealed ordinary vhost. Fail closed on ambiguity.
LEX=re.compile(r'''(?P<gap>\s+|\#[^\n]*)|(?P<quoted>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|(?P<symbol>[{};])|(?P<atom>(?:\$\{[A-Za-z0-9_]+\}|\\.|[^\s{};'"#\\])+ )''',re.DOTALL|re.VERBOSE)
def digest(b):return sha256(b).hexdigest()
def fail(label):raise Refused(label)

@dataclass(frozen=True)
class Node:
    words:tuple[str,...]
    children:tuple|None
    open_end:int|None

def nodes(text):
    frames=[([],None,None)]
    terms=[]
    i=0
    while i<len(text):
        m=LEX.match(text,i)
        if not m:fail("unsupported_token")
        i=m.end()
        if m.lastgroup=="gap":continue
        x=m.group()
        if m.lastgroup!="symbol":
            terms.append(x)
            continue
        if x=="{":
            if not terms or len(frames)>=32:fail("unsupported_block")
            frames.append(([],tuple(terms),i));terms=[]
        elif x==";":
            if not terms:fail("empty_directive")
            frames[-1][0].append(Node(tuple(terms),None,None));terms=[]
        else:
            if terms or len(frames)==1:fail("unbalanced_block")
            kids,words,offset=frames.pop()
            frames[-1][0].append(Node(words,tuple(kids),offset))
    if len(frames)!=1 or terms:fail("unbalanced_input")
    return tuple(frames[0][0])

def walk(ns):
    for n in ns:
        yield n
        if n.children is not None:yield from walk(n.children)

def select(text):
    root=nodes(text)
    all_=list(walk(root))
    if any(n.words[0]=="include" for n in all_):fail("local_include_unproven")
    upstream=[n for n in root if n.words==("upstream","botnote_backend") and n.children is not None]
    if len(upstream)!=1:fail("upstream_identity")
    picked=[]
    for site in root:
        if site.words!=("server",) or site.children is None:continue
        seen=[n.words for n in walk(site.children)]
        if any(n[0]=="proxy_pass" and n[1:]==("https://botnote_backend",) for n in seen):
            picked.append((site,seen))
    if len(picked)!=1:fail("ambiguous_proxy_server")
    site,seen=picked[0]
    routes=[w for w in seen if w[0]=="proxy_pass"]
    if routes!=[("proxy_pass","https://botnote_backend")]*8:fail("unexpected_proxy_destinations")
    ids=[w[2:] for w in seen if len(w)>=2 and w[0]=="proxy_set_header" and w[1].casefold()=="x-botnote-client-identity"]
    if ids!=[("$botnote_client_identity",)]*8:fail("identity_mapping")
    verify=[w for w in seen if w[0]=="proxy_ssl_verify"]
    server_verify=[n.words for n in site.children if n.words[0]=="proxy_ssl_verify"]
    if verify!=[("proxy_ssl_verify","on")] or verify!=server_verify:
        fail("proxy_tls_policy")
    # This profile sets its own headers in each location. Nginx inherits
    # proxy_set_header only when there are no such directives at that level.
    # Require the known direct locations; a global count cannot prove scope.
    scoped_routes=[]
    for location in site.children:
        if location.words[0]!="location" or location.children is None:
            continue
        direct=[n.words for n in location.children if n.children is None]
        if ("proxy_pass","https://botnote_backend") not in direct:
            continue
        local_ids=[w[2:] for w in direct if len(w)>=2 and w[0]=="proxy_set_header"
                   and w[1].casefold()=="x-botnote-client-identity"]
        if local_ids!=[("$botnote_client_identity",)]:fail("identity_mapping")
        scoped_routes.append(location.words)
    if len(scoped_routes)!=len(routes) or len(set(scoped_routes))!=len(routes):
        fail("proxy_location_scope")
    listens=[n.words for n in site.children if n.words[0]=="listen"]
    if not listens or any("default_server" in w or "default" in w for w in listens):fail("default_listener")
    names=[n.words[1:] for n in site.children if n.words[0]=="server_name"]
    if len(names)!=1 or not names[0] or any(not re.fullmatch(NAME,w,re.I) for w in names[0]):
        fail("non_imt_name")
    return site.open_end

def render(source,expected,attempt):
    if type(source) is not bytes or len(source)>SOURCE_LIMIT or b"\0" in source:fail("invalid_source")
    if type(expected) is not str or not re.fullmatch(HEX,expected) or digest(source)!=expected:fail("source_drift")
    if type(attempt) is not str or not re.fullmatch(TOKEN,attempt):fail("attempt")
    try:text=source.decode("utf-8")
    except UnicodeError:fail("source_encoding")
    if PATH_PREFIX in text:fail("already_rendered")
    where=select(text)
    guard=('\n    if (!-f '+PATH_PREFIX+attempt+
           '/admission-open) { return 503 "Maintenance IMTegrale en cours. Reessayez dans quelques minutes.\\n"; }\n')
    new=(text[:where]+guard+text[where:]).encode("utf-8")
    return new,Proof(expected,digest(new))

def render_live_copy(source,attempt):
    return render(source,LIVE_SHA,attempt)

def restore(active,original,proof,attempt):
    if not isinstance(proof,Proof) or type(active) is not bytes or digest(active)!=proof.new_sha256:fail("active_drift")
    rendered,checked=render(original,proof.old_sha256,attempt)
    if checked!=proof or active!=rendered:fail("proof_mismatch")
    return original
