"""Testes do preço à vista (Pix):  python3 -m unittest radar/tools/black/test_avista.py

Os trechos são recortes das páginas das lojas lidas em 24/12/2026."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lojas  # noqa: E402


def tray(tabela, avista, rotulo=""):
    return (f'<input type="hidden" id="preco_atual" value="{tabela}" /><div id=\'produto_preco\'><span id=\'info_preco\'>'
            f"<span class='txt-avista'>&agrave; <span>vista</span></span>{rotulo}<!-- 1|{avista}|{{lower_price_id}}|10547 --><br />"
            f"<!-- 3|66.66|{{lower_price}}|79 --></span><div id='detalhes_formas'></div>")


RELACIONADO = "<span class='txt-forma-pagamento'>Pix</span><!-- 1|55.80|{lower_price_id}|10547 -->"
BRAVO = ('<span class="product-big-price">R$ 69,99</span> </p><p class="product-price-off"><span class="desconto_parcela">7%</span>'
         ' OFF no PIX</p>')
ODISSEIA = ('<span class="product-big-price">R$ 79,90</span></p><p class="product-price-off">à vista <span class="desconto_avista">'
            'R$ 75,90</span> economize <span class="desconto_parcela">5%</span> <span> no Pix</span></p>')
MECA = '<div class="price" data-element="sale-price"> <b>R$ 42,20</b> <br /> <b>(R$ 37,98 Pix/Boleto com desconto)</b> <br></div>'
PALADINS = ("ou <strong class='fpg_boleto'> R$ 1.120,81</strong> &agrave; vista no dep&oacute;sito ou pix</p> </div> "
            '<input type="hidden" id="tem_variacao_preco" value="0" />')
NUVEM = ('<script>LS.variants = [{"price_number":80,"price_with_payment_discount_short":"R$74,40"},'
         '{"price_number":50,"price_with_payment_discount_short":"R$46,50"}]; LS.customer = null;</script>')


class TestAvista(unittest.TestCase):
    def test_plataformas(self):
        for html, tabela, certo in [(tray("64.99", "60.4407"), 64.99, 60.44), (tray("199.99", "179.991"), 199.99, 179.99),
                                    (BRAVO, 69.99, 65.09), (ODISSEIA, 79.9, 75.9), (MECA, 42.2, 37.98),
                                    (PALADINS, 1205.17, 1120.81), (NUVEM, 50.0, 46.5)]:
            self.assertEqual(lojas.preco_avista(html, tabela), certo)

    def test_pix_de_produto_relacionado_nao_entra(self):
        self.assertIsNone(lojas.preco_avista(RELACIONADO, 60.0))
        self.assertIsNone(lojas.preco_avista(RELACIONADO + tray("60.00", "60.00") + RELACIONADO, 60.0))
        for html in (BRAVO, ODISSEIA, MECA, NUVEM, tray("69.00", "64.17")):  # preço de tabela de outro produto
            self.assertIsNone(lojas.preco_avista(html, 71.0))

    def test_desconto_grande_demais_ou_sem_desconto(self):
        self.assertIsNone(lojas.preco_avista(tray("100.00", "79.00"), 100.0))
        self.assertIsNone(lojas.preco_avista(tray("100.00", "100.00"), 100.0))
        self.assertIsNone(lojas.preco_avista(BRAVO, None))

    def test_conferir_devolve_avista_tabela_e_reaproveita(self):
        html = '<meta property="product:price:amount" content="64.99">' + tray("64.99", "60.4407")
        with mock.patch.object(lojas, "_estado", {"lojas": {}, "precos": {}}), \
                mock.patch.object(lojas, "MODO", "educado"), mock.patch.object(lojas, "pagina", return_value=html) as pg:
            r = lojas.conferir("https://loja.exemplo/x", 60.44)
            self.assertEqual((r["preco"], r["tabela"]), (60.44, 64.99))
            r = lojas.conferir("https://loja.exemplo/x", 60.44)
            self.assertEqual((r["preco"], r["tabela"], r["reaproveitado"]), (60.44, 64.99, True))
            self.assertEqual(pg.call_count, 1)


if __name__ == "__main__":
    unittest.main()
