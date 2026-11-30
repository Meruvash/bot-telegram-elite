"""Cartão de prévia (og:image 1200×630) da Ofertas Elite, para o link no WhatsApp e nas redes.

Desenhado com Pillow (roda no GitHub Actions do radar, sem navegador): fundo preto com brilho dourado, logo,
"Ofertas Elite", o maior desconto real do momento, quantos jogos estão no radar e as capas das três melhores
ofertas com o selo de desconto. Só redesenha quando esses dados mudam (img/black/og-black.txt), para não gravar
uma imagem nova a cada leitura de 30 minutos. Saída: img/black/og-black.jpg.
"""
import hashlib
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[2]
SAIDA = ROOT / "img" / "black" / "og-black.jpg"
CHAVE = ROOT / "img" / "black" / "og-black.txt"
FONTE = ROOT / "fontes" / "public-sans.ttf"
LOGO = ROOT / "marca" / "logo-eb-156.webp"
OURO, VERDE, BRANCO, CINZA = (255, 196, 46), (76, 195, 138), (255, 255, 255), (170, 177, 189)
VERMELHO = (222, 38, 38)
W, H, S = 1200, 630, 2  # desenha em 2x e reduz: bordas e letras mais limpas


def fonte(tam, peso=800):
    f = ImageFont.truetype(str(FONTE), tam * S)
    try:
        f.set_variation_by_axes([peso])
    except Exception:
        pass
    return f


def pct(v):
    return f"{v * 100:.0f}%"


