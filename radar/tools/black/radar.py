"""Radar Ofertas Elite: ofertas de jogos de tabuleiro com desconto real de 20% ou mais.

Uso:
  python3 tools/black/radar.py varrer          # varre todos os jogos com preço do Compara Jogos (sitemap) e monta a lista
  python3 tools/black/radar.py coletar         # rotina diária: consulta só a lista de acompanhamento + quedas de preço
  python3 tools/black/radar.py coletar --limite 50   # teste rápido
  python3 tools/black/radar.py rapida          # leitura de 30 em 30 min: quedas de preço + radar + quem está perto do corte
  python3 tools/black/radar.py pagina          # só recalcula e gera /black/ com os dados já coletados

Fonte única: as páginas públicas de produto do Compara Jogos (comparajogos.com.br/item/<slug>), que o robots.txt
permite. Cada página traz a ficha do jogo (nota BGG, editora, tipo), as ofertas das lojas e 30 dias de histórico
do menor preço. A API de histórico longo (/api/) é proibida pelo robots.txt e não é usada: o histórico de 180 dias
é montado aqui, um ponto por dia, em conteudo/black/historico.json (decisão do usuário em 03/11/2026).

Regras (prompt "Radar Black Friday" do usuário, 03/11/2026):
  referência = média aparada (corta 10% mais altos e 10% mais baixos) dos pontos diários dos últimos 180 dias;
  desconto real = (referência - preço hoje) / referência; entra no radar com 20% ou mais.
  Histórico com menos de 180 dias: "BASE CURTA (X dias)". Com menos de MIN_DIAS, fica fora.
  Qualidade: nota BGG 7,0 ou mais, ou jogo premiado (Golden Geek, Spiel des Jahres, Kennerspiel) do nosso catálogo.
  Só jogo novo, de loja; Shopee, vendedores avulsos do Compara Jogos e marketplaces cujo vendedor o robô não
  consegue conferir (Amazon, Mercado Livre, Magalu, Americanas, Casas Bahia: robots.txt proíbe ou bloqueia) ficam fora.
Nunca troque o User-Agent nem contorne bloqueio: 403 ou 429 interrompe a coleta.
"""
import argparse
import datetime as dt
import io
import json
import re
import sys
import time
import unicodedata
from pathlib import Path
from statistics import mean
from zoneinfo import ZoneInfo

import requests

ROOT = Path(__file__).resolve().parents[2]
DADOS = ROOT / "conteudo" / "black"
HIST = DADOS / "historico.json"
LISTA = DADOS / "lista.json"
HOJE = DADOS / "ofertas.json"
BASE = "https://www.comparajogos.com.br"
HEADERS = {"User-Agent": "EliteBoardgamers/1.0 (+https://eliteboardgamers.com.br/black/robo/)"}
BR = ZoneInfo("America/Sao_Paulo")
PAUSA = 1.0          # segundos entre páginas (educação com o site)
JANELA = 180         # dias da referência
MIN_DIAS = 28        # abaixo disso o item fica fora (usuário aceitou base curta de ~30 dias em 03/11/2026)
CORTE = 0.20         # desconto real mínimo
QUASE = 0.15         # "Quase Black": de 15% a menos de 20% (seção à parte, pedida pelo usuário em 03/11/2026)
NOTA_MIN = 7.0
PRECO_MAX_HORAS = 96  # preço visto há mais de 4 dias não vai ao ar (auditoria de 20/11/2026: havia oferta de 9 e 13 dias)
SUSPEITO = 0.45      # oferta abaixo de 45% da referência: provável anúncio de outro produto; fica fora
# Piso do destaque (decisão do dono em 25/11/2026): oferta que economiza menos de R$ 30, ou que custa menos de
# R$ 50, continua na página, mas não vai para "Últimas novidades", não vira cartão "Destaque" nem alerta.
DESTAQUE_ECONOMIA_MIN = 30.0
DESTAQUE_PRECO_MIN = 50.0


def vale_destaque(x):
    """Oferta grande o bastante para topo, destaque e alerta: economia de R$ 30 ou mais e preço de R$ 50 ou mais."""
    por, ref = x.get("por"), x.get("ref")
    if not por or not ref:
        return False
    return por >= DESTAQUE_PRECO_MIN and (ref - por) >= DESTAQUE_ECONOMIA_MIN
FORA = re.compile(r"amazon|mercado ?livre|shopee|magalu|magazine|americanas|casas ?bahia|aliexpress|shein|brech[oó]|usad|seminov", re.I)
PREMIOS_OK = ("Golden Geek", "Spiel des Jahres", "Kennerspiel des Jahres")


class Bloqueado(Exception):
    pass


def agora():
    return dt.datetime.now(BR)


