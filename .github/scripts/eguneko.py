#!/usr/bin/env python3
"""Hitz Jokoa: eguneko edukia automatikoki sortzen du (Claude gabe).

1. Euskarazko albisteak irakurtzen ditu (Berria, Argia, Naiz, EITB, Wikipedia).
2. IA bati (OpenAI-rekin bateragarria den edozein API: Gemini lehenetsita) hitz eta esaera berriak eskatzen dizkio.
   Konfigurazioa: AI_API_KEY (secret), AI_BASE_URL eta AI_MODEL (aukerakoak, repository variables).
3. Emaitza egiaztatzen du (formatua, bikoiztuak, mailak, kopia ez izatea).
4. edukia/eguneko.json eta edukia/hitzak.txt eguneratzen ditu.
Artikulurik irakurri ezin bada edo IAk ez badu nahikoa hitz baliozko ematen, ez du ezer aldatzen.
Liburutegi estandarra bakarrik erabiltzen du.
"""
import html, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from collections import Counter
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FEED = os.path.join(ROOT, "edukia", "eguneko.json")
WORDS = os.path.join(ROOT, "edukia", "hitzak.txt")
TZ = ZoneInfo("Europe/Madrid")
TODAY = datetime.now(TZ).date()
DATE = TODAY.isoformat()
OK_DATES = {DATE, (TODAY - timedelta(days=1)).isoformat()}
TOKEN = os.environ.get("AI_API_KEY", "").strip()
BASE_URL = (os.environ.get("AI_BASE_URL") or "https://generativelanguage.googleapis.com/v1beta/openai").strip().rstrip("/")
MODELS = [m.strip() for m in (os.environ.get("AI_MODEL") or "gemini-3.5-flash,gemini-3.5-flash-lite").split(",") if m.strip()]
UA = "Mozilla/5.0 (X11; Linux x86_64) HitzJokoa/1.0 (+https://github.com/gmargut1975/Hitzjokoa)"
CATS = ["Etxea", "Janaria", "Gorputza", "Animaliak", "Denbora", "Jendea", "Hiria", "Lanbideak", "Aisia",
        "Sentimenduak", "Ekonomia", "Gizartea", "Politika", "Kultura", "Kirola", "Ingurumena", "Osasuna",
        "Zientzia", "Ikasketak"]

# Webgunea, azala, artikuluen esteken patroia
SITES = [
    ("Berria", "https://www.berria.eus/", r"https://www\.berria\.eus/[a-z0-9\-/]+_\d+_102\.html"),
    ("Argia", "https://www.argia.eus/", r"https://www\.argia\.eus/albistea/[a-z0-9\-]+"),
    ("Naiz", "https://www.naiz.eus/eu", r"https://www\.naiz\.eus/eu/info/albistea/\d{8}/[a-z0-9\-]+"),
    ("EITB", "https://www.eitb.eus/eu/", r"https://www\.eitb\.eus/eu/[a-z0-9\-/]+/osoa/\d+/[a-z0-9\-]+/"),
]


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def get(url, data=None, headers=None, timeout=30):
    h = {"User-Agent": UA, "Accept-Language": "eu,es;q=0.5"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode(r.headers.get_content_charset() or "utf-8", "replace")


def meta(page, *names):
    for n in names:
        m = re.search(r'<meta[^>]+(?:property|name)=["\']%s["\'][^>]+content=["\']([^"\']+)' % re.escape(n), page, re.I) \
            or re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\']%s["\']' % re.escape(n), page, re.I)
        if m:
            return html.unescape(m.group(1)).strip()
    return ""


def paragraphs(page):
    page = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", page)
    ps = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", p))).strip()
          for p in re.findall(r"(?is)<p[^>]*>(.*?)</p>", page)]
    return "\n".join(p for p in ps if len(p) > 60)


