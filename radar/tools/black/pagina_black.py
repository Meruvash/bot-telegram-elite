"""Gera /black/index.html (Ofertas Elite) a partir do que tools/black/radar.py calculou.

Chamado pelo próprio radar.py; não rode sozinho. As capas vêm da ficha do produto no Compara Jogos, baixadas uma
vez e guardadas em img/black/<slug>.webp (240 px), com crédito na página.
"""
import datetime as dt
import html
import re
import io
import sys
from pathlib import Path
from urllib.parse import urlparse
import json
from zoneinfo import ZoneInfo

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import seo  # noqa: E402
from build_home import pagina  # noqa: E402
from layout import SITE, cabecalho, rodape, trilha  # noqa: E402
import radar  # noqa: E402

e = html.escape
BR = ZoneInfo("America/Sao_Paulo")
IMG = ROOT / "img" / "black"
TESTAVEIS = set()  # domínios com teste no carrinho ligado (tools/black/cupons.py TESTE_APROVADAS)

CSS = """<style>
/* Ofertas Elite: vitrine escura, capa grande, desconto que se lê de longe */
.bk{padding-top:14px;padding-bottom:40px;display:grid;grid-template-columns:minmax(0,1fr);gap:22px;color:var(--ink)}.bk>*{min-width:0}
.bk h2{font-size:1.35rem;line-height:1.2;margin:0 0 4px;color:#fff}
.bk .sub{color:var(--muted);font-size:.95rem;margin:0}
.bk a{color:inherit}
/* topo */
.bk-hero{position:relative;overflow:hidden;border-radius:16px;padding:22px 18px 18px;background:
 radial-gradient(120% 90% at 100% 0,rgba(227,178,60,.28),transparent 55%),linear-gradient(160deg,#16130a,#000 60%);border:1px solid #3a2f12}
.bk-kick{display:inline-flex;align-items:center;gap:8px;flex-wrap:wrap;line-height:1.4;font-size:.74rem;font-weight:800;letter-spacing:.12em;text-transform:uppercase;color:var(--gold)}
.bk-kick::before{content:"";width:8px;height:8px;border-radius:50%;background:#4cc38a;box-shadow:0 0 0 4px rgba(76,195,138,.18)}
.bk-hero h1{font-size:clamp(2.1rem,8vw,3.6rem);line-height:1;letter-spacing:-.02em;margin:10px 0 10px;color:#fff;font-weight:800}
.bk-hero h1 span{color:var(--gold)}
.bk-hero .lide{font-size:1.05rem;line-height:1.5;color:#dfe3ea;max-width:62ch;margin:0}
.bk-hero .lide b{color:#fff}
.bk-stats{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin:18px 0 0;padding:0;list-style:none}
.bk-stats li{background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.1);border-radius:12px;padding:10px 12px}
.bk-stats b{display:block;font-size:1.5rem;line-height:1.1;color:#fff;font-variant-numeric:tabular-nums}
.bk-stats li.ouro b{color:var(--gold)}
.bk-stats span{font-size:.8rem;color:var(--muted)}
.bk-atual{margin:12px 0 0;font-size:.82rem;color:var(--muted)}
.bk-pulo{display:flex;flex-wrap:wrap;gap:8px;margin-top:14px}
.bk-pulo a{display:inline-flex;align-items:center;min-height:44px;padding:0 16px;border-radius:999px;font-weight:800;font-size:.92rem;text-decoration:none}
.bk .bk-pulo a.pri{background:var(--gold);color:#111}.bk-pulo a.sec{border:1px solid #4a4f58;color:#fff}
@media (min-width:760px){.bk-hero{padding:34px 34px 28px}.bk-stats{grid-template-columns:repeat(4,minmax(0,1fr))}}
/* faixa de confiança */
.bk-conf{display:grid;gap:8px;margin:0;padding:0;list-style:none}
.bk-conf li{display:flex;gap:10px;align-items:flex-start;font-size:.9rem;color:#cfd5de;line-height:1.4}
.bk-conf li::before{content:"✓";flex:none;width:22px;height:22px;border-radius:50%;display:grid;place-items:center;background:rgba(76,195,138,.15);color:#4cc38a;font-weight:800;font-size:.8rem}
@media (min-width:760px){.bk-conf{grid-template-columns:repeat(3,1fr)}}
/* cartão de oferta */
.of{position:relative;display:grid;grid-template-columns:96px minmax(0,1fr);gap:12px;align-items:start;padding:12px;border-radius:14px;background:#111419;border:1px solid #262a32}
.of:hover{border-color:#4a3f1c}
.of-img{position:relative;display:block;aspect-ratio:1;border-radius:10px;background:#fff;overflow:hidden}
.of-img img{width:100%;height:100%;object-fit:contain;display:block}
.of-pct{position:absolute;left:6px;top:6px;padding:3px 7px;border-radius:7px;background:var(--gold);color:#111;font-weight:900;font-size:.95rem;line-height:1.1;font-variant-numeric:tabular-nums;box-shadow:0 2px 8px rgba(0,0,0,.35)}
.of-c{min-width:0;display:grid;gap:4px;align-content:start}
.of-rec{justify-self:start;font-size:.68rem;font-weight:800;letter-spacing:.06em;text-transform:uppercase;color:#4cc38a;background:rgba(76,195,138,.12);border-radius:999px;padding:3px 8px}
.of-n{font-size:1rem;line-height:1.25;margin:0;color:#fff;font-weight:800;overflow-wrap:anywhere}
.of-m{margin:0;font-size:.8rem;color:var(--muted)}
.of-m .of-nota{color:#f0c44f;font-weight:700}
.of-p{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 10px;margin:4px 0 0}
.of-por{font-size:1.45rem;font-weight:900;color:#fff;font-variant-numeric:tabular-nums;letter-spacing:-.01em}
.of-ref{font-size:.85rem;color:var(--muted)}.of-ref s{text-decoration-thickness:1px}
.of-bar{position:relative;height:6px;border-radius:99px;background:#2a2f38;overflow:hidden;margin:4px 0 2px}
.of-bar span{position:absolute;inset:0 auto 0 0;background:linear-gradient(90deg,#4cc38a,#9be3bd);border-radius:99px}
.of-eco{margin:0;font-size:.86rem;font-weight:800;color:#4cc38a}
.of-loja{margin:2px 0 0;font-size:.82rem;color:#cfd5de}
.of-loja b{color:#fff}
.of-cp{display:inline-block;margin-top:2px;font-size:.74rem;font-weight:800;color:var(--gold);border:1px dashed var(--gold);border-radius:6px;padding:1px 6px}
.of-acao{grid-column:1/-1;display:grid;gap:2px}.dest .of-acao{padding:0 14px 14px}.dest .of-c{padding-bottom:0!important}.of-btn{display:flex;align-items:center;justify-content:center;gap:6px;min-height:46px;margin-top:2px;border-radius:10px;background:var(--gold);color:#111;font-weight:900;text-decoration:none;font-size:.95rem}
.bk .of-btn,.bk .of-btn:hover{color:#111}.of-btn:hover{background:#f0c44f}
.of-mais{margin-top:6px;font-size:.84rem}
.of-mais summary{cursor:pointer;color:#cfd5de;font-weight:700;min-height:32px;display:flex;align-items:center;list-style:none}
.of-mais summary::-webkit-details-marker{display:none}
.of-mais summary::after{content:"+";margin-left:6px;color:var(--gold);font-weight:900}.of-mais[open] summary::after{content:"−"}
.of-mais ul{list-style:none;margin:4px 0 0;padding:0;display:grid;gap:6px}
.of-mais li{display:flex;justify-content:space-between;gap:8px;align-items:center;border-top:1px solid #262a32;padding-top:6px;color:#cfd5de}
.of-mais li a{color:var(--gold);font-weight:800;white-space:nowrap}
.of-mais .calc{color:var(--muted);line-height:1.45}
/* destaques: o jogo grande */
.dest{display:grid;gap:12px;margin:0;padding:0;list-style:none}
.dest .of{grid-template-columns:1fr;padding:0;overflow:hidden}
.dest .of-img{aspect-ratio:4/3;border-radius:0}
.dest .of-img img{padding:12px;object-fit:contain}
.dest .of-pct{left:10px;top:10px;font-size:1.5rem;padding:6px 10px;border-radius:10px}
.dest .of-c{padding:0 14px 14px}
.dest .of-n{font-size:1.15rem}
.dest .of-por{font-size:1.9rem}
.of-fogo{color:#ffb347!important;border-color:#7a4a12!important}.of-novo{position:absolute;left:10px;bottom:10px;padding:4px 9px;border-radius:999px;background:#111;color:#5fd38d;font-weight:800;font-size:.78rem;border:1px solid #2f6e4a}.dest .pos{position:absolute;right:10px;top:10px;width:30px;height:30px;border-radius:50%;display:grid;place-items:center;background:#111;color:var(--gold);font-weight:900;font-size:.9rem;border:1px solid #4a3f1c}
@media (max-width:759px){.dest{grid-auto-flow:column;grid-auto-columns:84%;overflow-x:auto;scroll-snap-type:x mandatory;padding-bottom:6px;margin:0 -16px;padding-left:16px;padding-right:16px;scrollbar-width:none}
 .dest>li{scroll-snap-align:start}}
@media (min-width:760px){.dest{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media (min-width:1080px){.dest{grid-template-columns:repeat(3,minmax(0,1fr))}.dest>li:first-child{grid-column:span 2;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);align-items:stretch}.dest>li:first-child .of-img{aspect-ratio:auto;min-height:100%}.dest>li:first-child .of-c{padding:20px 20px 0 6px;align-content:end}.dest>li:first-child .of-acao{grid-column:2;padding:8px 20px 20px 6px;align-content:start}.dest>li:first-child .of-img{grid-row:span 2}.dest>li:first-child .of-n{font-size:1.5rem}.dest>li:first-child .of-por{font-size:2.4rem}}
.dica-arrasta{font-size:.8rem;color:var(--muted);margin:6px 0 0}
@media (min-width:760px){.dica-arrasta{display:none}}
/* filtros */
.bk-filtros{position:sticky;top:var(--nav-h,49px);z-index:10;display:grid;gap:8px;padding:10px;margin:0 -6px;border-radius:12px;background:rgba(10,11,14,.94);backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);border:1px solid #262a32}
.bk-filtros[hidden]{display:none}
.seg{display:flex;gap:4px;overflow-x:auto;scrollbar-width:none}
.seg button,.bk-chk{flex:none;display:inline-flex;align-items:center;gap:6px;min-height:40px;padding:0 14px;border-radius:999px;border:1px solid #3a3f48;background:none;color:#e9ecf1;font:inherit;font-size:.88rem;font-weight:700;cursor:pointer}
.seg button[aria-pressed=true]{background:#fff;color:#111;border-color:#fff}
.bk-chk input{accent-color:var(--gold);width:16px;height:16px}
.bk-linha2{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr);gap:8px}.bk-linha2>*{min-width:0;max-width:100%}
.bk-filtros input[type=search],.bk-filtros select{min-height:42px;border-radius:10px;border:1px solid #3a3f48;background:#14171c;color:#fff;font:inherit;font-size:16px;padding:0 12px}
.bk-cont{margin:0;font-size:.82rem;color:var(--muted)}
@media (min-width:900px){.bk-filtros{grid-template-columns:auto 1fr auto auto;align-items:center}.bk-linha2{grid-column:2}.bk-cont{text-align:right}}
.ofertas{display:grid;gap:10px;margin:12px 0 0;padding:0;list-style:none}
.lj-ofertas{display:grid;gap:10px;margin:10px 0 0;padding:0;list-style:none}
.lj{margin-top:12px;border:1px solid #3a3320;border-radius:14px;background:#15130d;padding:4px 12px 12px}
.lj summary{cursor:pointer;list-style:none;display:flex;flex-wrap:wrap;gap:4px 10px;align-items:baseline;min-height:46px;padding-top:10px}
.lj summary::-webkit-details-marker{display:none}
.lj summary b{color:var(--gold);font-size:1.1rem}.lj summary span{color:var(--muted);font-size:.9rem}
.lj summary::after{content:"+";margin-left:auto;color:var(--gold);font-weight:900}.lj[open] summary::after{content:"−"}
@media (min-width:760px){.ofertas{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media (min-width:1080px){.ofertas{grid-template-columns:repeat(3,minmax(0,1fr))}}
.ofertas .of[hidden]{display:none}
.vazio{padding:20px;border-radius:12px;border:1px dashed #3a3f48;color:var(--muted);text-align:center}
/* cupons */
.cupons{display:grid;gap:10px;margin:12px 0 0;padding:0;list-style:none}
@media (min-width:760px){.cupons{grid-template-columns:repeat(2,minmax(0,1fr))}}
.inst{display:inline-flex;align-items:center;gap:5px;padding:6px 12px;min-height:34px;border-radius:999px;border:1px solid #e3b23c;background:transparent;color:#e3b23c;font:800 .82rem/1 inherit;font-family:inherit;cursor:pointer}.inst[hidden]{display:none!important}.inst-guia{position:fixed;inset:0;z-index:99;background:rgba(0,0,0,.62);display:flex;flex-direction:column;padding:16px}.inst-br,.inst-bc{justify-content:flex-end}.inst-tr{justify-content:flex-start;flex-direction:column-reverse}.inst-caixa{position:relative;background:#16181d;color:#e9ecf1;border:1px solid #e3b23c;border-radius:14px;padding:16px 16px 12px;max-width:420px;width:100%;margin:0 auto;box-sizing:border-box}.inst-caixa ol{margin:8px 0 6px 18px;padding:0;display:grid;gap:6px}.inst-caixa p{margin:6px 0 0;font-size:.85rem;color:#c9ced8}.inst-t{color:#e3b23c}.inst-x{position:absolute;right:8px;top:6px;background:none;border:0;color:#c9ced8;font-size:1.1rem;min-width:36px;min-height:36px;cursor:pointer}.inst-seta{font-size:2.4rem;color:#e3b23c;animation:instq 1s ease-in-out infinite;text-align:center;line-height:1.2}.inst-br .inst-seta{text-align:right;padding-right:6px}.inst-tr .inst-seta{text-align:right;padding-right:10px}@keyframes instq{50%{transform:translateY(8px)}}.inst-tr .inst-seta{animation-name:instc}@keyframes instc{50%{transform:translateY(-8px)}}@media (prefers-reduced-motion:reduce){.inst-seta{animation:none}}.wp{margin:12px 0 6px}.wp [hidden]{display:none!important}.wp-pisca{animation:wpp 1.2s ease 2}@keyframes wpp{50%{background:#3a3220}}.wp p{border-radius:8px}.wp p{font-size:.92rem;color:#c9ced8;margin:10px 0 0}.wp-ok{color:#5fd38d!important;font-weight:700}
.wp-mais{margin-top:14px;border-top:1px solid #2a2f3a;padding-top:10px}.wp-mais summary{cursor:pointer;color:#e3b23c;font-weight:700}
.bk-alerta .al-os{margin:12px 0}.al-tag{font-weight:800;margin:0 0 10px}
.al-btn{display:flex;align-items:center;justify-content:center;width:100%;min-height:56px;padding:14px 18px;border-radius:14px;background:#e3b23c;color:#111;font-weight:900;font-size:1.08rem;text-decoration:none;border:0;cursor:pointer;font-family:inherit;box-sizing:border-box}
.bk-alerta a.al-btn,.bk-alerta a.al-btn:visited,.bk-alerta a.al-btn:hover{color:#111;text-decoration:none}
.bk-alerta a.al-tg,.bk-alerta a.al-tg:visited{background:#2aabee;color:#fff}
.al-btn:active{transform:scale(.98)}.al-dica,.al-ajuda,.al-txt,.al-canal{font-size:.9rem;color:#c9ced8;margin:10px 0 0}.al-dica a,.al-ajuda a{color:#e3b23c;font-weight:700}
.al-ajuda{background:#2a1f12;border:1px solid #6b5420;border-radius:10px;padding:10px}
.al-passos{list-style:none;margin:0;padding:0;display:grid;gap:10px}.al-qr{display:block;background:#fff;border-radius:12px;padding:8px;width:180px;height:180px}
.al-mini{background:transparent;border:1px solid #e3b23c;color:#e3b23c;border-radius:8px;padding:4px 10px;font-weight:700;cursor:pointer;font-family:inherit}
@media (min-width:760px){.al-btn{width:auto;min-width:340px}}
.bk-alerta{border:1px solid #3a3320;background:linear-gradient(180deg,#1a1710,#111419);border-radius:16px;padding:18px}
.bk-passos{margin:10px 0 12px;padding-left:20px;display:grid;gap:6px;color:#c9ced8}.bk-passos a{color:#e3b23c;font-weight:700}
.bk-passos code{background:#0b0d10;padding:2px 6px;border-radius:6px;color:#fff}
.bk-alerta-b{display:flex;flex-wrap:wrap;gap:10px;margin:6px 0}.bk-alerta-b a{padding:12px 16px;border-radius:12px;font-weight:800;text-decoration:none}
.bk-alerta-b .pri{background:#e3b23c;color:#111}.bk-alerta-b .sec{border:1px solid #e3b23c;color:#e3b23c}
.of-com{display:inline-block;font-size:.72rem;font-weight:800;padding:3px 8px;border-radius:999px;background:#2b2f3a;color:#e3b23c;margin:0 6px 6px 0}
.of-post{display:inline-block;font-size:.85rem;font-weight:700;color:#e3b23c;margin:2px 0 6px}
.cup-img{display:block;aspect-ratio:16/9;border-radius:10px;overflow:hidden;background:#fff;margin-bottom:4px}
.cup-img img{width:100%;height:100%;object-fit:contain;display:block}.cup-img svg,.of-img svg{width:100%;height:100%;display:block}
.cup-ref{margin:0;font-size:.86rem;color:#c9ced8}.cup-ref .real-ok{color:#5fd38d}.cup-ref .real-no{color:#ff8a7a}
.cup-c{display:grid;gap:6px;padding:14px;border-radius:14px;background:#111419;border:1px solid #262a32}
.cup-loja{margin:0;font-weight:800;color:#fff}
.cup-cod{justify-self:start;display:inline-flex;align-items:center;gap:10px;min-height:44px;padding:0 6px 0 14px;border-radius:10px;border:2px dashed var(--gold);background:rgba(227,178,60,.08);color:#fff;font:inherit;font-family:ui-monospace,Menlo,Consolas,monospace;font-size:1.05rem;font-weight:800;letter-spacing:.04em;cursor:pointer}
.cup-cod span{font-family:"Public Sans",system-ui,sans-serif;letter-spacing:0;font-size:.78rem;background:var(--gold);color:#111;border-radius:7px;padding:5px 9px}
.cup-txt{margin:0;font-size:.85rem;color:#cfd5de;line-height:1.45}
.cup-st{margin:0;font-size:.78rem;color:var(--muted)}
.cup-c a{font-size:.85rem;font-weight:800;color:var(--gold)}
/* armadilhas */
.arms{display:grid;gap:10px;margin:12px 0 0;padding:0;list-style:none}
.arm{display:grid;gap:6px;padding:14px;border-radius:14px;background:#160c0e;border:1px solid #4a1f27}
.arm-n{display:flex;flex-wrap:wrap;gap:8px}
.arm-fake{font-weight:800;color:#ff8a9a}.arm-fake s{text-decoration-thickness:2px}
.arm-real{font-weight:800;color:#fff}
/* informações */
.bk-info{border-radius:14px;background:#111419;border:1px solid #262a32}
.bk-info summary{cursor:pointer;list-style:none;display:flex;align-items:center;gap:10px;min-height:52px;padding:0 16px;font-weight:800;color:#fff}
.bk-info summary::-webkit-details-marker{display:none}
.bk-info summary::after{content:"+";margin-left:auto;color:var(--gold);font-size:1.3rem}.bk-info[open] summary::after{content:"−"}
.bk-info .dentro{padding:0 16px 16px;display:grid;gap:10px;color:#cfd5de;font-size:.92rem;line-height:1.55}
.bk-info .dentro p,.bk-info .dentro ul{margin:0}.bk-info .dentro ul{padding-left:1.1em;display:grid;gap:6px}
.bk-info b{color:#fff}
.bk .credito{font-size:.8rem;color:#a1a9b5;margin:10px 0 0}
</style>"""


