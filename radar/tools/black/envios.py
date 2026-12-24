"""Envios do site para o Radar Ofertas Elite: feed de loja ("Sou lojista") e promoção indicada por leitor.

O formulário do site (functions/black/enviar.js, no repositório do site) grava cada envio no bucket R2, em
envios/fila/. Este módulo roda dentro do ciclo dos robôs, lê a fila e decide sozinho:

Feed de loja: o robô baixa o arquivo (robots.txt respeitado, mesma identificação de sempre), confere que é um feed
  de produtos e que os links apontam para uma loja que o radar já acompanha. Passou: entra em feeds.json e a loja
  aparece no ciclo seguinte do robô educado. Loja que o radar não conhece, ou que está em pausa porque bloqueou o
  robô, fica em "aguardando" (envios.json) para o dono confirmar: o formulário não prova quem mandou.
Promoção indicada: só vale link de loja que o radar já acompanha (marketplace e link de afiliado ficam fora). O robô
  abre a página, lê o preço e o estoque e casa o título com um jogo da base. O preço publicado é o que o robô leu,
  nunca o que a pessoa digitou. A indicação vale 72 horas e é relida no máximo a cada 3 horas.

Loja "aguardando": o robô manda um aviso no Telegram privado do dono com um link de confirmação (código sorteado,
  que só ele recebe). O dono abre o link e toca em Liberar ou Recusar; o site grava a decisão no bucket
  (envios/decisoes/) e o robô, no ciclo seguinte, põe o feed em feeds.json ou descarta o pedido.

Nada do que a pessoa escreveu vai ao ar: contato fica só em envios.json, no disco do servidor.
"""
import collections
import datetime as dt
import ipaddress
import json
import os
import re
import secrets
import socket
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import feeds  # noqa: E402
import lojas  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DADOS = ROOT / "conteudo" / "black"
REGISTRO = DADOS / "envios.json"   # o que chegou e o que foi decidido (só no servidor)
DICAS = DADOS / "dicas.json"       # promoções indicadas ainda válidas
BUCKET = os.environ.get("R2_BUCKET", "elite-radar")
FILA, TAXA, DECISOES = "envios/fila/", "envios/taxa/", "envios/decisoes/"
SITE = "https://eliteboardgamers.com.br"
PENDENTE_DIAS = 30
POR_RODADA = 40
VALE_H, RELER_H = 72, 3
MAX_DICAS, MAX_POR_LOJA = 30, 5
HOST = re.compile(r"^(?=.{4,120}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$")
NAO_LOJA = re.compile(r"(?i)promobit|comparajogos|(^|\.)t\.me$|telegram|ludopedia|instagram|facebook|whatsapp|youtu|google|bit\.ly|linktr")
try:
    from verificar_site import AFILIADO_PUBLICO
except Exception:  # noqa: BLE001
    AFILIADO_PUBLICO = re.compile(r"(?i)[?&]tag=|amzn\.to/|meli\.la/|shope\.ee/|tidd\.ly/|lmd\.ink/|awin1\.com|redir\.lomadee")


def _agora():
    return dt.datetime.now(dt.timezone.utc)


def _ler(p, padrao):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return padrao


def _gravar(p, d):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(p)


def dom(url):
    return urlparse(url or "").netloc.lower().removeprefix("www.")


def _publico(host):
    """O nome resolve só para endereços públicos? (o robô nunca busca endereço interno a pedido de um formulário)"""
    try:
        ips = {i[4][0] for i in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)}
    except OSError:
        return False
    return bool(ips) and all(ipaddress.ip_address(i).is_global for i in ips)


