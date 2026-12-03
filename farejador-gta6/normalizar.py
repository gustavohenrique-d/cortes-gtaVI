#!/usr/bin/env python3
"""
Normaliza o audio de um corte para -14 LUFS, em DUAS passadas.

Por que duas: numa passada so, o loudnorm trabalha adivinhando conforme o
audio passa, e erra meio LU para cima ou para baixo. Em duas, a primeira
MEDE o arquivo inteiro e a segunda aplica a correcao exata.

Por que um script e nao o agente fazendo na mao: a segunda passada precisa
de cinco numeros medidos na primeira. Agente lendo numero da tela do ffmpeg
e redigitando e exatamente onde um digito troca -- e audio 10x mais alto
nao da erro, so sai errado.

O video NAO e reprocessado (-c:v copy): sem perda de imagem, sem tempo de
encode.

Uso:
    python normalizar.py render/VIDEO.mp4
    python normalizar.py render/*.mp4
    python normalizar.py render/VIDEO.mp4 --manter-original
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ALVO_I, ALVO_TP, ALVO_LRA = -14.0, -1.5, 9.0
TOLERANCIA = 1.0   # LU de folga no volume ao conferir o resultado
TETO_TP = -1.0     # dBTP acima disso o arquivo nao passa
TAXA = "48000"     # o padrao da casa; ver aplicar()
# O limitador do proprio loudnorm nao e confiavel: ele as vezes entrega o
# volume certo com o pico acima do teto. Quando isso acontece, refazemos a
# 2a passada com um limitador de verdade na frente.
#
# DOIS detalhes que custaram uma rodada de testes para achar:
#
# 1. O alimiter TEM que vir depois de um aresample=48000. O loudnorm trabalha
#    a 192 kHz por dentro; sem o reamostrar antes, o limitador corta picos na
#    taxa errada e a conversao posterior cria picos novos. Medido em campo:
#    sem o aresample, limitar PIOROU o pico de +1,3 para +2,2 dBTP.
#
# 2. O limite nao pode ser -1,5 dB. A codificacao AAC cria picos entre as
#    amostras, de 2 a 3 dB nesse tipo de material, e a relacao nao e linear.
#    Medido no mesmo clipe, pico final depois do AAC:
#        limite 0,8414 (-1,5 dB) -> +1,1 dBTP   estourado
#        limite 0,75   (-2,5 dB) -> -0,8 dBTP   ainda acima do teto
#        limite 0,70   (-3,1 dB) -> -2,9 dBTP   passa
#    De 0,75 para 0,70 o pico final cai 2 dB. Por isso a folga e grande.
LIMITES = [0.70, 0.60]  # tentativas, da mais suave para a mais apertada

# Limitar rouba volume: um clipe fechou o pico em 0,70 mas caiu para -15,2
# LUFS, fora da tolerancia. A saida e devolver o ganho ANTES do limitador e
# deixar ele cortar de novo -- medido no mesmo clipe, +1,0 dB subiu o volume
# para -14,5 e o pico ficou em -2,8 dBTP, dentro. O ganho e calculado por
# clipe, nao fixo, porque quanto o limitador rouba depende do material.
MAX_COMPENSACOES = 2    # por nivel de limitador
MAX_PASSADAS = 7        # teto duro de encodes, para nao girar sem fim


def diz(msg):
    """Toda mensagem de status no mesmo fluxo, em ordem.

    O .bat junta stdout e stderr com 2>&1. Com as mensagens em fluxos
    diferentes, elas saem embaralhadas no log e a sequencia de uma falha
    fica ilegivel.
    """
    print(msg, flush=True)


def ffmpeg(args):
    """Roda o ffmpeg e devolve (codigo, stderr). O ffmpeg escreve no stderr."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", *args],
                       capture_output=True, text=True, errors="replace")
    return r.returncode, r.stderr