# Feed de rolagem (28/11/2026): carrega black/feed.json e mostra 8 cartões por vez quando a pessoa chega perto do fim;
# marca como "novo para você" o que entrou depois da última visita (guardado só no aparelho, em localStorage)
JS_FEED = r"""<style>
.fd-lista{list-style:none;margin:16px 0 0;padding:0;display:grid;gap:14px;max-width:640px}
.fd-c{position:relative;display:grid;grid-template-columns:120px 1fr;gap:14px;align-items:center;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.14);border-radius:14px;padding:12px;opacity:0;transform:translateY(12px);transition:opacity .35s ease,transform .35s ease}
.fd-c.fd-on{opacity:1;transform:none}
.fd-c.fd-raro{border-color:var(--gold,#e8b84a);box-shadow:0 0 0 1px var(--gold,#e8b84a),0 0 24px rgba(232,184,74,.25)}
@media (prefers-reduced-motion:reduce){.fd-c{transition:none;opacity:1;transform:none}.fd-conf i{display:none}}
.fd-img{position:relative;display:block;aspect-ratio:1;border-radius:10px;overflow:hidden;background:#fff}
.fd-img img{width:100%;height:100%;object-fit:contain;display:block}
.fd-pct{position:absolute;left:6px;top:6px;background:#1f8a4c;color:#fff;font-weight:800;font-size:.85rem;padding:2px 7px;border-radius:999px}
.fd-n{margin:0 0 4px;font-weight:700;line-height:1.25;padding-right:34px}
.fd-p{margin:0;font-size:1.25rem;font-weight:800;color:#4cc38a}.fd-p s{font-size:.85rem;font-weight:400;opacity:.65;margin-left:6px}
.fd-m{margin:4px 0 8px;font-size:.85rem;opacity:.8}
.fd-tag{display:inline-block;font-size:.75rem;font-weight:700;padding:2px 8px;border-radius:999px;margin:0 6px 6px 0;background:#fff3c4;color:#5a4300}
.fd-tag.fd-nv{background:#ffe1e1;color:#8a0f0f}.fd-tag.fd-rr{background:var(--gold,#e8b84a);color:#111}
.fd-btn{display:inline-block;font-weight:700;padding:8px 14px;border-radius:10px;background:var(--gold,#e8b84a);color:#111;text-decoration:none;border:0;cursor:pointer;font-size:1rem}
.fd-fav{position:absolute;right:8px;top:8px;width:36px;height:36px;border-radius:50%;border:1px solid rgba(255,255,255,.25);background:rgba(0,0,0,.35);color:#fff;font-size:1.1rem;cursor:pointer;line-height:1}
.fd-fav[aria-pressed=true]{background:#c62828;border-color:#c62828;transform:scale(1.08)}
.fd-novas{font-weight:700;background:#ffe1e1;color:#8a0f0f;display:inline-block;padding:6px 12px;border-radius:999px;margin:0 0 8px}
.fd-novas[hidden],.fd-desejos[hidden],.fd-dia[hidden]{display:none}
.fd-desejos .fd-btn{white-space:nowrap;padding:6px 10px;font-size:.9rem}
.fd-som{justify-self:start;background:transparent;color:inherit;border:1px solid rgba(255,255,255,.25);border-radius:999px;padding:4px 12px;font-size:.85rem;cursor:pointer}
.fd-tag.fd-lj{background:#dbe7ff;color:#12306e}
.fd-c>div>.fd-tag:first-child{margin-right:38px}
.fd-c.fd-site{grid-template-columns:1fr}
.fd-sentinela{height:1px}
.fd-painel{display:grid;gap:10px;max-width:640px;margin:12px 0}
.fd-seq{display:flex;gap:10px;align-items:center;flex-wrap:wrap;font-weight:700}
.fd-seq b{font-size:1.4rem;color:var(--gold,#e8b84a)}
.fd-seq small{font-weight:400;opacity:.8}
.fd-barra{height:10px;border-radius:999px;background:rgba(255,255,255,.12);overflow:hidden}
.fd-barra i{display:block;height:100%;width:8%;background:linear-gradient(90deg,#4cc38a,var(--gold,#e8b84a));border-radius:999px;transition:width .4s ease}
.fd-prog{font-size:.85rem;opacity:.85;margin:0}
.fd-dia{border:1px dashed var(--gold,#e8b84a);border-radius:14px;padding:14px;text-align:center;max-width:640px}
.fd-dia .fd-c{text-align:left;margin-top:10px}
.fd-zap{display:flex;gap:12px;align-items:center;justify-content:space-between;flex-wrap:wrap;background:#0f3d24;border:1px solid #1f8a4c;border-radius:14px;padding:12px 14px;max-width:640px}
.fd-zap p{margin:0;font-weight:700}.fd-zap small{display:block;font-weight:400;opacity:.85}
.fd-zap a{background:#25d366;color:#062b14;font-weight:800;padding:9px 14px;border-radius:10px;text-decoration:none;white-space:nowrap}
.fd-lista .fd-zap{max-width:none}
.fd-desejos{max-width:640px}.fd-desejos ul{list-style:none;margin:8px 0 0;padding:0;display:grid;gap:8px}
.fd-desejos li{display:flex;justify-content:space-between;gap:10px;align-items:center;background:rgba(255,255,255,.06);border-radius:10px;padding:8px 12px;font-size:.92rem}
.fd-desejos li b{color:#4cc38a}.fd-desejos .cai{color:var(--gold,#e8b84a);font-weight:700}
.fd-conf{position:fixed;inset:0;pointer-events:none;overflow:hidden;z-index:60}
.fd-conf i{position:absolute;top:-12px;width:9px;height:14px;border-radius:2px;animation:fdcai 1.4s ease-in forwards}
@keyframes fdcai{to{transform:translateY(105vh) rotate(540deg);opacity:.2}}
@media (max-width:420px){.fd-c{grid-template-columns:96px 1fr;gap:10px}}
</style>
<script>
(function(){
  var lista=document.querySelector('.fd-lista'); if(!lista) return;
  var sec=document.getElementById('feed'), fim=document.querySelector('.fd-fim'), novas=document.querySelector('.fd-novas'), sent=document.querySelector('.fd-sentinela');
  var ZAP='__ZAP__';
  var ofertas=[], pos=0, LOTE=8, ultima='', proxRaro=5, proxZap=25;  // convite do grupo: no 25º cartão e depois a cada 40
  // tudo o que é da pessoa fica só no aparelho dela (localStorage): última visita, sequência, vistos do dia e lista de desejos
  function ler(k,pad){ try{ var v=localStorage.getItem(k); return v?JSON.parse(v):pad; }catch(e){ return pad; } }
  function gravar(k,v){ try{ localStorage.setItem(k,JSON.stringify(v)); }catch(e){} }
  try{ ultima=localStorage.getItem('elite_ultima_visita')||''; }catch(e){}
  function hojeBR(d){ return new Date((d||new Date()).getTime()-3*3600e3).toISOString().slice(0,10); }
  var hoje=hojeBR(), ontem=hojeBR(new Date(Date.now()-864e5));
  // sequência de dias seguidos de visita
  var seq=ler('elite_seq',{n:0,dia:'',max:0});
  if(seq.dia!==hoje){ seq.n=(seq.dia===ontem)?seq.n+1:1; seq.dia=hoje; seq.max=Math.max(seq.max||0,seq.n); gravar('elite_seq',seq); }
  var vistos=ler('elite_vistos',{dia:'',ids:[]}); if(vistos.dia!==hoje) vistos={dia:hoje,ids:[]};
  var desejos=ler('elite_desejos',{});  // id -> {n, p (preço quando salvou), u}
  function id(o){ return o.s||o.n; }
  function brl(v){ return 'R$ '+v.toFixed(2).replace('.',',').replace(/\B(?=(\d{3})+(?!\d))/g,'.'); }
  function esc(t){ var d=document.createElement('div'); d.textContent=t==null?'':String(t); return d.innerHTML; }
  function raro(o){ return o.d>=0.4&&!o.k; }  // só 40%+ (28/11/2026: com "recorde" junto, 100 de 143 viravam raros)
  // Sons (pedido do dono em 28/11/2026; gerados no ElevenLabs): só tocam depois do primeiro toque da pessoa na página
  // (regra dos navegadores) e podem ser desligados no botão 🔊, que fica lembrado no aparelho
  var somLigado=ler('elite_som',true), tocou=false, sons={}, ultimoSom=0;
  ['raro','dia','salvar','carga','fim'].forEach(function(n){ var a=new Audio('../img/black/som-'+n+'.mp3'); a.preload='none'; sons[n]=a; });
  var VOL={raro:.5,dia:.6,salvar:.45,carga:.18,fim:.55};
  function som(n){
    if(!somLigado||!tocou) return; var agora=Date.now(); if(n==='carga'&&agora-ultimoSom<1500) return; ultimoSom=agora;
    try{ var a=sons[n]; a.volume=VOL[n]; a.currentTime=0; var p=a.play(); if(p&&p.catch) p.catch(function(){}); }catch(e){}
  }
  ['pointerdown','keydown','touchstart'].forEach(function(ev){ window.addEventListener(ev,function(){ tocou=true; },{once:true,passive:true}); });
  function confete(){
    if(window.matchMedia&&matchMedia('(prefers-reduced-motion:reduce)').matches) return;
    var c=document.createElement('div'); c.className='fd-conf'; var cores=['#e8b84a','#4cc38a','#ff6b6b','#6ea8ff','#fff'];
    for(var k=0;k<36;k++){ var p=document.createElement('i'); p.style.left=(Math.random()*100)+'%'; p.style.background=cores[k%cores.length]; p.style.animationDelay=(Math.random()*.4)+'s'; c.appendChild(p); }
    document.body.appendChild(c); setTimeout(function(){ c.remove(); },2200);
    if(navigator.vibrate) try{ navigator.vibrate(30); }catch(e){}
  }
  function zapCard(txt,sub){
    return '<div class="fd-zap"><p>'+txt+'<small>'+sub+'</small></p><a href="'+ZAP+'" target="_blank" rel="noopener">Entrar no grupo do WhatsApp</a></div>';
  }
  // painel: sequência, progresso do dia, oferta do dia, lista de desejos e convite do grupo
  var painel=document.createElement('div'); painel.className='fd-painel';
  painel.innerHTML='<p class="fd-seq"><span>🔥 <b>'+seq.n+'</b> dia'+(seq.n>1?'s seguidos':'')+' caçando ofertas</span><small>'+
    (seq.n>=30?'Lenda das ofertas!':seq.n>=7?'Caçador de ouro. Próximo marco: 30 dias.':seq.n>=3?'Caçador de prata. Próximo marco: 7 dias.':'Volte amanhã para manter a sequência. Marco: 3 dias.')+'</small></p>'+
    '<button type="button" class="fd-som" aria-pressed="'+somLigado+'">'+(somLigado?'🔊 Som ligado':'🔇 Som desligado')+'</button>'+
    '<div class="fd-barra" role="progressbar" aria-label="Ofertas vistas hoje"><i></i></div><p class="fd-prog"></p>'+
    '<div class="fd-dia"><button type="button" class="fd-btn fd-abrir">🎁 Abrir a oferta do dia</button></div>'+
    '<div class="fd-desejos" hidden><b>❤️ Sua lista de desejos</b><ul></ul></div>'+
    zapCard('Receba as melhores ofertas no WhatsApp','Grupo da comunidade Elite: ofertas, dicas e mesa de jogo.');
  lista.parentNode.insertBefore(painel, novas);
  painel.querySelector('.fd-som').addEventListener('click',function(){ somLigado=!somLigado; gravar('elite_som',somLigado); this.setAttribute('aria-pressed',somLigado); this.textContent=somLigado?'🔊 Som ligado':'🔇 Som desligado'; tocou=true; if(somLigado) som('salvar'); });
  var barra=painel.querySelector('.fd-barra i'), prog=painel.querySelector('.fd-prog'), boxDes=painel.querySelector('.fd-desejos');
  function progresso(){
    var t=ofertas.length||1, v=Math.min(vistos.ids.length,t);
    barra.style.width=Math.max(8,Math.round(v/t*100))+'%';  // começa com um trecho preenchido
    prog.textContent=v>=t?'🏆 Você viu tudo o que há no feed hoje ('+t+' cartões)!':'Você já viu '+v+' de '+t+' ofertas de hoje.';
  }
  function pintaDesejos(){
    var ks=Object.keys(desejos); boxDes.hidden=!ks.length; if(!ks.length) return;
    var porId={}; ofertas.forEach(function(o){ porId[id(o)]=o; });
    boxDes.querySelector('ul').innerHTML=ks.map(function(k){
      var w=desejos[k], o=porId[k];
      if(!o) return '<li><span>'+esc(w.n)+'</span><span>fora das ofertas agora</span></li>';
      var caiu=o.p<w.p-0.005;
      return '<li><span>'+esc(o.n)+(caiu?' <span class="cai">⬇ caiu '+brl(w.p-o.p)+' desde que você salvou</span>':'')+'</span><a class="fd-btn" href="'+esc(o.u)+'" target="_blank" rel="noopener nofollow sponsored">'+brl(o.p)+' ↗</a></li>';
    }).join('');
  }
  function cartao(o, extra){
    if(o.sub!==undefined){ var ln=document.createElement('li'); ln.className='fd-c fd-site'; ln.dataset.id='site:'+o.u+'#'+o.n;
      ln.innerHTML='<div><span class="fd-tag">'+(o.k==='resenha'?'📖 Resenha':o.k==='lancamento'?'🆕 Lançamento':'📰 Notícia')+'</span><p class="fd-n">'+esc(o.n)+'</p><p class="fd-m">'+esc(o.sub)+'</p><a class="fd-btn" href="'+esc(o.u)+'">'+(o.k==='lancamento'?'Ver os lançamentos':'Ler no site')+'</a></div>'; return ln; }
    var li=document.createElement(extra?'div':'li'); li.className='fd-c'+(raro(o)?' fd-raro':''); li.dataset.id=id(o);
    var nova=ultima&&o.e&&o.e>ultima, tags='';
    if(nova) tags+='<span class="fd-tag fd-nv">🆕 novo para você</span>';
    if(o.k==='loja') tags+='<span class="fd-tag fd-lj">🏬 desconto anunciado pela loja</span>';
    if(o.k==='quase') tags+='<span class="fd-tag">quase lá</span>';
    if(raro(o)) tags+='<span class="fd-tag fd-rr">💎 achado raro</span>';
    if(o.rec) tags+='<span class="fd-tag">🏆 menor preço do período</span>';
    if(o.c) tags+='<span class="fd-tag">achado da comunidade</span>';
    var salvo=!!desejos[id(o)];
    li.innerHTML='<button type="button" class="fd-fav" aria-pressed="'+salvo+'" aria-label="Salvar na lista de desejos" title="Salvar na lista de desejos">'+(salvo?'❤️':'🤍')+'</button>'+
      '<a class="fd-img" href="'+esc(o.u)+'" target="_blank" rel="noopener nofollow sponsored">'+
      (o.i?'<img src="'+esc(o.i)+'" alt="" loading="lazy" decoding="async" width="240" height="240">':'')+
      '<span class="fd-pct">−'+Math.round(o.d*100)+'%</span></a><div>'+tags+
      '<p class="fd-n">'+esc(o.n)+'</p><p class="fd-p">'+brl(o.p)+(o.av?' à vista':'')+'<s>'+(o.k==='loja'?'de ':'média ')+brl(o.r)+'</s></p>'+
      '<p class="fd-m">'+esc(o.l)+' · '+(o.k==='loja'?'preço "de" informado pela loja, não conferido no histórico':brl(o.r-o.p)+' abaixo da média')+(o.m?' · +'+o.m+' loja'+(o.m>1?'s':''):'')+'</p>'+
      '<a class="fd-btn" href="'+esc(o.u)+'" target="_blank" rel="noopener nofollow sponsored">Ver na '+esc(o.l)+' ↗</a></div>';
    li.querySelector('.fd-fav').addEventListener('click',function(){
      var k=id(o);
      if(desejos[k]){ delete desejos[k]; this.setAttribute('aria-pressed','false'); this.textContent='🤍'; }
      else { desejos[k]={n:o.n,p:o.p,u:o.u}; this.setAttribute('aria-pressed','true'); this.textContent='❤️'; som('salvar'); if(navigator.vibrate) try{ navigator.vibrate(15); }catch(e){} }
      gravar('elite_desejos',desejos); pintaDesejos();
    });
    return li;
  }
  // conta como vista quando o cartão aparece na tela; achado raro solta confete uma vez por dia
  var vendo=('IntersectionObserver' in window)?new IntersectionObserver(function(es){
    es.forEach(function(en){ if(!en.isIntersecting) return; var k=en.target.dataset.id; vendo.unobserve(en.target);
      if(vistos.ids.indexOf(k)<0){ vistos.ids.push(k); gravar('elite_vistos',vistos); progresso();
        if(vistos.ids.length===ofertas.length){ confete(); som('fim'); }
        else if(en.target.classList.contains('fd-raro')){ confete(); som('raro'); } }
    });
  },{threshold:.6}):null;
  function mais(){
    var ate=Math.min(pos+LOTE, ofertas.length);
    if(pos>0&&ate>pos) som('carga');
    for(; pos<ate; pos++){
      var li=cartao(ofertas[pos]); lista.appendChild(li); if(vendo) vendo.observe(li);
      (function(el){ requestAnimationFrame(function(){ el.classList.add('fd-on'); }); })(li);
      if(pos+1===proxZap && pos+1<ofertas.length){ var z=document.createElement('li'); z.innerHTML=zapCard('Gostando das ofertas?','Entre no grupo e não perca as próximas.'); lista.appendChild(z); proxZap+=40; }
    }
    if(pos>=ofertas.length){ fim.hidden=false; if(io) io.disconnect(); }
  }
  var io=('IntersectionObserver' in window)?new IntersectionObserver(function(es){ if(es[0].isIntersecting) mais(); },{rootMargin:'600px 0px'}):null;
  fetch('feed.json',{cache:'no-cache'}).then(function(r){ return r.json(); }).then(function(d){
    var todas=d.ofertas||[], extras=(d.lojas||[]), quase=(d.quase||[]), site=(d.site||[]);
    // surpresa em posição variável: um achado raro (40%+) sobe para o meio do feed a cada 5 a 9 cartões
    var raros=todas.filter(raro), comuns=todas.filter(function(o){ return !raro(o); });
    while(comuns.length||raros.length){
      if(raros.length&&(ofertas.length+1>=proxRaro||!comuns.length)){ ofertas.push(raros.shift()); proxRaro=ofertas.length+5+Math.floor(Math.random()*5); }
      else ofertas.push(comuns.shift());
    }
    // mistura: a cada 3 ofertas com desconto real entra 1 promoção de loja; a cada 14 cartões, 1 notícia ou resenha;
    // no fim, as ofertas "quase lá" e o que sobrou das lojas
    var mist=[], reais=ofertas.slice(), nSite=0;
    while(reais.length){ mist.push(reais.shift()); 
      if(mist.length%4===3&&extras.length) mist.push(extras.shift());
      if(mist.length%9===8&&site.length) mist.push(site.shift()); }
    while(quase.length||extras.length){ if(quase.length) mist.push(quase.shift()); if(extras.length) mist.push(extras.shift());
      if(mist.length%9===8&&site.length) mist.push(site.shift()); }
    ofertas=mist; todas=ofertas.filter(function(o){ return !o.sub; });
    if(ultima){ var n=todas.filter(function(o){ return o.e&&o.e>ultima; }).length;
      if(n){ novas.textContent='🔥 '+n+' oferta'+(n>1?'s novas':' nova')+' desde a sua última visita'; novas.hidden=false; } }
    // oferta do dia: a melhor que a pessoa ainda não viu hoje (mesma para o dia inteiro depois de aberta)
    var dia=ler('elite_dia',{dia:'',id:''}), abrir=painel.querySelector('.fd-abrir'), boxDia=painel.querySelector('.fd-dia');
    function mostraDia(o,festa){ boxDia.innerHTML='<b>🎁 Sua oferta do dia</b>'; var c=cartao(o,true); c.classList.add('fd-on'); boxDia.appendChild(c); if(festa){ confete(); som('dia'); } }
    var jaAberta=dia.dia===hoje&&todas.filter(function(o){ return id(o)===dia.id; })[0];
    if(jaAberta) mostraDia(jaAberta,false);
    else if(!todas.length) boxDia.hidden=true;
    else abrir.addEventListener('click',function(){
      var reaisDia=todas.filter(function(o){ return !o.k; }); if(!reaisDia.length) reaisDia=todas;
      var cand=reaisDia.filter(function(o){ return vistos.ids.indexOf(id(o))<0; }); if(!cand.length) cand=reaisDia;
      cand=cand.slice().sort(function(a,b){ return b.d-a.d; }).slice(0,5);
      var o=cand[Math.floor(Math.random()*cand.length)];
      gravar('elite_dia',{dia:hoje,id:id(o)}); mostraDia(o,true);
    });
    progresso(); pintaDesejos(); mais(); if(io) io.observe(sent); else { while(pos<ofertas.length) mais(); }
    try{ localStorage.setItem('elite_ultima_visita', d.gerado||new Date().toISOString()); }catch(e){}
  }).catch(function(){ lista.insertAdjacentHTML('beforeend','<li class="sub">Não deu para carregar o feed agora. As ofertas estão em <a href="#todas">Todas as ofertas</a>.</li>'); });
})();
</script>""".replace("__ZAP__", "https://chat.whatsapp.com/IgQQkJdSkzHBaEq3UwFeAo")


