#!/usr/bin/env python3
"""
Coletor Kick -> candidatos para o Bot 1.

ATENCAO: o Kick nao tem endpoint publico oficial para listar clipes por jogo.
Este coletor usa a API INTERNA do site, que nao e documentada e pode mudar
sem aviso. Isso e uma escolha consciente, nao um descuido.

Por isso o modulo e construido para FALHAR ALTO:
  - os endpoints ficam isolados em ENDPOINTS, faceis de trocar
  - `--diagnostico` testa os endpoints e mostra o formato da resposta, para
    voce consertar o parser quando o Kick mexer em alguma coisa
  - nenhuma falha derruba o lote: o Kick e material ADICIONAL

Uso:
    python coletor_kick.py --diagnostico          # a API ainda responde?
    python coletor_kick.py --horas 24 --saida entrada/candidatos_kick.json
"""

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

# O terminal do Windows nao usa UTF-8 por padrao, e titulo de live vem cheio
# de emoji. Sem isto o print levanta UnicodeEncodeError e derruba o script
# inteiro por causa de um caractere decorativo. "replace" troca o que nao
# couber por "?": perder um emoji num diagnostico nao custa nada.
for _fluxo in (sys.stdout, sys.stderr):
    try:
        _fluxo.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass

JOGO = "Grand Theft Auto VI"
FUSO = timezone(timedelta(hours=-3))
MARGEM_ANTES, MARGEM_DEPOIS, ALVO_MIN = 12, 8, 45

# ---------------------------------------------------------------------------
# PONTO DE MANUTENCAO. Quando o Kick quebrar, e aqui que se mexe.
# Rode --diagnostico para ver qual ainda responde e com que formato.
# ---------------------------------------------------------------------------
ENDPOINTS = {
    # O parametro ?category= de /api/v2/clips e IGNORADO pelo Kick: a feed
    # volta misturada (Just Chatting, cassino, IRL). Verificado em campo.
    # Este caminho respeita a categoria, mas ainda vaza ~10%: filtre sempre
    # por category.slug no codigo.
    "clipes_por_categoria": "https://kick.com/api/v2/categories/{slug}/clips?{query}",
    "clipes_do_canal": "https://kick.com/api/v2/channels/{slug}/clips?{query}",
    "categoria": "https://kick.com/api/v1/subcategories/{slug}",
    "canal": "https://kick.com/api/v2/channels/{slug}",
    # Verificado em campo em 30/11/2026 via --achar. Se parar de responder,
    # e aqui que se mexe.
    "busca": "https://kick.com/api/search?searched_word={busca}",
}

# Quantas paginas de clipes puxar. Uma pagina sao ~20 clipes, e uns 10%
# saem fora de categoria, entao 1 pagina e pouco para o GTA 6 em 24h.
PAGINAS_MAX = 5
CATEGORIA_GTA = "grand-theft-auto-vi"

# O Kick fica atras de Cloudflare e recusa requisicao sem cara de navegador.
CABECALHOS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
}


def buscar(url, timeout=25):
    """Devolve (dados, erro). Nunca levanta excecao: Kick e opcional."""
    try:
        with urlopen(Request(url, headers=CABECALHOS), timeout=timeout) as r:
            return json.loads(r.read().decode()), None
    except HTTPError as e:
        corpo = e.read().decode(errors="replace")[:200]
        if e.code in (403, 503):
            return None, f"HTTP {e.code} — provavelmente Cloudflare bloqueando"
        return None, f"HTTP {e.code}: {corpo}"
    except URLError as e:
        return None, f"rede: {e.reason}"
    except json.JSONDecodeError:
        return None, "resposta nao e JSON (pagina de desafio do Cloudflare?)"


def diagnostico():
    """Os endpoints ainda respondem? Com que formato?"""
    print("Testando os endpoints internos do Kick...\n")
    ok = 0
    for nome, molde in ENDPOINTS.items():
        url = molde.format(
            slug=CATEGORIA_GTA,
            query=urlencode({"sort": "view", "time": "day"}),
        )
        dados, erro = buscar(url)
        if erro:
            print(f"  [FALHOU] {nome}\n            {erro}")
            continue
        ok += 1
        print(f"  [OK] {nome}")
        if isinstance(dados, dict):
            print(f"       chaves: {sorted(dados.keys())[:12]}")
            for chave in ("clips", "data"):
                itens = dados.get(chave)
                if isinstance(itens, list) and itens:
                    print(f"       {chave}: {len(itens)} itens")
                    print(f"       campos de um item: "
                          f"{sorted(itens[0].keys())[:20]}")
                    break
        elif isinstance(dados, list) and dados:
            print(f"       lista de {len(dados)}; "
                  f"campos: {sorted(dados[0].keys())[:20]}")
    print(f"\n{ok} de {len(ENDPOINTS)} endpoints responderam.")
    if ok == 0:
        print("\nTodos falharam. Duas causas prováveis:")
        print("  1. O Cloudflare passou a exigir desafio de navegador.")
        print("  2. O Kick mudou os caminhos da API interna.")
        print("Em qualquer dos casos: NAO improvise outra fonte.")
        print("Avise e siga o lote só com Twitch e YouTube.")
    return ok


