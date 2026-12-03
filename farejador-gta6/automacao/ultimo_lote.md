# Lote 30/11/2026

## Números
- **Entraram:** 107 candidatos da Twitch (47 BR + 60 internacionais). O YouTube veio vazio: nenhum dos 4 canais tinha heatmap.
- **Transcritos:** 15 (10 BR + 5 internacionais, no máximo 3 por streamer). Nenhum tinha transcrição anterior.
- **Selecionados pelo curador:** 2 acima da barra de 60.
- **Montados:** 2. **Aprovados pelo inspetor:** 1. **Reprovados:** 1.
- **Score aprovado:** 70, DeadP47_. É o único aprovado, então é o melhor e o pior ao mesmo tempo.

## Vídeo pronto
- `render/20261130_deadp47_reacao_controle-desconectou.mp4`, 30s, −14,4 LUFS
  - título: CONTROLE DESCONECTOU NA PESCA / E O GRINGO SURTOU KKKKK
  - agenda: `pronto`, sugerido para 01/12 nas três redes
  - folha de contato: `inspecao/folha_20261130_deadp47_reacao_controle-desconectou.jpg`
  - textos: `textos/textos_20261130.md`
  - **Atenção:** a parte de baixo do vídeo não tem gameplay. É a tela do PS5 "controle desconectado" do começo ao fim. O inspetor aprovou porque o título promete exatamente isso. A legenda em PT-BR tem palavrão pesado, o que pesa mais no TikTok, que ainda está aquecendo.

## O que o inspetor reprovou
- `20261130_yayahuz_fail_entregar-a-mala.mp4` (score 69), **veto 3: enquadramento quebrado.** A dica de HUD "Para arremessar, segure R2…" ficou decepada na borda esquerda do recorte vertical. O erro foi meu, no recorte do gameplay (x=400); o momento em si está no vídeo.
  - **O inspetor gravou `descartado` na agenda**, então esse momento nunca mais volta. Se quiser refazer o recorte, tire a linha na mão; o render reprovado continua em `render/`.
- **Sem substituto:** os outros candidatos ficaram abaixo de 60 (Rubius 56, calango 55, QuarterJade 53, Baiano 50), e o curador não escreveu título para nenhum deles. Não baixei a barra, então o lote sai com 1 vídeo.

## Faltou ou travou
- **A cota de transcrição diverge entre os arquivos.** O `lote_diario.md` diz 20 BR + 5 internacionais; o `CLAUDE.md`, etapa 2, diz 10 + 5. Segui o `CLAUDE.md`. Vale corrigir um dos dois.
- **Transcrições:** o fragger_sandropt saiu incoerente no small e alucinou no medium ("Legendas pela comunidade Amara.org"); provavelmente é PT-PT. O bratishkinOFF só tem gritos. Os dois ficaram `transcricao_ok: false`. Baiano e Cellbit/BURGAOfps precisaram de medium.
- **Formato do `candidatos_transcritos.json` mudou.** Ele traz só os 15 transcritos, com os campos de decisão e de download; os demais apontam para `candidatos.json`. Não montei a lista completa porque o ambiente não deixa rodar script Python avulso.
- **Transcrições antigas no lugar errado.** As de lotes anteriores estão em `brutos/transcricoes/`; a regra pede `transcricoes/`. Não movi nada, porque `brutos/` não se toca. As de hoje já estão em `transcricoes/`.
- **Descartes por nudez:** o curador descartou 4 candidatos, alanzoka, JunLiee, ohnePixel e bratishkinOFF, mas não gravou isso na agenda. Hoje só o inspetor escreve `descartado` lá, então esses links podem voltar na próxima coleta.
- **Perfis novos** em `perfis/streamers.json`: DeadP47_ (medido em 1440p) e yayahuz (1080p). O clipe da yayahuz tem a etiqueta "Dneymm" no canto superior esquerdo; o inspetor não considerou crédito de clipador.
- **Fonte do DeadP47_:** usei o clipe de 1440p em vez do trecho do VOD, porque os 30s já cobrem o surto e a regra de resolução favorece o clipe.