def basque(text):
    """Euskarazkoa den egiaztatzeko: gaztelaniazko hitz ohikoak gutxi izan behar dira."""
    w = re.findall(r"\w+", text.lower())
    es = sum(1 for x in w if x in {"el", "la", "los", "las", "que", "del", "por", "para", "con", "una", "se"})
    eu = sum(1 for x in w if x in {"eta", "da", "du", "dute", "ere", "bat", "dira", "zuen", "egin", "baina", "ez"})
    return eu > 2 * es


def section(url):
    parts = url.split("/")
    return parts[3] if len(parts) > 4 else ""


def news_articles(per_site=3, total=5):
    out, seen_sections = [], Counter()
    for site, home, pat in SITES:
        if len(out) >= total:
            break
        try:
            links = list(dict.fromkeys(re.findall(pat, get(home))))
        except Exception as e:
            log(f"[{site}] azala ezin irakurri: {e}")
            continue
        got = 0
        for url in links[:25]:
            if got >= per_site or len(out) >= total:
                break
            sec = section(url)
            if seen_sections[(site, sec)] >= 1 and len(links) > 8:
                continue  # gai desberdinak nahi ditugu
            try:
                page = get(url)
            except Exception as e:
                log(f"[{site}] {url}: {e}")
                continue
            pub = meta(page, "article:published_time", "og:published_time", "date", "dc.date")[:10]
            if pub and pub not in OK_DATES:
                continue
            text = paragraphs(page)
            if len(text) < 700 or not basque(text):
                continue
            title = meta(page, "og:title") or re.sub(r"\s+", " ", html.unescape(
                (re.search(r"(?is)<title>(.*?)</title>", page) or [None, url])[1])).strip()
            title = re.sub(r"\s*[|\-–]\s*(Berria|Argia|naiz:?|EITB).*$", "", title, flags=re.I).strip()
            out.append({"site": site, "title": title, "url": url, "text": text[:2600]})
            seen_sections[(site, sec)] += 1
            got += 1
            log(f"[{site}] ok: {title}")
    return out


def wikipedia_featured():
    """Euskarazko Wikipediaren azaleko nabarmendutako artikulua (ahal bada)."""
    try:
        api = "https://eu.wikipedia.org/w/api.php?action=parse&page=Azala&prop=links&format=json&formatversion=2"
        links = [l["title"] for l in json.loads(get(api))["parse"]["links"] if l.get("ns") == 0 and l.get("exists")]
        api2 = ("https://eu.wikipedia.org/w/api.php?action=parse&page=Azala&prop=text&format=json&formatversion=2")
        body = json.loads(get(api2))["parse"]["text"]
        m = re.search(r'(?is)(?:Nabarmendu|Astearen artikulu|Hilabeteko artikulu|Eguneko artikulu).*?<b><a href="/wiki/([^"#]+)"', body) \
            or re.search(r'(?is)<p><b><a href="/wiki/([^"#]+)"', body)
        if not m:
            return None
        title = urllib.parse.unquote(m.group(1)).replace("_", " ")
        if links and title not in links:
            log(f"[Wikipedia] ohartarazpena: {title} ez dago esteken artean")
        ex = json.loads(get("https://eu.wikipedia.org/w/api.php?action=query&prop=extracts&explaintext=1&exintro=0"
                            "&format=json&formatversion=2&titles=" + urllib.parse.quote(title)))
        text = ex["query"]["pages"][0].get("extract", "")
        if len(text) < 700:
            return None
        url = "https://eu.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))
        log(f"[Wikipedia] ok: {title}")
        return {"site": "Wikipedia", "title": title, "url": url, "text": text[:2600]}
    except Exception as e:
        log(f"[Wikipedia] {e}")
        return None


def api_post(url, body):
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json",
        "Accept": "application/json", "User-Agent": "HitzJokoa/1.0"})
    with urllib.request.urlopen(req, timeout=240) as r:
        return r.status, r.read().decode("utf-8", "replace")