def extrair_clipes(dados):
    """Os clipes de uma resposta, aceitando mais de um nome de campo."""
    if isinstance(dados, list):
        return dados
    if not isinstance(dados, dict):
        return []
    for chave in ("clips", "data", "items"):
        itens = dados.get(chave)
        if isinstance(itens, list):
            return itens
    return []


def extrair_cursor(dados):
    """O cursor da proxima pagina, se houver. Nome do campo varia."""
    if not isinstance(dados, dict):
        return None
    for chave in ("nextCursor", "next_cursor", "cursor"):
        v = dados.get(chave)
        if v not in (None, "", 0, "0"):
            return str(v)
    return None


def coletar_paginas(slug, paginas_max=PAGINAS_MAX, por_pagina_sort="view"):
    """Segue o cursor por varias paginas.

    Devolve (clipes, erro, paginas_lidas). Falha na PRIMEIRA pagina e erro de
    verdade: sem material nenhum. Falha numa pagina seguinte so interrompe a
    paginacao - fica o que ja veio, porque Kick e material adicional.
    """
    clipes, cursor, paginas = [], None, 0
    vistos = set()
    for _ in range(max(1, paginas_max)):
        params = {"sort": por_pagina_sort, "time": "day"}
        if cursor:
            params["cursor"] = cursor
        url = ENDPOINTS["clipes_por_categoria"].format(
            slug=slug, query=urlencode(params))
        dados, erro = buscar(url)
        if erro:
            if paginas == 0:
                return [], erro, 0
            print(f"[aviso] pagina {paginas + 1} do Kick falhou ({erro}). "
                  f"Seguindo com {len(clipes)} clipes.", file=sys.stderr)
            break
        itens = extrair_clipes(dados)
        if not itens:
            break
        novos = 0
        for it in itens:
            cid = it.get("id") or it.get("clip_id")
            # O cursor do Kick as vezes devolve a mesma pagina. Sem isso,
            # da para somar o mesmo clipe 5 vezes e achar que ha material.
            if cid is not None and cid in vistos:
                continue
            if cid is not None:
                vistos.add(cid)
            clipes.append(it)
            novos += 1
        paginas += 1
        cursor = extrair_cursor(dados)
        if not cursor or novos == 0:
            break
    return clipes, None, paginas


def coletar_canal(slug, paginas_max=2):
    """Clipes de UM canal, pela aba de clipes dele.

    Por que isto existe: a feed da categoria e ordenada por views no mundo
    todo, e canal BR nao compete com gringo de milhao de seguidor. Numa
    coleta de teste de 24h vieram 66 clipes de GTA e ZERO brasileiro. Ir
    direto no canal e o unico jeito de achar o material BR, que e o motivo
    de o Kick estar no pipeline.
    """
    clipes, cursor, paginas = [], None, 0
    vistos = set()
    for _ in range(max(1, paginas_max)):
        params = {"sort": "view", "time": "day"}
        if cursor:
            params["cursor"] = cursor
        url = ENDPOINTS["clipes_do_canal"].format(
            slug=slug, query=urlencode(params))
        dados, erro = buscar(url)
        if erro:
            print(f"[aviso] clipes de {slug} falharam ({erro}).",
                  file=sys.stderr)
            break
        itens = extrair_clipes(dados)
        if not itens:
            break
        novos = 0
        for it in itens:
            cid = it.get("id") or it.get("clip_id")
            if cid is not None and cid in vistos:
                continue
            if cid is not None:
                vistos.add(cid)
            clipes.append(it)
            novos += 1
        paginas += 1
        cursor = extrair_cursor(dados)
        if not cursor or novos == 0:
            break
    return clipes


