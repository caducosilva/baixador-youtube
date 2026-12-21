#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Baixa em MP4 todos os videos da aba /videos de um canal do YouTube.

Reaproveita o motor de ytdl/baixar.py (qualidade configurada em config.json,
staging local, entrega atomica com SHA-256, trava de espaco, historico e aviso
opcional ao Jellyfin).

Uso:
  python baixar_canal.py <url_do_canal/videos> [--subpasta Nome] [--so-inventario]

Exemplo:
  python baixar_canal.py https://www.youtube.com/@canal/videos --so-inventario

Garantias:
  - Somente a aba /videos (nada de Shorts, Lives, Playlists ou Comunidade).
  - Inventario gravado em saida/<subpasta>_inventario_<AAAAMMDD>.tsv (UTF-8).
  - Idempotente: o item cujo [id] ja existe em qualquer pasta do destino e pulado.
  - Retomavel: rodar de novo so baixa o que falta; falha de um item nao para os outros.
  - Log JSONL em logs/<subpasta>_download_<AAAAMMDD_HHMMSS>.jsonl, sem cookies/tokens.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

PROJETO_DIR = Path(__file__).resolve().parent
if str(PROJETO_DIR) not in sys.path:
    sys.path.insert(0, str(PROJETO_DIR))

from ytdl import historico  # noqa: E402
from ytdl.baixar import (  # noqa: E402
    DownloadError,
    YoutubeDL,
    _criar_pasta_staging,
    _entregar_atomico,
    _validar_espaco_livre,
    notificar_jellyfin,
    opcoes_base,
    opcoes_mp4,
)
from ytdl.comum import (  # noqa: E402
    RAIZ,
    arquivo_cookie,
    binario_ffmpeg,
    carregar_config,
    garantir_pastas,
    preparar_console,
)

LOGS = RAIZ / "logs"
SAIDA = RAIZ / "saida"
RE_ID = re.compile(r"\[([A-Za-z0-9_-]{11})\]\.mp4$")


class Log:
    """JSONL + eco. Nunca recebe valor de cookie: so mensagens controladas."""

    def __init__(self, caminho: Path) -> None:
        self.caminho = caminho
        caminho.parent.mkdir(parents=True, exist_ok=True)

    def __call__(self, evento: str, **campos) -> None:
        reg = {"ts": datetime.now().strftime("%d/%m/%Y %H:%M:%S"), "evento": evento, **campos}
        with open(self.caminho, "a", encoding="utf-8") as f:
            f.write(json.dumps(reg, ensure_ascii=False) + "\n")
        resto = " ".join(f"{k}={v}" for k, v in campos.items())
        print(f"[{reg['ts']}] {evento} {resto}".rstrip(), flush=True)


def subpasta_padrao(url: str) -> str:
    """Nome de pasta derivado da URL do canal (@handle, /channel/ID, /c/ ou /user/)."""
    m = re.search(r"youtube\.com/(?:@|c/|user/|channel/)([^/?#]+)", url)
    nome = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", m.group(1)).strip(" .") if m else ""
    return nome or "Canal"


def inventariar(url: str, cfg: dict) -> list[dict]:
    opts = {"extract_flat": True, "quiet": True, "no_warnings": True, "skip_download": True}
    ck = arquivo_cookie("youtube")
    if ck.exists():
        # copia: o yt-dlp regrava o arquivo e o inventario nao precisa mexer no original
        tmp = SAIDA / ".tmp_inventario_cookies.txt"
        shutil.copyfile(ck, tmp)
        opts["cookiefile"] = str(tmp)
    try:
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as exc:  # noqa: BLE001  (sem rede, canal inexistente, login vencido)
        print(f"ERRO no inventario: {type(exc).__name__}: {str(exc)[:200]}")
        return []
    finally:
        (SAIDA / ".tmp_inventario_cookies.txt").unlink(missing_ok=True)
    itens = []
    for e in (info or {}).get("entries") or []:
        if e and e.get("id"):
            itens.append({"id": e["id"], "titulo": e.get("title") or "", "duracao": e.get("duration")})
    return itens


def existente_por_id(destino_raiz: Path, vid: str) -> Path | None:
    for p in destino_raiz.rglob(f"*[[]{vid}[]].mp4"):
        if p.is_file() and p.stat().st_size > 0:
            return p
    return None


def validar_mp4(caminho: Path) -> tuple[bool, str]:
    ffprobe = Path(binario_ffmpeg()).with_name("ffprobe.exe")
    exe = str(ffprobe) if ffprobe.exists() else "ffprobe"
    try:
        r = subprocess.run(
            [exe, "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height,avg_frame_rate:format=duration",
             "-of", "json", str(caminho)],
            capture_output=True, text=True, timeout=120,
        )
        if r.returncode != 0:
            return False, (r.stderr or "ffprobe falhou")[:150]
        d = json.loads(r.stdout)
        tipos = {s.get("codec_type") for s in d.get("streams", [])}
        dur = float(d.get("format", {}).get("duration") or 0)
        v = next((s for s in d["streams"] if s.get("codec_type") == "video"), {})
        ok = {"video", "audio"} <= tipos and dur > 0
        return ok, f"{v.get('width')}x{v.get('height')} {v.get('codec_name')} {dur:.0f}s"
    except Exception as exc:  # noqa: BLE001
        return False, f"{type(exc).__name__}: {str(exc)[:100]}"