def nome(x):
    """Nome do jogo sem travessão (regra do usuário: nada de travessão no texto)."""
    return re.sub(r"\s*[–—]\s*", ": ", x["nome"] or "")


def brl(v):
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def pct(v):
    return f"{v * 100:.0f}%"


def quando(iso):
    try:
        t = dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(BR)
        return t.strftime("%d/%m/%Y %Hh%M")
    except Exception:
        return "não informado"


CORES = ["#e3b23c", "#2f7d5b", "#2b5c9e", "#a8432f", "#6b4fa0", "#1f7a85", "#9a6a1f", "#b3386b"]


def ilustra(titulo, loja="", selo=""):
    """Ilustração para promoção sem foto: um cartão desenhado em código (meeple, dado e o nome do jogo), na cor da
    loja. Nada de imagem gerada por IA (regra do usuário). Volta um <svg> pronto para pôr no lugar da foto."""
    import hashlib
    cor = CORES[int(hashlib.md5((loja or titulo).encode()).hexdigest(), 16) % len(CORES)]
    palavras = [p for p in re.sub(r"[^\wÀ-ú ]", " ", titulo or "").split() if len(p) > 2][:2] or ["?"]
    sigla = "".join(p[0] for p in palavras).upper()
    nome_curto = e((titulo or "")[:30] + ("…" if len(titulo or "") > 30 else ""))
    return (f'<svg viewBox="0 0 320 180" role="img" aria-label="Ilustração: {e(titulo or "")}" xmlns="http://www.w3.org/2000/svg">'
            f'<rect width="320" height="180" fill="{cor}"/>'
            f'<g fill="#000" opacity=".12"><circle cx="40" cy="30" r="44"/><circle cx="300" cy="170" r="70"/></g>'
            # meeple
            f'<path transform="translate(30 30) scale(.5)" fill="#fff" opacity=".92" d="M80 8c14 0 24 10 24 23 0 7-3 13-8 17l40 12c9 3 14 10 13 19-1 8-8 13-17 13h-14l18 48c3 8-2 16-11 16H85l-5-26-5 26H37c-9 0-14-8-11-16l18-48H30c-9 0-16-5-17-13-1-9 4-16 13-19l40-12c-5-4-8-10-8-17 0-13 10-23 24-23z"/>'
            # dado
            f'<g transform="translate(232 26) rotate(12)"><rect width="56" height="56" rx="10" fill="#fff" opacity=".92"/>'
            f'<g fill="{cor}"><circle cx="14" cy="14" r="5"/><circle cx="28" cy="28" r="5"/><circle cx="42" cy="42" r="5"/></g></g>'
            f'<text x="180" y="100" text-anchor="middle" font-family="Public Sans,Arial,sans-serif" font-weight="800" font-size="46" fill="#fff">{e(sigla)}</text>'
            f'<rect x="0" y="122" width="320" height="58" fill="#000" opacity=".28"/>'
            f'<text x="160" y="146" text-anchor="middle" font-family="Public Sans,Arial,sans-serif" font-weight="700" font-size="14" fill="#fff">{nome_curto}</text>'
            + (f'<text x="160" y="167" text-anchor="middle" font-family="Public Sans,Arial,sans-serif" font-size="12" fill="#fff" opacity=".85">{e(loja)}</text>' if loja else "")
            + (f'<rect x="12" y="12" width="74" height="28" rx="8" fill="#0b0d10"/><text x="49" y="31" text-anchor="middle" font-family="Public Sans,Arial,sans-serif" font-weight="800" font-size="15" fill="#e3b23c">{e(selo)}</text>' if selo else "")
            + "</svg>")


