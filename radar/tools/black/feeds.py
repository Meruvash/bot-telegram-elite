"""Feeds de produtos enviados pelas lojas (formato Google Shopping, XML) para o Radar Ofertas Elite.

Cadastro: conteudo/black/feeds.json, uma lista de {"loja": "Nome da loja", "url": "https://.../feed.xml"}.
Só entram feeds que a própria loja mandou (por e-mail ou Instagram) ou que ela publica para isso.
Cada feed é baixado no máximo uma vez a cada 12 horas (guardado em conteudo/black/feeds_cache/) e os produtos
cujo nome bate com um jogo acompanhado entram como oferta daquela loja, com fonte "feed da loja".
"""
import datetime as dt
import html as htmllib
import json
import re
import sys
import tarfile
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lojas  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CADASTRO = ROOT / "conteudo" / "black" / "feeds.json"
CACHE = ROOT / "conteudo" / "black" / "feeds_cache"
VALIDADE = dt.timedelta(hours=12)
G = "{http://base.google.com/ns/1.0}"
RUIDO = re.compile(r"\b(jogo de tabuleiro|board ?game|jogo de cartas|card game|galapagos|devir|conclave|meeplebr|grok|"
                   r"em portugues|pt br|edicao nacional|lacrado|novo|original)\b")


def chave(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", RUIDO.sub(" ", s)).strip()


def _num(v):
    m = re.search(r"(\d+(?:[.,]\d+)?)", (v or "").replace(".", "").replace(",", ".") if "," in (v or "") else (v or ""))
    return float(m.group(1)) if m else None


def _baixar(loja, url):
    dom = urlparse(url).netloc.lower()
    arq = CACHE / f"{dom}.json"
    if arq.exists():
        d = json.loads(arq.read_text(encoding="utf-8"))
        if d.get("hora", "") >= (dt.datetime.now(dt.timezone.utc) - VALIDADE).isoformat():
            return d["itens"]
    xml = lojas.pagina(url)
    if not xml:
        return json.loads(arq.read_text(encoding="utf-8"))["itens"] if arq.exists() else []
    itens = itens_do_xml(xml)
    if itens is None:
        return []
    CACHE.mkdir(parents=True, exist_ok=True)
    arq.write_text(json.dumps({"loja": loja, "hora": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), "itens": itens},
                              ensure_ascii=False) + "\n", encoding="utf-8")
    return itens


def itens_do_xml(xml):
    """Produtos de um feed no formato Google Shopping; None se o arquivo não é um XML de feed.
    Arquivo com DOCTYPE ou ENTITY é recusado: feed de loja não usa e é o caminho dos ataques de XML."""
    if re.search(r"<!\s*(DOCTYPE|ENTITY)", xml[:20000], re.I):
        return None
    try:
        raiz = ET.fromstring(xml.encode("utf-8"))
    except ET.ParseError:
        return None
    itens = []
    for it in raiz.iter("item"):
        g = lambda k: (it.findtext(G + k) or it.findtext(k) or "").strip()  # noqa: E731
        if g("condition") and g("condition") != "new":
            continue
        preco, promo = _num(g("price")), _num(g("sale_price"))
        itens.append({"titulo": g("title"), "url": g("link"), "de": preco, "por": promo or preco,
                      "estoque": g("availability") in ("in stock", "in_stock", "preorder", "") , "gtin": g("gtin")})
    return itens


PLATAFORMAS = ROOT / "conteudo" / "black" / "catalogos.json"