def achar_canal(busca):
    """Procura o slug do canal, em vez de chutar.

    Serve para o caso que o --verificar-canais pega: slug que existe mas e
    de outra pessoa (homonimo com 7 seguidores, por exemplo).
    """
    url = ENDPOINTS["busca"].format(busca=quote(busca))
    dados, erro = buscar(url)
    achou = []
    if isinstance(dados, dict):
        for chave in ("channels", "users", "data"):
            itens = dados.get(chave)
            if isinstance(itens, list):
                achou = itens
                break
    if erro or not achou:
        print(f"[erro] a busca do Kick nao respondeu como esperado "
              f"({erro or 'formato desconhecido'}).", file=sys.stderr)
        print(f"       Procure na mao: abra kick.com e busque {busca!r}.",
              file=sys.stderr)
        print("       Confira seguidores antes de por na lista: slug de "
              "homonimo existe e nao da erro.", file=sys.stderr)
        return False
    print(f"\nCanais encontrados para {busca!r}:\n")
    for it in achou[:10]:
        slug = it.get("slug") or (it.get("user") or {}).get("username") or "?"
        seg = it.get("followers_count") or it.get("followersCount")
        print(f"  {slug:24} seguidores={seg}")
        print(f"    https://kick.com/{slug}")
    print("\nPonha o slug na lista canais_br de canais_kick.json. "
          "Seguidor baixo = provavelmente homonimo.\n")
    return True


def verificar_canais(caminho="canais_kick.json"):
    """Confere se cada slug da lista BR existe no Kick.

    Importa porque a comparacao e por slug exato: se o arquivo diz "kosky" e
    o canal e "koskyy", o clipe cai na cota internacional SEM AVISO. Erro de
    digitacao aqui nao da erro, da material errado no lote.
    """
    canais = sorted(carregar_canais_br(caminho))
    if not canais:
        print(f"[erro] {caminho} ausente ou sem canais.", file=sys.stderr)
        return False
    print(f"Conferindo {len(canais)} canais de {caminho}\n")
    ok = True
    for slug in canais:
        dados, erro = buscar(ENDPOINTS["canal"].format(slug=slug))
        if erro or not isinstance(dados, dict) or not dados.get("id"):
            print(f"  [X] {slug:20} NAO resolveu ({erro or 'sem id na resposta'})")
            print(f"      confira o slug em https://kick.com/{slug}")
            ok = False
            continue
        user = (dados.get("user") or {}).get("username") or slug
        seguidores = dados.get("followers_count")
        viva = "AO VIVO" if dados.get("livestream") else ""
        print(f"  [ok] {slug:20} {user}  seguidores={seguidores}  {viva}")
    if not ok:
        print("\nCanal que nao resolve nao entra na cota BR: o clipe dele sai "
              "como internacional e com legenda.", file=sys.stderr)
    return ok


def extrair(item):
    """Normaliza um clipe do Kick, tolerando variacao de nome de campo.

    A API interna ja trocou nomes antes, entao cada campo tem alternativas.
    """
    def pega(*nomes, padrao=None):
        for n in nomes:
            if isinstance(item, dict) and item.get(n) is not None:
                return item[n]
        return padrao

    canal = pega("channel", padrao={}) or {}
    criador = (canal.get("slug") or canal.get("username")
               or pega("channel_slug", "creator", padrao=""))
    clipe_id = pega("id", "clip_id", padrao="")
    categoria = pega("category", padrao={}) or {}
    return {
        "id": str(clipe_id),
        "categoria_slug": (categoria.get("slug") if isinstance(categoria, dict)
                           else None) or pega("category_slug", padrao=""),
        "categoria_nome": (categoria.get("name") if isinstance(categoria, dict)
                           else None) or "",
        "criador": criador,
        "clipador": (pega("creator", padrao={}) or {}).get("username")
                    if isinstance(pega("creator"), dict) else pega("creator"),
        "titulo": pega("title", padrao=""),
        "views": int(pega("views", "view_count", padrao=0) or 0),
        "duracao": float(pega("duration", padrao=0) or 0),
        "criado_em": pega("created_at", "started_at", padrao=""),
        "url": (f"https://kick.com/{criador}/clips/{clipe_id}"
                if criador and clipe_id else pega("clip_url", padrao="")),
    }


def carregar_canais_br(caminho="canais_kick.json"):
    """Canais BR do Kick. O Kick NAO informa idioma do canal, entao sem esta
    lista todo clipe estrangeiro entraria na cota brasileira sem legenda."""
    import os
    if not os.path.exists(caminho):
        return set()
    dados = json.load(open(caminho, encoding="utf-8"))
    return {c.lower() for c in dados.get("canais_br", [])}