def capa(item, pre, lado=240):
    """Caminho da capa local; baixa da ficha do Compara Jogos na primeira vez.
    240 px para as linhas da lista; 640 px (arquivo <slug>-g.webp) para os destaques, onde o jogo aparece grande."""
    arq = IMG / (f"{item['slug']}.webp" if lado == 240 else f"{item['slug']}-g.webp")
    if not arq.exists() and item.get("imagem"):
        try:
            r = requests.get(item["imagem"], headers=radar.HEADERS, timeout=30)
            if r.status_code == 200:
                im = Image.open(io.BytesIO(r.content))
                if im.mode in ("RGBA", "LA", "P"):
                    im = im.convert("RGBA")
                    fundo = Image.new("RGB", im.size, "white")
                    fundo.paste(im, mask=im.split()[3])
                    im = fundo
                im = im.convert("RGB")
                im.thumbnail((lado, lado))
                IMG.mkdir(parents=True, exist_ok=True)
                im.save(arq, "WEBP", quality=82 if lado == 240 else 80)
        except Exception:
            pass
    return f"{pre}img/black/{arq.name}" if arq.exists() else ""


def base_txt(x):
    return "Compara Jogos" + (f" · BASE CURTA ({x['dias']} dias)" if x["dias"] < radar.JANELA else "")


def cupons():
    arq = ROOT / "conteudo" / "black" / "cupons.json"
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}


def limpa(s):
    return re.sub(r"\s*[–—]\s*", ", ", s or "")


def cupom_da_loja(url, cps):
    reg = cps.get(urlparse(url or "").netloc.lower())
    if not reg or not reg["cupons"]:
        return "nenhum anunciado"
    partes = []
    for c in reg["cupons"].values():
        t = c.get("teste")
        sit = (f"testado {quando(t['hora'])}: {'aplicou' if t['ok'] else 'recusado'}" if t else f"anunciado, visto {quando(c['visto'])}")
        partes.append(f"<b>{e(c['codigo'])}</b> ({e(sit)})")
    return "<br>".join(partes)


def hora(iso, agora_):
    """'hoje às 11h14' ou '02/11 às 18h40'."""
    try:
        t = dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(BR)
    except Exception:
        return "horário não informado"
    return (f"hoje às {t:%Hh%M}" if t.date() == agora_.date() else f"{t:%d/%m} às {t:%Hh%M}")


def trecho(texto, codigo, lado=45):
    """O pedaço da página da loja em volta do código do cupom: até a frase acabar ou, em texto de menu sem pontuação,
    umas poucas palavras de cada lado (o resto é menu e rodapé da loja)."""
    t = re.sub(r"\s+", " ", limpa(texto)).strip()
    i = t.upper().find(codigo.upper())
    if i < 0:
        return ""
    f = i + len(codigo)
    ini = max(i - lado, 0)
    p = max(t.rfind(". ", ini, i), t.rfind("! ", ini, i), t.rfind("? ", ini, i))
    ini = p + 2 if p >= 0 else (t.find(" ", ini) + 1 if ini > 0 else 0)
    fim = min(f + lado, len(t))
    q = [k for k in (t.find(".", f, fim + 1), t.find("!", f, fim + 1)) if k >= 0]
    fim = min(q) + 1 if q else (t.rfind(" ", f, fim) if fim < len(t) and t.rfind(" ", f, fim) > f else fim)
    pedaco = t[ini:fim].strip(" -,;:")
    return ("…" if ini > 0 and p < 0 else "") + pedaco + ("…" if not q and fim < len(t) else "")


def codigos(url, cps):
    reg = cps.get(urlparse(url or "").netloc.lower())
    return [c["codigo"] for c in reg["cupons"].values()] if reg and reg.get("cupons") else []


def nota_txt(x):
    return f'<span class="of-nota">★ {x["bgg"]:.1f}</span> no BGG'.replace(".", ",", 1) if x["bgg"] else "sem nota no BGG"


def cartao(grupo, pre, cps, agora_, destaque=False, pos=None, novo=None, selo=None):
    """Um jogo: a melhor oferta em destaque e, se houver, as outras lojas que também passaram no corte."""
    x = grupo[0]
    img = capa(x, pre, 640 if destaque else 240)
    eco = x["ref"] - x["por"]
    cods = codigos(x["url"], cps)
    loja = e(x["loja"])
    rel = 'target="_blank" rel="noopener nofollow sponsored"'
    outras = "".join(f'<li><span>{e(o["loja"])}: <b>{brl(o["por"])}</b>{" à vista" if o.get("tabela") else ""} ({pct(o["desc"])} abaixo da média)</span>'
                     f'<a href="{e(o["url"])}" {rel}>Ver</a></li>' for o in grupo[1:])
    calc = (f'<p class="calc">Média do período: {brl(x["ref"])} ({x["dias"]} dias de histórico{", base curta" if x["dias"] < radar.JANELA else ""}). '
            f'Menor preço do período: {brl(x["menor"])}. '
            + (f'Nota da oferta: {x["nota"]:.0f} de 100 ({e(x["nivel"])}), que soma desconto, menor preço do período, economia em R$, '
               f'procura pelo jogo e confiança no preço. ' if x.get("nota") is not None else "")
            + (f'Preço postado no {e(x["fonte_preco"].removeprefix("achado da comunidade (").rstrip(")"))} {hora(x["verificado"], agora_)}; vendedor e validade não conferidos pelo robô.</p>'
               if x.get("comunidade") else f'Preço lido {"no catálogo da loja" if x.get("fonte_preco") == "feed da loja" else "na " + e(x.get("fonte_preco", "Compara Jogos"))}, {hora(x["verificado"], agora_)}.'
               + (f' É o preço à vista (Pix); sem esse desconto, {brl(x["tabela"])}.' if x.get("tabela") else "") + "</p>"))
    dados = (f'data-tipo="{e(x["tipo"])}" data-desc="{x["desc"]:.4f}" data-eco="{eco:.2f}" data-bgg="{x["bgg"] or 0:.2f}" '
             f'data-nota="{x.get("nota", 0):.1f}" data-por="{x["por"]:.2f}" data-rec="{1 if x["recorde"] else 0}" data-busca="{e((nome(x) + " " + " ".join(o["loja"] for o in grupo) + " " + (x["editora"] or "")).lower())}"')
    return f"""<li class="of" {dados}>
 <a class="of-img" href="{e(x["url"])}" {rel} tabindex="-1" aria-hidden="true">{f'<img src="{img}" alt="" loading="lazy" decoding="async" width="{640 if destaque else 240}" height="{640 if destaque else 240}">' if img else ilustra(nome(x), x["loja"])}<span class="of-pct">−{pct(x["desc"])}</span>{f'<span class="pos">{pos}</span>' if pos else ""}{f'<span class="of-novo">🆕 entrou {e(novo)}</span>' if novo else ""}{f'<span class="of-novo of-fogo">{e(selo)}</span>' if selo else ""}</a>
 <div class="of-c">
  {'<span class="of-rec">Menor preço do período</span>' if x["recorde"] else ""}{f'<span class="of-com">Achado da comunidade · vendedor não conferido</span>' if x.get("comunidade") else ""}
  <h3 class="of-n">{e(nome(x))}</h3>
  <p class="of-m">{e(x["editora"] or "Editora não informada")} · {"Expansão · " if x["tipo"] == "expansion" else ""}{nota_txt(x)}</p>
  <p class="of-p"><b class="of-por">{brl(x["por"])}</b><span class="of-ref">{"à vista · " if x.get("tabela") else ""}média <s>{brl(x["ref"])}</s></span></p>
  <div class="of-bar" role="img" aria-label="Preço de hoje é {pct(1 - x["desc"])} da média"><span style="width:{max(4, min(100, (1 - x["desc"]) * 100)):.0f}%"></span></div>
  <p class="of-eco">{brl(eco)} abaixo da média ({pct(x["desc"])})</p>
  <p class="of-loja">na <b>{loja}</b>{f" (vendido por {e(x['vendedor'])})" if x.get("vendedor") else ""} · {"postado" if x.get("comunidade") else "preço visto"} {hora(x["verificado"], agora_)}{"".join(f' <span class="of-cp">cupom {e(c)}</span>' for c in cods)}</p>
 </div>
 <div class="of-acao">
  <a class="of-btn" href="{e(x["url"])}" {rel}>Ver na {loja} ↗</a>
  {f'<details class="of-mais"><summary>Mais {len(grupo) - 1} loja{"s" if len(grupo) > 2 else ""} com desconto real</summary><ul>{outras}</ul></details>' if outras else ""}
  {f'<a class="of-post" href="{e(x["post"])}" target="_blank" rel="noopener nofollow">Ver o post original ↗</a>' if x.get("post") else ""}
  <details class="of-mais"><summary>Como chegamos a esse desconto</summary>{calc}</details>
 </div>
</li>"""


JS = """<script>
(()=>{const f=document.querySelector('.bk-filtros');if(!f)return;f.hidden=false;
const ul=document.querySelector('.ofertas'),itens=[...ul.children],cont=f.querySelector('.bk-cont'),vazio=document.querySelector('.ofertas-vazio');
let tipo='',ord='novo';
const aplica=()=>{const q=f.querySelector('input[type=search]').value.trim().toLowerCase(),rec=f.querySelector('.bk-chk input').checked;
 const chave={novo:x=>+x.dataset.i,nota:x=>-x.dataset.nota,desc:x=>-x.dataset.desc,eco:x=>-x.dataset.eco,bgg:x=>-x.dataset.bgg,por:x=>+x.dataset.por}[ord];
 itens.sort((a,b)=>chave(a)-chave(b)).forEach(x=>ul.append(x));let n=0;
 itens.forEach(x=>{const ok=(!tipo||x.dataset.tipo===tipo)&&(!rec||x.dataset.rec==='1')&&(!q||x.dataset.busca.includes(q));x.hidden=!ok;n+=ok});
 cont.textContent=n+(n===1?' jogo':' jogos');vazio.hidden=n>0};
f.querySelectorAll('.seg button').forEach(b=>b.addEventListener('click',()=>{tipo=b.dataset.tipo;f.querySelectorAll('.seg button').forEach(o=>o.setAttribute('aria-pressed',o===b));aplica()}));
f.querySelector('select').addEventListener('change',e=>{ord=e.target.value;aplica()});
f.querySelector('.bk-chk input').addEventListener('change',aplica);f.querySelector('input[type=search]').addEventListener('input',aplica);aplica()})();
document.addEventListener('click',async e=>{const b=e.target.closest('.cup-cod');if(!b)return;const s=b.querySelector('span');
 try{await navigator.clipboard.writeText(b.dataset.cod);s.textContent='Copiado'}catch(_){s.textContent='Selecione e copie'}setTimeout(()=>s.textContent='Copiar',2200)});
</script>"""


DESTAQUE_CADA = 6  # um destaque de maior desconto a cada 6 cartões nas listas (pedido do usuário em 04/11/2026)
N_NOVIDADES = 8  # cartões em "Últimas novidades" (pedido do usuário em 04/11/2026)
NOVIDADES = Path(__file__).resolve().parents[2] / "conteudo" / "black" / "novidades.json"


JS_PUSH = """<script>
(()=>{const w=document.querySelector('.wp');if(!w)return;
const q=s=>w.querySelector(s),btn=q('.wp-ativar'),txt=btn.textContent;
const mostra=(s,m)=>{['.wp-ok','.wp-ios','.wp-neg','.wp-erro'].forEach(x=>q(x).hidden=x!==s);if(s&&m)q(s).textContent=m;btn.hidden=s==='.wp-ok';
 if(s&&s!=='.wp-ok'){const el=q(s);el.scrollIntoView({behavior:'smooth',block:'center'});el.classList.remove('wp-pisca');void el.offsetWidth;el.classList.add('wp-pisca')}};
const ua=navigator.userAgent,ios=/iPhone|iPad|iPod/i.test(ua)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1);
const embutido=/Instagram|FBAN|FBAV|FB_IAB|Line\\/|WhatsApp|Telegram|TikTok|musical_ly|; wv\\)/i.test(ua);
const app=window.matchMedia('(display-mode: standalone)').matches||navigator.standalone===true;
const tem='serviceWorker' in navigator&&'PushManager' in window&&'Notification' in window;
const chave=s=>{const p='='.repeat((4-s.length%4)%4),b=atob((s+p).replace(/-/g,'+').replace(/_/g,'/'));return Uint8Array.from(b,c=>c.charCodeAt(0))};
const prazo=(pr,ms,m)=>Promise.race([pr,new Promise((_,r)=>setTimeout(()=>r(new Error(m)),ms))]);
const api=w.dataset.api;
const motivo=()=>{if(embutido)return 'Você abriu o site dentro de outro aplicativo, e ele não deixa ligar notificações. Toque nos três pontinhos (⋮ ou …) e escolha "Abrir no navegador" ou "Abrir no Chrome/Safari"; depois toque de novo em Ativar alertas.';
 if(ios&&!app)return '';
 if(!tem)return 'Este navegador não aceita notificações de sites. Abra eliteboardgamers.com.br/black no Chrome (Android) ou no Safari (iPhone, depois de adicionar à Tela de Início).';
 return null};
if(tem&&!(ios&&!app))navigator.serviceWorker.register('/sw-black.js').then(async r=>{const s=await r.pushManager.getSubscription();if(!s||Notification.permission!=='granted')return;const d=await (await fetch(api+'/v1/push/temas',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({endpoint:s.endpoint})})).json();if((d.temas||[]).includes('black'))mostra('.wp-ok')}).catch(()=>{});
btn.addEventListener('click',async()=>{const m=motivo();
 if(m===''){mostra('.wp-ios');window.EliteGuia&&EliteGuia.abrir('instalar');return}
 if(m){mostra('.wp-erro',m);return}
 btn.textContent='Ativando…';btn.disabled=true;
 try{if(Notification.permission==='denied'){mostra('.wp-neg');window.EliteGuia&&EliteGuia.abrir('permissao');return}
  const p=await prazo(Notification.requestPermission(),60000,'a pergunta de permissão não apareceu');
  if(p!=='granted'){mostra('.wp-neg');window.EliteGuia&&EliteGuia.abrir('permissao');return}
  const r=await prazo(navigator.serviceWorker.register('/sw-black.js'),15000,'o navegador não registrou o serviço de alertas');
  await prazo(navigator.serviceWorker.ready,15000,'o serviço de alertas não ficou pronto');
  const s=(await r.pushManager.getSubscription())||await prazo(r.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:chave(w.dataset.chave)}),20000,'o serviço de push do navegador não respondeu');
  const x=await prazo(fetch(api+'/v1/push/inscrever',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({sub:s.toJSON(),temas:['black'],juntar:true})}),15000,'sem resposta do servidor do Elite');
  if(!x.ok)throw new Error('o servidor do Elite recusou a inscrição ('+x.status+')');
  mostra('.wp-ok');
  r.showNotification('Alertas do Ofertas Elite ativados',{body:'Quando um jogo entrar no radar com desconto real, o aviso chega aqui.',icon:'/icon-192.png',tag:'ativado'})}
 catch(e){mostra('.wp-erro','Não deu para ativar: '+(e&&e.message||e)+'. Confira se está no Chrome (Android) ou no Safari pela Tela de Início (iPhone) e tente de novo.')}
 finally{btn.textContent=txt;btn.disabled=false}});
q('.wp-sair').addEventListener('click',async()=>{try{const r=await navigator.serviceWorker.getRegistration('/sw-black.js');const s=r&&await r.pushManager.getSubscription();
 if(s){await fetch(api+'/v1/push/cancelar',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({endpoint:s.endpoint,temas:['black']})}).then(async x=>{const d=await x.json();try{localStorage.setItem('eb-sino',(d.temas||[]).join(','))}catch(e){}}).catch(()=>{})}}catch(e){}
 mostra('')})})();
</script>"""


