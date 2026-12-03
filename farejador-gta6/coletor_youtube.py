#!/usr/bin/env python3
"""
Coletor YouTube -> candidatos para o Bot 1, usando o grafico de
"momentos mais revistos" (heatmap) como detector de pico.

A Twitch nos da o pico de graca: alguem apertou "clipar". O YouTube nao tem
isso -- mas tem o heatmap, que diz onde o publico VOLTOU a assistir. E um
sinal melhor em um aspecto: vem de todo mundo que viu o video, nao so de quem
clicou em clipar.

Nao precisa de chave de API. Tudo sai do yt-dlp.

Uso:
    python coletor_youtube.py --horas 48 --saida entrada/candidatos_yt.json

Os canais monitorados ficam em canais_youtube.json, que VOCE controla:

    {
      "canais": [
        {"nome": "alanzoka", "url": "https://www.youtube.com/@alanzoka"},
        {"nome": "Cellbit",  "url": "https://www.youtube.com/@Cellbit"}
      ]
    }

O coletor olha a aba /streams de cada canal (lives e VODs de live).
"""

import argparse
import json
import os
import re
import statistics
import subprocess
import sys
from datetime import datetime, timedelta, timezone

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

# Quanto do video antes e depois do pico entra na janela.
MARGEM_ANTES, MARGEM_DEPOIS = 12, 8
# Picos mais proximos que isso sao o mesmo momento.
DISTANCIA_MIN_PICOS = 45
# Palavras que indicam que o video e de GTA 6.
PADRAO_GTA = re.compile(r"\bgta\s*(6|vi)\b|grand theft auto\s*(6|vi)", re.I)


def ytdlp(args, timeout=180):
    """Chama o yt-dlp e devolve stdout. None em qualquer falha."""
    try:
        r = subprocess.run(
            ["yt-dlp", *args], capture_output=True, text=True, timeout=timeout
        )
        return r.stdout if r.returncode == 0 else None
    except FileNotFoundError:
        raise SystemExit("yt-dlp nao encontrado. Instale antes de rodar.")
    except subprocess.TimeoutExpired:
        return None


def listar_videos(canal_url, limite=10):
    """VODs recentes da aba /streams, sem baixar nada."""
    url = canal_url.rstrip("/") + "/streams"
    saida = ytdlp([
        "--flat-playlist", "--dump-json",
        "--playlist-end", str(limite),
        "--ignore-errors", url,
    ])
    if not saida:
        return []
    videos = []
    for linha in saida.splitlines():
        try:
            videos.append(json.loads(linha))
        except json.JSONDecodeError:
            continue
    return videos


def detalhes(video_id):
    """info JSON completo de um video, que e onde vem o heatmap."""
    saida = ytdlp([
        "--dump-json", "--skip-download", "--no-warnings",
        f"https://www.youtube.com/watch?v={video_id}",
    ])
    if not saida:
        return None
    try:
        return json.loads(saida)
    except json.JSONDecodeError:
        return None


def achar_picos(heatmap, max_picos=6, desvios=1.2):
    """Picos do grafico de 'mais revistos'.

    heatmap: lista de {start_time, end_time, value}, value normalizado 0..1.

    Um ponto e pico quando esta acima da media + N desvios E e maior que os
    vizinhos imediatos. Picos a menos de DISTANCIA_MIN_PICOS segundos um do
    outro sao o mesmo momento: fica o mais intenso.
    """
    if not heatmap or len(heatmap) < 5:
        return []

    valores = [p.get("value", 0) for p in heatmap]
    media = statistics.fmean(valores)
    desvio = statistics.pstdev(valores)
    if desvio == 0:
        return []  # grafico plano: nenhum momento se destaca
    corte = media + desvios * desvio

    brutos = []
    for i in range(1, len(heatmap) - 1):
        v = valores[i]
        if v >= corte and v >= valores[i - 1] and v >= valores[i + 1]:
            p = heatmap[i]
            brutos.append({
                "centro": (p["start_time"] + p["end_time"]) / 2,
                "intensidade": v,
                "forca_relativa": round(100 * (v - media) / desvio, 1),
            })

    brutos.sort(key=lambda x: -x["intensidade"])
    escolhidos = []
    for p in brutos:
        if all(abs(p["centro"] - e["centro"]) >= DISTANCIA_MIN_PICOS
               for e in escolhidos):
            escolhidos.append(p)
        if len(escolhidos) >= max_picos:
            break

    escolhidos.sort(key=lambda x: x["centro"])
    return escolhidos


