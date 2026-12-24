"""Catálogo público das lojas de jogos de tabuleiro para o Radar Ofertas Elite.

As rotas foram descobertas em 24/12/2026 com o reverse-api-engineer (github.com/kalil0321/reverse-api-engineer), uma captura
por plataforma. Uma página de listagem traz de 12 a 100 produtos com nome, preço, preço à vista (Pix) e estoque, então a loja
inteira cabe em poucas visitas. Antes o radar só conhecia o preço que o Compara Jogos mostrava, e ele passou a recusar o robô.

Toda visita passa por lojas.pagina(): respeita o robots.txt, a pausa, a cota diária e o descanso da loja que recusou, com o
robô identificado. Os clientes que a ferramenta gerou se apresentam como navegador e, na Omniverse, disfarçam a conexão; nada
disso foi trazido para cá. /promocoes da Bravo e da Odisseia também ficou de fora: o robots.txt delas proíbe.
"""
import datetime as dt
import html as htmllib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin, urlparse

import lojas

DADOS = Path(__file__).resolve().parents[2] / "conteudo" / "black"
CACHE = DADOS / "catalogos_cache"
RESERVA = 25                          # páginas da cota diária que ficam para a conferência de ofertas
VALIDADE = dt.timedelta(hours=11)     # catálogo lido por inteiro: só volta à loja depois disso
GUARDA = dt.timedelta(hours=84)       # (loja grande leva 3 dias para ser lida inteira) produto que não é visto há mais tempo sai
JUNTAS = 10                           # lojas lidas ao mesmo tempo (cada loja, uma página por vez)

# domínio: (nome da loja, plataforma, caminho da listagem com {p} no número da página)
_TRAY = "?limit=48&available=1&pg={p}"
_NUVEM = "/page/{p}/"
LOJAS = {
    "www.tabuloja.com": ("TabuLoja", "tray", "/jogos-de-tabuleiro" + _TRAY),
    "www.cangaiajogos.com.br": ("Cangaia Jogos", "tray", "/jogos" + _TRAY),
    "www.playeasy.com.br": ("PlayEasy", "tray", "/loja/busca.php?palavra_busca=jogo&pg={p}"),
    "www.alquimistasdosjogos.com.br": ("Alquimistas dos Jogos", "tray", "/jogos" + _TRAY),
    "www.placegames.com.br": ("Place Games", "tray", "/jogosdetabuleiro" + _TRAY),
    "www.tavernareal.com": ("Taverna Real", "tray", "/tabuleiro" + _TRAY),
    "www.espacoarcs.com.br": ("ARCS", "tray", "/jogos" + _TRAY),
    "www.tabulerio.com.br": ("TabuleRIO", "tray", "/jogos" + _TRAY),
    "www.caixinhaboardgames.com.br": ("Caixinha Boardgames", "nuvem", "/jogos-de-tabuleiro" + _NUVEM),
    "www.pittasboardgames.com.br": ("Pittas Board Games", "nuvem", "/board-games" + _NUVEM),
    "www.riodemeepeiro.com.br": ("Rio de Meepeiro", "nuvem", "/boardgames" + _NUVEM),
    "www.caldeiraojogos.com.br": ("Caldeirão Jogos", "nuvem", "/boardgames" + _NUVEM),
    "www.nerdev.com.br": ("Nerdev", "nuvem", "/board-games" + _NUVEM),
    "loja.orcspace.com.br": ("Orc Space", "nuvem", "/produtos" + _NUVEM),
    "www.modoaviaobg.com.br": ("Modo Avião BG", "nuvem", "/produtos" + _NUVEM),
    "www.kobold.games": ("Kobold Games", "nuvem", "/produtos" + _NUVEM),
    "www.lojanerdz.com.br": ("Loja Nerdz", "nuvem", "/jogos-de-tabuleiro" + _NUVEM),
    "www.capivarajogos.com.br": ("Capivara Jogos", "nuvem", "/produtos" + _NUVEM),
    "www.labordo.com.br": ("Labordo", "nuvem", "/produtos" + _NUVEM),
    "overrungeek.com.br": ("Overrun Geek", "nuvem", "/board-games" + _NUVEM),
    "azuosmetal.com.br": ("Azuos Metal", "nuvem", "/board-games" + _NUVEM),
    "www.leaolivros.com.br": ("Leão Livros", "integrada", "/jogos-de-tabuleiro?pagina={p}"),
    "loja.frodosbg.com.br": ("Frodo's Board Games", "integrada", "/jogos-de-tabuleiro?pagina={p}"),
    "www.animusludere.com.br": ("Animus Ludere", "integrada", "/jogos-de-tabuleiro?pagina={p}"),
    "www.omniverse.com.br": ("Omniverse", "integrada", "/jogos-de-tabuleiro?pagina={p}"),
    "bravojogos.com.br": ("Bravo Jogos", "lista", "/jogos-de-tabuleiro-e-cardgames?page={p}"),
    "www.odisseiajogos.com.br": ("Odisseia Jogos", "lista", "/board-games?page={p}"),
}
# lojas que não cabem na cota de um dia: a página de promoções vem primeiro, uma vez por dia, e o resto segue aos poucos
PROMO = {
    "www.tavernareal.com": ("/promocoes" + _TRAY,),
    "www.playeasy.com.br": ("/ofertas-da-semana" + _TRAY, "/promocoes" + _TRAY),
    "www.cangaiajogos.com.br": ("/outlet" + _TRAY, "/promocoes" + _TRAY),
}
PROMO_VALE = dt.timedelta(hours=20)
PROMO_PAGINAS = 12
# usado, avariado, aberto ou aluguel não é a oferta que o leitor espera
NAO_NOVO = re.compile(r"(?i)\b(avariad[oa]s?|usad[oa]s?|semi ?-?nov[oa]s?|segunda m[aã]o|abert[oa]|danificad[oa]|loca[cç][aã]o|aluguel|brech[oó]|outlet)\b")