JS_INSTALA = """<script src="/guia-celular.js?v=2" defer></script>
<script>
document.addEventListener('DOMContentLoaded',()=>{const ua=navigator.userAgent,ios=/iPhone|iPad|iPod/i.test(ua)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1);
const app=window.matchMedia('(display-mode: standalone)').matches||navigator.standalone===true;
const bts=[...document.querySelectorAll('.inst:not(.guia-perm)')];let adiado=null;const liga=()=>{if(!app)bts.forEach(b=>b.hidden=false)};
window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();adiado=e;liga()});
window.addEventListener('appinstalled',()=>bts.forEach(b=>b.hidden=true));
if(ios||/Android/i.test(ua))liga();
bts.forEach(b=>b.addEventListener('click',async()=>{
 if(adiado){adiado.prompt();const r=await adiado.userChoice;adiado=null;if(r.outcome==='accepted')bts.forEach(x=>x.hidden=true);return}
 if('install' in navigator){try{await navigator.install();return}catch(e){}}
 window.EliteGuia&&EliteGuia.abrir('instalar')}));
document.querySelectorAll('.guia-perm').forEach(b=>b.addEventListener('click',()=>window.EliteGuia&&EliteGuia.abrir('permissao')))});
</script>"""


JS_ALERTA = """ <script>
 (()=>{const ua=navigator.userAgent,and=/Android/i.test(ua),ios=/iPhone|iPad|iPod/i.test(ua)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1);
 const os=and?'android':ios?'ios':'pc';document.querySelectorAll('.al-os').forEach(b=>b.hidden=b.dataset.os!==os);
 const a=document.querySelector('[data-al=android]');if(a)a.addEventListener('click',()=>{const t=setTimeout(()=>{if(!document.hidden)document.querySelector('.al-ajuda').hidden=false},2500);
  document.addEventListener('visibilitychange',()=>{if(document.hidden)clearTimeout(t)},{once:true})});
 document.querySelectorAll('.al-copia').forEach(b=>b.addEventListener('click',async()=>{const v=b.dataset.copia,o=b.textContent;
  try{await navigator.clipboard.writeText(v)}catch(e){const i=document.createElement('input');i.value=v;document.body.append(i);i.select();document.execCommand('copy');i.remove()}
  b.textContent='Copiado ✓';setTimeout(()=>b.textContent=o,2500)}))})();
 </script>
"""