def hhmmss(s):
    s = max(int(s), 0)
    return f"{s // 3600:02d}:{(s % 3600) // 60:02d}:{s % 60:02d}"


def montar_candidato(video, pico, agora, rank, total_picos, canal=None):
    vid = video["id"]
    centro = pico["centro"]
    dur_video = video.get("duration") or 0

    entrada = max(int(centro) - MARGEM_ANTES, 0)
    saida = int(centro) + MARGEM_DEPOIS
    if dur_video:
        saida = min(saida, int(dur_video))

    enviado = video.get("timestamp")
    criado = (datetime.fromtimestamp(enviado, timezone.utc) if enviado
              else agora)
    horas = max((agora - criado).total_seconds() / 3600, 0.25)
    views = video.get("view_count") or 0
    idioma = (canal or {}).get("idioma", "pt")

    return {
        "plataforma": "youtube",
        "fonte_coleta": "youtube_heatmap",
        "jogo": JOGO,
        "link": f"https://www.youtube.com/watch?v={vid}&t={entrada}s",
        "titulo_original": video.get("title", ""),
        "criador": video.get("uploader") or video.get("channel") or "",
        "clipador": None,
        # O idioma vem da lista de canais, nao do YouTube: a API nao diz em
        # que lingua o cara fala. Criador BR pode fazer conteudo em ingles,
        # entao quem decide e o campo "idioma" de canais_youtube.json.
        "idioma": idioma,
        "origem": "br" if idioma == "pt" else "internacional",
        "precisa_legenda_ptbr": idioma != "pt",
        "views": views,
        "publicado_em": criado.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "horas_desde_publicacao": round(horas, 2),
        "views_por_hora": round(views / horas, 1),
        "duracao_s": saida - entrada,
        "clipe_pronto": False,
        "fonte_do_timestamp": "heatmap_youtube",
        "entrada": "00:00",
        "saida": None,
        "precisa_contexto": False,
        "contexto_recuperavel": True,
        "vod_url": f"https://www.youtube.com/watch?v={vid}",
        "video_id": vid,
        "vod_offset_s": int(centro),
        "vod_entrada_s": entrada,
        "vod_saida_s": saida,
        "vod_entrada_hms": hhmmss(entrada),
        "vod_saida_hms": hhmmss(saida),
        "vod_duracao_s": int(dur_video) if dur_video else None,
        "vod_longo": False,
        "janela_total_s": saida - entrada,
        "permissao": "desconhecido",
        # Equivalencias com o schema da Twitch, para o Bot 1 nao precisar
        # saber de onde veio. O heatmap substitui o contador de clipadores.
        "clipes_do_mesmo_momento": 1,
        "clipadores": [],
        "clipadores_distintos": 0,
        "views_do_momento": views,
        "pico_heatmap_forca": pico["forca_relativa"],
        "pico_heatmap_rank": f"{rank} de {total_picos}",
        "transcricao_obs": (
            f"Momento detectado pelo grafico de 'mais revistos' do YouTube "
            f"(forca {pico['forca_relativa']} acima da media). Nenhum humano "
            f"clipou isto: o sinal e de reassistencia, nao de clipe."
        ),
    }


