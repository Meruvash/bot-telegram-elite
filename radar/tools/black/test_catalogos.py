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


class Juntar(unittest.TestCase):
    def juntar(self, itens, ofertas, hist):
        with mock.patch.object(c, "ler_todas", lambda: {"www.omniverse.com.br": itens}), mock.patch.object(feeds, "CADASTRO", Path("/nao/existe")), \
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
