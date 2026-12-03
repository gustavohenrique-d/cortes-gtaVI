@echo off
chcp 65001 >nul
setlocal

REM ===================================================================
REM Lote diario do farejador. Roda pelo Agendador de Tarefas do Windows.
REM NAO publica nada: para no video pronto e espera o Gustavo.
REM ===================================================================

REM O caminho vem da posicao do proprio .bat (ele mora em automacao\).
REM Assim nao ha caminho escrito aqui dentro: funciona com acento, com
REM espaco e dentro do OneDrive, que um .bat em ASCII nao conseguiria
REM guardar como texto.
set PROJETO=%~dp0..
set PY=python
set LOG=%~dp0logs\%date:~6,4%%date:~3,2%%date:~0,2%.log

cd /d "%PROJETO%" || (echo Pasta do projeto nao encontrada & exit /b 1)
if not exist "%~dp0logs" mkdir "%~dp0logs"

echo. >> "%LOG%"
echo ===== %date% %time% ===== >> "%LOG%"
echo Projeto: %CD% >> "%LOG%"

REM --- 1. Coleta -----------------------------------------------------
echo [1/3] Coletando Twitch... >> "%LOG%"
call %PY% coletor_twitch.py --horas 48 --saida entrada/candidatos.json >> "%LOG%" 2>&1
set ERRO_TWITCH=%errorlevel%

echo [2/3] Coletando YouTube... >> "%LOG%"
call %PY% coletor_youtube.py --horas 48 --saida entrada/candidatos_yt.json >> "%LOG%" 2>&1
set ERRO_YT=%errorlevel%

REM Twitch e a fonte principal. Sem ela nao ha lote.
if not "%ERRO_TWITCH%"=="0" (
  echo [PAROU] A coleta da Twitch falhou ^(codigo %ERRO_TWITCH%^). >> "%LOG%"
  echo         Provavel: .env ausente ou credencial expirada. >> "%LOG%"
  echo         NAO rodei o resto. Veja o log acima. >> "%LOG%"
  exit /b %ERRO_TWITCH%
)
if not "%ERRO_YT%"=="0" (
  echo [aviso] YouTube falhou ^(codigo %ERRO_YT%^). Seguindo so com Twitch. >> "%LOG%"
)

REM --- 2. Resto do lote, com os agentes -------------------------------
REM O `claude` do npm e um .cmd. Sem `call`, um .bat que chama outro .cmd
REM NAO retorna: o %errorlevel% abaixo e a linha final nunca rodariam, e o
REM log terminaria sem dizer se o lote deu certo.
echo [3/3] Chamando o Claude Code... >> "%LOG%"
call claude -p "Rode o lote diario. Siga automacao/lote_diario.md do inicio ao fim." --output-format text >> "%LOG%" 2>&1
set ERRO_CLAUDE=%errorlevel%

if not "%ERRO_CLAUDE%"=="0" (
  echo [PAROU] O lote falhou no Claude Code ^(codigo %ERRO_CLAUDE%^). >> "%LOG%"
  exit /b %ERRO_CLAUDE%
)

echo [ok] Lote concluido %date% %time% >> "%LOG%"
endlocal