def selo(d, centro, texto, tam):
    """Selo redondo vermelho de desconto, grande, para ler no celular. `centro` é o meio do selo."""
    f = fonte(tam, 900)
    cx, cy = centro
    l, t, r, b = d.textbbox((0, 0), texto, font=f)
    raio = int(max(r - l, b - t) * 0.64)
    d.ellipse((cx - raio - 5 * S, cy - raio - 5 * S, cx + raio + 5 * S, cy + raio + 5 * S), fill=BRANCO)
    d.ellipse((cx - raio, cy - raio, cx + raio, cy + raio), fill=VERMELHO)
    d.text((cx - (r - l) // 2 - l, cy - (b - t) // 2 - t), texto, font=f, fill=BRANCO)


def capa_quadro(img_path, lado):
    """Capa preenchendo o quadro arredondado (corte central), com borda branca."""
    borda = 8 * S
    quadro = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
    m = Image.new("L", (lado, lado), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, lado - 1, lado - 1), radius=26 * S, fill=255)
    fundo = Image.new("RGBA", (lado, lado), (255, 255, 255, 255))
    if img_path and Path(img_path).exists():
        c = Image.open(img_path).convert("RGB")
        dentro = lado - 2 * borda
        if 0.8 <= c.width / c.height <= 1.25:  # caixa quase quadrada: preenche o quadro
            c = ImageOps.fit(c, (dentro, dentro), Image.LANCZOS)
        else:                                  # caixa comprida: inteira, sobre branco
            c.thumbnail((dentro, dentro), Image.LANCZOS)
        mc = Image.new("L", c.size, 0)
        ImageDraw.Draw(mc).rounded_rectangle((0, 0, c.width - 1, c.height - 1), radius=20 * S, fill=255)
        fundo.paste(c, ((lado - c.width) // 2, (lado - c.height) // 2), mc)
    quadro.paste(fundo, (0, 0), m)
    return quadro


def _raios(tam, centro):
    """Raios de luz dourada saindo de trás das capas (dão movimento ao fundo)."""
    import math
    cam = Image.new("L", tam, 0)
    d = ImageDraw.Draw(cam)
    cx, cy = centro
    R = tam[0] * 2
    for k in range(18):
        a0, a1 = math.radians(k * 20), math.radians(k * 20 + 9)
        d.polygon([(cx, cy), (cx + R * math.cos(a0), cy + R * math.sin(a0)), (cx + R * math.cos(a1), cy + R * math.sin(a1))], fill=70)
    return cam.filter(ImageFilter.GaussianBlur(6 * S))


def gerar(top, n_jogos, maior, data_txt):
    """top: até 3 ofertas (dicts do radar, com 'slug' e 'desc'); devolve o caminho relativo do cartão.

    Desenho de 30/11/2026 (pedido do dono: imagem que dê vontade de clicar no WhatsApp). O número do desconto é o
    maior elemento, a chamada fica dentro do quadrado central (o WhatsApp às vezes corta a prévia em quadrado), as
    capas vão grandes com selo vermelho e o pé tem um botão dourado. Nada de preço: a prévia fica guardada no
    WhatsApp e preço velho enganaria."""
    capas = []
    for x in top[:3]:
        g = ROOT / "img" / "black" / f"{x['slug']}-g.webp"
        p = ROOT / "img" / "black" / f"{x['slug']}.webp"
        capas.append((g if g.exists() else p, x["desc"]))
    chave = hashlib.md5(repr(("v2", n_jogos, round(maior, 2), data_txt, [(str(c), round(d, 2)) for c, d in capas],
                              FONTE.stat().st_size)).encode()).hexdigest()
    if SAIDA.exists() and CHAVE.exists() and CHAVE.read_text() == chave:
        return SAIDA
    tam = (W * S, H * S)
    im = Image.new("RGB", tam, (9, 9, 12))
    # fundo: brilho quente atrás das capas, raios de luz e escuro à esquerda para o texto
    foco = (880 * S, 330 * S)
    brilho = Image.new("RGB", tam, (9, 9, 12))
    ImageDraw.Draw(brilho).ellipse((foco[0] - 430 * S, foco[1] - 430 * S, foco[0] + 430 * S, foco[1] + 430 * S), fill=(214, 150, 26))
    im = Image.blend(im, brilho.filter(ImageFilter.GaussianBlur(120 * S)), 0.95)
    im.paste(Image.new("RGB", tam, (255, 214, 110)), (0, 0), _raios(tam, foco))
    sombra_esq = Image.new("L", tam, 0)
    ImageDraw.Draw(sombra_esq).rectangle((0, 0, 560 * S, H * S), fill=235)
    im.paste(Image.new("RGB", tam, (9, 9, 12)), (0, 0), sombra_esq.filter(ImageFilter.GaussianBlur(110 * S)))
    d = ImageDraw.Draw(im)
    x0 = 52 * S
    # logo e nome
    xn = x0
    if LOGO.exists():
        lg = Image.open(LOGO).convert("RGBA")
        lg = lg.resize((int(lg.width * 60 * S / lg.height), 60 * S), Image.LANCZOS)
        im.paste(lg, (x0, 40 * S), lg)
        xn = x0 + lg.width + 18 * S
    d.text((xn, 54 * S), "OFERTAS ELITE", font=fonte(30, 900), fill=OURO)
    # chamada: "até" pequeno e o número enorme
    d.text((x0 + 4 * S, 128 * S), "JOGOS DE TABULEIRO ATÉ", font=fonte(30, 900), fill=BRANCO)
    num = f"−{pct(maior)}"
    fn = fonte(186, 900)
    l, t, r, b = d.textbbox((0, 0), num, font=fn)
    d.text((x0 - l + 4 * S, 176 * S - t + 4 * S), num, font=fn, fill=(0, 0, 0))   # sombra dura
    d.text((x0 - l, 176 * S - t), num, font=fn, fill=OURO)
    y = 176 * S + (b - t) + 26 * S
    d.text((x0 + 4 * S, y), "abaixo do preço médio", font=fonte(44, 900), fill=BRANCO)
    d.text((x0 + 4 * S, y + 58 * S), f"{n_jogos} ofertas com desconto de verdade", font=fonte(27, 700), fill=(214, 219, 228))
    # botão
    fb = fonte(31, 900)
    rot = "Ver as ofertas de hoje"
    l, t, r, b = d.textbbox((0, 0), rot, font=fb)
    by, bh, bw = 522 * S, 70 * S, (r - l) + 110 * S
    d.rounded_rectangle((x0, by, x0 + bw, by + bh), radius=bh // 2, fill=OURO)
    d.text((x0 + 36 * S - l, by + (bh - (b - t)) // 2 - t), rot, font=fb, fill=(17, 17, 17))
    sx, sy = x0 + bw - 52 * S, by + bh // 2
    d.polygon([(sx, sy - 13 * S), (sx + 20 * S, sy), (sx, sy + 13 * S)], fill=(17, 17, 17))
    d.text((x0 + bw + 22 * S, by + 22 * S), f"atualizado {data_txt}", font=fonte(22, 700), fill=(214, 219, 228))
    # capas em leque: a melhor oferta na frente; as outras duas atrás, inclinadas
    # x, y, lado, giro, letra do selo, canto do selo (fração do quadro: fica sempre na parte visível da capa)
    pos = [(748, 150, 350, -3, 44, (0.93, 0.93)), (622, 52, 250, -10, 32, (0.1, 0.12)), (910, 60, 236, 9, 32, (0.88, 0.1))]
    for (x, y, lado, giro, letra, canto), (cp, desc) in reversed(list(zip(pos, capas))):
        q = capa_quadro(cp, lado * S)
        mg = 60 * S
        folha = Image.new("RGBA", (q.width + 2 * mg, q.height + 2 * mg), (0, 0, 0, 0))
        ImageDraw.Draw(folha).rounded_rectangle((mg, mg + 16 * S, mg + q.width, mg + 16 * S + q.height), radius=26 * S, fill=(0, 0, 0, 215))
        folha = folha.filter(ImageFilter.GaussianBlur(20 * S))
        folha.paste(q, (mg, mg), q)
        selo(ImageDraw.Draw(folha), (mg + int(q.width * canto[0]), mg + int(q.height * canto[1])), f"−{pct(desc)}", letra)
        folha = folha.rotate(giro, resample=Image.BICUBIC, expand=True)
        im.paste(folha, ((x - 60) * S, (y - 60) * S), folha)
    im = im.resize((W, H), Image.LANCZOS)
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    im.save(SAIDA, "JPEG", quality=88, optimize=True, progressive=True)
    CHAVE.write_text(chave)
    return SAIDA