PROMPT = """Eres lexicógrafo de euskera y preparas el contenido diario de un juego para hispanohablantes que aprenden euskera.
Te doy varios artículos de hoy. Devuelve SOLO un objeto JSON:
{"words":[{"eu":"...","es":"...","cat":"...","maila":4,"ex":"..."}],"esaerak":[{"eu":"...","es":"...","gap":"...","maila":3}]}

Reglas:
- "words": 28 palabras o locuciones útiles que aparezcan en los artículos, en forma de cita vasca: sustantivos y adjetivos con artículo -a (lehortea, bidegabea), verbos en participio (leporatu). En minúsculas. NUNCA formas declinadas o conjugadas (no "aurrekaririk", "iraultzea", "etxean"): el lema del diccionario.
- Nivel ("maila") por frecuencia, abstracción y parecido con el castellano: 2 A2, 3 B1, 4 B2, 5 C1. El jugador quiere dificultad: como mucho 3 de nivel 2 y al menos la mitad de nivel 4 o 5. Nunca nivel 1.
- Evita cognados transparentes del castellano (kooperatiba, zibersegurtasuna, katalogatu, fakturatu, intentsitatea...). Prefiere palabras genuinamente vascas. Evita nombres propios y palabras básicas.
- Comprueba cada traducción con el sentido que tiene en el artículo; si dudas de una palabra, no la incluyas.
- "es": UNA sola traducción exacta y corta al castellano, con artículo si es sustantivo (la sequía, el ganadero), sin paréntesis ni explicaciones.
- "cat": una de: %s
- "ex": una frase de ejemplo corta y ORIGINAL en euskera correcto escrita por ti (6-12 palabras), sobre otro tema distinto al del artículo. Nunca copies ni parafrasees el texto de los artículos.
- "esaerak": 1-3 expresiones o modismos vascos que aparezcan en los artículos (si no hay, deja la lista vacía). "gap" es UNA palabra que aparece tal cual en "eu". Primera letra en mayúscula en "eu" y "es".
- No incluyas ninguna de estas palabras ya conocidas: %s

ARTÍCULOS:
%s"""


def ask_model(articles, known_sample, avoid):
    arts = "\n\n".join(f"### [{i}] {a['title']}\n{a['text']}" for i, a in enumerate(articles))
    prompt = PROMPT % (", ".join(CATS), ", ".join(sorted(avoid | known_sample)), arts)
    return ai_json(prompt)


def ai_json(prompt):
    last = None
    url = BASE_URL + "/chat/completions"
    for model in MODELS:
        for use_json in (True, False):
            req = {"model": model, "temperature": 0.4, "max_tokens": 24000,
                   "messages": [{"role": "system", "content": "Respondes solo con JSON válido."},
                                {"role": "user", "content": prompt}]}
            if use_json:
                req["response_format"] = {"type": "json_object"}
            body = json.dumps(req).encode()
            for attempt in range(3):
                raw = ""
                try:
                    status, raw = api_post(url, body)
                    content = json.loads(raw)["choices"][0]["message"]["content"] or ""
                    content = re.sub(r"^```(?:json)?|```$", "", content.strip()).strip()
                    if not content.startswith("{"):
                        m = re.search(r"\{.*\}", content, re.S)
                        if not m:
                            raise ValueError(f"JSONik ez: {content[:300]!r}")
                        content = m.group(0)
                    log(f"[IA] {model}: erantzuna jaso da")
                    return json.loads(content)
                except urllib.error.HTTPError as e:
                    last = f"{model}: HTTP {e.code} {e.read()[:400]!r}"
                    log("[IA]", last)
                    if e.code in (429, 500, 502, 503, 504):
                        time.sleep(30 * (attempt + 1))
                        continue
                    break  # 400: agian response_format ez da onartzen -> hurrengo saiakera json gabe
                except Exception as e:
                    last = f"{model}: {e} / {raw[:300]!r}"
                    log("[IA]", last)
                    break
            else:
                continue
            if last and "HTTP 400" not in last:
                break
    raise RuntimeError(f"IAk ez du erantzun: {last}")