def medir(caminho):
    """Passada 1: mede o arquivo inteiro. Devolve o dict do loudnorm."""
    codigo, saida = ffmpeg([
        "-i", caminho,
        "-af", f"loudnorm=I={ALVO_I}:TP={ALVO_TP}:LRA={ALVO_LRA}"
               ":print_format=json",
        "-f", "null", "-",
    ])
    if codigo != 0:
        return None, f"ffmpeg saiu com codigo {codigo}"
    # O JSON sai no fim do stderr, depois de todo o log.
    bloco = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", saida, re.S)
    if not bloco:
        return None, "o loudnorm nao devolveu JSON (versao antiga do ffmpeg?)"
    try:
        return json.loads(bloco[-1]), None
    except json.JSONDecodeError as e:
        return None, f"JSON do loudnorm ilegivel: {e}"


def aplicar(entrada, saida, m, limite=None, ganho=0.0):
    """Passada 2: aplica a correcao com os valores medidos."""
    filtro = (
        f"loudnorm=I={ALVO_I}:TP={ALVO_TP}:LRA={ALVO_LRA}"
        f":measured_I={m['input_i']}"
        f":measured_TP={m['input_tp']}"
        f":measured_LRA={m['input_lra']}"
        f":measured_thresh={m['input_thresh']}"
        f":offset={m['target_offset']}"
        ":linear=true:print_format=summary"
    )
    if abs(ganho) > 0.01:
        # Entra depois do loudnorm e ANTES do limitador: e o limitador que
        # segura o pico do que a gente acabou de levantar.
        filtro += f",volume={ganho:+.2f}dB"
    if limite is not None:
        # aresample ANTES do alimiter: ver o comentario em LIMITES.
        filtro += f",aresample={TAXA},alimiter=limit={limite}:level=disabled"
    return ffmpeg([
        "-i", entrada, "-c:v", "copy",
        "-af", filtro,
        # -ar 48000 NAO e detalhe: o loudnorm sobe a taxa para 192 kHz por
        # dentro, e sem isto o encoder AAC escolhe a maior que aceita e o
        # arquivo sai em 96 kHz. Todo render da casa e 48 kHz, e parte das
        # plataformas recodifica o que chega fora do padrao.
        "-ar", TAXA,
        "-c:a", "aac", "-b:a", "192k",
        "-y", saida,
    ])


def conferir(caminho):
    """Mede o resultado: volume E pico.

    Conferir so o volume foi o furo da primeira versao: um arquivo saiu em
    -14,9 LUFS (dentro) com pico de -0,7 dBTP (estourado) e passou como [ok].
    Volume certo com pico estourado e exatamente o arquivo que distorce no
    celular de quem assiste.
    """
    m, erro = medir(caminho)
    if erro:
        return None, None, erro
    return float(m["input_i"]), float(m["input_tp"]), None


def ja_esta_bom(caminho):
    """O arquivo ja esta no alvo? Entao nao mexe.

    Sem isto, `normalizar.py render/*.mp4` recomprime o AAC de todo video ja
    pronto a cada rodada. A perda e pequena por vez e cumulativa.
    """
    m, erro = medir(caminho)
    if erro:
        return False, None, None
    i, tp = float(m["input_i"]), float(m["input_tp"])
    return abs(i - ALVO_I) <= TOLERANCIA and tp <= TETO_TP, i, tp