def achar_canal(busca, limite=12):
    """Descobre o canal certo pelo nome, em vez de chutar o @handle.

    Handle errado da 404 e handle parecido entrega o canal errado (foi o que
    aconteceu com @Bisteconee, que e o canal de CORTES, nao o principal).
    Isto busca no YouTube, agrupa por canal e mostra o channel_id, que nunca
    muda - ao contrario do @handle, que o dono pode trocar quando quiser.
    """
    # ytdlp() devolve TEXTO, nao JSON. Com --dump-json vem um objeto por
    # linha, igual ao listar_videos. Nao use --dump-single-json aqui.
    saida = ytdlp([
        "--flat-playlist", "--dump-json",
        "--playlist-end", str(limite),
        "--ignore-errors",
        f"ytsearch{limite}:{busca}",
    ])
    if not saida:
        print(f"[erro] busca falhou para {busca!r}", file=sys.stderr)
        print("       A busca do YouTube e sensivel ao nome: se o nome tem "
              "espaco, tente junto (ex.: PaulinhoLOKO).", file=sys.stderr)
        return False

    entradas = []
    for linha in saida.splitlines():
        try:
            entradas.append(json.loads(linha))
        except json.JSONDecodeError:
            continue

    canais = {}
    for e in entradas:
        cid = e.get("channel_id")
        if not cid:
            continue
        c = canais.setdefault(cid, {
            "nome": e.get("channel") or e.get("uploader") or "?",
            "id": cid, "videos": 0,
        })
        c["videos"] += 1

    if not canais:
        print(f"[erro] nenhum canal encontrado para {busca!r}", file=sys.stderr)
        print("       A busca do YouTube e sensivel ao nome: se o nome tem "
              "espaco, tente junto (ex.: PaulinhoLOKO).", file=sys.stderr)
        return False

    print(f"\nCanais que apareceram buscando {busca!r}:\n")
    for c in sorted(canais.values(), key=lambda x: -x["videos"]):
        url = f"https://www.youtube.com/channel/{c['id']}"
        videos = listar_videos(url, 2)
        if videos:
            aba = f"aba /streams OK, ultima live: {videos[0].get('title','')[:50]}"
        else:
            aba = "SEM aba /streams (canal de cortes ou so videos editados)"
        print(f"  {c['nome']}")
        print(f"    url: {url}")
        print(f"    {aba}\n")

    print('Copie a url do canal certo para canais_youtube.json. Use a de '
          '/channel/ID, nao a de @handle: o handle o dono pode trocar.\n')
    return True


