# Farejador de Cortes — GTA 6

Pipeline que encontra os melhores momentos de GTA 6 nas lives (Twitch e YouTube),
transcreve, faz a curadoria com agentes do Claude Code, corta no formato da casa
e monta a fila de publicação. Nada é publicado sozinho: o lote para no vídeo pronto.

As instruções completas de cada etapa estão no [`CLAUDE.md`](CLAUDE.md).

## O que tem aqui

| Caminho | Para que serve |
|---|---|
| `coletor_twitch.py` | Coleta clipes da Twitch (fonte principal) |
| `coletor_youtube.py` + `canais_youtube.json` | Coleta picos do heatmap dos VODs no YouTube |
| `coletor_kick.py` + `canais_kick.json` | Coletor do Kick (aposentado, ver `CLAUDE.md`) |
| `normalizar.py` | Normaliza o áudio dos renders |
| `perfis/streamers.json` | Posição da webcam de cada streamer |
| `.claude/agents/` | Agentes **curador**, **inspetor** e **redator** |
| `.claude/settings.json` | Permissões do Claude Code para o projeto |
| `automacao/rodar_diario.bat` | Lote diário (coleta + Claude Code), roda pelo Agendador de Tarefas |
| `automacao/lote_diario.md` | Roteiro que o Claude segue no lote diário |
| `entrada/`, `decisoes/`, `inspecao/`, `textos/` | Saídas de cada etapa |
| `agenda/agenda.csv` | Fila de publicação |
| `desempenho/MODELO_desempenho.csv` | Modelo para anotar o desempenho dos cortes |

Os vídeos (`brutos/` e `render/`) **não** ficam no GitHub porque são pesados
demais; eles são compartilhados à parte.

## Instalação (Windows)

1. Instale **Python 3.11**, **ffmpeg**, **yt-dlp**, o **Whisper**
   (`pip install openai-whisper`) e o **Claude Code**
   (`npm install -g @anthropic-ai/claude-code`).
2. Clone o repositório:
   ```
   git clone https://github.com/gustavohenrique-d/cortes-gtaVI.git
   cd cortes-gtaVI/farejador-gta6
   ```
3. Copie `.env.example` para `.env` e preencha as credenciais da Twitch.
4. Teste a coleta:
   ```
   python coletor_twitch.py --horas 48 --saida entrada/candidatos.json
   ```

## Rodar o lote diário

- **Manual:** dê dois cliques em `automacao/rodar_diario.bat`. O log fica em
  `automacao/logs/AAAAMMDD.log`.
- **Automático:** no Agendador de Tarefas do Windows, crie uma tarefa diária
  que execute `automacao\rodar_diario.bat`. O script acha a pasta do projeto
  sozinho, então funciona em qualquer caminho.

O resumo do último lote fica em `automacao/ultimo_lote.md`.