def chave(nome):
    s = unicodedata.normalize("NFKD", nome or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def ler(p, padrao):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return padrao


def gravar(p, d):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


class _TravaDados:
    """Trava curta em volta de cada leitura-e-gravação dos arquivos compartilhados pelos dois robôs."""
    def __enter__(self):
        import fcntl
        DADOS.mkdir(parents=True, exist_ok=True)
        self.f = open(DADOS / ".dados_trava", "w")
        fcntl.flock(self.f, fcntl.LOCK_EX)
        return self

    def __exit__(self, *a):
        self.f.close()


def _hora(of):
    return max([of.get("verificado", "")] + [x.get("hora", "") for o in of.get("ofertas", []) for x in (o.get("loja_agora") or {}, o.get("api") or {})])


def _juntar_oferta(nova, velha):
    """Duas versões do mesmo jogo em ofertas.json: fica a leitura mais nova do Compara Jogos, com a conferência
    na loja (loja_agora) e a das APIs (api) mais recentes de cada link."""
    base, outra = (nova, velha) if nova.get("verificado", "") >= velha.get("verificado", "") else (velha, nova)
    extra = {o.get("url"): o for o in outra.get("ofertas", [])}
    for o in base.get("ofertas", []):
        e = extra.get(o.get("url"))
        if not e:
            continue
        for k in ("loja_agora", "api"):
            if e.get(k) and (not o.get(k) or e[k].get("hora", "") > o[k].get("hora", "")):
                o[k] = e[k]
    # ofertas do catálogo das lojas têm hora própria ("catalogo"): fica o catálogo mais novo, venha de que lado vier. Sem isso, um
    # robô que leu o arquivo antes do catálogo e gravou depois apagava as promoções novas (24/12/2026: 17 sumiram assim).
    fonte_cat = nova if nova.get("catalogo", "") >= velha.get("catalogo", "") else velha
    if fonte_cat.get("catalogo"):
        do_cat = [o for o in fonte_cat.get("ofertas", []) if o.get("fonte") == "feed da loja"]
        for o in do_cat:
            for e in [x for lado in (nova, velha) for x in lado.get("ofertas", []) if x.get("url") == o.get("url")]:
                for k in ("loja_agora", "api"):
                    if e.get(k) and (not o.get(k) or e[k].get("hora", "") > o[k].get("hora", "")):
                        o[k] = e[k]
        tem = {o.get("url") for o in do_cat}
        base["ofertas"] = [o for o in base.get("ofertas", []) if o.get("fonte") != "feed da loja" and o.get("url") not in tem] + do_cat
        base["catalogo"] = fonte_cat["catalogo"]
    return base


def mesclar(p, mudou, apagar=()):
    """Grava só os jogos que este robô mexeu, por cima da versão que está no disco agora (o outro robô pode ter gravado)."""
    with _TravaDados():
        atual = ler(p, {})
        for k, v in mudou.items():
            if k in atual and p == HIST:
                pts = dict(atual[k].get("pontos", {}))
                for d, preco in v.get("pontos", {}).items():
                    pts[d] = min(preco, pts.get(d, 1e9))
                v = {**v, "pontos": dict(sorted(pts.items()))}
            elif k in atual and p == HOJE:
                v = _juntar_oferta(v, atual[k])
            atual[k] = v
        for k in apagar:
            atual.pop(k, None)
        gravar(p, atual)
        return atual


def mesclar_lista(entra, sai):
    with _TravaDados():
        atual = set(ler(LISTA, []))
        atual |= set(entra)
        atual -= set(sai)
        gravar(LISTA, sorted(atual))


SESSAO = requests.Session()
SESSAO.headers.update(HEADERS)


def baixar(url):
    r = SESSAO.get(url, timeout=40)
    if r.status_code in (401, 403, 429):
        raise Bloqueado(f"{r.status_code} em {url}")
    return r.text if r.status_code == 200 else ""


def estado(html):
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        return {}
    return json.loads(m.group(1))["props"]["pageProps"].get("__APOLLO_STATE__") or {}


def ler_item(slug):
    """Ficha, ofertas e histórico de 30 dias de um produto do Compara Jogos."""
    st = estado(baixar(f"{BASE}/item/{slug}"))
    prod = next((v for k, v in st.items() if k.startswith("product:") and v.get("slug") == slug), None)
    if not prod:
        return None
    ref = lambda r: st.get(r["__ref"]) if isinstance(r, dict) and "__ref" in r else r  # noqa: E731
    editora = ref(prod.get("publisher")) or {}
    # lista de ofertas de jogo novo, sem extras (a consulta que a própria página usa para "Novos")
    chave_novos = next((k for k in prod if k.startswith("prices(") and '"condition":{"_eq":"NEW"}' in k and '"is_extra":{"_eq":false}' in k), None)
    ofertas = []
    for r in prod.get(chave_novos, []) if chave_novos else []:
        o = ref(r) or {}
        loja = ref(o.get("store")) or {}
        if o.get("condition") != "NEW" or o.get("damaged") or o.get("is_extra") or not o.get("available"):
            continue
        ofertas.append({
            "loja": loja.get("full_name") or loja.get("name") or "",
            "loja_id": loja.get("name") or "",
            "titulo": o.get("name"),
            "tipo": o.get("type"),
            "vendedor": (o.get("seller") or {}).get("name") if isinstance(o.get("seller"), dict) else None,
            "de": o.get("price_from"),
            "por": o.get("price_to"),
            "url": _url_sem_afiliado(o.get("url")),
            "atualizado": o.get("updated_at"),
        })
    rq = st.get("ROOT_QUERY", {})
    hist = {}
    for k, v in rq.items():
        if k.startswith("product_history") and isinstance(v, list):
            for p in v:
                p = ref(p) or {}
                if p.get("condition") == "NEW" and p.get("price"):
                    hist[p["date"]] = min(float(p["price"]), hist.get(p["date"], 1e9))
    return {
        "slug": slug, "nome": prod.get("name"), "tipo": prod.get("type"), "ano": prod.get("year"),
        "bgg": prod.get("bgg_rating"), "bgg_id": prod.get("bgg_id"),
        "editora": editora.get("name"), "editora_br": editora.get("brazilian"),
        "imagem": prod.get("image_url") or prod.get("thumbnail_url"),
        "ofertas": ofertas, "hist30": hist,
    }


def premiados():
    """Nomes (normalizados) de jogos premiados no nosso catálogo: Consulta Golden Geek, resenhas e pauta."""
    nomes = set()
    try:
        for x in json.loads((ROOT / "busca.json").read_text(encoding="utf-8")):
            if x.get("t") == "g":
                nomes.add(chave(x["n"]))
    except FileNotFoundError:
        pass
    pauta = ler(ROOT / "pauta.json", {})
    for j in (pauta.get("jogos") if isinstance(pauta, dict) else pauta) or []:
        if any(p.get("premio") in PREMIOS_OK for p in j.get("premiacoes", [])):
            nomes.add(chave(j["jogo"]))
    for arq in (ROOT / "conteudo").glob("*.json"):
        try:
            c = json.loads(arq.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(c, dict) and any(isinstance(p, dict) and p.get("premio") in PREMIOS_OK for p in c.get("premiacoes", []) or []):
            nomes.update({chave(c.get("jogo")), chave(c.get("og_titulo", "").split(":")[0])})
    nomes.discard("")
    return nomes


def qualifica(item, prem):
    return (item.get("bgg") or 0) >= NOTA_MIN or chave(item.get("nome")) in prem


def slugs_sitemap():
    xml = baixar(f"{BASE}/sitemap-products-priced.xml")
    return list(dict.fromkeys(re.findall(r"/item/([a-z0-9-]+)</loc>", xml)))


DESCOBERTA = DADOS / "descoberta.json"


def slugs_novos(maximo=250):
    """Jogos com preço no Compara Jogos que o robô ainda não acompanha (até `maximo` por leitura): é assim que os
    ~3 mil jogos sem nota 7 entram aos poucos, sem pesar no site (pedido do usuário em 04/11/2026)."""
    vistos = set(ler(LISTA, [])) | set(ler(HIST, {})) | set(ler(DESCOBERTA, []))
    novos = [s for s in slugs_sitemap() if s not in vistos][:maximo]
    gravar(DESCOBERTA, sorted(set(ler(DESCOBERTA, [])) | set(novos)))  # tentado uma vez; quem tem preço entra na lista
    return novos


def slugs_quedas():
    return list(dict.fromkeys(re.findall(r'href="/item/([a-z0-9-]+)"', baixar(f"{BASE}/price-drops"))))


def coletar(slugs, registrar_lista=False, limite=None):
    hist = ler(HIST, {})
    hoje_d = ler(HOJE, {})
    prem = premiados()
    hoje = agora().date().isoformat()
    vistos = erros = 0
    mh, mo, sai_o, entra_l, sai_l = {}, {}, set(), set(), set()

    def salvar():
        mesclar(HIST, mh), mesclar(HOJE, mo, sai_o)
        if registrar_lista:
            mesclar_lista(entra_l, sai_l)
        mh.clear(), mo.clear(), sai_o.clear(), entra_l.clear(), sai_l.clear()

    for i, s in enumerate(slugs[:limite] if limite else slugs):
        try:
            it = ler_item(s)
        except Bloqueado as ex:
            print(f"! bloqueado: {ex}. Coleta interrompida (não contornamos bloqueio).")
            break
        except Exception as ex:  # rede, JSON quebrado: segue para o próximo
            erros += 1
            print(f"  erro em {s}: {ex}")
            time.sleep(PAUSA)
            continue
        time.sleep(PAUSA)
        if not it:
            continue
        vistos += 1
        # todos os jogos entram (pedido do usuário em 04/11/2026); os sem nota 7 nem prêmio vão para "Outras promoções"
        ok = qualifica(it, prem)
        if registrar_lista:
            entra_l.add(s)
        h = hist.setdefault(s, {"pontos": {}})
        h.update({k: it[k] for k in ("nome", "tipo", "ano", "bgg", "bgg_id", "editora", "editora_br", "imagem")})
        h["principal"] = ok
        # o Compara Jogos fecha o dia em UTC: depois das 21h de Brasília o histórico dele já traz o dia seguinte com o
        # preço de agora. Esse ponto "do futuro" contava a promoção duas vezes na média e derrubava ofertas da página
        # toda noite (erro achado em 06/11/2026); só entram dias até hoje no horário de Brasília
        h["pontos"].update({d: p for d, p in it["hist30"].items() if d <= hoje})
        # ponto de hoje: menor preço de jogo novo entre as lojas, como o histórico do próprio Compara Jogos
        lojas = [o["por"] for o in it["ofertas"] if o["por"] and o["tipo"] == "LINK" and not FORA.search(o["loja"] + o["loja_id"])]
        if lojas:
            h["pontos"][hoje] = min([*lojas, h["pontos"].get(hoje, 1e9)])
        corte = (agora().date() - dt.timedelta(days=JANELA + 10)).isoformat()
        h["pontos"] = {d: p for d, p in sorted(h["pontos"].items()) if d >= corte}
        mh[s] = h
        mo[s] = hoje_d[s] = {"verificado": agora().isoformat(timespec="minutes"), "ofertas": it["ofertas"]}
        if i % 100 == 0:
            print(f"  {i} páginas, {vistos} produtos")
            salvar()
    salvar()
    print(f"ok {vistos} produtos lidos, {erros} erros, {len(ler(HOJE, {}))} jogos acompanhados")


def aparada(valores):
    v = sorted(valores)
    k = int(len(v) * 0.10)
    v = v[k:len(v) - k] if len(v) - 2 * k > 0 else v
    return mean(v)


def fonte(nome, fn):
    """Roda uma fonte de ofertas isolada: erro numa fonte vira aviso no registro e as outras seguem.
    Diretriz do dono (30/11/2026): promoção nova não pode parar por causa de um erro simples numa das fontes."""
    try:
        return fn()
    except Exception as ex:  # noqa: BLE001
        print(f"aviso: fonte pulada nesta rodada: {nome} ({ex.__class__.__name__}: {str(ex)[:160]})")
        return None


CATALOGO_RELER = dt.timedelta(hours=3)  # intervalo entre conferências de uma oferta de catálogo que está no ar
CATALOGO_LOTE = 12                      # no máximo tantas páginas dessas por loja em cada rodada do robô rápido
PRECOS_LOJAS = DADOS / "precos_lojas.json"  # o que o próprio radar anotou, à parte: {jogo: {dia: menor preço}}
FAIXA = (SUSPEITO, 1.6)                 # preço fora desta faixa da média é provável erro ou única loja cara: não entra no histórico


def registrar_precos():
    """Histórico próprio: anota o menor preço do dia de cada jogo entre as lojas, pela mesma régua do Compara Jogos (só loja, produto
    em estoque, sem Amazon nem Mercado Livre). Desde 24/12/2026, porque o Compara Jogos passou a recusar o robô e a média pararia
    no tempo. Só anota jogo que apareceu num catálogo inteiro: preço visto só quando há promoção puxaria a média para baixo."""
    hist, novos = ler(HIST, {}), {}
    hoje = agora().date()
    for s, of in ler(HOJE, {}).items():
        pts = [p for d, p in (hist.get(s) or {}).get("pontos", {}).items() if d >= (hoje - dt.timedelta(days=JANELA)).isoformat()]
        if not pts:
            continue
        ref, dias, no_catalogo = aparada(pts), {}, set()
        for o in of.get("ofertas", []):
            catalogo, la = o.get("fonte") == "feed da loja", o.get("loja_agora") or {}
            if o.get("tipo") != "LINK" or not o.get("por") or FORA.search(o["loja"] + o["loja_id"]) or outro_produto(o, hist[s]):
                continue
            quando, por = _instante(o.get("atualizado")), o["por"]
            if la and (not catalogo or _instante(la.get("hora")) >= quando):
                if la.get("estoque") is False:
                    continue
                quando, por = _instante(la.get("hora")), la["preco"]
            elif not catalogo:
                continue  # preço que o Compara Jogos informou: já está no histórico dele
            dia = quando.astimezone(BR).date()
            if (hoje - dia).days > 4 or not ref * FAIXA[0] <= por <= ref * FAIXA[1]:
                continue
            dias[dia.isoformat()] = min(por, dias.get(dia.isoformat(), 1e9))
            if catalogo:
                no_catalogo.add(dia.isoformat())
        dias = {d: p for d, p in dias.items() if d in no_catalogo}
        if dias:
            novos[s] = dias
    mesclar(HIST, {s: {**hist[s], "pontos": d} for s, d in novos.items()})
    with _TravaDados():
        meu, corte = ler(PRECOS_LOJAS, {}), (hoje - dt.timedelta(days=400)).isoformat()
        for s, d in novos.items():
            junto = meu.get(s, {})
            for dia, p in d.items():
                junto[dia] = min(p, junto.get(dia, 1e9))
            meu[s] = {k: v for k, v in sorted(junto.items()) if k >= corte}
        gravar(PRECOS_LOJAS, meu)
    print(f"ok histórico próprio: preço do dia anotado para {len(novos)} jogos")


def conferir_lojas(margem=0.15):
    """Abre na própria loja as ofertas candidatas (desconto real de 15% ou mais pelo Compara Jogos) e grava preço e estoque."""
    import lojas
    hist, hoje_d = ler(HIST, {}), ler(HOJE, {})
    lidas = 0
    mexidos, por_loja = set(), {}
    rapido = lojas.MODO != "educado"
    for s, of in hoje_d.items():
        pts = list(hist.get(s, {}).get("pontos", {}).values())
        if not pts:  # quem pode ir ao ar é conferido, mesmo com poucos dias de histórico (Rebirth esgotado, 24/12/2026)
            continue
        ref = aparada(pts)
        for o in of["ofertas"]:
            antes = o.pop("loja_agora", None) or {}
            if o["tipo"] != "LINK" or not o["por"] or FORA.search(o["loja"] + o["loja_id"]):
                continue
            if (ref - o["por"]) / ref < margem or o["por"] < ref * SUSPEITO:
                continue
            catalogo = o.get("fonte") == "feed da loja"
            if catalogo and rapido:
                # oferta do catálogo que está no ar: o robô rápido volta à página a cada CATALOGO_RELER, para o esgotado sair logo
                vista = _instante(antes.get("hora"))
                if (ref - o["por"]) / ref < CORTE or por_loja.get(o["loja_id"], 0) >= CATALOGO_LOTE or (
                        vista >= _instante(o.get("atualizado")) and agora() - vista < CATALOGO_RELER):
                    continue
                por_loja[o["loja_id"]] = por_loja.get(o["loja_id"], 0) + 1
            r = lojas.conferir(o["url"], o["por"], desde=_instante(o.get("atualizado")).astimezone(dt.timezone.utc).isoformat() if catalogo else None)
            lidas += 1
            if r:
                o["loja_agora"] = {**r, "hora": _instante(r["hora"]).astimezone(BR).isoformat(timespec="minutes")}
                mexidos.add(s)
    hoje_d = mesclar(HOJE, {s: hoje_d[s] for s in mexidos})
    ok = sum(1 for of in hoje_d.values() for o in of["ofertas"] if o.get("loja_agora"))
    print(f"ok lojas: {lidas} páginas tentadas, {ok} conferidas; bloqueadas: {', '.join(lojas.bloqueadas()) or 'nenhuma'}")


EXCLUIR = DADOS / "excluir.json"  # ofertas conferidas a olho que são outro produto ligado ao jogo por engano
# marcas de brinquedo que lançam jogos com o mesmo nome de jogos de tabuleiro conhecidos (ex.: "Código Secreto Pakitoys")
MARCAS_OUTRAS = re.compile(r"(?i)\b(pakitoys|paki toys|uniplac|nig brinquedos|toyster|xalingo|pais ?& ?filhos|pais e filhos|"
                           r"brincadeira de crian[cç]a|elka|big star|zoop toys|lugo|junges|ggb plast)\b")


AUDITORIA = ROOT / "conteudo" / "auditoria_links.json"  # tools/auditoria_links.py (a cada 6 h no GitHub Actions)
_LINKS_RUINS = None


def links_ruins():
    """Links de oferta que a última auditoria abriu e achou com ERRO (página inicial, busca, 404, sem produto, outro
    jogo, intermediário ou rastreio). Regra do usuário (04/11/2026): link que não leva à oferta de verdade não vai
    para o site; a oferta sai. A auditoria seguinte confere de novo esses links e devolve os que ficarem certos."""
    global _LINKS_RUINS
    if _LINKS_RUINS is None:
        try:
            rel = json.loads(AUDITORIA.read_text(encoding="utf-8"))
            _LINKS_RUINS = {v["url"] for v in rel.get("links", []) if v.get("status") == "ERRO"}
        except (FileNotFoundError, ValueError):
            _LINKS_RUINS = set()
    return _LINKS_RUINS


def url_oferta(o, api):
    """Mercado Livre pela API: abre o anúncio do vendedor conferido (loja oficial ou MercadoLíder), não a página geral do
    produto, onde o destaque pode ser de outro vendedor e outro preço (pedido do usuário em 04/11/2026)."""
    m = re.search(r"mercadolivre\.com\.br/(?:[^/]+/)?p/(MLB\d+)", o.get("url") or "")
    if api and api.get("fonte") == "API do Mercado Livre" and api.get("anuncio") and m:
        return f"https://www.mercadolivre.com.br/p/{m.group(1)}?pdp_filters=item_id:{api['anuncio']}"
    return o["url"]


def _instante(quando):
    """Data e hora com fuso, para comparar leituras gravadas em fusos diferentes; ilegível conta como a mais antiga."""
    try:
        t = dt.datetime.fromisoformat(str(quando).replace("Z", "+00:00"))
    except ValueError:
        return dt.datetime.min.replace(tzinfo=dt.timezone.utc)
    return t if t.tzinfo else t.replace(tzinfo=BR)


def preco_velho(quando):
    """O preço foi visto há mais de PRECO_MAX_HORAS? Data que não se lê conta como velha."""
    try:
        t = dt.datetime.fromisoformat(str(quando).replace("Z", "+00:00"))
    except ValueError:
        return True
    if t.tzinfo is None:
        t = t.replace(tzinfo=BR)
    return agora() - t > dt.timedelta(hours=PRECO_MAX_HORAS)


def link_oferta(url):
    """Link de oferta pronto para o site, ou None quando ele não leva direto à página do produto."""
    if not url or not url.startswith("http") or INDIRETO.search(url):
        return None
    limpo = _sem_rastreio(url)
    if _AFILIADO_PUBLICO.search(limpo) or url in links_ruins() or limpo in links_ruins():
        return None
    return limpo


def outro_produto(o, h):
    """A oferta é de outro produto que o Compara Jogos ligou ao jogo? Pela lista de exclusão ou pela marca no
    título do anúncio (quando a marca não é a editora do jogo)."""
    try:
        excl = set(json.loads(EXCLUIR.read_text(encoding="utf-8")))
    except FileNotFoundError:
        excl = set()
    if o.get("url") in excl:
        return True
    texto = f'{o.get("titulo") or ""} {o.get("url") or ""}'
    m = MARCAS_OUTRAS.search(texto)
    return bool(m and m.group(1).lower() not in (h.get("editora") or "").lower())


try:  # a regra da trava de publicação, numa fonte só
    sys.path.insert(0, str(ROOT / "tools"))
    from verificar_site import AFILIADO_PUBLICO as _AFILIADO_PUBLICO
except Exception:  # noqa: BLE001 — sem a verificação (dependência ausente), vale a cópia
    _AFILIADO_PUBLICO = re.compile(r"(?i)[?&]tag=[a-z0-9_-]+-2[0-9]\b|amzn\.to/|amzlink\.to/|link\.amazon/|amzlinks\.|meli\.la/|"
                                   r"mercadoli[vb]re\.com(\.br)?/(sec|social)/|shope\.ee/|s\.shopee|tidd\.ly/|lmd\.ink/|awin1\.com|redir\.lomadee")


COMUNIDADE_HORAS = 72  # promoção postada em canal costuma acabar rápido: só as dos últimos 3 dias entram na conta geral


# Link direto da loja nos achados da comunidade (pedido do usuário em 04/11/2026): post do canal do Compara Jogos aponta
# para a página do jogo no Compara Jogos, e outros canais usam encurtadores (amzn.to, meli.la...) que podem levar
# afiliado de quem postou. Trocamos pelo link da própria loja que o Compara Jogos já lista para o jogo (sem abrir o
# encurtador) e tiramos parâmetros de rastreio e de afiliado.
INDIRETO = re.compile(r"(comparajogos\.com\.br|amzn\.to|a\.co/|link\.amazon|amzlinks|amzlink\.to|meli\.la|bit\.ly|tinyurl|cutt\.ly|"
                      r"encurtador|t\.me/|telegram\.me|s\.click|shope\.ee|tidd\.ly|lmd\.ink|onelink|ccnl\.app|is\.gd|ow\.ly|"
                      r"buff\.ly|rebrand\.ly|rb\.gy|shorturl\.at|//t\.co/|goo\.gl|l\.ead\.me|compre\.vc|promobit\.com\.br|"
                      r"pelando\.com\.br|linktr\.ee|hotm\.art|s\.shopee|shp\.ee|awin1\.com|redir\.lomadee|amzlink\.to|"
                      r"mercadoli[vb]re\.com(?:\.br)?/(?:sec|social)/)", re.I)


def _url_sem_afiliado(url):
    """Link de oferta como veio do Compara Jogos, sem afiliado de ninguém: tag removível sai (fica o produto);
    encurtador de afiliado (s.shopee, amzn.to, meli.la...) vira None, e a oferta fica sem link (não entra no site)."""
    if not url or not _AFILIADO_PUBLICO.search(url):
        return url
    limpo = _sem_rastreio(url)
    return None if _AFILIADO_PUBLICO.search(limpo) or INDIRETO.search(limpo) else limpo


def afiliado(url):
    """O link leva afiliado de outra pessoa? Mesma regra da trava de publicação (tools/verificar_site.py, que barra o
    ciclo inteiro), para o robô tirar o link na origem em vez de travar a publicação (20/11/2026: o Compara Jogos
    passou a listar a Shopee com encurtador de afiliado s.shopee.com.br, e os robôs normal e educado ficaram 3 dias
    sem publicar)."""
    return bool(url and (INDIRETO.search(url) or _AFILIADO_PUBLICO.search(url)))
RASTREIO = re.compile(r"^(utm_.*|tag|ref|ref_|linkcode|ascsubtag|camp.*|creative.*|afil.*|aff.*|partner.*|parceiro.*|matt_.*|"
                      r"source|fbclid|gclid|psc|smid|th|sr|qid|keywords|pd_rd_.*|pf_rd_.*|content-id|spm|clickid)$", re.I)


def _sem_rastreio(url):
    from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
    try:
        u = urlsplit(url)
    except ValueError:
        return url
    q = [(k, v) for k, v in parse_qsl(u.query, keep_blank_values=True) if not RASTREIO.match(k)]
    m = re.search(r"amazon\.com\.br/(?:[^/]+/)?(?:dp|gp/product)/([A-Z0-9]{10})", url)
    if m:  # Amazon: só o produto
        return f"https://www.amazon.com.br/dp/{m.group(1)}"
    return urlunsplit((u.scheme, u.netloc, u.path, urlencode(q), ""))


def _norm_loja(t):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower())


_DOMINIOS = {}


def _dominios_lojas(hoje_d):
    """loja → endereço do site, a partir de todas as ofertas do Compara Jogos (para o último recurso do link)."""
    if not _DOMINIOS and hoje_d:
        from urllib.parse import urlsplit
        for of in hoje_d.values():
            for o in of.get("ofertas", []):
                u = o.get("url") or ""
                if u.startswith("http") and not afiliado(u):
                    _DOMINIOS.setdefault(_norm_loja(o.get("loja")), f"{urlsplit(u).scheme}://{urlsplit(u).netloc}/")
    return _DOMINIOS


def link_direto(url, loja, ofertas_jogo, nome=None, hoje_d=None, slug_cache=None):
    """Link da loja para o achado: o da própria loja na lista do Compara Jogos quando o post aponta para página
    intermediária; sempre sem rastreio. Sem link da loja na lista, fica o do post."""
    if url and not INDIRETO.search(url) and not _AFILIADO_PUBLICO.search(_sem_rastreio(url)):
        return _sem_rastreio(url)
    alvo = _norm_loja(loja)
    if alvo and slug_cache:
        for k, u in (_links_cj().get(slug_cache) or {}).items():
            if not k.startswith("_") and (k == alvo or alvo in k or k in alvo):
                return _sem_rastreio(u)
    for o in ofertas_jogo or []:
        u = o.get("url") or ""
        if u and not afiliado(u) and alvo and (_norm_loja(o.get("loja")) == alvo or alvo in _norm_loja(o.get("loja"))
                                                      or _norm_loja(o.get("loja")) in alvo):
            return _sem_rastreio(u)
    # sem página do produto dessa loja: não há link direto (o robô relê a página do jogo no Compara Jogos antes,
    # em atualizar_links_comunidade; se nem assim, o achado fica fora: link tem que levar à oferta de verdade)
    return None


# Canais do Telegram postam com link de afiliado de quem posta: o Black não mostra botão para o post de NENHUM canal
# (pedido do usuário em 05/11/2026, ampliando a regra que valia só para BG Turbo, Board Oferta, GameBox e Ludofertas).
CANAL_AFILIADO = re.compile(r"(?i)^Telegram:|BG Turbo|Board Oferta|GameBox|Ludofertas")
def preco_voltou(v, loja, por, ofertas_jogo):
    """A loja do post já está bem mais cara numa leitura do Compara Jogos feita depois do post? Então a promoção acabou."""
    alvo = _norm_loja(loja)
    return bool(alvo and por and any(o.get("por") and o["por"] > por * 1.10 and str(o.get("atualizado") or "") > str(v.get("publicado") or "")
                                     and _norm_loja(o.get("loja")) == alvo for o in ofertas_jogo or []))


SEM_LINK = set()  # achados da comunidade sem página do produto na loja (o robô relê a página do jogo)


LINKS_CJ = DADOS / "links_cj.json"  # slug → {loja normalizada: link do produto, "_hora": quando leu}, vale 24 h


def _links_cj():
    try:
        return json.loads(LINKS_CJ.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def atualizar_links_comunidade(maximo=40):
    """Relê no Compara Jogos a página dos jogos de achados da comunidade cujo link da loja não está nos dados (a lista
    de ofertas guardada pode estar velha): a página traz o link do produto em cada loja (04/11/2026, links da Bravo).
    Guarda em links_cj.json; não mexe na lista de jogos acompanhados."""
    SEM_LINK.clear()
    achados_comunidade(ler(HIST, {}), dt.date.today(), ler(HOJE, {}))
    cache = _links_cj()
    limite = (agora() - dt.timedelta(hours=24)).isoformat(timespec="minutes")
    faltam = [sl for sl in sorted(SEM_LINK) if (cache.get(sl) or {}).get("_hora", "") < limite][:maximo]
    for sl in faltam:
        try:
            it = ler_item(sl)
        except Exception as ex:  # noqa: BLE001 — sem rede ou página fora: tenta na próxima leitura
            print(f"aviso: {sl}: {ex.__class__.__name__}")
            continue
        time.sleep(2)
        cache[sl] = {"_hora": agora().isoformat(timespec="minutes"),
                     **{_norm_loja(o["loja"]): o["url"] for o in (it or {}).get("ofertas", []) if o.get("url") and not afiliado(o["url"])}}
    if faltam:
        gravar(LINKS_CJ, cache)
    SEM_LINK.clear()
    achados_comunidade(ler(HIST, {}), dt.date.today(), ler(HOJE, {}))
    print(f"ok links da comunidade: {len(faltam)} jogos relidos no Compara Jogos; {len(SEM_LINK)} achados ficam fora por não ter página do produto na loja")


def achados_comunidade(hist, hoje, hoje_d=None):
    """Promoções postadas nos canais públicos (Telegram) e no Promobit, no mesmo formato das ofertas do radar.
    Só entram com preço de referência confiável (nossa base ou 14+ dias de histórico no Compara Jogos), jogo com
    nota BGG 7+ ou premiado, preço não suspeito e postagem das últimas 72 horas. O vendedor não é conferido."""
    prem = premiados()
    achados = {}
    for arq in (DADOS / "promobit.json", DADOS / "comunidade.json"):
        achados.update(ler(arq, {}))
    limite = (agora() - dt.timedelta(hours=COMUNIDADE_HORAS)).isoformat()
    saida = []
    for k, v in achados.items():
        if not v.get("preco") or v.get("tipo_preco") == "COUPON" or not v.get("link_loja") and not v.get("link"):
            continue
        quando = v.get("publicado") or v.get("visto") or ""
        try:
            quando_br = dt.datetime.fromisoformat(quando.replace("Z", "+00:00")).astimezone(BR).isoformat()
        except ValueError:
            continue
        if quando_br < limite:
            continue
        h = hist.get(v.get("jogo") or "")
        if h and h.get("pontos"):
            janela = {d: p for d, p in h["pontos"].items() if (hoje - dt.timedelta(days=JANELA)).isoformat() <= d <= hoje.isoformat()}
            if not janela:
                continue
            slug, nome, tipo, editora, bgg, img = v["jogo"], h["nome"], h.get("tipo"), h.get("editora"), h.get("bgg"), h.get("imagem")
            ref, menor = aparada(janela.values()), min(janela.values())
            dias = (hoje - dt.date.fromisoformat(min(janela))).days + 1
        elif v.get("ref") and (v.get("ref_dias") or 0) >= 14:
            slug, nome, tipo, editora, bgg, img = (v.get("slug_cj"), v.get("nome_cj") or v["titulo"], v.get("tipo_cj"),
                                                   v.get("editora"), v.get("bgg"), v.get("imagem"))
            ref, menor, dias = v["ref"], v.get("menor") or v["ref"], v["ref_dias"]
        else:
            continue
        if not slug:
            continue
        bom = (bgg or 0) >= NOTA_MIN or chave(nome) in prem
        por = v["preco"]
        if por < ref * SUSPEITO:
            continue
        loja = v.get("loja") or "loja não informada"
        link = link_direto(v.get("link_loja") or v["link"], loja, ((hoje_d or {}).get(slug) or {}).get("ofertas"), nome, hoje_d, slug)
        if not link:
            SEM_LINK.add(slug)
            continue
        if not link_oferta(link):
            continue  # a auditoria de links abriu este link e ele não leva à página do produto
        # a loja já voltou ao preço normal? (05/11/2026, Wyrmspan: post a R$ 464,92, Amazon a R$ 999,75 no Compara Jogos
        # depois do post): leitura do Compara Jogos mais nova que o post, na mesma loja, 10% acima do postado → acabou
        if preco_voltou(v, loja, por, ((hoje_d or {}).get(slug) or {}).get("ofertas")):
            continue
        saida.append({"slug": slug, "nome": nome, "tipo": tipo or "game", "editora": editora, "bgg": bgg, "imagem": img,
                      "loja": loja, "url": link,
                      "por": por, "de": v.get("preco_antes"),
                      "ref": ref, "desc": (ref - por) / ref, "menor": menor, "recorde": por <= menor, "dias": dias,
                      "fonte_preco": f'achado da comunidade ({(v.get("fonte") or "Promobit").removeprefix("Telegram: ")})',
                      "vendedor": None, "verificado": quando_br, "editora_br": None, "comunidade": True,
                      # canal do Telegram: sem o botão "Ver o post original", para não levar o leitor ao link de
                      # afiliado de outra pessoa (05/11/2026)
                      "post": None if CANAL_AFILIADO.search(v.get("fonte") or "") else v.get("link"), "principal": bom})
    return saida


def calcular():
    """Itens do radar, armadilhas e itens no menor preço, a partir do histórico e das ofertas de hoje."""
    hist, hoje_d = ler(HIST, {}), ler(HOJE, {})
    hoje = agora().date()
    radar, armadilhas, quase, outras = [], [], [], []
    for s, h in hist.items():
        of = hoje_d.get(s)
        if not of:
            continue
        janela = {d: p for d, p in h["pontos"].items() if (hoje - dt.timedelta(days=JANELA)).isoformat() <= d <= hoje.isoformat()}
        if not janela:
            continue
        dias = (hoje - dt.date.fromisoformat(min(janela))).days + 1
        if dias < MIN_DIAS:
            continue
        ref = aparada(janela.values())
        menor = min(janela.values())
        # o menor preço do período sem contar hoje, para saber se hoje bateu o recorde
        antes = [p for d, p in janela.items() if d < hoje.isoformat()]
        menor_antes = min(antes) if antes else menor
        for o in of["ofertas"]:
            if outro_produto(o, h):
                continue
            api = o.get("api") if (o.get("api") or {}).get("vendedor_ok") else None
            if o["tipo"] != "LINK" or not o["por"] or (FORA.search(o["loja"] + o["loja_id"]) and not api):
                continue  # marketplace só entra com vendedor conferido pela API (Amazon pelo Keepa, Mercado Livre pela API)
            la = o.get("loja_agora")
            if la and o.get("fonte") == "feed da loja" and _instante(la.get("hora")) < _instante(o.get("atualizado")):
                la = None  # conferência anterior à leitura do catálogo: vale o preço mais novo
            if la and la.get("estoque") is False:
                continue  # a página da loja diz que acabou
            url = link_oferta(o.get("url"))
            if not url:
                continue  # sem link direto para a página do produto (intermediário ou ERRO na auditoria de links)
            url = url_oferta({**o, "url": url}, api)
            # preço da API oficial, ou lido agora na página da loja; senão, o que a loja informou ao Compara Jogos
            por = api["preco"] if api else (la["preco"] if la else o["por"])
            desc = (ref - por) / ref
            if por < ref * SUSPEITO:
                continue
            base = {"slug": s, "nome": h["nome"], "tipo": h["tipo"], "editora": h.get("editora"), "bgg": h.get("bgg"),
                    "imagem": h.get("imagem"), "loja": o["loja"], "url": url, "por": por, "de": o["de"],
                    "ref": ref, "desc": desc, "menor": menor, "recorde": por <= menor_antes, "dias": dias,
                    "fonte_preco": api["fonte"] if api else ("página da loja" if la or o.get("indicada") else ("feed da loja" if o.get("fonte") == "feed da loja" else "Compara Jogos")),
                    "vendedor": api.get("vendedor") if api else None,
                    "tabela": None if api else (la or o).get("tabela"),  # só quando "por" é o preço à vista lido na loja
                    "verificado": (api or la or {}).get("hora") or o.get("atualizado") or of["verificado"], "editora_br": h.get("editora_br")}
            if preco_velho(base["verificado"]):
                continue  # preço lido há mais de PRECO_MAX_HORAS: a promoção pode ter acabado
            if h.get("principal") is False:  # jogo sem nota 7 nem prêmio: só entra em "Outras promoções", com 20% ou mais
                if desc >= CORTE:
                    outras.append({**base, "principal": False})
                continue
            if desc >= CORTE:
                radar.append(base)
            elif desc >= QUASE:
                quase.append(base)
            elif o["de"] and o["por"] and (o["de"] - o["por"]) / o["de"] >= CORTE:
                armadilhas.append(base)
    # achados da comunidade (Telegram e Promobit) entram na conta geral com a mesma régua (pedido do usuário em 03/11/2026)
    for base in achados_comunidade(hist, hoje, hoje_d):
        if base.get("principal") is False:
            if base["desc"] >= CORTE:
                outras.append(base)
            continue
        if base["desc"] >= CORTE:
            radar.append(base)
        elif base["desc"] >= QUASE:
            quase.append(base)
    # nota de qualidade (nota.py, plano de 25/11/2026): decide a ordem; quem entra continua sendo o corte de 20%
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import nota  # noqa: E402 (mesmo diretório)
    nota.anotar(radar + quase + outras, hoje_d, premiados())
    # uma linha por jogo e loja; no radar, a melhor oferta de cada jogo vem primeiro
    radar.sort(key=lambda x: (-x["nota"], -x["desc"]))
    vistos, unicos = set(), []
    for x in radar:
        if (x["slug"], x["loja"]) not in vistos:
            vistos.add((x["slug"], x["loja"]))
            unicos.append(x)
    armadilhas.sort(key=lambda x: -((x["de"] - x["por"]) / x["de"]))
    # Quase Black: um por jogo (a melhor loja) e só jogos que não estão no radar principal
    no_radar = {x["slug"] for x in unicos}
    quase.sort(key=lambda x: (-x["nota"], -x["desc"]))
    vq, quase_u = set(), []
    for x in quase:
        if x["slug"] not in no_radar and (x["slug"], x["loja"]) not in vq:
            vq.add((x["slug"], x["loja"]))
            quase_u.append(x)
    outras.sort(key=lambda x: (-x["nota"], -x["desc"]))
    vo, outras_u = set(), []
    for x in outras:
        if x["slug"] not in no_radar and (x["slug"], x["loja"]) not in vo:
            vo.add((x["slug"], x["loja"]))
            outras_u.append(x)
    # variedade só no desempate (nota.variedade): nunca passa à frente de uma nota bem maior
    return nota.variedade(unicos), armadilhas[:30], nota.variedade(quase_u), nota.variedade(outras_u)


def perto_do_corte(maximo=350):
    """Jogos acompanhados cuja melhor oferta de loja está a menos de 35% da referência (no radar ou quase)."""
    hist, hoje_d = ler(HIST, {}), ler(HOJE, {})
    notas = []
    for s, h in hist.items():
        pts = list(h.get("pontos", {}).values())
        # inclui Amazon e Mercado Livre: aqui é só para escolher quem conferir (o vendedor é checado depois, pela API)
        lojas = [o["por"] for o in hoje_d.get(s, {}).get("ofertas", []) if o.get("por") and o["tipo"] == "LINK"]
        if len(pts) >= 5 and lojas:
            ref = aparada(pts)
            folga = (min(lojas) - ref * (1 - CORTE)) / ref
            if folga < 0.15:
                notas.append((folga, s))
    return [s for _, s in sorted(notas)[:maximo]]


def trava(robo):
    """Cada robô tem a sua trava: o mesmo robô não roda duas vezes ao mesmo tempo, mas o normal e o educado rodam juntos."""
    import fcntl
    DADOS.mkdir(parents=True, exist_ok=True)
    f = open(DADOS / f".trava_{robo}", "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit(f"o robô {robo} ainda está na leitura anterior; esta foi pulada")
    return f


def main(robo=None, acao=None):
    """Dois robôs independentes, cada um com a sua agenda e a sua trava (pedido do usuário em 03/11/2026):
      robô normal  (tools/black/robo_normal.py):  leitura rápida de quedas e candidatos, conferência nas lojas no
                    ritmo do primeiro robô e promoções do Promobit; feito para pegar oferta nova cedo.
      robô educado (tools/black/robo_educado.py): lista inteira (ou varredura do sitemap), conferência educada nas
                    lojas, Keepa e Mercado Livre, feeds e cupons.
    Os dois gravam os mesmos arquivos por mescla (cada um só regrava os jogos que leu)."""
    ap = argparse.ArgumentParser()
    ap.add_argument("acao", nargs="?", choices=["varrer", "coletar", "rapida", "pagina"], default=acao)
    ap.add_argument("--robo", choices=["normal", "educado"], default=robo)
    ap.add_argument("--limite", type=int)
    ap.add_argument("--desde", type=int, default=0, help="retoma a varredura a partir desta posição do sitemap")
    a = ap.parse_args()
    if not a.acao:
        ap.error("diga a leitura (rapida, coletar, varrer ou pagina)")
    robo = a.robo or ("normal" if a.acao == "rapida" else "educado")
    _t = trava(robo) if a.acao != "pagina" else None  # noqa: F841
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import lojas
    lojas.modo(robo)
    print(f"-- robô {robo}, leitura {a.acao}")
    if a.acao == "varrer":
        fonte("Compara Jogos (varredura)", lambda: coletar(slugs_sitemap()[a.desde:], registrar_lista=True, limite=a.limite))
    elif a.acao == "coletar":
        fonte("Compara Jogos (coleta)", lambda: coletar(list(dict.fromkeys(ler(LISTA, []) + slugs_quedas())), registrar_lista=True, limite=a.limite))
    elif a.acao == "rapida":
        fonte("Compara Jogos (leitura rápida)", lambda: coletar(list(dict.fromkeys(slugs_quedas() + perto_do_corte())), limite=a.limite))
        try:
            novos = slugs_novos()
        except Exception as ex:  # sitemap fora do ar: a descoberta fica para a próxima leitura
            novos = []
            print("aviso: descoberta de jogos novos pulada:", ex)
        if novos:
            print(f"-- descoberta: {len(novos)} jogos ainda não acompanhados")
            fonte("Compara Jogos (jogos novos)", lambda: coletar(novos, registrar_lista=True))
    if a.acao != "pagina":
        # DIRETRIZ DO DONO (30/11/2026): a continuidade das promoções novas é essencial. Cada fonte roda isolada
        # (fonte()): se uma falha, as outras seguem e a página é publicada com o que deu certo. Nunca ponha uma
        # fonte nova aqui fora de fonte().
        if robo == "educado":
            def _apis_e_feeds():
                import apis
                import feeds
                ofertas = ler(HOJE, {})
                alvo = set(perto_do_corte(1200))
                fonte("APIs (Keepa e Mercado Livre)", lambda: apis.enriquecer(ofertas, so=alvo))
                mudou = fonte("feeds e catálogos das lojas", lambda: feeds.juntar(ler(HIST, {}), ofertas)) or set()
                mesclar(HOJE, {s: ofertas[s] for s in ofertas if s in alvo or s in mudou})
            fonte("APIs e feeds", _apis_e_feeds)

        def _envios():  # feed de loja e promoção indicada pelo formulário do site (tools/black/envios.py)
            import envios
            envios.processar(sys.modules[__name__])
        fonte("envios do site", _envios)
        fonte("conferência nas lojas", conferir_lojas)
        if robo == "educado":
            fonte("histórico próprio de preços", registrar_precos)
            fonte("cupons das lojas", lambda: __import__("cupons").ler())
            fonte("cupons do Promobit", lambda: __import__("promobit").ler_cupons())
        else:
            fonte("ofertas do Promobit", lambda: __import__("promobit").ler_ofertas())
            fonte("canais públicos do Telegram", lambda: __import__("telegram").ler())
        fonte("links da comunidade", atualizar_links_comunidade)
        fonte("estado das lojas", lojas.salvar)
    import pagina_black
    with _TravaDados():
        r = calcular()
    pagina_black.build(*r)
    pagina_black.robo()
    pagina_black.lojista()
    if a.acao != "pagina":
        def _alertas():  # alerta no celular de quem assinou o canal, para cada jogo que entrou no radar
            import alertas
            with _TravaDados():
                alertas.avisar(r[0] + r[3])
        fonte("alertas no celular", _alertas)


if __name__ == "__main__":
    main()