def normalizar(c, agora, canais_br=frozenset()):
    try:
        criado = datetime.strptime(
            c["criado_em"][:19].replace("Z", ""), "%Y-%m-%dT%H:%M:%S"
        ).replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        criado = agora
    eh_br = c["criador"].lower() in canais_br
    horas = max((agora - criado).total_seconds() / 3600, 0.25)
    dur = round(c["duracao"], 1)
    m, s = divmod(int(round(dur)), 60)

    return {
        "plataforma": "kick",
        "fonte_coleta": "kick_api_interna",
        "jogo": JOGO,
        "link": c["url"],
        "titulo_original": c["titulo"],
        "criador": c["criador"],
        "clipador": c["clipador"],
        "categoria_kick": c.get("categoria_nome") or c.get("categoria_slug"),
        "idioma": "pt" if eh_br else "desconhecido",
        "origem": "br" if eh_br else "internacional",
        "precisa_legenda_ptbr": not eh_br,
        "views": c["views"],
        "publicado_em": criado.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "horas_desde_publicacao": round(horas, 2),
        "views_por_hora": round(c["views"] / horas, 1),
        "duracao_s": dur,
        "clipe_pronto": True,
        "fonte_do_timestamp": "clipe_kick",
        "entrada": "00:00",
        "saida": f"{m:02d}:{s:02d}",
        "precisa_contexto": dur < ALVO_MIN,
        # O Kick nao expoe offset do clipe dentro do VOD: nao da para esticar.
        "contexto_recuperavel": False,
        "vod_url": None,
        "video_id": None,
        "vod_offset_s": None,
        "vod_entrada_s": None,
        "vod_saida_s": None,
        "vod_longo": False,
        "janela_total_s": None,
        "permissao": "desconhecido",
        "clipes_do_mesmo_momento": 1,
        "clipadores": [c["clipador"]] if c["clipador"] else [],
        "clipadores_distintos": 1 if c["clipador"] else 0,
        "views_do_momento": c["views"],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--diagnostico", action="store_true")
    ap.add_argument("--verificar-canais", action="store_true",
                    help="confere se os slugs de canais_kick.json existem")
    ap.add_argument("--horas", type=int, default=24)
    ap.add_argument("--min-views", type=int, default=50)
    ap.add_argument("--teto", type=int, default=30)
    ap.add_argument("--paginas-canal", type=int, default=2,
                    help="paginas de clipes por canal BR (padrao 2)")
    ap.add_argument("--paginas", type=int, default=PAGINAS_MAX,
                    help=f"paginas de clipes a puxar (padrao {PAGINAS_MAX})")
    ap.add_argument("--achar", metavar="NOME",
                    help="procura o slug de um canal no Kick")
    ap.add_argument("--saida", default="entrada/candidatos_kick.json")
    a = ap.parse_args()

    if a.diagnostico:
        sys.exit(0 if diagnostico() else 1)
    if a.verificar_canais:
        sys.exit(0 if verificar_canais() else 1)
    if a.achar:
        sys.exit(0 if achar_canal(a.achar) else 1)

    agora = datetime.now(timezone.utc)
    canais_br = carregar_canais_br()
    if not canais_br:
        print("[aviso] canais_kick.json ausente ou vazio: TODO clipe vai sair "
              "como internacional e com precisa_legenda_ptbr=true.",
              file=sys.stderr)
    brutos, erro, paginas = coletar_paginas(CATEGORIA_GTA, a.paginas)

    if erro:
        # Falha do Kick NAO derruba o lote. Grava o motivo e sai limpo.
        saida = {
            "coletado_em": datetime.now(FUSO).isoformat(timespec="seconds"),
            "fonte": "kick_api_interna",
            "falhou": True,
            "motivo": erro,
            "candidatos_br": [],
            "candidatos_internacional": [],
            "nota_para_o_agente": (
                "A coleta do Kick falhou nesta rodada. Isso e esperado de "
                "tempos em tempos: a API usada nao e oficial. Siga o lote "
                "apenas com Twitch e YouTube."
            ),
        }
        with open(a.saida, "w", encoding="utf-8") as f:
            json.dump(saida, f, ensure_ascii=False, indent=2)
        print(f"[FALHOU] Kick: {erro}", file=sys.stderr)
        print("         Rode --diagnostico para ver o que mudou.",
              file=sys.stderr)
        print("         O lote segue com Twitch e YouTube.", file=sys.stderr)
        sys.exit(0)

    # A feed da categoria e dominada por canal gringo grande. Para achar BR
    # e preciso bater em cada canal da lista.
    ids_vistos = {it.get("id") or it.get("clip_id") for it in brutos}
    por_canal = 0
    for slug in sorted(canais_br):
        for it in coletar_canal(slug, a.paginas_canal):
            cid = it.get("id") or it.get("clip_id")
            if cid is not None and cid in ids_vistos:
                continue
            if cid is not None:
                ids_vistos.add(cid)
            brutos.append(it)
            por_canal += 1
    if canais_br:
        print(f"[ok] +{por_canal} clipes vindos dos {len(canais_br)} canais BR",
              file=sys.stderr)

    limite = agora - timedelta(hours=a.horas)

    # Contadores de descarte. Sem eles, "0 candidatos BR" nao diz se faltou
    # material, se as views estavam baixas ou se o clipe era longo demais.
    descartes = {"fora_de_categoria": 0, "sem_url": 0, "poucas_views": 0,
                 "duracao": 0, "antigo": 0}
    cands = []
    for item in brutos:
        c = extrair(item)
        # O endpoint de categoria ainda vaza outros jogos e Just Chatting.
        # Sem este filtro entram cassino, IRL e conteudo sexualizado.
        if c["categoria_slug"] and c["categoria_slug"] != CATEGORIA_GTA:
            descartes["fora_de_categoria"] += 1
            continue
        if not c["url"]:
            descartes["sem_url"] += 1
            continue
        if c["views"] < a.min_views:
            descartes["poucas_views"] += 1
            continue
        if not (8 <= c["duracao"] <= 60):
            descartes["duracao"] += 1
            continue
        n = normalizar(c, agora, canais_br)
        if datetime.strptime(n["publicado_em"], "%Y-%m-%dT%H:%M:%SZ").replace(
                tzinfo=timezone.utc) < limite:
            descartes["antigo"] += 1
            continue
        cands.append(n)

    cands.sort(key=lambda x: -x["views_por_hora"])
    br = [c for c in cands if c["origem"] == "br"][: a.teto]
    intl = [c for c in cands if c["origem"] == "internacional"][: a.teto]
    for grupo in (br, intl):
        n = len(grupo)
        for i, c in enumerate(grupo):
            c["tracao_relativa"] = round(100 * (n - i) / n) if n else 0

    saida = {
        "coletado_em": datetime.now(FUSO).isoformat(timespec="seconds"),
        "fonte": "kick_api_interna",
        "falhou": False,
        "janela_horas": a.horas,
        "total_bruto": len(brutos),
        "paginas_lidas": paginas,
        "clipes_vindos_dos_canais_br": por_canal,
        "descartes": descartes,
        "candidatos_br": br,
        "candidatos_internacional": intl,
        "nota_para_o_agente": (
            "FONTE KICK. Clipes prontos, como os da Twitch. DIFERENCA "
            "IMPORTANTE: o Kick nao expoe o offset do clipe dentro do VOD, "
            "entao contexto_recuperavel e sempre false e clipe curto NAO da "
            "para esticar. Nesses, penalize como manda a rubrica. "
            "clipadores_distintos aqui e 1 ou 0: a API nao agrupa clipes do "
            "mesmo momento, entao esse campo NAO e sinal de pico nesta fonte. "
            "Pontue o pico pela transcricao. "
            "ORIGEM: o Kick nao informa o idioma do canal. A origem vem de uma "
            "lista de canais BR mantida a mao; canal fora dela sai como "
            "internacional por precaucao, mesmo que seja brasileiro. "
            "CONTEUDO: a feed do Kick traz mais material adulto e de cassino "
            "que a da Twitch. Inspecao visual antes de montar nao e opcional "
            "aqui."
        ),
    }
    with open(a.saida, "w", encoding="utf-8") as f:
        json.dump(saida, f, ensure_ascii=False, indent=2)
    print(f"[ok] Kick: {len(br)} BR + {len(intl)} internacionais de "
          f"{len(brutos)} brutos em {paginas} pagina(s) -> {a.saida}",
          file=sys.stderr)
    print(f"     descartes: {descartes}", file=sys.stderr)
    if not br and canais_br:
        print("     ZERO candidatos BR. Se repetir alguns dias, o Kick esta "
              "custando mais do que traz: ele entrou no pipeline por material "
              "brasileiro.", file=sys.stderr)
    if paginas < a.paginas:
        print(f"     O cursor acabou em {paginas} pagina(s): isso e todo o "
              f"material que a categoria tinha.", file=sys.stderr)


if __name__ == "__main__":
    main()
