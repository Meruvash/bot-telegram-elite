"""Testes das regras dos envios do site (python3 -m unittest tools/black/test_envios.py, dentro de radar/)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import envios  # noqa: E402

SIM = lambda h: True  # noqa: E731
DOMS = {"lojaboa.com.br": "Loja Boa"}
FEED = """<?xml version="1.0"?><rss xmlns:g="http://base.google.com/ns/1.0"><channel>
<item><title>Catan</title><link>https://www.lojaboa.com.br/catan</link><g:price>299,90 BRL</g:price><g:availability>in stock</g:availability></item>
<item><title>Azul</title><link>https://www.lojaboa.com.br/azul</link><g:price>199,90 BRL</g:price><g:availability>in stock</g:availability></item>
</channel></rss>"""


class Url(unittest.TestCase):
    def test_aceita_https_publico(self):
        self.assertEqual(envios.url_segura("https://www.lojaboa.com.br/catan?utm=x#a", False, SIM), "https://www.lojaboa.com.br/catan")
        self.assertEqual(envios.url_segura("https://lojaboa.com.br/feed.xml?t=1", True, SIM), "https://lojaboa.com.br/feed.xml?t=1")

    def test_recusa_o_que_nao_e_site_publico(self):
        for u in ("http://lojaboa.com.br/x", "https://127.0.0.1/feed.xml", "https://localhost/feed.xml", "https://u:s@lojaboa.com.br/x",
                  "https://lojaboa.com.br:8443/x", "ftp://lojaboa.com.br/x", "https://interno/feed.xml", "javascript:alert(1)//aaaa", None, 7):
            self.assertIsNone(envios.url_segura(u, True, SIM), u)

    def test_recusa_endereco_interno_pelo_dns(self):
        self.assertIsNone(envios.url_segura("https://lojaboa.com.br/x", True, lambda h: False))

    def test_recusa_afiliado(self):
        for u in ("https://amzn.to/abc123456", "https://www.amazon.com.br/dp/B0?tag=alguem-20", "https://meli.la/abcdefgh"):
            self.assertIsNone(envios.url_segura(u, True, SIM), u)


class Loja(unittest.TestCase):
    def test_feed_de_loja_conhecida_entra(self):
        res, entra = envios.avaliar_loja({"loja": "Loja Boa", "feed": "https://lojaboa.com.br/feed.xml"}, DOMS, [], lambda u: FEED, SIM)
        self.assertEqual(res, "aceito")
        self.assertEqual((entra["loja"], entra["url"]), ("Loja Boa", "https://lojaboa.com.br/feed.xml"))

    def test_loja_desconhecida_espera_o_dono(self):
        res, entra = envios.avaliar_loja({"loja": "Outra", "feed": "https://lojaboa.com.br/feed.xml"}, {}, [], lambda u: FEED, SIM)
        self.assertTrue(res.startswith("aguardando"))
        self.assertIsNone(entra)

    def test_arquivo_que_nao_e_feed(self):
        for corpo in ("<html><body>oi</body></html>", '<!DOCTYPE x [<!ENTITY a "b">]><rss><channel><item/></channel></rss>'):
            res, entra = envios.avaliar_loja({"loja": "Loja Boa", "feed": "https://lojaboa.com.br/feed.xml"}, DOMS, [], lambda u, c=corpo: c, SIM)
            self.assertTrue(res.startswith("recusado"), res)
            self.assertIsNone(entra)

    def test_loja_do_radar_que_nao_deixa_ler_espera_o_dono(self):
        res, entra = envios.avaliar_loja({"loja": "Loja Boa", "feed": "https://www.lojaboa.com.br/feed.xml"}, DOMS, [], lambda u: None, SIM)
        self.assertTrue(res.startswith("aguardando"), res)
        envios.lojas._bloqueadas.add("www.outra.com.br")
        try:
            res, _ = envios.avaliar_loja({"loja": "Outra", "feed": "https://www.outra.com.br/feed.xml"}, DOMS, [], lambda u: FEED, SIM)
        finally:
            envios.lojas._bloqueadas.discard("www.outra.com.br")
        self.assertTrue(res.startswith("aguardando"), res)

    def test_repetido(self):
        cad = [{"loja": "Loja Boa", "url": "https://lojaboa.com.br/feed.xml"}]
        self.assertEqual(envios.avaliar_loja({"loja": "Loja Boa", "feed": "https://lojaboa.com.br/feed.xml"}, DOMS, cad, lambda u: FEED, SIM)[0], "já cadastrado")


class Dica(unittest.TestCase):
    def test_loja_conhecida(self):
        res, entra = envios.avaliar_dica({"url": "https://www.lojaboa.com.br/catan?ref=zap"}, DOMS, [], SIM)
        self.assertEqual(res, "aceito")
        self.assertEqual(entra["url"], "https://www.lojaboa.com.br/catan")

    def test_fora(self):
        for u in ("https://www.amazon.com.br/dp/B0ABC", "https://lojanova.com.br/catan", "https://lojaboa.com.br/", "https://amzn.to/abc123456"):
            res, entra = envios.avaliar_dica({"url": u}, DOMS, [], SIM)
            self.assertTrue(res.startswith("recusado"), u)
            self.assertIsNone(entra)

    def test_limite_por_loja(self):
        ativas = [{"url": f"https://lojaboa.com.br/j{i}"} for i in range(envios.MAX_POR_LOJA)]
        self.assertTrue(envios.avaliar_dica({"url": "https://lojaboa.com.br/novo"}, DOMS, ativas, SIM)[0].startswith("recusado"))

    def test_casar_titulo(self):
        nomes = envios._nomes({"catan": {"nome": "Catan: O Jogo"}, "azul": {"nome": "Azul Mosaico"}})
        self.assertEqual(envios.casar("Azul Mosaico | Loja Boa", nomes), "azul")
        self.assertIsNone(envios.casar("Outro Jogo Qualquer", nomes))


class Dono(unittest.TestCase):
    def test_pedido_e_decisao(self):
        reg, cad, msgs = {"envios": []}, [], []
        envios.pedir_confirmacao(reg, {"loja": "Loja Nova", "feed": "https://lojanova.com.br/feed.xml", "contato": "a@b.c"}, "loja nova", msgs.append)
        envios.pedir_confirmacao(reg, {"loja": "Loja Nova", "feed": "https://lojanova.com.br/feed.xml"}, "loja nova", msgs.append)
        self.assertEqual(len(reg["pendentes"]), 1)
        cod = reg["pendentes"][0]["codigo"]
        self.assertRegex(cod, r"^[0-9a-f]{32}$")
        self.assertIn(f"/black/enviar?pedido={cod}", msgs[0])
        self.assertEqual(envios.decidir(reg, cad, {"0" * 32: "aprovar", cod: "qualquer"}, msgs.append), 0)
        self.assertEqual(len(reg["pendentes"]), 1)
        self.assertEqual(envios.decidir(reg, cad, {cod: "aprovar"}, msgs.append), 1)
        self.assertEqual((cad[0]["loja"], cad[0]["url"]), ("Loja Nova", "https://lojanova.com.br/feed.xml"))
        self.assertEqual(reg["pendentes"], [])

    def test_pareamento_so_com_o_codigo_em_conversa_privada(self):
        import hashlib
        antigo, envios.PAREAMENTO = envios.PAREAMENTO, hashlib.sha256(b"codigo-certo").hexdigest()
        try:
            msg = lambda tipo, txt, cid: {"message": {"chat": {"type": tipo, "id": cid}, "text": txt}}  # noqa: E731
            self.assertIsNone(envios.parear(None, [msg("private", "oi", 1), msg("group", "codigo-certo", 2), {"edited_message": {}}]))
            self.assertEqual(envios.parear(None, [msg("private", "errado", 1), msg("private", " Codigo-Certo ", 3)]), 3)
        finally:
            envios.PAREAMENTO = antigo

    def test_reaviso(self):
        reg = {"pendentes": []}
        envios.pedir_confirmacao(reg, {"loja": "X Y", "feed": "https://lojanova.com.br/feed.xml"}, "m", lambda t: False)
        self.assertFalse(reg["pendentes"][0]["avisado"])
        self.assertTrue(envios.reavisar(reg, lambda t: True))
        self.assertTrue(reg["pendentes"][0]["avisado"])

    def test_recusa(self):
        reg, cad = {"envios": []}, []
        envios.pedir_confirmacao(reg, {"loja": "X Y", "feed": "https://lojanova.com.br/feed.xml"}, "m", lambda t: True)
        self.assertEqual(envios.decidir(reg, cad, {reg["pendentes"][0]["codigo"]: "recusar"}, lambda t: True), 0)
        self.assertEqual((cad, reg["pendentes"]), ([], []))


if __name__ == "__main__":
    unittest.main()