def baixar_item(vid: str, cfg: dict, destino: Path, log: Log) -> tuple[str, str]:
    url = f"https://www.youtube.com/watch?v={vid}"
    staging = _criar_pasta_staging()
    try:
        _validar_espaco_livre(destino, cfg)
        opts = opcoes_base(cfg, url, verboso=False, playlist=False, modo="mp4", contador={})
        opts.pop("match_filter", None)  # idempotencia e feita por [id] no disco
        opts.update(opcoes_mp4(cfg, url, False, pasta_saida=str(staging)))
        # trabalha em copia do cookie para nao corromper o original se for interrompido
        if "cookiefile" in opts:
            tmp = staging / "ck.txt"
            shutil.copyfile(opts["cookiefile"], tmp)
            opts["cookiefile"] = str(tmp)
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
        if not info:
            return "ERRO", "sem informacoes (indisponivel ou bloqueado)"
        gerados = [p for p in staging.rglob("*.mp4") if p.is_file()]
        if not gerados:
            return "ERRO", "yt-dlp terminou sem gerar MP4"
        final = _entregar_atomico(gerados[0], destino, Path(gerados[0].name))
        ok, detalhe = validar_mp4(final)
        if not ok:
            return "ERRO", f"arquivo entregue nao passou no ffprobe: {detalhe}"
        try:
            historico.registrar(info, modo="mp4", site="youtube", arquivo=str(final))
        except Exception:  # noqa: BLE001
            pass
        return "OK", f"{final.name} | {final.stat().st_size} bytes | {detalhe}"
    except DownloadError as exc:
        return "ERRO", str(exc)[:240]
    except Exception as exc:  # noqa: BLE001
        return "ERRO", f"{type(exc).__name__}: {str(exc)[:200]}"
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def main() -> int:
    preparar_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--subpasta", default=None, help="pasta dentro de pasta_mp4 (padrao: nome do canal)")
    ap.add_argument("--so-inventario", action="store_true")
    a = ap.parse_args()

    if not a.url.rstrip("/").endswith("/videos"):
        print("ERRO: informe a URL da aba /videos do canal (nao baixa outras abas).")
        return 2

    subpasta = a.subpasta or subpasta_padrao(a.url)
    cfg = carregar_config()
    garantir_pastas(cfg)
    destino_raiz = Path(cfg["pasta_mp4"])
    destino = destino_raiz / subpasta
    destino.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(exist_ok=True)
    SAIDA.mkdir(exist_ok=True)
    log = Log(LOGS / f"{subpasta.lower()}_download_{datetime.now():%Y%m%d_%H%M%S}.jsonl")

    itens = inventariar(a.url, cfg)
    inv = SAIDA / f"{subpasta.lower()}_inventario_{datetime.now():%Y%m%d}.tsv"
    inv.write_text(
        "".join(f"{i['id']}\t{i['duracao']}\t{i['titulo']}\n" for i in itens), encoding="utf-8"
    )
    log("INVENTARIO", itens=len(itens), arquivo=inv.name)
    if not itens:
        log("ERRO", motivo="inventario vazio (login vencido ou canal inacessivel)")
        return 1
    if a.so_inventario:
        return 0

    resultado: dict[str, str] = {}
    novos = 0
    for n, it in enumerate(itens, 1):
        vid = it["id"]
        ja = existente_por_id(destino_raiz, vid)
        if ja:
            resultado[vid] = "JA_EXISTIA"
            log("PULADO", n=f"{n}/{len(itens)}", id=vid, arquivo=ja.name)
            continue
        tentativa_status, detalhe = "ERRO", ""
        for tent in (1, 2, 3):
            log("BAIXANDO", n=f"{n}/{len(itens)}", id=vid, tentativa=tent, titulo=it["titulo"][:60])
            tentativa_status, detalhe = baixar_item(vid, cfg, destino, log)
            if tentativa_status == "OK":
                break
            texto = detalhe.lower()
            if "sign in" in texto or "not available" in texto or "private" in texto or "removed" in texto:
                break  # nao adianta repetir
            time.sleep(10 * tent)
        resultado[vid] = tentativa_status
        if tentativa_status == "OK":
            novos += 1
        log("RESULTADO", id=vid, status=tentativa_status, detalhe=detalhe)

    if novos:
        if notificar_jellyfin(cfg):
            log("JELLYFIN", atualizado="sim")

    ok = sum(1 for v in resultado.values() if v in ("OK", "JA_EXISTIA"))
    erros = [k for k, v in resultado.items() if v == "ERRO"]
    log("FIM", total=len(itens), baixados_agora=novos,
        ja_existiam=sum(1 for v in resultado.values() if v == "JA_EXISTIA"),
        erros=len(erros), ids_com_erro=",".join(erros) or "-", destino=str(destino))
    return 0 if ok == len(itens) else 1


if __name__ == "__main__":
    raise SystemExit(main())