def url_segura(u, com_query, resolver=_publico):
    """Endereço https de site público, sem usuário, porta ou link de afiliado; None se não serve.
    `com_query=False` corta tudo depois do caminho (rastreio e marcação de afiliado vão embora)."""
    if not isinstance(u, str) or not 12 <= len(u.strip()) <= 400:
        return None
    u = u.strip()
    if re.search(r"[\s<>\"'\\^`{|}]", u) or AFILIADO_PUBLICO.search(u):
        return None
    try:
        p = urlparse(u)
        porta = p.port
    except ValueError:
        return None
    host = (p.hostname or "").lower()
    if p.scheme != "https" or p.username or p.password or porta or not HOST.match(host) or not resolver(host):
        return None
    limpo = f"https://{p.netloc.lower()}{p.path or '/'}"
    return limpo + (f"?{p.query}" if com_query and p.query else "")


def conhecidas(hoje_d, fora=None):
    """Lojas que o radar já acompanha: {domínio sem www: nome}. Marketplace, brechó e agregador não entram."""
    fora = fora or re.compile(r"(?i)amazon|mercado ?livre|shopee|magalu|magazine|americanas|casas ?bahia|aliexpress|shein|brech[oó]|usad|seminov")
    doms = {}
    for of in hoje_d.values():
        for o in of.get("ofertas", []):
            d = dom(o.get("url"))
            if d and o.get("tipo") == "LINK" and not fora.search(d + (o.get("loja") or "")) and not lojas.NUNCA.search(d) and not NAO_LOJA.search(d):
                doms.setdefault(d, o.get("loja") or d)
    for d in lojas._estado.get("lojas", {}):
        d = d.lower().removeprefix("www.")
        if HOST.match(d) and not lojas.NUNCA.search(d) and not NAO_LOJA.search(d) and not fora.search(d):
            doms.setdefault(d, d)
    return doms


def em_pausa(host):
    """A loja bloqueou o robô? Vale o descanso gravado (em qualquer modo de leitura) e o bloqueio visto nesta rodada."""
    ate = (lojas._estado.get("lojas", {}).get(host) or {}).get("descanso_ate")
    return bool(ate and ate > _agora().isoformat()) or host in lojas._bloqueadas


def _texto(v, n):
    return re.sub(r"\s+", " ", re.sub(r"[<>\x00-\x1f]", " ", str(v or ""))).strip()[:n]


def avaliar_loja(d, doms, cad, baixar=None, resolver=_publico):
    """Decide um envio de feed. Devolve (resultado, entrada para feeds.json ou None)."""
    baixar = baixar or (lambda u: lojas.pagina(u, bloquear=False))
    nome, url = _texto(d.get("loja"), 60), url_segura(d.get("feed"), True, resolver)
    if len(nome) < 2 or not url:
        return "recusado: nome ou link inválido", None
    if any(f.get("url") == url for f in cad):
        return "já cadastrado", None
    if lojas.NUNCA.search(dom(url)) or NAO_LOJA.search(dom(url)):
        return "recusado: endereço que o robô não lê", None
    host = urlparse(url).netloc.lower()
    if em_pausa(host):
        return "aguardando: a loja está em pausa porque bloqueou o robô; o dono confirma o pedido com a loja", None
    xml = baixar(url)
    if not xml:
        if em_pausa(host) or dom(url) in doms:  # loja do radar que não deixou ler: pode ser bloqueio; quem decide é o dono
            return "aguardando: o robô não conseguiu ler o feed desta loja (pode ser bloqueio); o dono confirma o pedido com a loja", None
        return "recusado: o robô não conseguiu ler o arquivo (robots.txt, bloqueio ou erro)", None
    itens = feeds.itens_do_xml(xml)
    if not itens:
        return "recusado: o arquivo não é um feed de produtos no formato do Google Shopping", None
    conta = collections.Counter(dom(i.get("url")) for i in itens if i.get("url"))
    if not conta:
        return "recusado: feed sem link de produto", None
    d_itens, n = conta.most_common(1)[0]
    if n < 0.8 * sum(conta.values()):
        return "recusado: os links do feed apontam para sites diferentes", None
    if d_itens not in doms:
        return f"aguardando: {d_itens} ainda não é uma loja acompanhada pelo radar; o dono confirma", None
    return "aceito", {"loja": doms[d_itens] if doms[d_itens] != d_itens else nome, "url": url,
                      "desde": _agora().date().isoformat(), "origem": "formulário do site"}


