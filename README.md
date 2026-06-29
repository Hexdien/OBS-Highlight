# Highlight Daemon

> Marcadores automáticos para gravações do **OBS Studio** via hotkeys globais.

Enquanto o OBS grava, o Highlight Daemon fica em segundo plano. Ao pressionar
uma hotkey (ex.: `F9`), ele consulta o **tempo exato da gravação no próprio OBS**
e registra um marcador — sem você precisar lembrar dos horários depois. Ao final
da gravação, gera automaticamente arquivos `JSON`, `CSV` e `Markdown` com todos
os melhores momentos, prontos para a edição.

Pensado para produção de conteúdo de gameplay (GTA e afins) em **Linux**
(Arch e derivados), com arquitetura modular preparada para evoluir (Whisper,
FFmpeg, DaVinci Resolve, API REST, etc.).

---

## Sumário

- [Recursos](#recursos)
- [Como funciona](#como-funciona)
- [Arquitetura](#arquitetura)
- [Instalação](#instalação)
- [Pré-requisitos do sistema](#pré-requisitos-do-sistema)
- [Habilitar o OBS WebSocket](#habilitar-o-obs-websocket)
- [Configuração](#configuração)
- [Uso (CLI)](#uso-cli)
- [Arquivos gerados](#arquivos-gerados)
- [Hotkeys, overlay e Wayland](#hotkeys-overlay-e-wayland)
- [Executar como serviço (systemd)](#executar-como-serviço-systemd)
- [Personalização](#personalização)
- [Desenvolvimento e testes](#desenvolvimento-e-testes)
- [Roadmap](#roadmap)

---

## Recursos

- 🔌 Conecta ao OBS WebSocket e **reconecta sozinho** se o OBS reiniciar.
- 🎬 Detecta automaticamente início e fim das gravações.
- ⌨️ Captura **hotkeys globais** — funciona mesmo com o jogo em primeiro plano.
- ⏱️ Usa o **timecode oficial do OBS** (`GetRecordStatus`), nunca o relógio do sistema.
- 💾 Salva marcadores e gera `JSON`, `CSV` e `Markdown` por gravação.
- 🔔 Notificação visual discreta de ~1 segundo a cada marcador.
- 🧩 Arquitetura modular orientada a eventos, fácil de estender.

## Como funciona

```
┌──────────┐   RecordStateChanged   ┌───────────────┐
│   OBS     │ ─────────────────────▶ │  OBSClient     │
│ WebSocket │ ◀───────────────────── │ (reconexão)    │
└──────────┘   GetRecordStatus       └──────┬─────────┘
                                            │ eventos (event bus)
┌──────────┐   tecla F9..F12         ┌──────▼─────────┐   grava   ┌──────────┐
│ Teclado   │ ─────────────────────▶ │ HighlightDaemon │ ────────▶ │ Storage   │
│ (evdev)   │                         │  (orquestrador) │           │ JSON/CSV/ │
└──────────┘                          └──────┬─────────┘           │   MD      │
                                            │ confirma            └──────────┘
                                      ┌──────▼─────────┐
                                      │ Overlay         │  ⭐ Highlight salvo
                                      │ (notify/tk)     │
                                      └────────────────┘
```

Fluxo de uma gravação:

1. **Gravação inicia** → o daemon abre uma nova *sessão de marcadores*.
2. **Hotkey pressionada** → consulta o timecode no OBS, cria o marcador, mostra o overlay.
3. **Gravação termina** → finaliza a sessão e gera os arquivos auxiliares ao lado do vídeo.

## Arquitetura

```
OBS-Highlight/
├── highlight_daemon/            # Pacote Python
│   ├── __init__.py              # Versão
│   ├── cli.py                   # CLI (start/stop/status/config/version)
│   ├── daemon.py                # Orquestrador (liga os plugins via event bus)
│   ├── pidfile.py               # Controle de PID (start/stop/status)
│   ├── timecode.py              # Conversão de timecode HH:MM:SS
│   └── plugins/
│       ├── config.py            # Carregamento + validação da config (YAML)
│       ├── logger.py            # Logging rotativo
│       ├── events.py            # Event bus (pub/sub) + tipos de evento
│       ├── obs.py               # Cliente OBS WebSocket (+ reconexão)
│       ├── hotkeys.py           # Hotkeys globais (backends evdev / pynput)
│       ├── overlay.py           # Notificação (backends notify / tk / none)
│       ├── storage.py           # Marcadores + geração JSON/CSV/MD
│       ├── whisper.py           # (futuro) transcrição
│       ├── ffmpeg.py            # (futuro) cortes automáticos
│       └── davinci.py           # (futuro) integração DaVinci Resolve
├── config/
│   └── config.example.yaml      # Modelo de configuração
├── outputs/                     # Saída padrão (quando não for "alongside")
├── logs/                        # Logs e arquivo de PID
├── tests/                       # Testes (pytest)
├── main.py                      # Atalho para rodar sem instalar
├── requirements.txt
├── pyproject.toml
└── README.md
```

**Princípios:** cada plugin tem uma responsabilidade única e se comunica pelo
event bus (`plugins/events.py`). Isso desacopla produtores (OBS, hotkeys) de
consumidores (storage, overlay) e permite adicionar novos módulos apenas
assinando eventos — sem tocar no núcleo.

## Instalação

Requer **Python 3.12+** (testado em 3.14).

```bash
git clone <repo> OBS-Highlight && cd OBS-Highlight

# Ambiente virtual (recomendado)
python -m venv .venv && source .venv/bin/activate

# Instala o pacote + comando "highlight-daemon"
pip install -e .

# Opcional: backend X11 de hotkeys/overlay
pip install -e ".[x11]"

# Opcional: ferramentas de desenvolvimento (pytest, ruff, mypy)
pip install -e ".[dev]"
```

> Sem instalar o pacote, você também pode rodar diretamente: `python main.py <comando>`.

## Pré-requisitos do sistema

No **Arch Linux**:

```bash
# Notificações (overlay backend "notify") — recomendado em Wayland
sudo pacman -S libnotify
# e um daemon de notificações: dunst, mako (sway), ou o nativo do GNOME/KDE

# Overlay backend "tk" (alternativa X11/XWayland)
sudo pacman -S tk

# Acesso a /dev/input para hotkeys via evdev:
sudo usermod -aG input "$USER"
# Faça logout/login (ou reinicie) para o grupo ter efeito.
```

> Verifique se o seu usuário está no grupo `input` com `groups | grep input`.

## Habilitar o OBS WebSocket

O OBS Studio (27.x+) já inclui o servidor WebSocket v5.

1. Abra o OBS → menu **Ferramentas** → **Configurações do WebSocket**.
2. Marque **Ativar Servidor WebSocket**.
3. Anote a **Porta do Servidor** (padrão `4455`).
4. Se **Ativar Autenticação** estiver marcado, copie a **Senha do Servidor**.
5. Coloque porta e senha na sua configuração (veja abaixo).

## Configuração

Crie sua configuração a partir do exemplo:

```bash
highlight-daemon config --init      # cria config/config.yaml
$EDITOR config/config.yaml
```

A configuração é procurada nesta ordem: `--config` → `$HIGHLIGHT_DAEMON_CONFIG`
→ `./config/config.yaml` → `~/.config/highlight-daemon/config.yaml` →
`config/config.example.yaml`.

Trecho principal:

```yaml
obs:
  host: "localhost"
  port: 4455
  password: ""          # ou use $HIGHLIGHT_DAEMON_OBS_PASSWORD

hotkeys:
  backend: "auto"        # auto | evdev | pynput
  bindings:
    F9: "highlight"
    F10: "funny"
    F11: "bug"
    F12: "short"

markers:
  types:
    highlight: { label: "Highlight", emoji: "⭐" }
    funny:     { label: "Funny",     emoji: "😂" }
    bug:       { label: "Bug",       emoji: "🐞" }
    short:     { label: "Short",     emoji: "🔥" }

overlay:
  backend: "auto"        # auto | notify | tk | none
  duration_ms: 1000

output:
  directory: "alongside" # ao lado do vídeo, ou um caminho fixo
  formats: ["json", "csv", "md"]
```

### Senha do OBS (`.env`)

A senha pode ser definida de três formas (em ordem de prioridade):

1. **Variável de ambiente** exportada no shell (`HIGHLIGHT_DAEMON_OBS_PASSWORD`).
2. **Arquivo `.env`** na raiz do projeto — **recomendado**.
3. Campo `obs.password` no `config/config.yaml`.

> ⚠️ Um `export` no terminal **só vale para aquele shell** — ele *não* é herdado
> por lançadores como o **wofi** nem pelo **systemd**. Por isso a forma robusta é
> o arquivo `.env`, que o daemon carrega automaticamente seja qual for a maneira
> de iniciá-lo.

```bash
cp .env.example .env
$EDITOR .env            # preencha HIGHLIGHT_DAEMON_OBS_PASSWORD=sua-senha
chmod 600 .env          # opcional
```

O daemon procura o `.env` em: `$HIGHLIGHT_DAEMON_ENV` → `./.env` → 
`~/.config/highlight-daemon/.env` → `<repo>/.env`. Tanto `.env` quanto
`config/config.yaml` já estão no `.gitignore`.

## Uso (CLI)

```bash
highlight-daemon start            # inicia em foreground (Ctrl+C para parar)
highlight-daemon start -b         # inicia em segundo plano (daemoniza)
highlight-daemon stop             # para a instância em execução
highlight-daemon status           # mostra o estado (em execução / parado)
highlight-daemon config           # mostra a configuração ativa
highlight-daemon config --init    # cria config/config.yaml a partir do exemplo
highlight-daemon version          # mostra a versão
```

Fluxo típico:

```bash
highlight-daemon start            # deixe rodando antes de gravar
# ... grave no OBS e use F9/F10/F11/F12 durante a gameplay ...
# ao parar a gravação no OBS, os arquivos são gerados automaticamente
```

## Arquivos gerados

Para uma gravação `Gameplay_023.mkv`, são criados (por padrão, ao lado do vídeo):

**`Gameplay_023.json`**
```json
[
  {
    "timestamp": "00:14:55",
    "label": "Highlight",
    "emoji": "⭐",
    "real_time": "2026-06-29T22:14:52",
    "video": "Gameplay_023.mkv"
  }
]
```

**`Gameplay_023.csv`**
```csv
Timestamp,Label,Emoji
00:14:55,Highlight,⭐
00:31:22,Funny,😂
01:12:41,Short,🔥
```

**`Gameplay_023.md`**
```markdown
# Gameplay 023

## Highlights

⭐ 00:14:55 — Highlight
😂 00:31:22 — Funny
🔥 01:12:41 — Short
```

## Hotkeys, overlay e Wayland

Este projeto foi desenhado para Linux moderno (**Wayland** é o padrão no Arch).

### Hotkeys

- **`evdev` (recomendado):** lê diretamente de `/dev/input/event*`. Funciona em
  **Wayland e X11**, inclusive com jogos em tela cheia, e **não rouba** as teclas
  (o jogo continua recebendo o `F9`). Requer pertencer ao grupo `input`.
- **`pynput` (X11):** alternativa via `pip install -e ".[x11]"`. **Não** captura
  teclas de forma confiável em sessões Wayland nativas.
- **`auto`:** tenta `evdev` e cai para `pynput`.

### Overlay

- **`notify` (recomendado em Wayland):** usa `notify-send` (libnotify). Discreto,
  transitório, não rouba foco. Requer `libnotify` + um daemon de notificações.
- **`tk` (X11/XWayland):** janela própria sempre-no-topo. Requer o pacote `tk`.
- **`none`:** sem overlay (o marcador ainda é registrado e logado).

> **Limitação importante (fullscreen exclusivo):** no Wayland, *nenhuma* janela
> comum (notify ou tk) é desenhada por cima de um jogo em **tela cheia
> exclusiva**. Para jogos em **fullscreen borderless** (modo mais comum do GTA),
> o backend `notify` aparece normalmente. Se você joga em fullscreen exclusivo e
> quer feedback *dentro* do jogo, a alternativa garantida é adicionar uma fonte
> de **Texto** ou **Browser** no próprio OBS e exibir a confirmação por ali —
> esse é um ponto de extensão planejado. Em qualquer caso, cada marcador é
> sempre registrado no log, então nada é perdido.

## Executar como serviço (systemd)

Crie `~/.config/systemd/user/highlight-daemon.service`:

```ini
[Unit]
Description=Highlight Daemon (OBS)
After=graphical-session.target

[Service]
Type=simple
ExecStart=%h/OBS-Highlight/.venv/bin/highlight-daemon start
Environment=HIGHLIGHT_DAEMON_CONFIG=%h/OBS-Highlight/config/config.yaml
# Environment=HIGHLIGHT_DAEMON_OBS_PASSWORD=sua-senha
Restart=on-failure

[Install]
WantedBy=default.target
```

```bash
systemctl --user daemon-reload
systemctl --user enable --now highlight-daemon
journalctl --user -u highlight-daemon -f
```

## Personalização

**Adicionar uma hotkey:** edite `config/config.yaml`, defina um tipo em
`markers.types` e mapeie a tecla em `hotkeys.bindings`:

```yaml
hotkeys:
  bindings:
    F8: "epic"
markers:
  types:
    epic: { label: "Epic", emoji: "💥" }
```

**Trocar emojis/rótulos:** ajuste `markers.types`.

**Mudar o diretório de saída:** em `output.directory`, use `"alongside"` (ao lado
do vídeo) ou um caminho fixo (`"/home/voce/highlights"`).

**Escolher formatos:** `output.formats: ["json", "md"]`.

**Duração da notificação:** `overlay.duration_ms`.

Nada é hardcoded — tudo vem do arquivo de configuração.

## Desenvolvimento e testes

```bash
pip install -e ".[dev]"

pytest                 # roda a suíte de testes
ruff check .           # lint
mypy highlight_daemon  # type-check
```

Os testes cobrem: configuração (carregamento/validação), persistência e geração
dos arquivos, conversão de timestamps e o event bus.

## Roadmap

A arquitetura já reserva pontos de extensão (módulos stub em `plugins/`):

- [ ] Transcrição via **Whisper** (`whisper.py`)
- [ ] Sugestão automática de highlights via **LLM**
- [ ] Cortes automáticos via **FFmpeg** (`ffmpeg.py`)
- [ ] Integração com **DaVinci Resolve** (`davinci.py`)
- [ ] Exportação de capítulos para o **YouTube**
- [ ] Integração com **n8n**
- [ ] **API REST** e **interface gráfica**

## Licença

MIT.