def _n(v):
    return lojas._numero(v) if v not in (None, "", False) else None


def _item(titulo, url, tabela, avista=None, de=None, estoque=True, gtin=None):
    """Produto no formato dos feeds. "por" é o preço à vista quando ele é confiável; aí "tabela" guarda o preço sem o Pix."""
    if not titulo or not url or not tabela:
        return None
    if not (avista and tabela * lojas.AVISTA_MIN - 0.01 <= avista < tabela - 0.004):
        avista = None
    return {"titulo": htmllib.unescape(re.sub(r"\s+", " ", titulo)).strip(), "url": url.split("?")[0], "de": max(de or 0, tabela),
            "por": round(avista or tabela, 2), "tabela": tabela if avista else None, "estoque": bool(estoque), "gtin": gtin or None}


def _json_em(html, marca):
    m = re.search(marca, html)
    if not m:
        return None
    try:
        return json.JSONDecoder().raw_decode(html, m.end())[0]
    except ValueError:
        return None


def ler_tray(html, base):
    """dataLayer.listProducts traz nome, preço e estoque; o Pix está no cartão: <!-- 1|224.1|{lower_price_id}|... -->."""
    dl = _json_em(html, r"dataLayer\s*=\s*(?=\[)")
    prods = (dl[0].get("listProducts") if isinstance(dl, list) and dl and isinstance(dl[0], dict) else None) or []
    cam = lambda u: urlparse(u).path.rstrip("/")  # noqa: E731
    caminhos = {cam(p.get("urlProduct") or "") for p in prods}
    pix, atual = {}, None
    for m in re.finditer(r'href="([^"]+)"|<!--\s*1\|(\d+(?:\.\d+)?)\|\{lower_price_id\}', html):
        if m.group(1):
            c = cam(m.group(1))
            atual = c if c in caminhos else atual
        elif atual:
            pix.setdefault(atual, float(m.group(2)))
    # produto esgotado aparece com availability YES, mas sem o bloco de pagamento. Se a loja mostra o Pix nos outros, ele esgotou
    # (24/12/2026: 1.330 esgotados pareciam disponíveis em 5 lojas). Loja que não mostra Pix nenhum: a página do produto decide.
    for p in prods:
        cheio, venda = _n(p.get("price")), _n(p.get("sellPrice"))
        url = re.sub(r"^http:", "https:", p.get("urlProduct") or "")
        yield _item(p.get("nameProduct"), url, venda or cheio, pix.get(cam(url)), cheio,
                    p.get("availability") == "YES" and (not pix or cam(url) in pix))