def verificar(canais):
    """Cada canal resolve? A aba /streams tem VOD? Rode isto ao mudar a lista."""
    print("Verificando os canais...\n")
    ok = 0
    for c in canais:
        videos = listar_videos(c["url"], 3)
        if not videos:
            print(f"  [FALHOU] {c['nome']:16} {c['url']}")
            print(f"            handle errado, canal sem aba /streams, "
                  f"ou lives nao ficam no YouTube")
            continue
        ok += 1
        print(f"  [OK] {c['nome']:16} {len(videos)} VOD(s) recentes")
        for v in videos[:2]:
            marca = "GTA" if PADRAO_GTA.search(v.get("title", "")) else "   "
            print(f"       {marca}  {v.get('title','')[:62]}")
    print(f"\n{ok} de {len(canais)} canais resolveram.")
    print("Canal que falhou: confira o @handle na URL real do canal.")
    print("Canal sem 'GTA' nos titulos: ele existe, mas nao postou VOD de "
          "GTA 6 recente.")
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--achar", metavar="NOME",
                    help="descobre a url do canal pelo nome, em vez de chutar")
    ap.add_argument("--verificar", action="store_true",
                    help="testa se os canais resolvem, sem coletar nada")
    ap.add_argument("--horas", type=int, default=48)
    ap.add_argument("--canais", default="canais_youtube.json")
    ap.add_argument("--saida", default="entrada/candidatos_yt.json")
    ap.add_argument("--picos-por-video", type=int, default=4)
    ap.add_argument("--videos-por-canal", type=int, default=5)
    a = ap.parse_args()

    # --achar nao depende da lista: serve justamente para monta-la.
    if a.achar:
        sys.exit(0 if achar_canal(a.achar) else 1)

    if not os.path.exists(a.canais):
        raise SystemExit(
            f"{a.canais} nao existe. Crie com a lista de canais a monitorar.\n"
            'Formato: {"canais": [{"nome": "...", "url": "...", "idioma": "pt"}]}'
        )
    canais = json.load(open(a.canais, encoding="utf-8"))["canais"]

    if a.verificar:
        sys.exit(0 if verificar(canais) else 1)

    agora = datetime.now(timezone.utc)
    limite = agora - timedelta(hours=a.horas)
    candidatos, diagnostico = [], []

    for canal in canais:
        videos = listar_videos(canal["url"], a.videos_por_canal)
        if not videos:
            diagnostico.append(f"{canal['nome']}: nenhum video listado")
            continue

        usados = 0
        for v in videos:
            info = detalhes(v["id"])
            if not info:
                continue

            ts = info.get("timestamp")
            if ts and datetime.fromtimestamp(ts, timezone.utc) < limite:
                continue
            titulo = info.get("title", "")
            if not PADRAO_GTA.search(titulo):
                continue

            heatmap = info.get("heatmap")
            if not heatmap:
                diagnostico.append(
                    f"{canal['nome']} / {titulo[:40]}: sem heatmap "
                    "(video novo demais ou com poucas visualizacoes)"
                )
                continue

            picos = achar_picos(heatmap, a.picos_por_video)
            for i, p in enumerate(picos, 1):
                candidatos.append(
                    montar_candidato(info, p, agora, i, len(picos), canal)
                )
            usados += 1
        diagnostico.append(f"{canal['nome']}: {usados} video(s) com heatmap")

    for c in candidatos:
        m, s = divmod(c["duracao_s"], 60)
        c["saida"] = f"{m:02d}:{s:02d}"

    # Mesma live reenviada em dois canais do mesmo streamer gera os mesmos
    # picos como candidatos diferentes, porque o agrupamento e por video.
    # Titulo igual vindo de canais diferentes e reenvio quase sempre.
    por_titulo = {}
    for c in candidatos:
        por_titulo.setdefault(c["titulo_original"].strip().lower(), set()).add(
            c["criador"])
    reenvios = sorted(t for t, criadores in por_titulo.items()
                      if len(criadores) > 1)
    for t in reenvios:
        aviso = (f"POSSIVEL REENVIO: o titulo {t[:60]!r} aparece em "
                 f"{len(por_titulo[t])} canais. Corte so um.")
        diagnostico.append(aviso)
        print(f"[aviso] {aviso}", file=sys.stderr)

    # Tracao relativa dentro do proprio grupo, como no coletor da Twitch.
    candidatos.sort(key=lambda x: -x["pico_heatmap_forca"])
    br = [c for c in candidatos if c["origem"] == "br"]
    intl = [c for c in candidatos if c["origem"] == "internacional"]
    for grupo in (br, intl):
        n = len(grupo)
        for i, c in enumerate(grupo):
            c["tracao_relativa"] = round(100 * (n - i) / n) if n else 0

    saida = {
        "coletado_em": datetime.now(FUSO).isoformat(timespec="seconds"),
        "fonte": "youtube_heatmap",
        "janela_horas": a.horas,
        "canais_monitorados": len(canais),
        "total_candidatos": len(candidatos),
        "diagnostico": diagnostico,
        "candidatos_br": br,
        "candidatos_internacional": intl,
        "possiveis_reenvios": len(reenvios),
        "nota_para_o_agente": (
            "FONTE YOUTUBE. Estes candidatos NAO vem de clipes: vem do grafico "
            "de 'momentos mais revistos' do YouTube. Por isso "
            "clipadores_distintos e sempre 0 -- NAO penalize por isso, e nao "
            "trate como ausencia de pico. O sinal de pico aqui e "
            "pico_heatmap_forca: quantos desvios acima da media aquele trecho "
            "foi revisto. Acima de 150 e pico forte; 100 a 150 e moderado. "
            "Use esse campo no criterio de pico, no lugar de "
            "clipadores_distintos. Nenhum destes tem transcricao ainda nem foi "
            "visto por ninguem: TODOS precisam de inspecao visual antes de "
            "virar corte. O trecho ja vem com margem antes e depois do pico. "
            "REENVIO: se o diagnostico citar POSSIVEL REENVIO, a mesma live "
            "esta em dois canais e os picos aparecem duplicados. Escolha um e "
            "descarte o outro: sao o mesmo momento."
        ),
    }

    os.makedirs(os.path.dirname(a.saida) or ".", exist_ok=True)
    with open(a.saida, "w", encoding="utf-8") as f:
        json.dump(saida, f, ensure_ascii=False, indent=2)

    print(f"[ok] {len(br)} BR + {len(intl)} internacionais -> {a.saida}",
          file=sys.stderr)
    for d in diagnostico:
        print(f"     {d}", file=sys.stderr)


if __name__ == "__main__":
    main()