def ngrams(text, n=5):
    w = re.findall(r"\w+", text.lower())
    return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}


def variants(eu):
    """ahalegin ~ ahalegina, aurrekaria ~ aurrekari: -a artikuluarekin eta gabe."""
    return {eu[:-1]} if eu.endswith("a") else {eu + "a"}


DECLINED = re.compile(r"(rik|ek|aren|arekin|ean|etan|ekin|ari|ago|enik|tzea|tzen|ten|ko)$")


def lemma_ok(eu):
    last = eu.split()[-1]
    if " " in eu:
        return True  # lokuzioak (aurre egin, bertan behera utzi...)
    return not DECLINED.search(last)


def cognate(eu, es):
    """Gaztelaniazko kognatu gardenak detektatzeko (errenta/renta, intentsitatea/intensidad...)."""
    import difflib

    def norm_eu(x):
        x = x[:-1] if x.endswith("a") else x
        x = re.sub(r"tasun$", "tate", x)
        x = re.sub(r"atu$", "ar", re.sub(r"itu$", "ir", x))
        x = re.sub(r"^err", "r", x)
        return x.replace("ts", "s").replace("tz", "z").replace("rr", "r").replace("x", "s")

    def norm_es(x):
        x = re.sub(r"^(el|la|los|las|lo|un|una)\s+", "", x.lower())
        x = x.translate(str.maketrans("áéíóúü", "aeiouu"))
        x = re.sub(r"dad$", "tate", x).replace("cion", "zion")
        x = re.sub(r"c(?=[ei])", "z", x).replace("qu", "k").replace("c", "k")
        return x.replace("v", "b").replace("h", "").replace("rr", "r").replace("ll", "il")

    return difflib.SequenceMatcher(None, norm_eu(eu), norm_es(es)).ratio() >= 0.75


def clean(result, known, articles):
    src = set().union(*(ngrams(a["text"]) for a in articles))
    words, esaerak, seen, rejected = [], [], set(known), []
    for w in result.get("words", []):
        try:
            eu, es = str(w["eu"]).strip().lower(), str(w["es"]).strip()
            cat, maila, ex = str(w["cat"]).strip(), int(w["maila"]), str(w["ex"]).strip()
        except Exception:
            continue
        why = None
        if not eu or not es or not ex: why = "hutsik"
        elif eu in seen or variants(eu) & seen: why = "badago"
        elif not lemma_ok(eu): why = "ez da lema"
        elif cognate(eu, es): why = "kognatua"
        elif "(" in es or "/" in es or ";" in es or len(es) > 40: why = "itzulpen luzea"
        elif cat not in CATS: why = "kategoria"
        elif maila not in (2, 3, 4, 5): why = "maila"
        elif ngrams(ex) & src: why = "kopia"
        if why:
            rejected.append(eu); log(f"  - {eu}: {why}"); continue
        seen.add(eu)
        words.append({"eu": eu, "es": es, "cat": cat, "maila": maila, "ex": ex})
    for e in result.get("esaerak", [])[:3]:
        try:
            eu, es, gap, maila = str(e["eu"]).strip(), str(e["es"]).strip(), str(e["gap"]).strip(), int(e["maila"])
        except Exception:
            continue
        toks = re.findall(r"\w+", eu.lower())
        if eu.lower() in seen or gap.lower() not in toks or maila not in (2, 3, 4, 5) or not es:
            log(f"  - esaera {eu}: baztertua"); continue
        seen.add(eu.lower())
        esaerak.append({"eu": eu[:1].upper() + eu[1:], "es": es[:1].upper() + es[1:], "gap": gap.lower(), "maila": maila})
    # Zailtasuna: gehienez 3 maila-2, gutxienez erdia 4-5 mailan, gehienez 20 hitz
    hard = [w for w in words if w["maila"] >= 4]
    easy, n2 = [], 0
    for w in words:
        if w["maila"] < 4:
            if w["maila"] == 2:
                if n2 >= 3: continue
                n2 += 1
            easy.append(w)
    n_e = min(len(easy), 8)
    n_h = min(len(hard), 20 - n_e)
    n_e = min(n_e, n_h)
    final = hard[:n_h] + easy[:n_e]
    return final, esaerak, rejected


