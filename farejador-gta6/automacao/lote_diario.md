# Lote diário — roteiro do agente

Isto roda sem ninguém olhando. As decisões que não dá para desfazer **param e
esperam**; o resto você decide sozinho e escreve o que decidiu.

A coleta já rodou antes de você: `entrada/candidatos.json` e
`entrada/candidatos_yt.json` estão na pasta. Se não estiverem, pare e escreva
isso no relatório — **não colete por conta própria e não invente um coletor.**

## 1. Transcrever

Regras em `CLAUDE.md`, etapa 2. Resumindo o que mais se erra:

- cota: 10 BR + 5 internacionais, **máximo 3 por streamer**
- `--output_dir transcricoes/` é obrigatório
- português: `small`. Outros idiomas: `medium`. Se o medium falhar, auto-detect.

**Pule o que já tem transcrição.** A janela da Twitch é de 48h e a coleta é
diária, então metade dos candidatos repete de um dia para o outro. Se já
existe `transcricoes/<id>.txt`, não transcreva de novo — é o passo mais caro
do lote e transcrever o mesmo clipe duas vezes não traz nada.

## 2. Curar

Chame o subagente **curador**. Ele não vê vídeo: alimente com os JSONs de
entrada, as transcrições e `agenda/agenda.csv`.

Saída: `decisoes/decisoes_AAAAMMDD.json`.

## 3. Montar

Para cada selecionado, siga `CLAUDE.md` etapas 4 a 7: baixar, decidir o
arquétipo pelos frames quando o curador marcou `arquetipo_confianca: baixa`,
montar em 1080×1920, banner, normalizar o áudio para −14 LUFS.

**Monte no máximo 4**, mesmo que o curador tenha selecionado mais. São 3 por
dia; o quarto é reserva para o caso de o inspetor reprovar um.

Ao terminar, escreva `render/manifesto_AAAAMMDD.json` com o que você montou
**nesta rodada**:

```json
{"montado_em": "ISO", "arquivos": [
  {"arquivo": "render/NOME.mp4", "link": "", "score": 0, "arquetipo": "A",
   "titulo": "LINHA 1 / LINHA 2"}
]}
```

O inspetor só olha o que está aí. Sem o manifesto ele não sabe o que é desta
rodada e o que é de semanas atrás, e vídeo já publicado acabaria reinspecionado
— ou pior, marcado como `descartado` na agenda.

## 4. Inspecionar

Chame o subagente **inspetor**. Ele não pode ser você: o portão existe
justamente para quem não montou.

O inspetor devolve três vereditos, e cada um tem um caminho:

- **`aprovado`** → segue para a etapa 5
- **`remontar`** → o clipe presta, a montagem não. Volte à etapa 3 e **monte
  de novo o mesmo clipe**, consertando o que ele apontou. Uma vez só. Não
  grave nada na agenda: o clipe continua elegível.
- **`descartado`** → o clipe não pode ir ao ar. Vai para a agenda com o
  motivo. Monte outro candidato no lugar, se houver.

Em qualquer dos dois casos, **uma segunda falha encerra aquele clipe** e o
lote sai menor. Lote de 2 bons é melhor que 3 com um problema.

## 5. Escrever os textos

Chame o subagente **redator**, com os aprovados em mãos.

Cadência por plataforma, **não 3 iguais nas três**: o TikTok levou restrição
por postar 3 por dia em conta nova. Shorts leva até 3 por dia; TikTok, 1;
Reels, 1 ou 2. Sobrou vídeo? Fica para o dia seguinte — não force volume numa
rede que ainda está aquecendo.

## 6. Entregar

Os vídeos montados ficam em `render/`.

Monte uma folha de contato com os aprovados, para o Gustavo olhar de uma vez:

```
ffmpeg -i VIDEO -vf "fps=1/4,scale=240:-1,tile=5x2" -frames:v 1 inspecao/folha_NOME.jpg
```

Atualize `agenda/agenda.csv` **só com os aprovados**, `status=pronto`,
mantendo o arquivo em CRLF,
levando junto o `score` e o `arquetipo` que o curador deu. É isso que permite,
semanas depois, cruzar nota com retenção sem abrir dois arquivos.

Os reprovados já foram gravados pelo inspetor, com o motivo. Não regrave:
duas mãos na mesma linha é como nasce agenda duplicada.

## 7. Relatório

Escreva `automacao/ultimo_lote.md`, curto:

- quantos candidatos entraram, quantos viraram vídeo
- score do melhor e do pior aprovado
- **o que o inspetor reprovou e por quê**
- o que faltou ou travou

## O que para e espera

- **Nada é publicado. Nunca.** Você entrega arquivo pronto.
- Nada é apagado de `render/` nem da agenda.
- Se a coleta vier vazia ou nada passar da barra, **não baixe a barra**:
  escreva que o dia não teve material. Dia sem corte bom é melhor que corte
  ruim no ar.