def avaliar_dica(d, doms, ativas, resolver=_publico):
    """Decide uma promoção indicada. Devolve (resultado, entrada para dicas.json ou None)."""
    url = url_segura(d.get("url"), False, resolver)
    if not url:
        return "recusado: link inválido ou de afiliado", None
    dm = dom(url)
    if lojas.NUNCA.search(dm) or dm not in doms:
        return "recusado: loja que o robô não consegue conferir", None
    if urlparse(url).path in ("", "/"):
        return "recusado: o link é da página inicial, não de um produto", None
    if any(a["url"] == url for a in ativas):
        return "já indicado", None
    if sum(1 for a in ativas if dom(a["url"]) == dm) >= MAX_POR_LOJA or len(ativas) >= MAX_DICAS:
        return "recusado: indicações demais em aberto", None
    return "aceito", {"url": url, "loja": doms[dm], "quando": _agora().isoformat(timespec="minutes")}


def _titulo(html):
    for padrao in (r'<meta[^>]+property="og:title"[^>]+content="([^"]+)"', r'<meta[^>]+content="([^"]+)"[^>]+property="og:title"', r"<title[^>]*>(.*?)</title>"):
        m = re.search(padrao, html, re.I | re.S)
        if m:
            import html as h
            return h.unescape(re.sub(r"\s+", " ", m.group(1))).strip()
    return ""


def casar(titulo, nomes):
    """Jogo da base cujo nome é o título da página (inteiro ou antes de um separador: "Catan | Loja X")."""
    tentativas = [titulo]
    for sep in (" | ", " - ", " – ", " — ", ": "):
        if sep in titulo:
            tentativas.append(titulo.split(sep)[0])
    for t in tentativas:
        s = nomes.get(feeds.chave(t))
        if s:
            return s
    return None


def _nomes(hist):
    nomes = {}
    for s, h in hist.items():
        k = feeds.chave(h.get("nome"))
        if k and (len(k.split()) >= 2 or len(k) >= 6):
            nomes.setdefault(k, s)
    return nomes


