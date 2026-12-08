"""
Coletor do Himalayas (https://himalayas.app), board de vagas remotas com API
pública e gratuita, sem chave. Usa a busca:

    GET https://himalayas.app/jobs/api/search?q=<termo>&country=Brazil&page=<n>
        -> {"jobs": [...], ...}

`country=Brazil` traz só vagas que aceitam candidato no Brasil (confirmado em
07/11/2026: "revenue operations" + Brazil = 62 vagas). O feed geral
(/jobs/api, 116 mil vagas, só as mais novas) quase não rendia: 1 vaga em 500.

Cada vaga traz `locationRestrictions` (países aceitos; vazio = mundo todo),
`timezoneRestrictions` (fusos aceitos, em horas de UTC; vazio = qualquer),
salário, senioridade e a descrição em HTML. Os dois campos decidem antes do
Jev (07/11/2026), sem depender da descrição: com restrição de país, fica só se
a lista citar Brasil/LATAM/Américas; com restrição de fuso, só se algum fuso
estiver entre UTC-5 e UTC-2 (o Brasil vai de -5 a -2). Termos de uso: linkar a
página da vaga no Himalayas.

Limite de requisições (23/11/2026): sem chave, todo mundo divide uma cota
pública, de tamanho não divulgado. Com as 4 buscas simultâneas de antes, a
rodada do Perfil 2 tomou 429 em 22 de 31 buscas em 25 s. Agora as chamadas,
de qualquer busca, saem uma por vez, com INTERVALO_S entre elas; o 429 é
tentado de novo depois do Retry-After (ou 20 s, 40 s), e a pausa vale para
todas as buscas. Se o 429 continuar, a API bloqueou esta rodada e as buscas
seguintes desistem na hora, para a coleta não ficar parada aqui.
"""
from __future__ import annotations

import datetime as dt
import re
import sys
import threading
import time

import requests

from ._util import aceita_brasil, registrar_board, strip_html, title_matches

HIMALAYAS_URL = "https://himalayas.app/jobs/api/search"
UA = {"User-Agent": "Mozilla/5.0 (compatible; job-fit-screener/1.0)", "Accept": "application/json"}
POR_PAGINA = 20

# Intervalo mínimo entre duas chamadas à API, somando todas as buscas (o
# screen.py roda até 4 termos ao mesmo tempo): ~30 por minuto, metade dos 60
# que a API dá a quem tem chave
INTERVALO_S = 2.0
# Retry-After acima disto é bloqueio longo: esperar não adianta, desiste na hora
ESPERA_MAX_S = 90
TENTATIVAS = 3
_PROXIMA = [0.0]  # time.monotonic() da próxima vaga livre na fila
_PAUSA_ATE = [0.0]  # pausa pedida por um 429, vale para todas as buscas
_VEZ_LOCK = threading.Lock()
_BLOQUEADO = threading.Event()


def _esperar_vez() -> None:
    """Reserva a próxima vaga na fila (INTERVALO_S entre chamadas) e espera por
    ela fora do lock; se um 429 pediu pausa nesse meio tempo, reserva de novo
    depois da pausa."""
    with _VEZ_LOCK:
        alvo = max(time.monotonic(), _PROXIMA[0], _PAUSA_ATE[0])
        _PROXIMA[0] = alvo + INTERVALO_S
    while True:
        falta = alvo - time.monotonic()
        if falta > 0:
            time.sleep(falta)
        with _VEZ_LOCK:
            if _PAUSA_ATE[0] <= time.monotonic():
                return
            alvo = max(_PROXIMA[0], _PAUSA_ATE[0])
            _PROXIMA[0] = alvo + INTERVALO_S


def _pausar(segundos: float) -> None:
    with _VEZ_LOCK:
        _PAUSA_ATE[0] = max(_PAUSA_ATE[0], time.monotonic() + segundos)


def resetar() -> None:
    """Zera fila, pausa e bloqueio (testes; cada rodada é um processo novo)."""
    with _VEZ_LOCK:
        _PROXIMA[0] = _PAUSA_ATE[0] = 0.0
    _BLOQUEADO.clear()


def _erro_bloqueio() -> requests.HTTPError:
    return requests.HTTPError("429 Too Many Requests (Himalayas bloqueou esta rodada; buscas seguintes puladas)")