def ler_nuvem(html, base):
    """Cada cartão tem o nome e o endereço em JSON-LD e os preços em data-variants. Junta pelo código do produto."""
    for m in re.finditer(r'data-variants="(\[.*?\])"', html, re.S):
        try:
            vs = json.loads(htmllib.unescape(m.group(1)))
        except ValueError:
            continue
        vs = [v for v in vs if v.get("available") and v.get("price_number")]
        if not vs or len({v["price_number"] for v in vs}) > 1:
            continue  # variações com preços diferentes podem ser produtos diferentes
        v = vs[0]
        # o bloco do cartão vai deste data-variants até o próximo
        fim = html.find('data-variants="', m.end())
        bloco = html[m.end():fim if fim > 0 else len(html)]
        for b in re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", bloco, re.S):
            try:
                p = next(iter(lojas._produtos(json.loads(b))), None)
            except ValueError:
                continue
            preco, _ = lojas._ofertas_ld(p) if p else (None, None)
            # o preço dos dois lados tem que ser o mesmo: assim o nome de um cartão não pega o preço de outro
            if not p or preco is None or abs(preco - float(v["price_number"])) > 0.01:
                continue
            of = p.get("offers") if isinstance(p.get("offers"), dict) else {}
            pg = p.get("mainEntityOfPage")
            url = of.get("url") or p.get("url") or (pg.get("@id") if isinstance(pg, dict) else pg)
            yield _item(p.get("name"), url, float(v["price_number"]), _n(v.get("price_with_payment_discount_short")), _n(v.get("compare_at_price_number")))
            break


def ler_integrada(html, base):
    for b in re.split(r'<div class="(?=listagem-item )', html)[1:]:
        nome = re.search(r'<a href="([^"]+)"[^>]*class="nome-produto[^"]*"[^>]*>(.*?)</a>', b, re.S)
        venda = re.search(r'data-sell-price="([\d.]+)"', b)
        if not nome or not venda:
            continue
        pix = re.search(r'class="desconto-a-vista">.*?<strong[^>]*>\s*R\$\s*([\d.,]+)\s*</strong>\s*via\s+Pix', b, re.S | re.I)
        cheio = re.search(r'<s class="preco-venda[^"]*">\s*R\$\s*([\d.,]+)', b)
        yield _item(re.sub(r"<[^>]+>", "", nome.group(2)), urljoin(base, nome.group(1)), float(venda.group(1)),
                    _n(pix.group(1)) if pix else None, _n(cheio.group(1)) if cheio else None,
                    not re.search(r'class="[^"]*indisponivel', b) and not b[:200].count("indisponivel"))


def ler_lista(html, base):
    """Bravo e Odisseia: a página traz `let productList = [...]` com o cadastro dos produtos."""
    for r in _json_em(html, r"let\s+productList\s*=\s*(?=\[)") or []:
        p = r.get("CatalogoProduto") or {}
        da = p.get("desconto_avista") or {}
        venda, cheio = _n(p.get("valor_inicio")), _n(p.get("valor_fim"))
        if p.get("slug"):
            yield _item(p.get("nome"), f"{base}/{p['slug']}", venda, _n(da.get("valor_com_desconto")) if isinstance(da, dict) else None,
                        cheio, p.get("disponivel") is not False and (_n(p.get("estoque_total")) or 0) > 0, p.get("ean"))


LEITORES = {"tray": ler_tray, "nuvem": ler_nuvem, "integrada": ler_integrada, "lista": ler_lista}


def itens_da_pagina(tipo, html, base):
    return [i for i in LEITORES[tipo](html, base) if i]


def pausadas():
    """Lojas que pediram para o robô parar (um domínio por linha). Nenhuma é visitada até liberar."""
    arq = Path(__file__).resolve().parent / "lojas_pausadas.txt"
    linhas = arq.read_text(encoding="utf-8").splitlines() if arq.exists() else []
    return {x.strip().lower() for x in linhas if x.strip() and not x.startswith("#")}