def conferir_dicas(ativas, hist, suspeito=0.45, aparada=None):
    """Relê as indicações válidas (no máximo a cada 3 horas cada uma). Devolve {slug: [ofertas]} para o radar."""
    agora = _agora()
    limite = (agora - dt.timedelta(hours=VALE_H)).isoformat()
    ativas[:] = [a for a in ativas if a.get("quando", "") >= limite and a.get("estado") != "fora"]
    nomes = None
    saida = {}
    for a in ativas:
        if a.get("lido", "") < (agora - dt.timedelta(hours=RELER_H)).isoformat():
            html = lojas.pagina(a["url"])
            if html is None:
                if not a.get("lido"):
                    a["tentativas"] = a.get("tentativas", 0) + 1
                    if a["tentativas"] >= 4:
                        a["estado"] = "fora"
                continue  # loja em pausa, cota do dia ou erro: fica com a leitura anterior, se houver
            preco, estoque = lojas._ler_pagina(html, a["url"])
            avista = lojas.preco_avista(html, preco)  # à vista (Pix), a mesma base do histórico
            if not a.get("jogo"):
                nomes = nomes if nomes is not None else _nomes(hist)
                a["jogo"] = casar(_titulo(html), nomes)
            a.update({"lido": agora.isoformat(timespec="minutes"), "preco": avista or preco, "estoque": estoque, "tabela": preco if avista else None})
            if not a["jogo"] or not preco:
                a["estado"] = "fora"  # jogo fora da base ou página sem preço legível: não vai ao ar
                continue
        s, preco = a.get("jogo"), a.get("preco")
        pts = list((hist.get(s) or {}).get("pontos", {}).values())
        if not s or not preco or a.get("estoque") is False or not pts:
            continue
        ref = aparada(pts) if aparada else sorted(pts)[len(pts) // 2]
        if not ref * suspeito <= preco <= ref * 1.6:
            continue  # longe demais da referência: provável outro produto
        saida.setdefault(s, []).append({
            "loja": a["loja"], "loja_id": urlparse(a["url"]).netloc, "tipo": "LINK", "vendedor": None, "de": a.get("tabela") or preco, "por": preco,
            "url": a["url"], "atualizado": a["lido"], "fonte": "página da loja", "indicada": True,
            "loja_agora": {"preco": preco, "estoque": a.get("estoque"), "hora": a["lido"],
                           **({"tabela": a["tabela"]} if a.get("tabela") else {})}})
    return saida


def _s3():
    if not all(os.environ.get(k) for k in ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY")):
        return None
    import boto3
    return boto3.client("s3", endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
                        aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"], aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
                        region_name="auto")


def _fila(s3):
    """Envios à espera no bucket: [(chave, dado)]. Objeto grande ou quebrado é apagado sem ler."""
    r = s3.list_objects_v2(Bucket=BUCKET, Prefix=FILA, MaxKeys=POR_RODADA)
    saida = []
    for o in r.get("Contents", []):
        dado = None
        if o["Size"] <= 6000:
            try:
                dado = json.loads(s3.get_object(Bucket=BUCKET, Key=o["Key"])["Body"].read().decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                dado = None
        saida.append((o["Key"], dado if isinstance(dado, dict) else None))
    return saida


def _limpar_taxa(s3):
    """Apaga os marcadores do limite de envios por pessoa com mais de 2 dias."""
    corte = _agora() - dt.timedelta(days=2)
    r = s3.list_objects_v2(Bucket=BUCKET, Prefix=TAXA, MaxKeys=1000)
    velhos = [{"Key": o["Key"]} for o in r.get("Contents", []) if o["LastModified"] < corte]
    if velhos:
        s3.delete_objects(Bucket=BUCKET, Delete={"Objects": velhos})


CHAT_DONO = DADOS / "dono_chat.json"
# Pareamento do chat do dono sem mexer nas variáveis do servidor: o dono manda ao bot, em conversa privada, o código
# de uso único que recebeu do Claude. Aqui fica só o resumo (SHA-256) do código; quem não tem o código não pareia.
PAREAMENTO = "e22e701b090a953050f2e7c61b35a7b5552f8a438a6fbec6d4b7c6822a2f573e"


def parear(tg, atualizacoes=None):
    """Procura nas mensagens privadas recebidas pelo bot o código de pareamento; devolve o chat do dono ou None."""
    import hashlib
    if atualizacoes is None:
        r = tg.chamar("getUpdates", {"timeout": 0, "allowed_updates": ["message"]})
        atualizacoes = r.get("result") or [] if r.get("ok") else []
    for u in atualizacoes:
        m = u.get("message") or {}
        chat = m.get("chat") or {}
        if chat.get("type") == "private" and hashlib.sha256((m.get("text") or "").strip().lower().encode()).hexdigest() == PAREAMENTO:
            return chat.get("id")
    return None


def chat_dono(tg):
    """Chat privado do dono: variável do servidor, pareamento já feito ou pareamento agora."""
    chat = os.environ.get("TELEGRAM_CHAT_AVISOS") or os.environ.get("TELEGRAM_CHAT_WHATSAPP")
    if chat:
        return chat
    salvo = _ler(CHAT_DONO, {}).get("chat")
    if salvo:
        return str(salvo)
    novo = parear(tg)
    if novo:
        _gravar(CHAT_DONO, {"chat": novo, "desde": _agora().isoformat(timespec="minutes")})
        tg.texto(str(novo), "✅ Ofertas Elite: este chat agora recebe os pedidos de lojas para liberar ou recusar.")
        print("ok pareamento: chat do dono gravado")
        return str(novo)
    return None


def avisar_dono(texto):
    """Aviso no Telegram privado do dono. Falha de aviso não para nada."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        print("aviso: sem TELEGRAM_BOT_TOKEN; o pedido fica só em envios.json")
        return False
    try:
        sys.path.insert(0, str(ROOT.parent / "telegram"))
        import bot
        tg = bot.Telegram(token)
        chat = chat_dono(tg)
        if not chat:
            print("aviso: chat do dono ainda não pareado; o pedido fica guardado e o aviso sai quando parear")
            return False
        return bool(tg.texto(bot.canal(chat), texto).get("ok"))
    except Exception as ex:  # noqa: BLE001
        print("aviso: não consegui avisar o dono no Telegram:", type(ex).__name__)
        return False


def pedir_confirmacao(reg, d, motivo, avisar=avisar_dono):
    """Guarda o pedido de loja que depende do dono e manda o link de confirmação para ele."""
    feed = url_segura(d.get("feed"), True, lambda h: True)
    if not feed or any(p["feed"] == feed for p in reg.setdefault("pendentes", [])):
        return
    p = {"codigo": secrets.token_hex(16), "loja": _texto(d.get("loja"), 60), "feed": feed, "contato": _texto(d.get("contato"), 120),
         "motivo": motivo, "quando": _agora().isoformat(timespec="minutes")}
    reg["pendentes"].append(p)
    p["avisado"] = bool(avisar(_texto_pedido(p)))


def _texto_pedido(p):
    return (f"🏬 Ofertas Elite: a loja {p['loja']} ({dom(p['feed'])}) pediu para entrar no radar pelo feed de produtos.\n"
            f"{p['motivo']}.\nContato deixado: {p['contato'] or 'nenhum'}\n\n"
            f"Liberar ou recusar: {SITE}/black/enviar?pedido={p['codigo']}")


def reavisar(reg, avisar=avisar_dono):
    """Pedidos cujo aviso ainda não saiu (chat do dono não pareado, Telegram fora): tenta de novo a cada ciclo."""
    mudou = False
    for p in reg.get("pendentes", []):
        if not p.get("avisado"):
            if not avisar(_texto_pedido(p)):
                break
            p["avisado"] = mudou = True
    return mudou


def decidir(reg, cad, decisoes, avisar=avisar_dono):
    """Aplica as decisões do dono ({código: "aprovar" ou "recusar"}). Devolve quantas lojas foram liberadas."""
    corte = (_agora() - dt.timedelta(days=PENDENTE_DIAS)).isoformat()
    reg["pendentes"] = [p for p in reg.get("pendentes", []) if p.get("quando", "") >= corte]
    liberadas = 0
    for p in list(reg["pendentes"]):
        dec = decisoes.get(p["codigo"])
        if dec not in ("aprovar", "recusar"):
            continue
        reg["pendentes"].remove(p)
        if dec == "aprovar" and not any(f.get("url") == p["feed"] for f in cad):
            cad.append({"loja": p["loja"], "url": p["feed"], "desde": _agora().date().isoformat(), "origem": "formulário do site, liberado pelo dono"})
            liberadas += 1
        reg.setdefault("envios", []).append({"tipo": "loja", "loja": p["loja"], "feed": p["feed"], "contato": p["contato"],
                                             "quando": _agora().isoformat(timespec="minutes"),
                                             "resultado": "liberado pelo dono" if dec == "aprovar" else "recusado pelo dono"})
        print(f"decisão do dono: {p['loja']} -> {'liberada' if dec == 'aprovar' else 'recusada'}")
        avisar(f"✅ Ofertas Elite: {p['loja']} liberada. O feed entra na próxima leitura do robô (até 3 horas)." if dec == "aprovar"
               else f"Ofertas Elite: pedido da loja {p['loja']} recusado e apagado.")
    return liberadas


def _decisoes(s3):
    """Decisões gravadas pelo site: {código: decisão}. Cada objeto é lido uma vez e apagado."""
    saida = {}
    for o in s3.list_objects_v2(Bucket=BUCKET, Prefix=DECISOES, MaxKeys=100).get("Contents", []):
        cod = o["Key"][len(DECISOES):].removesuffix(".json")
        if re.fullmatch(r"[0-9a-f]{32}", cod) and o["Size"] <= 200:
            try:
                saida[cod] = json.loads(s3.get_object(Bucket=BUCKET, Key=o["Key"])["Body"].read().decode("utf-8")).get("decisao")
            except (ValueError, UnicodeDecodeError, AttributeError):
                pass
        s3.delete_object(Bucket=BUCKET, Key=o["Key"])
    return saida


def processar(radar):
    """Chamado pelo radar a cada ciclo, depois da coleta. Nunca levanta erro que pare o ciclo."""
    hist, hoje_d = radar.ler(radar.HIST, {}), radar.ler(radar.HOJE, {})
    doms = conhecidas(hoje_d, radar.FORA)
    reg = _ler(REGISTRO, {"envios": []})
    ativas = _ler(DICAS, [])
    cad = _ler(feeds.CADASTRO, [])
    s3 = _s3()
    novos = 0
    if s3:
        for chave, d in _fila(s3):
            if d and d.get("tipo") == "loja":
                res, entra = avaliar_loja(d, doms, cad)
                if entra:
                    cad.append(entra)
                    _gravar(feeds.CADASTRO, cad)
                elif res.startswith("aguardando"):
                    pedir_confirmacao(reg, d, res.removeprefix("aguardando: "))
                reg["envios"].append({"tipo": "loja", "loja": _texto(d.get("loja"), 60), "feed": _texto(d.get("feed"), 400),
                                      "contato": _texto(d.get("contato"), 120), "quando": _texto(d.get("quando"), 30), "resultado": res})
                print(f"envio de loja: {_texto(d.get('loja'), 60)} -> {res}")
            elif d and d.get("tipo") == "dica":
                res, entra = avaliar_dica(d, doms, ativas)
                if entra:
                    ativas.append(entra)
                reg["envios"].append({"tipo": "dica", "url": _texto(d.get("url"), 400), "quando": _texto(d.get("quando"), 30), "resultado": res})
                print(f"promoção indicada ({dom(_texto(d.get('url'), 400)) or 'link inválido'}) -> {res}")
            s3.delete_object(Bucket=BUCKET, Key=chave)
            novos += 1
        _limpar_taxa(s3)
        antes = json.dumps(reg.get("pendentes", []), sort_keys=True)
        if decidir(reg, cad, _decisoes(s3)):
            _gravar(feeds.CADASTRO, cad)
        reavisar(reg)
        if json.dumps(reg.get("pendentes", []), sort_keys=True) != antes:
            novos += 1  # força gravar o registro
    ofertas = conferir_dicas(ativas, hist, radar.SUSPEITO, radar.aparada)
    _gravar(DICAS, ativas)
    if novos:
        reg["envios"] = reg["envios"][-300:]
        _gravar(REGISTRO, reg)
    mudou = {}
    agora = radar.agora().isoformat(timespec="minutes")
    for s, novas in ofertas.items():
        ent = hoje_d.get(s) or {"verificado": agora, "ofertas": []}
        ja = {(dom(o.get("url")), urlparse(o.get("url") or "").path.rstrip("/")) for o in ent["ofertas"] if not o.get("indicada")}
        novas = [o for o in novas if (dom(o["url"]), urlparse(o["url"]).path.rstrip("/")) not in ja]  # o radar já tem esse link
        if not novas:
            continue
        ent["ofertas"] = [o for o in ent["ofertas"] if not o.get("indicada")] + novas
        mudou[s] = ent
    if mudou:
        radar.mesclar(radar.HOJE, mudou)
    aguardando = len(reg.get("pendentes", []))
    print(f"ok envios do site: {novos} novos, {len(ativas)} indicações em aberto, {sum(len(v) for v in mudou.values())} no ar, "
          f"{aguardando} lojas aguardando o dono")