def _get(params: dict):
    """GET com fila e nova tentativa no 429 (Retry-After até ESPERA_MAX_S; sem
    ele, 20 s e depois 40 s). Erro de rede ou 5xx: 1 nova tentativa."""
    if _BLOQUEADO.is_set():
        raise _erro_bloqueio()
    espera = 20
    repetiu = False
    for i in range(TENTATIVAS):
        _esperar_vez()
        try:
            resp = requests.get(HIMALAYAS_URL, params=params, headers=UA, timeout=30)
        except (requests.ConnectionError, requests.Timeout):
            if repetiu or i == TENTATIVAS - 1:
                raise
            repetiu = True
            continue
        if resp.status_code >= 500 and not repetiu and i < TENTATIVAS - 1:
            repetiu = True
            continue
        if resp.status_code != 429:
            resp.raise_for_status()
            return resp
        pedido = str((getattr(resp, "headers", None) or {}).get("Retry-After", "")).strip()
        if (pedido.isdigit() and int(pedido) > ESPERA_MAX_S) or i == TENTATIVAS - 1:
            _BLOQUEADO.set()
            raise _erro_bloqueio()
        segundos = int(pedido) if pedido.isdigit() else espera
        _pausar(segundos)
        espera *= 2
    raise _erro_bloqueio()  # não chega aqui


def _local(j: dict) -> str:
    restr = j.get("locationRestrictions") or []
    nomes = [r.get("name", "") if isinstance(r, dict) else str(r) for r in restr]
    return ", ".join(n for n in nomes if n) or "Worldwide"


# fusos do Brasil (Acre -5 até Fernando de Noronha -2)
FUSO_BR = (-5.0, -2.0)


def _fusos(j: dict) -> list[float]:
    """timezoneRestrictions como números: -3, "-3", "UTC-3", "GMT-03:00"..."""
    fusos = []
    for t in j.get("timezoneRestrictions") or []:
        if isinstance(t, (int, float)):
            fusos.append(float(t))
            continue
        texto = str(t)
        if "/" in texto:  # nome IANA ("America/Sao_Paulo")
            try:
                from zoneinfo import ZoneInfo

                fusos.append(dt.datetime.now(ZoneInfo(texto)).utcoffset().total_seconds() / 3600)
            except Exception:  # noqa: BLE001 — fuso que não reconheço não decide nada
                pass
            continue
        m = re.search(r"([-+\u2212]?)\s*(\d{1,2})(?::?(\d{2}))?", texto)
        if m:
            h = int(m.group(2)) + int(m.group(3) or 0) / 60
            fusos.append(-h if m.group(1) in ("-", "\u2212") else h)
    return fusos


def elegivel(j: dict) -> bool:
    """Decide pelos campos estruturados, sem ler a descrição."""
    restr = j.get("locationRestrictions") or []
    if restr and not aceita_brasil(_local(j)):
        return False
    fusos = _fusos(j)
    if fusos and not any(FUSO_BR[0] <= f <= FUSO_BR[1] for f in fusos):
        return False
    return True


def _data(valor) -> str:
    if isinstance(valor, (int, float)) and valor > 0:
        return dt.datetime.fromtimestamp(valor, dt.timezone.utc).date().isoformat()
    return str(valor or "")[:10]


def _salario(j: dict) -> str:
    lo, hi, moeda = j.get("minSalary"), j.get("maxSalary"), j.get("currency") or "USD"
    if lo and hi:
        return f"{moeda} {lo:,} a {hi:,} /ano"
    return f"{moeda} {(lo or hi):,} /ano" if (lo or hi) else ""


def fetch_himalayas(term: str, country: str = "Brazil", term_filter=None, max_pages: int = 3,
                    limit: int | None = None) -> list[dict]:
    jobs: list[dict] = []
    total = 0
    for pagina in range(1, max_pages + 1):
        params = {"q": term, "page": pagina}
        if country:
            params["country"] = country
        try:
            resp = _get(params)
        except requests.RequestException as e:
            # a 1ª página falhou: a busca falhou (vira aviso e conta na aba
            # Coletores); numa página seguinte, fica com o que já veio
            if pagina == 1:
                raise
            print(f"  [aviso] Himalayas '{term}': página {pagina} falhou ({e}); ficam as "
                  f"{len(jobs)} vagas das anteriores", file=sys.stderr)
            break
        lote = resp.json().get("jobs") or []
        total += len(lote)
        for j in lote:
            titulo = (j.get("title") or "").strip()
            if not titulo or (term_filter is not None and not title_matches(titulo, term_filter)):
                continue
            if not elegivel(j):
                continue
            local = _local(j)
            descricao = strip_html(j.get("description") or j.get("excerpt") or "")
            jobs.append({
                "id": f"himalayas:{j.get('guid') or j.get('applicationLink')}",
                "fonte": "himalayas",
                "titulo": titulo,
                "empresa": (j.get("companyName") or "").strip(),
                "cidade": f"Remoto internacional — {local}",
                "estado": "",
                "remoto": True,
                "link": j.get("guid") or j.get("applicationLink") or "",
                "descricao": descricao,
                "publicado_em": _data(j.get("pubDate")),
                "salario": _salario(j),
            })
        if len(lote) < POR_PAGINA or (limit is not None and len(jobs) >= limit):
            break
    registrar_board("himalayas", term, total)
    return jobs[:limit] if limit is not None else jobs