def gen_words(known_set):
    articles = news_articles()
    wiki = wikipedia_featured()
    if wiki and len(articles) < 5:
        articles.append(wiki)
    if not articles:
        log("Ez da artikulurik irakurri.")
        return None
    sample = set(known_set)  # IAri hitz ezagun guztiak bidaltzen zaizkio; bikoiztuak hemen ere kentzen dira
    words, esaerak, rejected = clean(ask_model(articles, sample, set()), known_set, articles)
    if len(words) < 15:
        log(f"[IA] {len(words)} hitz bakarrik; berriro saiatzen")
        avoid = set(rejected) | {w["eu"] for w in words}
        w2, e2, _ = clean(ask_model(articles, sample, avoid), known_set | {w["eu"] for w in words} | {e["eu"].lower() for e in esaerak}, articles)
        words, esaerak = clean({"words": words + w2, "esaerak": esaerak + e2}, known_set, articles)[:2]
    if len(words) < 15:
        log(f"Hitz baliozko gutxiegi ({len(words)}).")
        return None
    return {"sources": [{"site": a["site"], "title": a["title"], "url": a["url"]} for a in articles],
            "words": words, "esaerak": esaerak}


# ---------------- EGUNEKO BERTSOA (Wikisource, jabari publikoa) ----------------
WS = "https://eu.wikisource.org/w/api.php?format=json&formatversion=2&"
BERTSO_CATS = ["Kategoria:Bertsoak egilearen arabera", "Kategoria:Bertso jarriak", "Kategoria:Euskal Herriko kantu herrikoiak"]
USED = os.path.join(ROOT, "edukia", "bertsoak.txt")
PD_YEAR = TODAY.year - 81  # Espainia: egilea hil eta 80 urte (1987 baino lehen hildakoak)


def ws(params):
    return json.loads(get(WS + urllib.parse.urlencode(params)))


def ws_members(cat, depth=1, limit=1500):
    out, subs, cont = [], [], {}
    while len(out) < limit:
        d = ws({"action": "query", "list": "categorymembers", "cmtitle": cat, "cmlimit": 500, **cont})
        for m in d["query"]["categorymembers"]:
            (out if m["ns"] == 0 else subs if m["ns"] == 14 else []).append(m["title"])
        if "continue" not in d:
            break
        cont = {"cmcontinue": d["continue"]["cmcontinue"]}
    if depth > 0:
        for c in subs:
            out += ws_members(c, depth - 1, limit)
    return out


def author_ok(author):
    """Egilea hil zela 80 urte baino gehiago: Egilea orriko «NNNNko heriotzak» kategoria."""
    if not author or re.search(r"anonim|herrikoi|ezezagun", author, re.I):
        return True, ""
    try:
        p = ws({"action": "query", "prop": "categories", "cllimit": 50, "titles": "Egilea:" + author})["query"]["pages"][0]
    except Exception:
        return False, ""
    years = [int(m.group(1)) for c in p.get("categories", []) for m in [re.search(r"(\d{4})(?:ko|eko) heriotzak", c["title"])] if m]
    return (bool(years) and years[0] <= PD_YEAR), (str(years[0]) if years else "")


def strophes(wikitext):
    blocks = re.findall(r"(?is)<poem[^>]*>(.*?)</poem>", wikitext) or [wikitext]
    out = []
    for blk in blocks:
        for st in re.split(r"\n\s*\n", blk):
            lines = []
            for l in st.split("\n"):
                l = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", l)
                l = re.sub(r"\{\{[^}]*\}\}|<[^>]+>|'{2,}", "", l).strip()
                if l and not re.fullmatch(r"[\dIVXLC]+[.)]?", l):
                    lines.append(l)
            if 4 <= len(lines) <= 10 and all(len(l) < 70 for l in lines):
                out.append("\n".join(lines))
    return out


