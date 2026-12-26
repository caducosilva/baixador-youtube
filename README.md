![baixador-youtube](documentacao/imagens/capa.png)

# baixador-youtube

Fila de downloads em MP3 e MP4 para o computador. Não repete música, retoma de onde parou e aceita playlist, álbum e canal inteiro.

| | |
| :-- | :-- |
| Linguagem | Python 3.10 ou mais novo, interface em PySide6 |
| Precisa de | [FFmpeg](https://ffmpeg.org/) no PATH. Node.js é opcional |
| Motor | [yt-dlp](https://github.com/yt-dlp/yt-dlp) |
| Licença | [MIT](LICENSE) |

![Tela principal](documentacao/imagens/tela.png)

## Começar

```bash
git clone https://github.com/caducosilva/baixador-youtube.git
cd baixador-youtube
pip install -r requirements.txt
python app.py
```

No Windows, `Abrir_Interface.bat` faz o mesmo que a última linha.

## Usar

Cole o link, escolha **Música** ou **Vídeo** e clique em **Baixar**. Cada link novo entra na fila e baixa na ordem.

Pelo terminal:

```bash
python baixar.py <link> [<link>...]          # MP3
python baixar.py --mp4 <link> [<link>...]    # MP4
python baixar_canal.py https://www.youtube.com/@canal/videos --so-inventario   # só lista
python baixar_canal.py https://www.youtube.com/@canal/videos                   # baixa o canal
```

## Como funciona

```text
 LINK
   |
   v
 música, vídeo, playlist ou canal?     descobre pelo próprio link
   |
   v
 já está no histórico?  ---- sim --->  pula
   |
   v
 baixa um por vez                      pausa curta entre as faixas
   |
   +--- MP3: capa, título e artista ------>  ~/Music
   |
   +--- MP4: nome aleatório, sem dados --->  ~/Videos/VideoDownloader
```

## Regras

| Nº | Regra |
| :-: | :-- |
| R01 | A mesma música não baixa duas vezes, mesmo com link diferente: `AURORA - Runaway (Official Video)` e `AURORA - Runaway [HD]` são a mesma faixa |
| R02 | Fechar no meio não perde a fila |
| R03 | O vídeo sai com nome aleatório e sem título, link ou descrição. Desligue em `nome_aleatorio_mp4` e `remover_metadados_mp4` |
| R04 | No canal inteiro, cada vídeo é conferido (imagem, som e duração) antes de ir para a pasta final. Rodar de novo baixa só o que falta |
| R05 | A falha de um item não para os outros |

Tempo medido: cerca de 18 segundos por música, contando a pausa. São 30 minutos para 100 músicas.

## Login

Parte do conteúdo só abre com uma conta. Rode `Fazer_Login_YouTube.bat` (ou `python abrir_login.py`): ele abre o Chrome em um perfil separado do seu, você entra normalmente e o programa guarda a sessão em `cookies/`.

> A pasta `cookies/` vale como senha das suas contas. Ela não sobe para o GitHub: não envie a ninguém nem sincronize com nuvem.

## Configuração

Funciona sem configurar nada. Para mudar, copie `config.exemplo.json` para `config.json`.

| Campo | O que faz |
| :-- | :-- |
| `pasta_mp3`, `pasta_mp4` | Onde salvar (aceita `~`) |
| `qualidade_mp3` | `0` é a melhor |
| `altura_maxima_mp4` | `1080`, `720`, `2160`. `0` tira o limite |
| `limite_itens_playlist` | `0` baixa tudo |
| `avisar_acima_de` | Pergunta antes de baixar listas maiores que isso |
| `pausa_entre_musicas_min`, `pausa_entre_musicas_max` | Pausa entre as faixas, em segundos |
| `pasta_por_playlist`, `numerar_playlist` | Organização das playlists |
| `baixar_legendas`, `idioma_legendas` | Legendas |
| `espaco_minimo_gb` | O canal inteiro não começa com menos espaço livre que isso |

Para atualizar a biblioteca do Jellyfin depois de baixar um canal, defina as variáveis de ambiente `JELLYFIN_URL` e `JELLYFIN_TOKEN`. O token nunca vai em arquivo versionado.

## Estrutura

| Arquivo | Função |
| :-- | :-- |
| `app.py` | Janela |
| `baixar.py`, `baixar_mp3.py`, `baixar_mp4.py` | Terminal |
| `baixar_canal.py` | Canal inteiro |
| `abrir_login.py`, `capturar_login.py` | Login |
| `ytdl/` | Download, fila, histórico e configuração |

## Problemas

| Aconteceu | Faça |
| :-- | :-- |
| `ffmpeg não encontrado` | `winget install Gyan.FFmpeg` e abra o terminal de novo |
| Pede para confirmar que você não é um robô | Faça o login acima |
| Parou de funcionar de repente | `pip install -U yt-dlp` |

## Uso responsável

Baixe o que é seu, o que tem licença livre ou o que você tem permissão para guardar.

## Histórico

| Data | Mudança |
| :-- | :-- |
| 26/12/2026 | Visual novo, textos com acento e documentação refeita |

## Apoie

Se ajudou, um Pix é bem-vindo: `f74458dc-2a36-49bd-9250-1cef4365ebb8`

Feito por [Carlos Eduardo](https://github.com/caducosilva), sob licença [MIT](LICENSE).