def _catalogo_publico(dom):
    """Catálogo que a própria loja publica sem login: WooCommerce (Store API) ou Shopify (products.json).
    Só lê se o robots.txt permitir; descobre a plataforma uma vez por semana; até 10 páginas de produtos."""
    reg = json.loads(PLATAFORMAS.read_text(encoding="utf-8")) if PLATAFORMAS.exists() else {}
    info = reg.get(dom, {})
    hoje = dt.date.today()
    if not info.get("testado") or (hoje - dt.date.fromisoformat(info["testado"])).days >= 7:
        info = {"testado": hoje.isoformat(), "tipo": None}
        for tipo, caminho in (("woo", "/wp-json/wc/store/v1/products?per_page=1"), ("shopify", "/products.json?limit=1")):
            h = lojas.pagina(f"https://{dom}{caminho}", bloquear=False)
            if h and h.strip()[:1] in "[{":
                try:
                    json.loads(h)
                    info["tipo"] = tipo
                    break
                except ValueError:
                    pass
        reg[dom] = info
        PLATAFORMAS.write_text(json.dumps(reg, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    if not info.get("tipo"):
        return []
    arq = CACHE / f"{dom}.json"
    if arq.exists():
        d = json.loads(arq.read_text(encoding="utf-8"))
        if d.get("hora", "") >= (dt.datetime.now(dt.timezone.utc) - VALIDADE).isoformat():
            return d["itens"]
    itens = []
    for pg in range(1, 11):
        if info["tipo"] == "woo":
            h = lojas.pagina(f"https://{dom}/wp-json/wc/store/v1/products?per_page=100&page={pg}")
            lote = json.loads(h) if h and h.strip()[:1] == "[" else []
            for p in lote:
                pr = p.get("prices") or {}
                dec = 10 ** int(pr.get("currency_minor_unit", 2))
                por = int(pr.get("price") or 0) / dec
                de = int(pr.get("regular_price") or 0) / dec
                itens.append({"titulo": htmllib.unescape(p.get("name", "")), "url": p.get("permalink"), "de": de or por, "por": por,
                              "estoque": bool(p.get("is_in_stock")), "gtin": None})
        else:
            h = lojas.pagina(f"https://{dom}/products.json?limit=250&page={pg}")
            lote = (json.loads(h).get("products") or []) if h and h.strip()[:1] == "{" else []
            for p in lote:
                v = (p.get("variants") or [{}])[0]
                por = float(v.get("price") or 0)
                itens.append({"titulo": p.get("title", ""), "url": f"https://{dom}/products/{p.get('handle')}",
                              "de": float(v.get("compare_at_price") or 0) or por, "por": por, "estoque": bool(v.get("available")), "gtin": v.get("barcode")})
        if len(lote) < (100 if info["tipo"] == "woo" else 250):
            break
    CACHE.mkdir(parents=True, exist_ok=True)
    arq.write_text(json.dumps({"loja": dom, "hora": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), "itens": itens},
                              ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"   catálogo público de {dom} ({info['tipo']}): {len(itens)} produtos")
    return itens


def _sem_www(url):
    u = urlparse(url or "")
    return u.netloc.lower().removeprefix("www.") + u.path.rstrip("/").lower()


VERSAO = re.compile(r"\b(mini|slim|pocket|viagem|travel|grab go|combo|kit|bundle|pack|sleeves?|playmat|insert|organizador|promo|fichas de metal|"
                    r"demo|demonstracao|refil)\b")


def outra_versao(titulo, h):
    """O link é do jogo, mas o anúncio é de outra coisa: versão menor, combo, acessório ou expansão ligada ao jogo base.
    O Compara Jogos junta esses anúncios ao jogo e a média do jogo cheio faria um desconto falso (Quantik Mini, 24/12/2026)."""
    t, n = chave(titulo), chave(h.get("nome"))
    if set(VERSAO.findall(t)) - set(VERSAO.findall(n)):
        return True
    return "expans" in t and "expans" not in n and h.get("tipo") in ("game", "base")


LINKS = ROOT / "conteudo" / "black" / "links_lojas.json"  # {link sem www: [jogos]}: que jogo é cada página de produto
SEMENTE = ROOT.parent / "railway"


def links_conhecidos(ofertas):
    """Registro permanente dos links que o Compara Jogos ligou a cada jogo. A oferta do catálogo toma o lugar da dele em
    ofertas.json, e sem este registro o link se perdia: na rodada seguinte o produto não casava mais (24/12/2026: o radar caiu
    de 88 para 70 jogos). Na primeira vez, recupera os links da cópia inicial dos dados (railway/semente-*.tgz)."""
    def somar(fonte):
        for s, of in fonte.items():
            for o in of.get("ofertas", []):
                if o.get("tipo") == "LINK" and o.get("url") and o.get("fonte") != "feed da loja" and s not in reg.setdefault(_sem_www(o["url"]), []):
                    reg[_sem_www(o["url"])].append(s)
    try:
        reg = json.loads(LINKS.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        reg = {}
        for arq in sorted(SEMENTE.glob("semente-*.tgz"))[-1:]:
            with tarfile.open(arq) as t:
                somar(json.load(t.extractfile("conteudo/black/ofertas.json")))
    somar(ofertas)
    LINKS.parent.mkdir(parents=True, exist_ok=True)
    novo = LINKS.with_suffix(".tmp")
    novo.write_text(json.dumps(reg, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    novo.replace(LINKS)
    return reg


def indices(hist, ofertas):
    """({link sem www: jogo}, {nome limpo: jogo}). Link ou nome que serve a dois jogos fica de fora: na dúvida, não casa."""
    por_link, por_nome = {u: {s for s in js if s in hist} for u, js in links_conhecidos(ofertas).items()}, {}
    for s, h in hist.items():
        k = chave(h.get("nome"))
        if k and (len(k.split()) >= 2 or len(k) >= 6):
            por_nome.setdefault(k, set()).add(s)
    return tuple({k: next(iter(v)) for k, v in d.items() if len(v) == 1} for d in (por_link, por_nome))


def juntar(hist, ofertas):
    """Acrescenta às ofertas de hoje os produtos dos feeds e catálogos que batem com jogos acompanhados.
    Devolve os jogos que mudaram (inclusive os que perderam uma oferta que saiu do catálogo)."""
    import catalogos_lojas
    cad = json.loads(CADASTRO.read_text(encoding="utf-8")) if CADASTRO.exists() else []
    # lojas que já aparecem no radar: testa se publicam o catálogo sem login (uma vez por semana)
    doms, nome_da_loja, fora = {}, {}, catalogos_lojas.pausadas()
    for of in ofertas.values():
        for o in of.get("ofertas", []):
            d = urlparse(o.get("url") or "").netloc.lower()
            if d and d not in fora and not lojas.NUNCA.search(d) and o.get("tipo") == "LINK" and not re.search(r"(?i)brech|usad|seminov", d + (o.get("loja") or "")):
                nome_da_loja.setdefault(d.removeprefix("www."), o.get("loja") or d)
                if d not in catalogos_lojas.LOJAS:
                    doms.setdefault(d, o.get("loja") or d)
    agora = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")
    por_link, por_nome = indices(hist, ofertas)
    mudou, total = set(), 0

    def entrar(loja_nome, itens):
        nonlocal total
        achados = {}
        for it in itens:
            if not it["estoque"] or not it["por"] or not it["url"] or catalogos_lojas.NAO_NOVO.search(it["titulo"] or ""):
                continue
            s = por_link.get(_sem_www(it["url"])) or por_nome.get(chave(it["titulo"]))
            if s and s in hist and not outra_versao(it["titulo"], hist[s]):
                achados[it["url"]] = (s, it)
        # o catálogo novo substitui o anterior da mesma loja: o que esgotou sai do radar
        casas = {urlparse(u).netloc.lower().removeprefix("www.") for u in [i["url"] or "" for i in itens]}
        for s, of in ofertas.items():
            fica = [o for o in of["ofertas"] if not (o.get("fonte") == "feed da loja" and urlparse(o["url"]).netloc.lower().removeprefix("www.") in casas)]
            if len(fica) != len(of["ofertas"]):
                of["ofertas"] = fica
                mudou.add(s)
        for url, (s, it) in achados.items():
            lista = ofertas.setdefault(s, {"verificado": agora, "ofertas": []})["ofertas"]
            lista[:] = [o for o in lista if _sem_www(o.get("url")) != _sem_www(url)]
            lista.append({"loja": loja_nome, "loja_id": urlparse(url).netloc, "tipo": "LINK", "vendedor": None, "titulo": it["titulo"],
                          "de": it["de"], "por": it["por"], "tabela": it.get("tabela"), "url": url,
                          "atualizado": it.get("hora") or agora, "fonte": "feed da loja"})
            mudou.add(s)
            total += 1

    for f in cad:
        entrar(f["loja"], _baixar(f["loja"], f["url"]))
    for d, itens in catalogos_lojas.ler_todas().items():
        entrar(nome_da_loja.get(d.removeprefix("www."), catalogos_lojas.LOJAS[d][0]), itens)
    for d, nome in sorted(doms.items()):
        entrar(nome, _catalogo_publico(d))
    fim = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    for s in mudou:
        ofertas[s]["catalogo"] = fim  # radar._juntar_oferta usa para não deixar um robô atrasado apagar o catálogo novo
    print(f"ok feeds e catálogos: {len(cad)} feeds cadastrados, {len(catalogos_lojas.LOJAS)} catálogos de loja, "
          f"{len(doms)} lojas testadas, {total} ofertas casadas com jogos acompanhados")
    return mudou