def build(radar_itens, armadilhas, quase=(), outras=()):
    pre = "../"
    url = f"{SITE}/black/"
    agora_ = radar.agora()
    cps = cupons()
    try:
        tg = json.loads((ROOT / "conteudo" / "black" / "alertas_config.json").read_text(encoding="utf-8")).get("telegram")
    except (FileNotFoundError, ValueError):
        tg = None
    try:
        push = json.loads((ROOT / "conteudo" / "black" / "push.json").read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        push = None
    tg_btn = (f'<a class="al-btn al-tg" href="https://t.me/{e(tg.lstrip("@"))}" target="_blank" rel="noopener">'
              f'Entrar no canal do Telegram (1 toque)</a>') if tg else ""
    titulo = "Ofertas Elite: ofertas de jogos de tabuleiro com desconto real"
    # um grupo por jogo, na ordem do maior desconto; a primeira oferta de cada grupo é a melhor
    grupos = {}
    for x in radar_itens:
        grupos.setdefault(x["slug"], []).append(x)
    melhor = {s: g[0] for s, g in grupos.items()}
    n_jogos = sum(1 for x in melhor.values() if x["tipo"] != "expansion")
    n_exps = len(melhor) - n_jogos
    maior = max((x["desc"] for x in melhor.values()), default=0)
    recordes = sum(1 for x in melhor.values() if x["recorde"])
    n_cupons = sum(len(r["cupons"]) for r in cps.values())
    curta = min((x["dias"] for x in radar_itens), default=None)
    # um cartão por jogo também no Quase Black (05/11/2026: o mesmo jogo saía uma vez por loja); as outras lojas vão em
    # "Mais lojas", como nas outras listas
    g_quase = {}
    for x in sorted(quase, key=lambda x: (-x.get("nota", 0), -x["desc"])):
        g_quase.setdefault(x["slug"], []).append(x)
    quase_html = "".join(cartao(g, pre, cps, agora_) for g in g_quase.values())
    # Outras promoções: jogos sem nota 7 no BGG nem prêmio, com o mesmo corte de 20% (pedido do usuário em 04/11/2026);
    # contam no total do topo
    g_outras = {}
    for x in outras:
        g_outras.setdefault(x["slug"], []).append(x)
    # Últimas novidades (pedido do usuário em 04/11/2026, no lugar do Top 5 parado): as ofertas que entraram por
    # último no radar (bem avaliados e outras promoções), a mais nova primeiro. A hora de entrada de cada jogo fica em
    # conteudo/black/novidades.json; jogo que sai do radar e volta conta como novidade de novo.
    todos_g = {**{x["slug"]: grupos[x["slug"]] for x in melhor.values()}, **{sl: g for sl, g in g_outras.items() if sl not in grupos}}
    try:
        entrou, primeira = json.loads(NOVIDADES.read_text(encoding="utf-8")), False
    except (FileNotFoundError, ValueError):
        entrou, primeira = {}, True
        # primeira vez: o dia em que cada jogo entrou no radar e gerou alerta (alertas_estado.json); sem ele, fica vazio
        try:
            entrou = dict(json.loads((NOVIDADES.parent / "alertas_estado.json").read_text(encoding="utf-8")).get("avisados") or {})
        except (FileNotFoundError, ValueError):
            pass
    marca = "" if primeira else agora_.isoformat(timespec="minutes")
    entrou = {sl: (entrou[sl] if sl in entrou else marca) for sl in todos_g}
    def quando(v):  # data sozinha (vinda dos alertas) mostra só o dia
        if not v:
            return None
        if len(v) == 10:
            return None  # só o dia (dos alertas): sem selo, o cartão já mostra a hora em que o preço foi visto
        return hora(v, agora_)
    try:
        NOVIDADES.write_text(json.dumps(entrou, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    except OSError:
        pass
    # primeiro quem tem hora exata de entrada (mais nova primeiro); depois, o preço conferido mais recentemente
    exata = lambda v: v if v and len(v) > 10 else ""
    ordem = sorted(todos_g, key=lambda sl: (exata(entrou[sl]), str(todos_g[sl][0].get("verificado") or "")), reverse=True)
    # regra do usuário (05/11/2026): em Últimas novidades só entra jogo com foto (o cartão sem foto vira ilustração)
    # piso do destaque (25/11/2026): economia de R$ 30 ou mais e preço de R$ 50 ou mais
    ordem = [sl for sl in ordem if capa(todos_g[sl][0], pre, 640) and radar.vale_destaque(todos_g[sl][0])]
    top = [todos_g[sl][0] for sl in ordem[:N_NOVIDADES]]
    # Feed de ofertas (pedido do dono em 28/11/2026): todas as ofertas, a mais nova primeiro, num arquivo leve que a
    # página carrega aos poucos enquanto a pessoa rola (black/feed.json; sem repetir o HTML das listas)
    ordem_feed = sorted(todos_g, key=lambda sl: (exata(entrou[sl]), str(todos_g[sl][0].get("verificado") or "")), reverse=True)
    feed = []
    for sl in ordem_feed:
        x = todos_g[sl][0]
        feed.append({"s": sl, "n": nome(x), "i": capa(x, "/", 640) or capa(x, "/", 240) or None, "l": x["loja"], "p": round(x["por"], 2),
                     "r": round(x["ref"], 2), "d": round(x["desc"], 4), "u": x["url"], "e": exata(entrou[sl]) or None,
                     "rec": bool(x.get("recorde")), "c": bool(x.get("comunidade")), "av": bool(x.get("tabela")), "b": x.get("bgg"),
                     "v": x.get("verificado"), "nv": x.get("nivel"), "m": len(todos_g[sl]) - 1})
    # Mais novidade no feed (pedido do dono em 28/11/2026): "Quase lá" (15% a 19%), promoções das grandes lojas de
    # varejo (desconto anunciado pela loja, tools/black/varejo.py) e as notícias e resenhas mais recentes do site
    quase_feed = []
    for sl, g in g_quase.items():
        x = g[0]
        if sl in todos_g:
            continue
        quase_feed.append({"s": sl, "n": nome(x), "i": capa(x, "/", 240) or None, "l": x["loja"], "p": round(x["por"], 2),
                           "r": round(x["ref"], 2), "d": round(x["desc"], 4), "u": x["url"], "e": None, "rec": bool(x.get("recorde")),
                           "c": bool(x.get("comunidade")), "av": bool(x.get("tabela")), "m": len(g) - 1, "k": "quase"})
    varejo_feed = []
    try:
        import varejo
        por_loja = {}
        for a in varejo.promocoes():
            por_loja.setdefault(a["l"], []).append(a)
        # uma de cada loja por vez, para uma loja em liquidação não tomar o feed inteiro
        while any(por_loja.values()) and len(varejo_feed) < 120:
            for lj in list(por_loja):
                if por_loja[lj]:
                    a = por_loja[lj].pop(0)
                    varejo_feed.append({"s": "v:" + a["u"], "n": a["n"], "i": a.get("i"), "l": a["l"], "p": round(a["p"], 2),
                                        "r": round(a["t"], 2), "d": round(a["d"], 4), "u": a["u"], "e": a.get("entrou"),
                                        "rec": False, "c": False, "m": 0, "k": "loja"})
    except Exception as ex:  # noqa: BLE001 — sem o varejo, o feed segue com o resto
        print("aviso: varejo fora do feed nesta leitura:", ex)
    site_feed = []
    try:
        busca = json.loads((ROOT / "busca.json").read_text(encoding="utf-8"))
        # as 9 notícias mais recentes (a lista já vem da mais nova para a mais antiga) e 3 resenhas
        for b in [x for x in busca if x.get("t") == "n"][:9] + [x for x in busca if x.get("t") == "r"][:3]:
            if b.get("u"):
                site_feed.append({"n": b["n"], "sub": b.get("s") or "", "u": "/" + b["u"].lstrip("/"), "k": "noticia" if b["t"] == "n" else "resenha"})
    except (FileNotFoundError, ValueError):
        pass
    # lançamentos do mês (calendário do site; servidor/rodar.sh baixa o arquivo): até 6 lançados e 4 previstos, um a
    # cada duas notícias. O cartão leva para a nossa página de lançamentos.
    try:
        cal = json.loads((ROOT / "lancamentos-mes.json").read_text(encoding="utf-8"))
        lanc = [{"n": j["nome"], "sub": f'{(j.get("editora") or {}).get("nome") or "Editora não informada"} · {rot} em {cal.get("label") or "este mês"}',
                 "u": "/lancamentos/", "k": "lancamento"}
                for chave_, rot, n in (("lancados", "lançado", 6), ("previstos", "previsto", 4)) for j in (cal.get(chave_) or [])[:n] if j.get("nome")]
        mistura = []
        while site_feed or lanc:
            mistura += site_feed[:2]
            site_feed = site_feed[2:]
            if lanc:
                mistura.append(lanc.pop(0))
        site_feed = mistura
    except (FileNotFoundError, ValueError, AttributeError, TypeError):
        pass
    (ROOT / "black").mkdir(exist_ok=True)
    (ROOT / "black" / "feed.json").write_text(json.dumps({"gerado": agora_.isoformat(timespec="minutes"), "ofertas": feed,
                                                          "quase": quase_feed, "lojas": varejo_feed, "site": site_feed},
                                                         ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    # Listas na ordem do usuário (04/11/2026): os mais recentes em cima, os mais antigos embaixo e, a cada
    # DESTAQUE_CADA cartões, um destaque com o maior desconto que ainda não apareceu (sem repetir cartão)
    def em_ordem(gs):
        cron = sorted(gs, key=lambda sl: (exata(entrou.get(sl, "")), str(gs[sl][0].get("verificado") or "")), reverse=True)
        # só vira destaque quem passa no piso (25/11/2026); os outros seguem na lista, na ordem de entrada
        grandes = [sl for sl in gs if radar.vale_destaque(gs[sl][0])]
        # entre os que passam no piso, a ordem é a da nota da oferta (nota.py, 25/11/2026), não só o % de desconto
        por_desc = sorted(grandes, key=lambda sl: (-gs[sl][0].get("nota", 0), -gs[sl][0]["desc"]))[:max(1, len(gs) // DESTAQUE_CADA)] if grandes else []
        dest = [sl for sl in por_desc]
        fila = [sl for sl in cron if sl not in dest]
        saida, i = [], 0
        while fila or dest:
            if dest and (i + 1) % (DESTAQUE_CADA + 1) == 0:
                saida.append((dest.pop(0), True))
            elif fila:
                saida.append((fila.pop(0), False))
            else:
                saida.append((dest.pop(0), True))
            i += 1
        html_ = ""
        for n, (sl, d) in enumerate(saida):
            c = cartao(gs[sl], pre, cps, agora_, selo=f"🔥 {gs[sl][0].get('nivel') or 'Destaque'}: −{pct(gs[sl][0]['desc'])}" if d else None)
            html_ += c.replace('<li class="of" ', f'<li class="of{" of-dest" if d else ""}" data-i="{n}" ', 1)
        return html_
    lista_html = em_ordem({x["slug"]: grupos[x["slug"]] for x in melhor.values()})
    outras_html = em_ordem(g_outras)
    dest_html = "".join(cartao(todos_g[sl], pre, cps, agora_, destaque=True, novo=quando(entrou[sl])) for sl in ordem[:N_NOVIDADES])
    # Lojas com muitas ofertas (docs/PLANO_RADAR.md, Frente 1, item 3): loja com 8+ ofertas de nota alta ao mesmo tempo
    # ganha um bloco no topo com todas; nada de limite por loja (decisão do dono, 25/11/2026). Marketplace fica fora.
    import nota  # noqa: E402 (mesmo diretório)
    fortes = nota.lojas_fortes(list(radar_itens) + list(outras), excluir=radar.FORA)
    lojas_html = ""
    for i, (lj, ofs) in enumerate(fortes.items()):
        eco_lj = sum(x["ref"] - x["por"] for x in ofs)
        lojas_html += (f'<details class="lj"{" open" if i == 0 else ""}><summary><b>🏬 {e(lj)}</b>'
                       f'<span>{len(ofs)} ofertas com nota alta · até −{pct(max(x["desc"] for x in ofs))} · '
                       f'{brl(eco_lj)} de economia somada</span></summary>'
                       f'<ul class="lj-ofertas">{"".join(cartao([x], pre, cps, agora_) for x in ofs)}</ul></details>')
    n_outras = len(g_outras)
    total = len(melhor) + n_outras
    maior = max([maior, *(x["desc"] for x in outras)], default=maior)
    cps_html = ""
    for dom, reg in sorted(cps.items(), key=lambda kv: kv[1]["loja"].lower()):
        for c in reg["cupons"].values():
            t = c.get("teste")
            teste = (f"Testado no carrinho {quando(t['hora'])}: {'aplicou' if t['ok'] else 'recusado'}{', ' + e(t['detalhe']) if t.get('detalhe') else ''}" if t
                     else ("Não testado no carrinho: fonte Promobit, a loja não permite robôs" if c.get("fonte") == "Promobit"
                           else "Não testado no carrinho: o robots.txt da loja proíbe robôs no carrinho") if dom not in TESTAVEIS else "Aguardando teste no carrinho")
            dito = trecho(c["texto"], c["codigo"])
            cps_html += (f'<li class="cup-c"><p class="cup-loja">{e(reg["loja"])}</p>'
                         f'<button type="button" class="cup-cod" data-cod="{e(c["codigo"])}" aria-label="Copiar o cupom {e(c["codigo"])}">{e(c["codigo"])}<span>Copiar</span></button>'
                         + (f'<p class="cup-txt">A loja diz: “{e(dito)}”</p>' if dito else "")
                         + f'<p class="cup-st">Visto na página da loja {hora(c["visto"], agora_)}. {teste}.</p>'
                         + (f'<a href="{e(c["pagina"])}" target="_blank" rel="noopener nofollow">Ver no Promobit ↗</a></li>'  # cupom lido no Promobit: o link é a fonte, não a loja
                            if "promobit.com.br" in c["pagina"] else
                            f'<a href="{e(c["pagina"])}" target="_blank" rel="noopener nofollow">Ver na loja ↗</a></li>' if not radar.INDIRETO.search(c["pagina"]) else "</li>"))
    pb_arq = ROOT / "conteudo" / "black" / "promobit.json"
    pbs = json.loads(pb_arq.read_text(encoding="utf-8")) if pb_arq.exists() else {}
    cm_arq = ROOT / "conteudo" / "black" / "comunidade.json"  # canais públicos do Telegram
    if cm_arq.exists():
        pbs.update(json.loads(cm_arq.read_text(encoding="utf-8")))
    hist = radar.ler(radar.HIST, {})
    hoje_d = radar.ler(radar.HOJE, {})
    pb_html = ""
    def _ref(v):
        """Preço de referência do achado: média aparada da nossa base ou do Compara Jogos (buscado pelo robô)."""
        h = hist.get(v.get("jogo") or "")
        if h and h.get("pontos"):
            return radar.aparada(h["pontos"].values()), len(h["pontos"]), min(h["pontos"].values())
        if v.get("ref") and (v.get("ref_dias") or 0) >= 14:  # menos de 14 dias de histórico não vale como referência
            return v["ref"], v.get("ref_dias") or 0, v.get("menor")
        return None

    def _real(v):
        r = _ref(v)
        if r and v.get("preco") and v.get("tipo_preco") != "COUPON":
            return (r[0] - v["preco"]) / r[0]
        return None
    # primeiro os achados com desconto real de 15% ou mais sobre a nossa base; depois os mais recentes (até 80)
    ordem = sorted(pbs.values(), key=lambda v: ((_real(v) or -1) >= radar.QUASE, v.get("publicado") or ""), reverse=True)
    # um cartão por jogo (05/11/2026: dois canais postando o mesmo jogo saíam duas vezes): fica o da ordem acima, o de
    # desconto real e mais recente; post sem jogo identificado conta pelo título
    vistos_c, unicos_c = set(), []
    for v in ordem:
        ch = v.get("jogo") or v.get("slug_cj") or radar.chave(limpa(v.get("titulo") or ""))
        if ch in vistos_c:
            continue
        vistos_c.add(ch)
        unicos_c.append(v)
    ordem = unicos_c[:80]
    sem_foto_html = ""
    for v in ordem:
        h0 = hist.get(v.get("jogo") or "")
        img_slug, img_url = (v["jogo"], h0.get("imagem")) if h0 and h0.get("imagem") else (v.get("slug_cj"), v.get("imagem"))
        foto = capa({"slug": img_slug, "imagem": img_url}, pre) if img_slug and img_url else ""
        r = _ref(v)
        tem_preco = v.get("preco") and v.get("tipo_preco") != "COUPON"
        # "Ver na loja" só com link direto da página do produto (sem encurtador, Compara Jogos nem rastreio; pedido do
        # usuário em 04/11/2026); sem ele, o cartão fica só com o link do post original
        sl = v.get("jogo") or v.get("slug_cj")
        loja_url = radar.link_direto(v.get("link_loja") or v.get("link"), v.get("loja") or "",
                                     (hoje_d.get(sl) or {}).get("ofertas"), None, hoje_d, sl)
        loja_url = radar.link_oferta(loja_url) if loja_url else None
        # regras de 05/11/2026: promoção que a loja já desfez sai; canal que posta com link de afiliado não ganha botão
        # para o post (o post leva ao afiliado de outra pessoa); sem link nenhum para conferir, o achado não entra
        if v.get("preco") and radar.preco_voltou(v, v.get("loja") or "", v["preco"], (hoje_d.get(sl) or {}).get("ofertas")):
            continue
        post_url = None if radar.CANAL_AFILIADO.search(v.get("fonte") or "") else v.get("link")
        if not loja_url and not post_url:
            continue
        if r and tem_preco:
            ref, dias, menor = r
            d = (ref - v["preco"]) / ref
            real = (f'<b class="real-ok">Desconto real: {pct(d)}</b> sobre a média de {brl(ref)} ({dias} dias no Compara Jogos)' if d > 0
                    else f'<b class="real-no">Sem desconto real:</b> {pct(-d)} acima da média de {brl(ref)} ({dias} dias no Compara Jogos)')
            if dias < radar.MIN_DIAS:
                real += " (base curta)"
            if menor:
                real += f' · menor preço do período {brl(menor)}'
            if v["preco"] < ref * radar.SUSPEITO:
                real += ". Atenção: preço muito abaixo da média, pode ser outro produto ou outra edição; confira na loja"
        elif tem_preco and v.get("preco_antes"):
            real = (f'Preço anterior informado no post: {brl(v["preco_antes"])} '
                    f'(−{pct((v["preco_antes"] - v["preco"]) / v["preco_antes"])}). Jogo não encontrado no Compara Jogos para conferir a média.')
        elif tem_preco and v.get("ref"):
            real = f"Sem preço de referência confiável: o Compara Jogos só tem {v.get('ref_dias') or 0} dias de histórico deste jogo."
        elif tem_preco:
            real = "Sem preço de referência: o post não informa o preço anterior e o jogo não foi encontrado no Compara Jogos."
        else:
            real = ""
        preco = brl(v["preco"]) if v.get("preco") and v.get("tipo_preco") != "COUPON" else "Ver cupom"
        antes = f' <span class="of-ref"><s>{brl(v["preco_antes"])}</s></span>' if v.get("preco_antes") else ""
        selo = f'−{pct((v["preco_antes"] - v["preco"]) / v["preco_antes"])}' if v.get("preco_antes") and v.get("preco") and v["preco_antes"] > v["preco"] else ""
        topo = (f'<span class="cup-img"><img src="{foto}" alt="" loading="lazy" decoding="async" width="240" height="240"></span>' if foto
                else f'<span class="cup-img">{ilustra(limpa(v["titulo"]), v.get("loja") or "", selo)}</span>')
        cartao_c = (f'<li class="cup-c">{topo}<p class="cup-loja">{e(limpa(v["titulo"]))}</p>'
                    f'<p class="of-p" style="margin:0"><b class="of-por" style="font-size:1.2rem">{preco}</b>{antes}</p>'
                    f'<p class="cup-txt">{e(v.get("loja") or "")}{f" · cupom <b>{e(v['cupom'])}</b>" if v.get("cupom") else ""}</p>'
                    + (f'<p class="cup-ref">{real}</p>' if real else "")
                    + f'<p class="cup-st">Postada {hora(v.get("publicado") or v["visto"], agora_)}. Vendedor e validade não conferidos.</p>'
                    + (f'<a href="{e(loja_url)}" target="_blank" rel="noopener nofollow">Ver na loja ↗</a> ' if loja_url else "")
                    + (f'<a href="{e(post_url)}" target="_blank" rel="noopener nofollow">Ver no {e((v.get("fonte") or "Promobit").removeprefix("Telegram: "))} ↗</a>' if post_url else "")
                    + '</li>')
        if foto:
            pb_html += cartao_c
        else:
            sem_foto_html += cartao_c
    arm_html = "".join(
        f'<li class="arm"><p style="margin:0"><b>{e(nome(x))}</b> em {e(x["loja"])}</p><div class="arm-n">'
        f'<span class="arm-fake">A loja anuncia <s>−{pct((x["de"] - x["por"]) / x["de"])}</s></span><span class="arm-real">Desconto real: {pct(max(x["desc"], 0))}</span></div>'
        f'<p class="cup-txt">De {brl(x["de"])} por {brl(x["por"])}, mas a média real do período é {brl(x["ref"])}.</p></li>' for x in armadilhas)
    # PlayStation 5 abaixo de ps5.LIMITE (pedido do usuário em 20/11/2026; R$ 3.700 desde 25/11): seção própria
    import ps5
    ps5_itens, ps5_dados = ps5.vitrine()
    # sem PS5 abaixo do limite: mostra o mais barato encontrado até agora, com o link (pedido do dono em 27/11/2026)
    if not ps5_itens:  # os mais baratos encontrados, mesmo acima do limite (pedido do dono em 28/11/2026)
        ps5_itens = [{**b, "observacao": f"Acima de {ps5.limite_txt()}: um dos PS5 novos mais baratos que o robô encontrou agora."
                      + ("" if b.get("vendedor_ok", True) else " Vendedor não conferido pelo robô: veja a reputação antes de comprar.")}
                     for b in ps5.mais_baratos(5, ps5_dados)]
    ps5_html = "".join(
        f'<li class="cup-c"><span class="cup-img">'
        + (f'<img src="{e(a["imagem"])}" alt="{e(a["modelo"])}" loading="lazy" decoding="async" width="240" height="240">'
           if (a.get("imagem") or "").startswith("https://") else ilustra(a["modelo"], a["loja"])) + '</span>'
        f'<p class="cup-loja">{e(a["modelo"])}</p>'
        f'<p class="of-p" style="margin:0"><b class="of-por" style="font-size:1.2rem">{brl(a["preco"])}</b>'
        + (f' <span class="of-ref">{e(a["parcelado"])}</span>' if a.get("parcelado") else "") + '</p>'
        f'<p class="cup-txt">{e(a["loja"])}{f" · {e(a["vendedor"])}" if a.get("vendedor") else ""}{f" ({e(a["nivel"])})" if a.get("nivel") else ""}</p>'
        + (f'<p class="cup-ref">{e(a["observacao"])}</p>' if a.get("observacao") else "")
        + f'<p class="cup-st">Preço visto {hora(a["verificado"], agora_)} ({e(a.get("fonte") or "conferido na página da loja")}). Confira na loja antes de comprar.</p>'
        f'<a href="{e(a["url"])}" target="_blank" rel="noopener nofollow">Ver na loja ↗</a></li>' for a in ps5_itens)
    # nem preço: mostra os PS5 do catálogo do Mercado Livre, com link, para a pessoa ver o preço lá (28/11/2026)
    if not ps5_html and ps5_dados.get("catalogo"):
        ps5_html = "".join(
            f'<li class="cup-c"><span class="cup-img">{ilustra(c["modelo"], "Mercado Livre")}</span>'
            f'<p class="cup-loja">{e(c["modelo"])}</p>'
            f'<p class="cup-txt">Mercado Livre · preço não informado pela API</p>'
            f'<p class="cup-st">Catálogo lido {hora(c["visto"], agora_)}. Veja o preço e o vendedor na página antes de comprar.</p>'
            f'<a href="{e(c["url"])}" target="_blank" rel="noopener nofollow">Ver preço no Mercado Livre ↗</a></li>'
            for c in ps5_dados["catalogo"][:4] if ps5.eh_console(c.get("modelo")))
    menor_api = min((a["preco"] for a in ps5_dados.get("api", []) if ps5.eh_console(a.get("modelo"), a.get("preco"))
                     and not radar.preco_velho(a.get("verificado"))), default=None)
    ps5_vazio = (f"Nenhum PlayStation 5 novo abaixo de {ps5.limite_txt()} nesta leitura"
                 + (f" (o mais barato de loja oficial ou MercadoLíder no Mercado Livre está em {brl(menor_api)})" if menor_api else "")
                 + ". O robô confere de novo a cada 30 minutos.")
    corpo = f"""{cabecalho(pre, "Ofertas Elite")}
<main id="conteudo" class="in bk">
 {trilha(("Início", pre), ("Ofertas Elite", ""))}
 <header class="bk-hero">
  <span class="bk-kick">Radar de preços · Black Friday 2026</span>
  <h1>Ofertas <span>Elite</span></h1>
  <p class="lide">Só entra aqui jogo de tabuleiro que está <b>pelo menos 20% abaixo do preço médio real</b> dos últimos meses. Nada de comparar com um preço "de" inventado na véspera.</p>
  <ul class="bk-stats">
   <li class="ouro"><b>{total}</b><span>jogos com desconto real ({len(melhor)} bem avaliados e {n_outras} em outras promoções)</span></li>
   <li class="ouro"><b>até {pct(maior)}</b><span>abaixo da média</span></li>
   <li><b>{recordes}</b><span>no menor preço do período</span></li>
   <li><b>{n_cupons}</b><span>cupom{"s" if n_cupons != 1 else ""} anunciado{"s" if n_cupons != 1 else ""} pelas lojas</span></li>
  </ul>
  <p class="bk-atual">Atualizado em {agora_.strftime("%d/%m/%Y às %Hh%M")} (horário de Brasília). O radar lê os preços de novo a cada 30 minutos.</p>
  <nav class="bk-pulo" aria-label="Atalhos"><a class="pri" href="#feed">Rolar o feed de ofertas</a><a class="sec" href="#melhores">Novidades</a><a class="sec" href="#alertas">🔔 Alertas no celular</a><a class="sec" href="#indicar">📣 Indicar promoção</a><button type="button" class="inst" hidden>📲 Tela de Início</button><a class="sec" href="#todas">Bem avaliados ({len(melhor)})</a>{f'<a class="sec" href="#outras">Outras promoções ({n_outras})</a>' if n_outras else ""}{f'<a class="sec" href="#quase">Quase lá ({len(g_quase)})</a>' if quase else ""}{'<a class="sec" href="#cupons">Cupons</a>' if cps_html else ""}{'<a class="sec" href="#comunidade">Achados da comunidade</a>' if pb_html else ""}{'<a class="sec" href="#sem-foto">Achados sem foto</a>' if sem_foto_html else ""}</nav>
 </header>
 <section id="feed" aria-labelledby="h-feed" class="fd">
  <h2 id="h-feed">Feed de ofertas</h2>
  <p class="sub">As ofertas com desconto real, a mais nova primeiro, misturadas com promoções anunciadas pelas grandes lojas (marcadas no cartão) e as novidades do site. Role para ver mais.</p>
  <p class="fd-novas" hidden></p>
  <ol class="fd-lista" aria-live="polite"></ol>
  <p class="fd-fim" hidden>Você viu todas as ofertas de agora. O radar confere de novo em 30 minutos.</p>
  <div class="fd-sentinela" aria-hidden="true"></div>
  <noscript><p class="sub">O feed precisa de JavaScript. As mesmas ofertas estão logo abaixo, em <a href="#todas">Todas as ofertas</a>.</p></noscript>
 </section>
 {JS_FEED}
 <ul class="bk-conf">
  <li>Desconto calculado sobre a média aparada do histórico de preços, não sobre o preço "de" da loja.</li>
  <li>Preço conferido na página da própria loja, com o horário da leitura em cada oferta. Promoções postadas pela comunidade (Telegram e Promobit) também entram na conta, com o selo "achado da comunidade" e link para o post.</li>
  <li>Na lista principal, só jogo bem avaliado: nota 7 ou mais no BGG, ou premiado. Os outros jogos com o mesmo desconto real ficam em "Outras promoções". Links sem comissão.</li>
 </ul>
 <section id="alertas" aria-labelledby="h-alertas" class="bk-alerta">
  <h2 id="h-alertas">🔔 Receba as promoções no celular</h2>
  <p class="sub">Quando um jogo entra no Ofertas Elite, chega uma notificação no seu celular, como mensagem, com o preço, a loja e o desconto real. {"Grátis, sem instalar nada e sem cadastro: um toque e pronto." if push else "Grátis, sem cadastro e sem e-mail, pelo app ntfy (gratuito e de código aberto)."}</p>
  {f'''<div class="wp" data-chave="{e(push["chave"])}" data-api="{e(push["api"])}">
   <button type="button" class="al-btn wp-ativar">🔔 Ativar alertas neste celular</button>
   <p class="wp-ok" hidden>✅ Pronto! Os alertas do Ofertas Elite vão chegar neste aparelho. <button type="button" class="al-mini wp-sair">Desativar</button></p>
   <p class="wp-ios" hidden>No iPhone, a Apple só deixa sites mandarem notificação depois de adicionados à tela de início: toque em <b>Compartilhar</b> (o quadrado com a seta ⬆️), depois em <b>Adicionar à Tela de Início</b>. Abra o Elite pelo ícone novo, volte aqui e toque em <b>Ativar alertas</b>.</p>
   <p class="wp-neg" hidden>As notificações estão bloqueadas para este site. É preciso liberar no navegador (leva 3 toques). <button type="button" class="inst guia-perm">📍 Me mostre onde tocar</button></p>
   <p class="wp-erro" hidden>Este navegador não aceita notificações de sites. Use o Chrome no Android, o Safari no iPhone (depois de adicionar à tela de início) ou um navegador de computador.</p>
   <p class="al-dica">Sem instalar nada: o próprio navegador mostra o alerta na barra de notificações, com o preço e o desconto real. Para parar, é só tocar em Desativar.</p>
  </div>
  <details class="wp-mais"><summary>Prefere receber por um app (ntfy ou Telegram)?</summary>''' if push else ""}
  <div class="al-os" data-os="android">
   <p class="al-tag">No seu Android, é um toque só:</p>
   <a class="al-btn" href="intent://ntfy.sh/eliteboardgamers-black?display=Ofertas%20Elite#Intent;scheme=ntfy;package=io.heckel.ntfy;S.browser_fallback_url=https%3A%2F%2Fplay.google.com%2Fstore%2Fapps%2Fdetails%3Fid%3Dio.heckel.ntfy;end" data-al="android">Ativar alertas no celular</a>
   <p class="al-dica">Se o app ntfy ainda não estiver instalado, a Google Play abre: toque em <b>Instalar</b>, volte para esta página e toque de novo no botão. O app abre já no canal do Ofertas Elite: toque em <b>Assinar</b> (Subscribe) e pronto.</p>
   {f'<p class="al-tag" style="margin-top:16px">Ou pelo Telegram, também com um toque:</p>{tg_btn}' if tg else ""}
   <p class="al-ajuda" hidden>Não abriu? <a href="https://play.google.com/store/apps/details?id=io.heckel.ntfy" target="_blank" rel="noopener">Instale o ntfy na Google Play</a> e toque no botão de novo. Ou abra o ntfy, toque em <b>+</b> e digite <b>eliteboardgamers-black</b>.</p>
  </div>
  <div class="al-os" data-os="ios">
   {f'<p class="al-tag">No iPhone, é um toque só:</p>{tg_btn}<p class="al-dica">Abre o Telegram no canal do Ofertas Elite: toque em <b>Entrar</b> e as promoções chegam como mensagem. Não tem Telegram? <a href="https://apps.apple.com/app/telegram-messenger/id686449807" target="_blank" rel="noopener">Instale aqui</a>.</p><p class="al-tag" style="margin-top:16px">Prefere sem Telegram? Pelo app ntfy, são 3 passos:</p>' if tg else '<p class="al-tag">No iPhone, são 3 passos:</p>'}
   <ol class="al-passos">
    <li><a class="al-btn" href="https://apps.apple.com/app/ntfy/id1625396347" target="_blank" rel="noopener">1. Instalar o ntfy (App Store)</a></li>
    <li><button type="button" class="al-btn al-copia" data-copia="eliteboardgamers-black">2. Copiar o nome do canal</button></li>
    <li class="al-txt">3. Abra o ntfy, toque em <b>+</b> no canto de cima, cole o nome e toque em <b>Subscribe</b>. Na primeira vez, toque em <b>Permitir</b> notificações.</li>
   </ol>
  </div>
  <div class="al-os" data-os="pc">
   <p class="al-tag">Aponte a câmera do celular para o código: ele abre esta página no celular, com o botão certo para o seu aparelho.</p>
   <img class="al-qr" src="../img/black/qr-alertas.svg" width="180" height="180" alt="QR code que abre a página de alertas do Ofertas Elite no celular">
   {f'<p class="al-tag" style="margin-top:16px">Ou entre no canal do Telegram:</p>{tg_btn}' if tg else ""}
   <p class="al-dica">Prefere receber neste computador? <a href="https://ntfy.sh/eliteboardgamers-black" target="_blank" rel="noopener">Abra o canal no navegador</a>, toque em <b>Subscribe</b> e permita as notificações.</p>
  </div>
  {"</details>" if push else ""}
  <p class="al-canal">Nome do canal: <b>eliteboardgamers-black</b> <button type="button" class="al-mini al-copia" data-copia="eliteboardgamers-black">Copiar</button> · para parar, é só cancelar a assinatura no app.</p>
 </section>
 {JS_ALERTA}
 {JS_PUSH if push else ""}
 {JS_INSTALA}
 <section id="ps5" aria-labelledby="h-ps5">
  <h2 id="h-ps5">PlayStation 5 abaixo de {ps5.limite_txt()}</h2>
  <p class="sub">Fora dos jogos de tabuleiro, um vigia à parte: console PS5 novo (Slim, Digital ou Pro) por menos de {ps5.limite_txt()} à vista. No Mercado Livre, só loja oficial ou MercadoLíder, lido pela API oficial; das outras lojas, só achado que alguém abriu na página da loja. Usado, recondicionado, importado e acessório ficam fora. Preço com mais de 4 dias sai sozinho.</p>
  {f'<ul class="cupons">{ps5_html}</ul>' if ps5_html else f'<p class="vazio">{ps5_vazio}</p>'}
 </section>
 {f"""<section id="lojas-black" aria-labelledby="h-lojas">
  <h2 id="h-lojas">Lojas com muitas ofertas</h2>
  <p class="sub">Quando uma loja tem {nota.LOJA_FORTE_MIN} ou mais ofertas com nota alta ao mesmo tempo, ela ganha um bloco aqui com todas elas. As mesmas ofertas continuam na lista geral. Marketplaces (Mercado Livre, Amazon) ficam fora: lá cada oferta é de um vendedor.</p>
  {lojas_html}
 </section>""" if lojas_html else ""}
 <section id="melhores" aria-labelledby="h-melhores">
  <h2 id="h-melhores">Últimas novidades</h2>
  <p class="sub">As ofertas que acabaram de entrar no radar, a mais nova primeiro. Muda a cada leitura, de 30 em 30 minutos.</p>
  {f'<ol class="dest">{dest_html}</ol><p class="dica-arrasta">Arraste para o lado para ver as outras.</p>' if dest_html else '<p class="vazio">Nenhum jogo passou no corte nesta leitura. O radar tenta de novo em 30 minutos.</p>'}
 </section>
 <section id="todas" aria-labelledby="h-todas">
  <h2 id="h-todas">Todas as ofertas com desconto real</h2>
  <p class="sub">Os mais recentes em cima, com destaques de maior desconto no meio. Um cartão por jogo, com a loja mais barata. Quando outra loja também passou no corte, ela aparece em "Mais lojas".</p>
  <div class="bk-filtros" role="group" aria-label="Filtrar e ordenar ofertas" hidden>
   <div class="seg"><button type="button" data-tipo="" aria-pressed="true">Tudo ({len(melhor)})</button><button type="button" data-tipo="game" aria-pressed="false">Jogos base ({n_jogos})</button><button type="button" data-tipo="expansion" aria-pressed="false">Expansões ({n_exps})</button>
    <label class="bk-chk"><input type="checkbox"> Menor preço do período</label></div>
   <div class="bk-linha2"><input type="search" placeholder="Buscar jogo, loja ou editora" aria-label="Buscar jogo, loja ou editora">
    <select aria-label="Ordenar"><option value="novo">Mais recentes (com destaques)</option><option value="nota">Melhores ofertas (nota)</option><option value="desc">Maior desconto</option><option value="eco">Maior economia em R$</option><option value="bgg">Melhor nota BGG</option><option value="por">Menor preço</option></select></div>
   <p class="bk-cont" aria-live="polite"></p>
  </div>
  {f'<ul class="ofertas">{lista_html}</ul>' if lista_html else ""}
  <p class="vazio ofertas-vazio" hidden>Nenhuma oferta com esses filtros.</p>
  <p class="credito">Preços, histórico, nota BGG e imagens das caixas: Compara Jogos (comparajogos.com.br). Links levam à loja; não ganhamos comissão.</p>
 </section>
 <section id="outras" aria-labelledby="h-outras">
  <h2 id="h-outras">Outras promoções: 20% ou mais abaixo da média ({n_outras})</h2>
  <p class="sub">Jogos com o mesmo desconto real da lista principal, com a mesma conferência na loja, mas sem nota 7 no BGG nem prêmio (ou ainda sem nota). Vale olhar a avaliação antes de comprar.</p>
  {f'<ul class="ofertas outras">{outras_html}</ul>' if outras_html else '<p class="vazio">Nenhum jogo nessa faixa nesta leitura.</p>'}
 </section>
 <section id="quase" aria-labelledby="h-quase">
  <h2 id="h-quase">Quase lá: de 15% a 19% abaixo da média</h2>
  <p class="sub">Jogos que ainda não chegaram aos 20% do Ofertas Elite, mas já estão abaixo da média real do período. Mesmo cálculo e mesma conferência na loja. Se o preço cair mais, o jogo sobe para a lista principal.</p>
  {f'<ul class="ofertas quase">{quase_html}</ul>' if quase_html else '<p class="vazio">Nenhum jogo nessa faixa nesta leitura.</p>'}
 </section>
 <section id="indicar" aria-labelledby="h-ind" class="bk-alerta">
  <h2 id="h-ind">📣 Viu uma promoção? Manda pra gente</h2>
  <p class="sub">Cole o link da página do jogo na loja. O robô abre a página, confere o preço e o estoque e, se for desconto de verdade, a oferta entra no radar para todo mundo. Vale link de loja de jogos de tabuleiro; marketplace e link encurtado ficam de fora.</p>
  <form class="env-f" data-tipo="dica" data-ok="Recebido! O robô confere o preço na loja e, se for desconto de verdade, a oferta entra no radar." novalidate>
   <label for="env-url">Link do jogo na loja</label>
   <input id="env-url" name="url" type="url" inputmode="url" required maxlength="400" placeholder="https://loja.com.br/nome-do-jogo" autocomplete="off">
   <input class="env-isca" name="isca" type="text" tabindex="-1" autocomplete="off" aria-hidden="true">
   <button type="submit">Mandar promoção</button>
   <p class="env-msg" role="status" aria-live="polite"></p>
  </form>
  <p class="al-dica">Tem uma loja de jogos? <a href="lojista/">Coloque a sua loja no Ofertas Elite</a>, de graça.</p>
 </section>
 <section id="cupons" aria-labelledby="h-cupons">
  <h2 id="h-cupons">Cupons anunciados pelas lojas</h2>
  <p class="sub">Códigos que as lojas do radar publicam na própria página e cupons das grandes lojas (Amazon, Mercado Livre, Magalu, Americanas, Casas Bahia) publicados no Promobit, com a hora em que o robô viu cada um. Cupom que some da página sai daqui em até 36 horas. Toque no código para copiar.</p>
  {f'<ul class="cupons">{cps_html}</ul>' if cps_html else '<p class="vazio">Nenhum cupom anunciado nas lojas do radar nesta leitura.</p>'}
 </section>
 <section id="comunidade" aria-labelledby="h-pb">
  <h2 id="h-pb">Achados da comunidade</h2>
  <p class="sub">Promoções de jogos de tabuleiro postadas nos últimos 7 dias no Promobit e em canais públicos do Telegram (Compara Jogos, Ludofertas, BG Turbo Ofertas, Board Oferta, GameBox Tabuleiro), inclusive de Amazon, Mercado Livre e Magalu. O robô não confere o vendedor nem se a promoção ainda vale: confira na loja. Quando o jogo está na nossa base, mostramos o desconto real sobre a média.</p>
  {f'<ul class="cupons">{pb_html}</ul>' if pb_html else '<p class="vazio">Nenhuma promoção de jogo de tabuleiro postada nos últimos 7 dias.</p>'}
 </section>
 <section id="sem-foto" aria-labelledby="h-sf">
  <h2 id="h-sf">Achados sem foto</h2>
  <p class="sub">Promoções que a gente encontrou nos canais da comunidade, mas de jogos que ainda não estão na nossa base de fotos. No lugar da capa, um cartão desenhado pelo site com o nome do jogo e a cor da loja. Confira na loja antes de comprar.</p>
  {f'<ul class="cupons">{sem_foto_html}</ul>' if sem_foto_html else '<p class="vazio">Nenhuma promoção sem foto nesta leitura.</p>'}
 </section>
 <section aria-labelledby="h-arm">
  <h2 id="h-arm">Desconto de mentira</h2>
  <p class="sub">Ofertas em que a loja anuncia 20% ou mais de desconto entre o preço "de" e o "por", mas o preço de hoje está menos de 20% abaixo da média real.</p>
  {f'<ul class="arms">{arm_html}</ul>' if arm_html else '<p class="vazio">Nenhuma armadilha nesta leitura.</p>'}
 </section>
 <details class="bk-info">
  <summary>Como calculamos o desconto</summary>
  <div class="dentro"><ul>
   <li><b>Referência:</b> média aparada dos pontos diários de menor preço de jogo novo dos últimos 180 dias (ou do período disponível, marcado como base curta). A média é aparada: tiramos os 10% de preços mais altos e os 10% mais baixos do histórico e fazemos a conta com o resto.</li>
   <li><b>Desconto real:</b> (referência menos preço de hoje) dividido pela referência. Entra com 20% ou mais.</li>
   <li><b>Qualidade:</b> nota 7,0 ou mais no BGG, ou jogo premiado no Golden Geek, Spiel des Jahres ou Kennerspiel.</li>
   <li><b>Lojas:</b> só jogo novo de loja que anuncia no Compara Jogos. Oferta abaixo de 45% da referência é descartada como provável anúncio de outro produto.</li>
   <li><b>Jogo base e expansão</b> aparecem separados.</li>
  </ul></div>
 </details>
 <details class="bk-info">
  <summary>Antes de comprar: limites do radar</summary>
  <div class="dentro">
   <p><b>Base curta.</b> O histórico vem das páginas públicas do Compara Jogos, que mostram 30 dias. Gravamos um ponto por
   dia desde 03/11/2026 até completar 180 dias; até lá, cada oferta mostra quantos dias de base a conta usou{f" (hoje, a partir de {curta} dias)" if curta else ""}.</p>
   <p><b>Amazon e Mercado Livre.</b> Os sites não deixam robôs lerem as páginas. A Amazon entra pelo Keepa, só com produto
   vendido pela própria Amazon, e o Mercado Livre pela API oficial, só com loja oficial ou MercadoLíder, quando essas fontes
   estão ligadas. Promoções dessas e de outras grandes lojas postadas no Promobit aparecem numa seção à parte, com o vendedor
   ainda não conferido. Shopee e vendedores avulsos ficam de fora.</p>
   <p><b>Preço conferido na loja.</b> Antes de publicar, o robô abre a página do produto na própria loja e lê o preço e o
   estoque. Quando a página mostra o preço à vista (Pix), é ele que vale, com o aviso "à vista" na oferta; no cartão
   sai mais caro. Onde a página não mostra, fica o preço de tabela. Lojas que
   bloqueiam robôs ficam com o preço informado ao Compara Jogos.</p>
   <p><b>Confira antes de pagar.</b> Frete não é verificado pelo robô, e cupom só é testado onde a loja permite. Preço muda rápido: cada oferta mostra a hora
   em que o preço foi lido.</p>
  </div>
 </details>
</main>
{rodape(pre)}
{JS}
{JS_ENVIO}"""
    ld = seo.script({"@type": "CollectionPage", "@id": url, "url": url, "name": titulo, "inLanguage": "pt-BR",
                     "dateModified": agora_.isoformat(timespec="minutes")},
                    seo.trilha(("Início", f"{SITE}/"), ("Ofertas Elite", url)))
    descr_curta = (f"{total} jogos de tabuleiro até {pct(maior)} abaixo do preço médio real. Desconto calculado sobre o histórico, "
                   "não sobre o preço \"de\" da loja. Atualizado a cada 30 minutos.") if melhor else None
    descr = descr_curta or ("Radar de ofertas de jogos de tabuleiro com desconto real de 20% ou mais sobre a média aparada do histórico "
             "de preços, com nota BGG, loja, link e horário da verificação.")
    if melhor:  # título da prévia do link (WhatsApp, redes): o número do dia chama o clique
        titulo = f"Ofertas Elite: jogos de tabuleiro até {pct(maior)} abaixo do preço médio"
    # cartão de prévia do WhatsApp com os números e as capas das três melhores ofertas (tools/black/cartao_black.py);
    # o ?v= muda quando o cartão muda, para o WhatsApp e as redes buscarem a imagem nova
    og_img = f"{SITE}/img/og/capa-premios.jpg"
    try:
        import hashlib
        import cartao_black
        arq = cartao_black.gerar(top[:5], total, maior, agora_.strftime("%d/%m"))
        og_img = f"{SITE}/img/black/{arq.name}?v={hashlib.md5(arq.read_bytes()).hexdigest()[:8]}"
    except Exception as ex:  # sem o cartão, a página segue com a imagem antiga
        print("aviso: cartão da Black não gerado:", ex)
    (ROOT / "black").mkdir(exist_ok=True)
    (ROOT / "black" / "index.html").write_text(pagina(titulo, descr, url, og_img, pre, corpo,
                                                      head_extra="\n" + CSS, jsonld=ld), encoding="utf-8")
    print(f"ok black/index.html: {total} jogos com desconto real ({len(melhor)} bem avaliados, {n_outras} em outras promoções), {len(armadilhas)} armadilhas")


# Formulários do Ofertas Elite: promoção indicada por leitor e feed de loja. Enviam para /black/enviar (função do site,
# que grava no bucket); o robô confere tudo antes de publicar (tools/black/envios.py).
JS_ENVIO = r"""<style>
.env-f{display:grid;gap:10px;max-width:560px;margin:12px 0 0}
.env-f label{font-weight:800;font-size:.92rem}
.env-f input[type=url],.env-f input[type=text]{width:100%;box-sizing:border-box;min-height:48px;padding:10px 14px;border-radius:12px;border:1px solid #4a4f58;background:#0c0e12;color:#fff;font:inherit;font-size:1rem}
.env-f input:focus-visible,.env-f button:focus-visible{outline:3px solid #e3b23c;outline-offset:2px}
.env-f button{min-height:52px;padding:12px 18px;border-radius:14px;border:0;background:#e3b23c;color:#111;font:inherit;font-weight:900;font-size:1.02rem;cursor:pointer}
.env-f button[disabled]{opacity:.6;cursor:wait}
.env-f .env-isca{position:absolute;left:-9999px;width:1px;height:1px;opacity:0}
.env-msg{margin:4px 0 0;font-weight:700;min-height:1.4em}.env-msg.ok{color:#3ddc84}.env-msg.erro{color:#ff8094}
.env-claro input[type=url],.env-claro input[type=text]{background:#fff;color:#111;border-color:#b9bec8}.env-claro .env-msg.ok{color:#157a43}.env-claro .env-msg.erro{color:#a3122a}
</style>
<script>
(function(){
  document.querySelectorAll('form.env-f').forEach(function(f){
    f.addEventListener('submit',function(ev){
      ev.preventDefault();
      var msg=f.querySelector('.env-msg'),bt=f.querySelector('button'),d={tipo:f.dataset.tipo};
      f.querySelectorAll('input[name]').forEach(function(i){d[i.name]=i.value.trim();});
      msg.className='env-msg';msg.textContent='Enviando...';bt.disabled=true;
      fetch('/black/enviar',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(d)})
        .then(function(r){return r.json().catch(function(){return {};}).then(function(j){return {ok:r.ok,j:j};});})
        .then(function(x){
          if(x.ok){msg.className='env-msg ok';msg.textContent=f.dataset.ok;f.reset();}
          else{msg.className='env-msg erro';msg.textContent=x.j.erro||'Não deu certo agora. Tente de novo em alguns minutos.';}
        })
        .catch(function(){msg.className='env-msg erro';msg.textContent='Sem conexão. Tente de novo.';})
        .then(function(){bt.disabled=false;});
    });
  });
})();
</script>"""


def robo():
    """Página /black/robo/: quem é o robô do Ofertas Elite, o que ele lê e como a loja pede ajuste ou exclusão."""
    import lojas
    pre = "../../"
    url = f"{SITE}/black/robo/"
    titulo = "Robô do Ofertas Elite: o que ele lê e como falar com a gente"
    corpo = f"""{cabecalho(pre, "Ofertas Elite", sub=True)}
<main id="conteudo" class="in"><div class="nota guia bk">
 {trilha(("Início", pre), ("Ofertas Elite", f"{pre}black/"), ("Robô", ""))}
 <article class="bloco">
  <h1>Robô do Ofertas Elite</h1>
  <p class="lide">Se você tem uma loja e viu <b>EliteBoardgamers/1.0</b> no registro do seu servidor, é o robô do
  <a class="mais-g" href="{pre}black/">Ofertas Elite</a>, o radar de ofertas de jogos de tabuleiro da Elite Boardgamers.
  Ele leva gente para a sua loja: cada oferta do radar tem link direto para a página do produto.</p>
 </article>
 <section class="bloco"><h2>O que ele faz</h2><ul class="lista" style="display:grid;gap:10px;padding-left:20px;list-style:disc">
  <li>Lê as páginas de listagem de jogos e de promoções da loja (as mesmas que o cliente vê) no máximo 2 vezes por dia, para achar promoções.</li>
  <li>Abre a página de produtos que já estão no nosso radar, para conferir preço e estoque antes de publicar a oferta.</li>
  <li>Abre a página inicial e a de promoções no máximo 3 vezes por dia, para ver cupons que a loja anuncia.</li>
  <li>Na leitura completa, espera 6 segundos entre uma página e outra da mesma loja, não passa de {lojas.LIMITE_DIA} páginas por dia por loja e reaproveita por 12 horas o preço que já leu.</li>
  <li>Na leitura rápida, que confere ofertas novas, espera 2 segundos entre páginas da mesma loja e abre só as ofertas candidatas do momento.</li>
  <li>Não faz login, não fecha pedido e não preenche formulário.</li>
 </ul></section>
 <section class="bloco"><h2>O que ele respeita</h2><ul class="lista" style="display:grid;gap:10px;padding-left:20px;list-style:disc">
  <li>O seu robots.txt, tanto para <code>EliteBoardgamers</code> quanto para os robôs da Anthropic (<code>ClaudeBot</code>, <code>Claude-User</code>), porque o radar é operado com o Claude.</li>
  <li>Bloqueio: se a loja responder 401, 403 ou 429, o robô para de visitar a loja naquela leitura; na leitura completa, fica 48 horas sem visitar. Ele nunca troca de identidade nem de endereço para insistir.</li>
 </ul></section>
 <section class="bloco"><h2>Quer ajustar ou sair?</h2>
  <p class="criterio">Para o robô não visitar a sua loja, basta pôr no robots.txt:</p>
  <pre style="background:#fff;border:1px solid var(--paper-line);border-radius:8px;padding:12px;overflow-x:auto">User-agent: EliteBoardgamers
Disallow: /</pre>
  <p class="criterio">Prefere que a gente leia um arquivo só, uma vez por dia, em vez das páginas? Mande o link do seu feed de produtos
  (o mesmo do Google Shopping) pelo <a class="mais-g" href="../lojista/">formulário para lojistas</a>.
  Com o feed, todos os seus jogos entram no radar e a sua loja recebe menos visitas do robô.</p>
 </section>
</div></main>
{rodape(pre)}"""
    ld = seg_ld = seo.script({"@type": "WebPage", "@id": url, "url": url, "name": titulo, "inLanguage": "pt-BR"},
                             seo.trilha(("Início", f"{SITE}/"), ("Ofertas Elite", f"{SITE}/black/"), ("Robô", url)))
    descr = "O que o robô do Ofertas Elite lê nas lojas, com que frequência, o que ele respeita e como pedir ajuste ou exclusão."
    (ROOT / "black" / "robo").mkdir(parents=True, exist_ok=True)
    (ROOT / "black" / "robo" / "index.html").write_text(pagina(titulo, descr, url, f"{SITE}/img/og/capa-premios.jpg", pre, corpo,
                                                               head_extra="\n" + CSS, jsonld=ld), encoding="utf-8")


def lojista():
    """Página /black/lojista/: a loja manda o link do feed de produtos e entra no radar sem visita do robô."""
    pre = "../../"
    url = f"{SITE}/black/lojista/"
    titulo = "Sou lojista: coloque a sua loja no Ofertas Elite"
    corpo = f"""{cabecalho(pre, "Ofertas Elite", sub=True)}
<main id="conteudo" class="in"><div class="nota guia bk">
 {trilha(("Início", pre), ("Ofertas Elite", f"{pre}black/"), ("Sou lojista", ""))}
 <article class="bloco">
  <h1>Coloque a sua loja no Ofertas Elite</h1>
  <p class="lide">O <a class="mais-g" href="{pre}black/">Ofertas Elite</a> mostra as promoções de jogos de tabuleiro com link direto
  para a página do produto na loja. É de graça, não tem comissão e não tem cadastro: basta o link do feed de produtos da sua loja.</p>
 </article>
 <section class="bloco"><h2>Como funciona</h2><ul class="lista" style="display:grid;gap:10px;padding-left:20px;list-style:disc">
  <li>O feed de produtos é o arquivo que a sua plataforma gera para o Google Shopping, com nome, preço, estoque e link de cada produto. As plataformas de loja virtual mais usadas geram esse arquivo sozinhas: procure por "Google Shopping", "feed de produtos" ou "XML" no painel da sua loja.</li>
  <li>O robô lê esse arquivo no máximo duas vezes por dia. As páginas da sua loja não recebem visita do robô por causa do feed.</li>
  <li>Os jogos da sua loja que estiverem com desconto real sobre o histórico de preços aparecem no radar, com o nome da loja e o link direto para o produto.</li>
  <li>O robô confere o arquivo antes de aceitar. Se a sua loja ainda não é acompanhada pelo radar, a gente confirma o pedido com você antes de publicar.</li>
 </ul></section>
 <section class="bloco env-claro"><h2>Enviar o feed</h2>
  <form class="env-f" data-tipo="loja" data-ok="Recebido! O robô vai conferir o arquivo. Se estiver tudo certo, a loja entra no radar nas próximas horas." novalidate>
   <label for="lj-nome">Nome da loja</label>
   <input id="lj-nome" name="loja" type="text" required minlength="2" maxlength="60" autocomplete="organization">
   <label for="lj-feed">Link do feed de produtos (começa com https://)</label>
   <input id="lj-feed" name="feed" type="url" inputmode="url" required maxlength="400" placeholder="https://sualoja.com.br/feed.xml" autocomplete="off">
   <label for="lj-contato">Contato para a gente falar com você (opcional: e-mail ou Instagram)</label>
   <input id="lj-contato" name="contato" type="text" maxlength="120" autocomplete="email">
   <input class="env-isca" name="isca" type="text" tabindex="-1" autocomplete="off" aria-hidden="true">
   <button type="submit">Enviar o feed da loja</button>
   <p class="env-msg" role="status" aria-live="polite"></p>
  </form>
  <p class="criterio">O contato não é publicado: serve só para a gente responder. Para sair do radar a qualquer momento, veja a página do <a class="mais-g" href="../robo/">robô do Ofertas Elite</a>.</p>
 </section>
</div></main>
{rodape(pre)}
{JS_ENVIO}"""
    ld = seo.script({"@type": "WebPage", "@id": url, "url": url, "name": titulo, "inLanguage": "pt-BR"},
                    seo.trilha(("Início", f"{SITE}/"), ("Ofertas Elite", f"{SITE}/black/"), ("Sou lojista", url)))
    descr = "Loja de jogos de tabuleiro: mande o link do feed de produtos e apareça no Ofertas Elite, de graça, sem visita do robô às suas páginas."
    (ROOT / "black" / "lojista").mkdir(parents=True, exist_ok=True)
    (ROOT / "black" / "lojista" / "index.html").write_text(pagina(titulo, descr, url, f"{SITE}/img/og/capa-premios.jpg", pre, corpo,
                                                                  head_extra="\n" + CSS, jsonld=ld), encoding="utf-8")