BERTSO_PROMPT = """Eres profesor de euskera. Este es un bertso antiguo (dominio público) tal cual aparece en Wikisource:

%s

Devuelve SOLO JSON: {"g":[["palabra o expresión tal como aparece en el bertso","traducción corta al castellano"], ...]}
- 4 o 5 entradas, las más útiles o difíciles para un estudiante. Copia "eu" EXACTAMENTE como aparece en el texto (ortografía antigua incluida).
- Si es forma antigua o dialectal, puedes añadir entre paréntesis la forma actual, p. ej. "voy (noa)"; nada más.
"""


def daily_bertso(feed):
    used = set()
    if os.path.exists(USED):
        used = {l.strip() for l in open(USED, encoding="utf-8") if l.strip()}
    used |= {d["bertso"]["w"] for d in feed["days"] if d.get("bertso")}
    pages = []
    for c in BERTSO_CATS:
        try:
            pages += ws_members(c)
        except Exception as e:
            log(f"[Bertsoa] {c}: {e}")
    pages = [p for p in dict.fromkeys(pages) if p not in used]
    import random
    random.Random(DATE).shuffle(pages)
    for title in pages[:25]:
        try:
            pg = ws({"action": "query", "prop": "revisions|categories", "rvprop": "content", "rvslots": "main",
                     "cllimit": 50, "titles": title})["query"]["pages"][0]
            text = pg["revisions"][0]["slots"]["main"]["content"]
        except Exception as e:
            log(f"[Bertsoa] {title}: {e}"); continue
        m = re.search(r"\|\s*author\s*=\s*([^|}\n]*)", text)
        author = (m.group(1).strip() if m else "")
        ok, died = author_ok(author)
        if not ok:
            log(f"[Bertsoa] {title}: egilea ({author or '?'}) ez dago jabari publikoan edo ez da ezagutzen"); continue
        sts = strophes(text)
        if not sts:
            continue
        st = sts[0] if len(sts) < 3 else random.Random(DATE + title).choice(sts[:6])
        yr = [re.search(r"(\d{4}) urteko testuak", c["title"]) for c in pg.get("categories", [])]
        yr = next((x.group(1) for x in yr if x), "") or (re.search(r"\b(1[5-9]\d\d)\b", title) or [None, ""])[1]
        try:
            g = ai_json(BERTSO_PROMPT % st).get("g", [])
        except Exception as e:
            log(f"[Bertsoa] IA: {e}"); g = []
        low = st.lower()
        g = [[str(e).strip(), str(c).strip()] for e, c in (x[:2] for x in g if isinstance(x, list) and len(x) >= 2)
             if str(e).strip() and str(e).strip().lower() in low and str(c).strip()][:5]
        b = {"t": st, "a": author or "Herri-bertsoa (anonimoa)", "y": yr or (f"egilea †{died}" if died else "herrikoia"),
             "w": title, "g": g, "url": "https://eu.wikisource.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))}
        log(f"[Bertsoa] ok: {title} ({b['a']})")
        return b
    return None


# ---------------- PODCASTAK: RSS zerrendak biltegian (nabigatzaileak ez du uzten zuzenean irakurtzen) ----------------
PODS = os.path.join(ROOT, "edukia", "podcastak.json")
POD_FEEDS = [f"https://guau.eus/series/{i}/rss.xml" for i in (1257, 1259, 1308, 1282, 1289)] + [
    "https://podcast.eus/feed/", "https://bloga.tropela.eus/category/podcastak/?feed=rss2"]


def update_podcasts():
    import xml.etree.ElementTree as ET
    old = {}
    if os.path.exists(PODS):
        try:
            old = json.load(open(PODS, encoding="utf-8")).get("feeds", {})
        except Exception:
            pass
    feeds = {}
    for url in POD_FEEDS:
        try:
            ch = ET.fromstring(get(url, timeout=40).encode("utf-8")).find("channel")
            eps = []
            for it in ch.findall("item"):
                en = it.find("enclosure")
                if en is None or not en.get("url"):
                    continue
                dur = next((c.text for c in it if c.tag.endswith("}duration")), "") or ""
                eps.append({"t": (it.findtext("title") or "").strip(), "u": en.get("url"),
                            "d": (it.findtext("pubDate") or "").strip(), "len": dur.strip()})
                if len(eps) >= 20:
                    break
            desc = re.sub(r"<[^>]+>", "", html.unescape(ch.findtext("description") or ""))[:220].strip()
            if eps:
                feeds[url] = {"t": (ch.findtext("title") or "").strip(), "desc": desc, "eps": eps}
                log(f"[Podcast] {url}: {len(eps)} atal")
        except Exception as e:
            log(f"[Podcast] {url}: {e}")
            if url in old:
                feeds[url] = old[url]
    if feeds and feeds != old:
        with open(PODS, "w", encoding="utf-8") as f:
            json.dump({"updated": DATE, "feeds": feeds}, f, indent=1, ensure_ascii=False)
            f.write("\n")
        return True
    return False


def main():
    if not TOKEN:
        print("::error::AI_API_KEY secret-a falta da (Settings → Secrets and variables → Actions). Ez da ezer aldatu.")
        return 1
    force = os.environ.get("FORCE", "") in ("1", "true", "yes")
    known_set = {l.strip().lower() for l in open(WORDS, encoding="utf-8") if l.strip()}
    feed = json.load(open(FEED, encoding="utf-8"))
    day = next((d for d in feed["days"] if d["date"] == DATE), None)
    day = dict(day) if day else {"date": DATE, "sources": [], "words": [], "esaerak": []}
    changed, notes = False, []
    # Gaurko hitzak jada badaude, ez dira aldatzen (jokalariaren aurrerapena gordetzeko), FORCE ez bada
    if force or len(day.get("words", [])) < 15:
        res = gen_words(known_set)
        if res:
            day.update(res); changed = True
            new = {w["eu"] for w in res["words"]} | {e["eu"].lower() for e in res["esaerak"]}
            with open(WORDS, "w", encoding="utf-8") as f:
                f.write("\n".join(sorted(known_set | new)) + "\n")
            lv = Counter(w["maila"] for w in res["words"])
            notes.append(f"{len(res['words'])} hitz ({', '.join(f'{k}. maila: {lv[k]}' for k in sorted(lv))}) eta "
                         f"{len(res['esaerak'])} esaera. Iturriak: " + " · ".join(a["title"] for a in res["sources"]))
    if force or not day.get("bertso"):
        try:
            b = daily_bertso(feed)
        except Exception as e:
            log(f"[Bertsoa] {e}"); b = None
        if b:
            day["bertso"] = b; changed = True
            with open(USED, "a", encoding="utf-8") as f:
                f.write(b["w"] + "\n")
            notes.append(f"Bertsoa: {b['w']} ({b['a']})")
    try:
        if update_podcasts():
            notes.append("podcastak eguneratuta")
    except Exception as e:
        log(f"[Podcast] {e}")
    if not changed or not day.get("words"):
        print("Ez dago hitz edo bertso berririk." + (" Podcastak eguneratuta." if notes else ""))
        return 0
    feed["days"] = sorted([d for d in feed["days"] if d["date"] != DATE] + [day], key=lambda d: d["date"])  # corpusa: egun guztiak gordetzen dira
    feed["updated"] = DATE
    with open(FEED, "w", encoding="utf-8") as f:
        json.dump(feed, f, indent=1, ensure_ascii=False)
        f.write("\n")
    summary = f"{DATE}: " + " · ".join(notes)
    print(summary)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(summary + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