def ler_loja(dom):
    """Produtos novos e em estoque da loja, cada um com a hora em que foi visto. Lê o que couber na cota do dia e, se a loja
    for grande, continua da página seguinte na próxima rodada."""
    _, tipo, caminho = LOJAS[dom]
    arq = CACHE / f"{dom}.json"
    try:
        c = json.loads(arq.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        c = {"proxima": 1, "inicio": "", "completo": "", "itens": {}}
    iso = lambda t: t.isoformat(timespec="seconds")  # noqa: E731
    agora = lambda: dt.datetime.now(dt.timezone.utc)  # noqa: E731
    base, lidas = f"https://{dom}", 0
    tem_cota = lambda: lojas.MODO != "educado" or lojas._loja(dom)["paginas"] < lojas.LIMITE_DIA - RESERVA  # noqa: E731

    def abrir(url):
        """None quando a página não veio; senão {link: produto} do que ela lista."""
        nonlocal lidas
        h = lojas.pagina(url)
        lidas += h is not None
        return None if h is None else {i["url"]: {**i, "hora": iso(agora())} for i in itens_da_pagina(tipo, h, base)}

    def gravar():
        corte = iso(agora() - GUARDA)
        c["itens"] = {u: i for u, i in c["itens"].items() if i["hora"] >= corte}
        CACHE.mkdir(parents=True, exist_ok=True)
        arq.write_text(json.dumps(c, ensure_ascii=False) + "\n", encoding="utf-8")

    if dom in PROMO and c.get("promo", "") < iso(agora() - PROMO_VALE):
        for lista in PROMO[dom]:
            vistos, p = set(), 1
            while tem_cota() and lidas < PROMO_PAGINAS:
                achados = abrir(base + lista.format(p=p)) or {}
                if not set(achados) - vistos:
                    break
                vistos |= set(achados)
                c["itens"].update(achados)
                c["promo"] = iso(agora())
                p += 1
        gravar()
    if c["proxima"] > 1 or c["completo"] < iso(agora() - VALIDADE):
        if c["proxima"] == 1:
            c["inicio"], c["vistos"] = iso(agora()), []
        vistos = set(c.get("vistos") or [])  # só o que esta varredura já listou: produto visto na página de promoções não conta
        while tem_cota():
            url = base + caminho.format(p=c["proxima"])
            achados = abrir(url)
            if achados is None and (c["proxima"] == 1 or not lojas.permitido(url)):
                break  # recusou, saiu do ar ou acabou a cota: continua daqui na próxima vez
            achados = achados or {}
            c["itens"].update(achados)
            if not set(achados) - vistos:  # página vazia, repetida ou além da última: acabou o catálogo
                if c["proxima"] > 1:  # a primeira página vazia é erro de leitura, não loja vazia
                    c["itens"] = {u: i for u, i in c["itens"].items() if i["hora"] >= c["inicio"]}  # o que sumiu, esgotou
                    c["completo"] = iso(agora())
                c["proxima"], vistos = 1, set()
                break
            vistos |= set(achados)
            c["proxima"] += 1
        c["vistos"] = sorted(vistos)
        gravar()
    bons = [i for i in c["itens"].values() if i["estoque"] and i["por"] > 1 and not NAO_NOVO.search(i["titulo"])]
    print(f"   catálogo de {dom}: {lidas} páginas lidas agora, {len(bons)} produtos em estoque")
    return bons


def ler_todas(doms=None):
    """{domínio: produtos}. Uma loja com erro não derruba as outras."""
    fora = pausadas()
    alvo = [d for d in (doms or LOJAS) if d not in fora]

    def uma(dom):
        try:
            return dom, ler_loja(dom)
        except Exception as ex:  # noqa: BLE001
            print(f"aviso: catálogo de {dom} pulado ({ex.__class__.__name__}: {str(ex)[:120]})")
            return dom, []
    with ThreadPoolExecutor(JUNTAS) as ex:
        return dict(ex.map(uma, alvo))
