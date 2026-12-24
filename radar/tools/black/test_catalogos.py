"""Testes do leitor de catálogos das lojas (catalogos_lojas.py) e de como feeds.juntar casa os produtos."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalogos_lojas as c  # noqa: E402
import feeds  # noqa: E402
import radar  # noqa: E402

B = "https://loja.com.br"
TRAY = ('<script>dataLayer = [{"listProducts":[' + ",".join(json.dumps(p) for p in (
    {"nameProduct": "Bohnanza", "price": "119.90", "sellPrice": "99.90", "availability": "YES", "urlProduct": "http://loja.com.br/j/bohnanza"},
    {"nameProduct": "Catan", "price": "300.00", "sellPrice": "300.00", "availability": "NO", "urlProduct": "https://loja.com.br/j/catan"})) + ']}];</script>'
    '<a href="https://loja.com.br/j/bohnanza">x</a><a href="/carrinho">c</a><!-- 1|89.91|{lower_price_id}|1 --><!-- 2|49.95|{lower_price_id}|1 -->'
    '<a href="https://loja.com.br/j/catan">x</a>')


def cartao(nome, preco, pix, ld_preco=None, extra=()):
    v = [{"product_id": 1, "price_number": preco, "price_with_payment_discount_short": pix, "compare_at_price_number": None, "available": True}, *extra]
    ld = {"@type": "Product", "name": nome, "offers": {"@type": "Offer", "price": str(ld_preco or preco), "url": f"{B}/produtos/{nome.lower()}/?x=1"}}
    return f'<div data-variants="{json.dumps(v).replace(chr(34), "&quot;")}"></div><script type="application/ld+json">{json.dumps(ld)}</script>'


class Leitores(unittest.TestCase):
    def test_tray(self):
        a, b = c.itens_da_pagina("tray", TRAY, B)
        self.assertEqual((a["por"], a["tabela"], a["de"], a["estoque"], a["url"]), (89.91, 99.9, 119.9, True, f"{B}/j/bohnanza"))
        self.assertEqual((b["por"], b["tabela"], b["estoque"]), (300.0, None, False))

    def test_tray_sem_bloco_de_pagamento_esgotou(self):
        self.assertFalse(c.itens_da_pagina("tray", TRAY.replace('"NO"', '"YES"'), B)[1]["estoque"])
        sem_pix = TRAY.replace('"NO"', '"YES"').replace("{lower_price_id}", "x")
        self.assertTrue(all(i["estoque"] for i in c.itens_da_pagina("tray", sem_pix, B)))

    def test_nuvem(self):
        i = c.itens_da_pagina("nuvem", cartao("Jungo", 59.9, "R$55,71") + cartao("Koi", 100, "R$93,00"), B)
        self.assertEqual([(x["titulo"], x["por"], x["url"]) for x in i], [("Jungo", 55.71, f"{B}/produtos/jungo/"), ("Koi", 93.0, f"{B}/produtos/koi/")])

    def test_nuvem_na_duvida_nao_le(self):
        outra = {"product_id": 1, "price_number": 80, "available": True}
        self.assertEqual(c.itens_da_pagina("nuvem", cartao("Koi", 100, None, ld_preco=50) + cartao("Jungo", 59.9, None, extra=[outra]), B), [])

    def test_integrada(self):
        def bloco(extra, corpo):
            return f'<div class="listagem-item {extra}" data-id="1"><a href="/koi" class="nome-produto x">Koi</a>{corpo}</div>'
        preco = ('<s class="preco-venda "> R$ 1.359,90 </s><strong data-sell-price="1347.90">R$ 1.347,90</strong>'
                 '<span class="desconto-a-vista"> ou <strong class="t">R$ 1.253,55</strong> via Pix </span>')
        a, b = c.itens_da_pagina("integrada", bloco("", preco) + bloco("indisponivel", preco) + bloco("", ""), B)
        self.assertEqual((a["por"], a["tabela"], a["de"], a["estoque"], a["url"]), (1253.55, 1347.9, 1359.9, True, f"{B}/koi"))
        self.assertFalse(b["estoque"])

    def test_lista(self):
        def p(est):
            return {"CatalogoProduto": {"nome": "Dobble", "slug": "j/dobble", "estoque_total": est, "valor_inicio": "89.99", "valor_fim": "99.99",
                                        "desconto_avista": {"valor_com_desconto": "83.69"}}}
        a, b = c.itens_da_pagina("lista", "let productList = " + json.dumps([p("3"), p("0")]) + ";", B)
        self.assertEqual((a["por"], a["tabela"], a["de"], a["estoque"], b["estoque"]), (83.69, 89.99, 99.99, True, False))

    def test_pix_absurdo_vira_tabela(self):
        self.assertEqual(c._item("X", B, 100.0, 30.0)["por"], 100.0)

    def test_paginas_da_listagem_sao_so_de_loja_nao_pausada(self):
        self.assertFalse(set(c.LOJAS) & c.pausadas())
        self.assertTrue(all("{p}" in x[2] and "promocoes" not in x[2] for x in c.LOJAS.values()))


class LerLoja(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        estado = {"paginas": 0}
        for alvo, nome, v in ((c, "CACHE", Path(self.t.name)), (c, "LOJAS", {"l": ("L", "nuvem", "/p/{p}/")}), (c.lojas, "MODO", "educado"),
                              (c.lojas, "_loja", lambda d: estado), (c.lojas, "permitido", lambda u: True)):
            p = mock.patch.object(alvo, nome, v)
            p.start()
            self.addCleanup(p.stop)
        self.estado = estado

    def ler(self, paginas):
        vistas = []

        def pagina(u):
            vistas.append(u)
            self.estado["paginas"] += 1
            return paginas.get(int(u.rstrip("/").split("/")[-1]))
        with mock.patch.object(c.lojas, "pagina", pagina):
            return sorted(i["titulo"] for i in c.ler_loja("l")), len(vistas)

    def test_le_ate_o_fim_e_depois_usa_o_guardado(self):
        pgs = {1: cartao("Koi", 100, None), 2: cartao("Jungo", 50, None) + cartao("Azul usado", 50, None)}
        self.assertEqual(self.ler(pgs), (["Jungo", "Koi"], 3))
        self.assertEqual(self.ler(pgs), (["Jungo", "Koi"], 0))

    def test_cota_do_dia_continua_depois(self):
        pgs = {n: cartao(f"Jogo{n}", 100, None) for n in range(1, 61)}
        self.assertEqual(self.ler(pgs)[1], c.lojas.LIMITE_DIA - c.RESERVA)
        self.assertEqual(self.ler(pgs)[1], 0)
        self.estado["paginas"] = 0
        nomes, n = self.ler(pgs)
        self.assertEqual((len(nomes), n), (60, 61 - (c.lojas.LIMITE_DIA - c.RESERVA)))

    def test_loja_fora_do_ar_mantem_o_que_tinha(self):
        self.ler({1: cartao("Koi", 100, None)})
        arq = Path(self.t.name) / "l.json"
        d = json.loads(arq.read_text())
        d["completo"] = "2020"
        arq.write_text(json.dumps(d))
        self.estado["paginas"] = 0
        self.assertEqual(self.ler({}), (["Koi"], 1))


    def test_promocoes_primeiro_e_nao_encerram_a_varredura(self):
        lidas = []
        promo, lista = {1: cartao("Koi", 90, None), 2: cartao("Koi", 90, None)}, {1: cartao("Koi", 90, None), 2: cartao("Jungo", 50, None)}

        def pagina(u):
            lidas.append(u)
            return (promo if "/promo/" in u else lista).get(int(u.rstrip("/").split("/")[-1]))
        with mock.patch.object(c, "PROMO", {"l": ("/promo/{p}/",)}), mock.patch.object(c.lojas, "pagina", pagina):
            self.assertEqual(sorted(i["titulo"] for i in c.ler_loja("l")), ["Jungo", "Koi"])
            self.assertEqual([u.split("/", 3)[3] for u in lidas], ["promo/1/", "promo/2/", "p/1/", "p/2/", "p/3/"])
            lidas.clear()
            c.ler_loja("l")
        self.assertEqual(lidas, [])


class HistoricoEConferencia(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        d = Path(t.name)
        for k, v in {"DADOS": d, "HIST": d / "h.json", "HOJE": d / "o.json", "PRECOS_LOJAS": d / "p.json", "EXCLUIR": d / "e.json"}.items():
            p = mock.patch.object(radar, k, v)
            p.start()
            self.addCleanup(p.stop)
        self.t = radar.agora()

    def quando(self, horas):
        return (self.t - radar.dt.timedelta(hours=horas)).astimezone(radar.dt.timezone.utc).isoformat()

    def dados(self, *ofertas):
        pts = {(self.t.date() - radar.dt.timedelta(days=n)).isoformat(): 200.0 for n in range(5, 90)}
        radar.gravar(radar.HIST, {"koi": {"nome": "Koi", "tipo": "game", "pontos": pts}})
        radar.PRECOS_LOJAS.unlink(missing_ok=True)
        base = {"loja": "O", "loja_id": "o", "tipo": "LINK", "de": 200, "atualizado": self.quando(0)}
        radar.gravar(radar.HOJE, {"koi": {"verificado": "", "ofertas": [{**base, "url": f"https://o.com/{n}", **o} for n, o in enumerate(ofertas)]}})

    def anotado(self, *ofertas):
        self.dados(*ofertas)
        radar.registrar_precos()
        dia = self.t.date().isoformat()
        self.assertEqual(radar.ler(radar.HIST, {})["koi"]["pontos"].get(dia), radar.ler(radar.PRECOS_LOJAS, {}).get("koi", {}).get(dia))
        return radar.ler(radar.HIST, {})["koi"]["pontos"].get(dia)

    def test_anota_o_menor_preco_do_dia_entre_as_lojas(self):
        cat = {"fonte": "feed da loja"}
        lido = lambda p, e=True: {"loja_agora": {"preco": p, "estoque": e, "hora": self.t.isoformat()}}  # noqa: E731
        self.assertEqual(self.anotado({**cat, "por": 180.0}, {**cat, "por": 170.0}, {"por": 190.0, **lido(160.0)}), 160.0)
        self.assertEqual(self.anotado({**cat, "por": 180.0}, {**cat, "por": 150.0, **lido(150.0, False)}, {**cat, "por": 20.0}, {"por": 100.0},
                                      {**cat, "por": 120.0, "loja": "Amazon"}), 180.0)

    def test_nao_anota_sem_catalogo_nem_preco_absurdo(self):
        self.assertIsNone(self.anotado({"por": 150.0, "loja_agora": {"preco": 150.0, "estoque": True, "hora": self.t.isoformat()}}))
        self.assertIsNone(self.anotado({"fonte": "feed da loja", "por": 500.0}))

    def test_robo_rapido_volta_a_oferta_do_catalogo_a_cada_3_horas(self):
        def visitas(por, horas):
            la = {"loja_agora": {"preco": por, "estoque": True, "hora": (self.t - radar.dt.timedelta(hours=horas)).isoformat()}} if horas is not None else {}
            self.dados({"fonte": "feed da loja", "por": por, "atualizado": self.quando(8), **la})
            with mock.patch.object(c.lojas, "MODO", "normal"), mock.patch.object(c.lojas, "conferir", return_value={
                    "preco": por, "estoque": False, "hora": self.quando(0)}) as m:
                radar.conferir_lojas()
            return m.call_count
        self.assertEqual([visitas(120.0, h) for h in (None, 1, 4, 9)], [1, 0, 1, 1])
        self.assertEqual(visitas(165.0, None), 0)
        self.assertEqual(visitas(120.0, 4), 1)
        self.assertFalse(radar.ler(radar.HOJE, {})["koi"]["ofertas"][0]["loja_agora"]["estoque"])

    def test_jogo_com_pouco_historico_tambem_e_conferido(self):
        self.dados({"fonte": "feed da loja", "por": 120.0})
        h = radar.ler(radar.HIST, {})
        h["koi"]["pontos"] = dict(list(h["koi"]["pontos"].items())[:2])
        radar.gravar(radar.HIST, h)
        with mock.patch.object(c.lojas, "MODO", "normal"), mock.patch.object(c.lojas, "conferir", return_value=None) as m:
            radar.conferir_lojas()
        self.assertEqual(m.call_count, 1)

    def test_leitura_reaproveitada_guarda_a_hora_real(self):
        h = self.quando(5)
        with mock.patch.dict(c.lojas._estado["precos"], {"u": {"preco": 9.0, "estoque": True, "cj": 9.0, "hora": h}}), \
                mock.patch.object(c.lojas, "MODO", "educado"), mock.patch.object(c.lojas, "pagina", return_value=None) as p:
            self.assertEqual(c.lojas.conferir("u", 9.0)["hora"], h)
            self.assertIsNone(c.lojas.conferir("u", 9.0, desde=self.quando(2)))
            self.assertEqual(p.call_count, 1)

    def test_pagina_sem_preco_e_esgotado(self):
        with mock.patch.object(c.lojas, "pagina", return_value='<input id="preco_atual" value="0.00" />'), mock.patch.dict(c.lojas._estado["precos"], {}):
            self.assertEqual(c.lojas.conferir("https://x.com/a", 50.0)["estoque"], False)
        with mock.patch.object(c.lojas, "pagina", return_value="<p>manutenção</p>"):
            self.assertIsNone(c.lojas.conferir("https://x.com/b", 50.0))


class Juntar(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.links = Path(t.name) / "links.json"

    def test_link_continua_casando_nas_rodadas_seguintes(self):
        of = {"koi": {"verificado": "x", "ofertas": [{"loja": "Omni", "tipo": "LINK", "por": 99, "url": "https://omniverse.com.br/koi/"}]}}
        for _ in range(3):
            self.juntar([self.item("Título diferente", "koi")], of, {"koi": {"nome": "Koi"}})
            self.assertEqual([o["fonte"] for o in of["koi"]["ofertas"]], ["feed da loja"])

    def test_links_perdidos_voltam_da_semente(self):
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "o.json"
            arq.write_text(json.dumps({"koi": {"ofertas": [{"tipo": "LINK", "url": "https://www.l.com/koi?a=1"}]}}))
            with feeds.tarfile.open(Path(d) / "semente-1.tgz", "w:gz") as t:
                t.add(arq, "conteudo/black/ofertas.json")
            with mock.patch.object(feeds, "LINKS", self.links), mock.patch.object(feeds, "SEMENTE", Path(d)):
                self.assertEqual(feeds.indices({"koi": {"nome": "Koi"}}, {})[0], {"l.com/koi": "koi"})

    def juntar(self, itens, ofertas, hist):
        with mock.patch.object(c, "ler_todas", lambda: {"www.omniverse.com.br": itens}), mock.patch.object(feeds, "CADASTRO", Path("/nao/existe")), \
                mock.patch.object(feeds, "LINKS", self.links), mock.patch.object(feeds, "SEMENTE", Path("/nao/existe")), \
                mock.patch.object(feeds, "_catalogo_publico", lambda d: []):
            return feeds.juntar(hist, ofertas)

    def item(self, titulo, cam, por=80.0):
        return {"titulo": titulo, "url": f"https://www.omniverse.com.br/{cam}", "de": 100.0, "por": por, "tabela": 86.0, "estoque": True, "gtin": None, "hora": "2026-12-24T01:00:00+00:00"}

    def test_casa_por_link_e_por_nome_e_tira_o_que_saiu(self):
        velho = {"loja": "O", "tipo": "LINK", "por": 9, "url": "https://www.omniverse.com.br/sumiu", "fonte": "feed da loja"}
        cj = {"loja": "Omni", "tipo": "LINK", "por": 99, "url": "https://omniverse.com.br/koi/?a=1", "fonte": None}
        of = {"koi": {"verificado": "x", "ofertas": [cj]}, "velho": {"verificado": "x", "ofertas": [velho]}}
        hist = {"koi": {"nome": "Koi"}, "jogo-novo": {"nome": "Terra Alta"}, "velho": {"nome": "Velho Jogo"}, "a1": {"nome": "Nome Igual"}, "a2": {"nome": "Nome Igual"}}
        m = self.juntar([self.item("Título diferente", "koi"), self.item("Terra Alta - Board Game", "novo"), self.item("Nome Igual", "igual"),
                         self.item("Terra Alta Avariado", "outro")], of, hist)
        self.assertEqual(m, {"koi", "jogo-novo", "velho"})
        self.assertEqual(of["velho"]["ofertas"], [])
        o, = of["koi"]["ofertas"]
        self.assertEqual((o["loja"], o["por"], o["tabela"], o["atualizado"][:10]), ("Omni", 80.0, 86.0, "2026-12-24"))
        self.assertEqual(len(of["jogo-novo"]["ofertas"]), 1)

    def test_outra_versao_nao_casa(self):
        q = {"nome": "Quantik", "tipo": "game"}
        self.assertTrue(feeds.outra_versao("Quantik Mini", q))
        self.assertTrue(feeds.outra_versao("Quantik + Sleeves", q))
        self.assertTrue(feeds.outra_versao("Quantik - Expansão Azul", q))
        self.assertFalse(feeds.outra_versao("Jogo Quantik 2ª Edição", q))
        self.assertFalse(feeds.outra_versao("Civil War - Expansão Marvel United", {"nome": "Marvel United: Civil War", "tipo": "expansion"}))

    def junta(self, nova, velha):
        return sorted(o["url"] for o in radar._juntar_oferta(nova, velha)["ofertas"])

    def test_robo_atrasado_nao_apaga_o_catalogo(self):
        cat = lambda u: {"url": u, "fonte": "feed da loja"}  # noqa: E731
        disco = {"verificado": "1", "catalogo": "5", "ofertas": [cat("novo"), {"url": "cj"}]}
        for atrasado in ({"verificado": "1", "ofertas": [{"url": "cj"}]}, {"verificado": "1", "catalogo": "3", "ofertas": [cat("velho"), {"url": "cj"}]}):
            self.assertEqual(self.junta(atrasado, json.loads(json.dumps(disco))), ["cj", "novo"])
        # leitura nova do Compara Jogos: troca as dele e mantém o catálogo
        self.assertEqual(self.junta({"verificado": "2", "ofertas": [{"url": "cj2"}]}, json.loads(json.dumps(disco))), ["cj2", "novo"])
        # catálogo mais novo sem o produto: ele esgotou e sai
        self.assertEqual(self.junta({"verificado": "1", "catalogo": "6", "ofertas": [{"url": "cj"}]}, disco), ["cj"])

    def test_preco_mais_novo_vence_a_conferencia_antiga(self):
        t = radar.agora()
        dia = lambda n: (t.date() - radar.dt.timedelta(days=n)).isoformat()  # noqa: E731
        hist = {"koi": {"nome": "Koi", "tipo": "game", "pontos": {dia(n): 200.0 for n in range(1, 90)}}}
        def por(horas):
            o = {"loja": "O", "loja_id": "o", "tipo": "LINK", "de": 200, "por": 120.0, "tabela": 130.0, "url": "https://omniverse.com.br/koi", "fonte": "feed da loja",
                 "atualizado": (t - radar.dt.timedelta(hours=1)).astimezone(radar.dt.timezone.utc).isoformat(),
                 "loja_agora": {"preco": 100.0, "estoque": True, "hora": (t - radar.dt.timedelta(hours=horas)).isoformat()}}
            dados = {radar.HIST: hist, radar.HOJE: {"koi": {"verificado": "", "ofertas": [o]}}}
            with mock.patch.object(radar, "ler", lambda p, x: dados.get(p, x)):
                r = radar.calcular()
            return [i["por"] for l in r for i in l]
        self.assertEqual((por(5), por(0)), ([120.0], [100.0]))


if __name__ == "__main__":
    unittest.main()