def normalizar(caminho, manter_original=False, forcar=False):
    nome = os.path.basename(caminho)
    if not os.path.isfile(caminho):
        diz(f"  [X] {caminho}: nao existe")
        return False

    if not forcar:
        bom, i, tp = ja_esta_bom(caminho)
        if bom:
            diz(f"  [--] {nome}: ja esta em {i:.1f} LUFS / {tp:.1f} dBTP, "
                  f"nao mexi")
            return True

    m, erro = medir(caminho)
    if erro:
        diz(f"  [X] {nome}: {erro}")
        return False
    antes = float(m["input_i"])

    pasta = os.path.dirname(caminho) or "."
    fd, temporario = tempfile.mkstemp(suffix=".mp4", dir=pasta)
    os.close(fd)
    try:
        # Duas coisas podem dar errado, e cada uma tem sua saida:
        #   pico alto   -> aperta o limitador (sobe um degrau em LIMITES)
        #   volume baixo-> devolve o ganho que o limitador roubou
        # A versao anterior so tratava o pico: quando o limitador fechava o
        # pico mas derrubava o volume, o script desistia ali.
        limite, ganho, nivel, compensacoes = None, 0.0, -1, 0
        for _ in range(MAX_PASSADAS):
            codigo, saida = aplicar(caminho, temporario, m, limite, ganho)
            if codigo != 0:
                diz(f"  [X] {nome}: ffmpeg falhou na 2a passada ({codigo})")
                diz(saida[-600:])
                return False

            depois, pico, erro = conferir(temporario)
            if erro:
                diz(f"  [X] {nome}: nao consegui conferir o resultado "
                    f"({erro})")
                return False

            volume_ok = abs(depois - ALVO_I) <= TOLERANCIA
            pico_ok = pico <= TETO_TP
            if volume_ok and pico_ok:
                break

            if not pico_ok:
                nivel += 1
                if nivel >= len(LIMITES):
                    break
                limite, ganho, compensacoes = LIMITES[nivel], 0.0, 0
                diz(f"  [..] {nome}: pico em {pico:.1f} dBTP, acima do teto "
                    f"de {TETO_TP}. Refazendo com limitador em {limite}.")
                continue

            # Pico dentro, volume fora: so faz sentido compensar se ha um
            # limitador segurando o pico do que vamos levantar.
            if limite is None or compensacoes >= MAX_COMPENSACOES:
                break
            ajuste = ALVO_I - depois
            ganho += ajuste
            compensacoes += 1
            diz(f"  [..] {nome}: volume em {depois:.1f} LUFS depois do "
                f"limitador. Devolvendo {ajuste:+.1f} dB.")
            continue
        else:
            diz(f"  [X] {nome}: nao fechou em {MAX_PASSADAS} passadas. "
                f"NAO substitui.")
            return False

        if not (volume_ok and pico_ok):
            # Nao substitui: arquivo errado no lugar do certo e pior que
            # arquivo nao normalizado, porque ninguem percebe.
            motivo = []
            if not volume_ok:
                motivo.append(f"volume {depois:.1f} LUFS (alvo {ALVO_I} "
                              f"+-{TOLERANCIA})")
            if not pico_ok:
                motivo.append(f"pico {pico:.1f} dBTP (teto {TETO_TP})")
            diz(f"  [X] {nome}: {' e '.join(motivo)}. NAO substitui - "
                f"precisa de revisao na mao.")
            return False

        if manter_original:
            shutil.copy2(caminho, caminho + ".original")
        os.replace(temporario, caminho)
        temporario = None
        marca = f" (limitador {limite}" if limite is not None else ""
        if limite is not None:
            marca += f", ganho {ganho:+.1f} dB)" if ganho else ")"
        diz(f"  [ok] {nome}: {antes:.1f} -> {depois:.1f} LUFS, "
              f"pico {pico:.1f} dBTP{marca}")
        return True
    finally:
        if temporario and os.path.exists(temporario):
            os.remove(temporario)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("arquivos", nargs="+")
    ap.add_argument("--manter-original", action="store_true",
                    help="guarda uma copia .original antes de substituir")
    ap.add_argument("--forcar", action="store_true",
                    help="normaliza mesmo o que ja esta no alvo")
    a = ap.parse_args()

    if not shutil.which("ffmpeg"):
        raise SystemExit("ffmpeg nao encontrado no PATH.")

    diz(f"Normalizando {len(a.arquivos)} arquivo(s) para {ALVO_I} LUFS, "
          f"em duas passadas:\n")
    ok = sum(normalizar(c, a.manter_original, a.forcar) for c in a.arquivos)
    falhou = len(a.arquivos) - ok
    diz(f"\n{ok} normalizado(s), {falhou} com problema.")
    sys.exit(1 if falhou else 0)


if __name__ == "__main__":
    main()
