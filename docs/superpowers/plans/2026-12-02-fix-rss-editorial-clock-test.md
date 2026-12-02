# Fix Clock-Dependent Test in `test_rss_editorial.py` Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tornar `test_isolamento_de_falhas_reel_e_canais_fb_tg` em `tests/test_rss_editorial.py` 100% determinístico e independente do relógio do sistema, levando a suíte local de 67/68 para 68/68 aprovados.

**Architecture:** O código de produção em `rss_editorial.py` já é consistente: tanto `filtrar_pautas_ineditas` (`rss_editorial.py:1328`) quanto `registrar_pauta_rss` (`rss_editorial.py:1484`) normalizam o timestamp para BRT naive (`agora_brt(agora).replace(tzinfo=None)`). A falha ocorre apenas em `tests/test_rss_editorial.py:360-362`, onde o teste grava a pauta usando o relógio fixo `agora_utc = datetime(2026, 11, 25, 18, 0, 0, tzinfo=timezone.utc)` (`2026-11-25T15:00:00` BRT), mas consulta `storage_db.pauta_ja_publicada(...)` sem passar `agora=`, caindo em `datetime.now()` (que expirou a janela de 7 dias em `2026-12-02 15:00:00` BRT). A correção passa o mesmo relógio BRT naive de referência (`agora=ref_brt`) e valida explicitamente ambos os lados da janela de 7 dias (`ref_brt` e `ref_brt + timedelta(days=8)`).

**Tech Stack:** Python 3 (`datetime`, `unittest`).

**Spec:** Investigação da falha `test_isolamento_de_falhas_reel_e_canais_fb_tg` (`tests/test_rss_editorial.py:360`) na execução da suíte completa em `2026-12-02`.

## Global Constraints

- Não alterar o comportamento de produção de `rss_editorial.py` nem `storage_db.py` (ambos já operam de forma consistente com `agora_brt(agora).replace(tzinfo=None)`).
- Manter a suíte 100% executável localmente no Windows via `python -m unittest discover -s tests -v` sem dependências extras.
- Nunca executar `git push`; finalizar apenas com commit local (ou informar os comandos ao usuário caso o sandbox bloqueie `.git/index.lock`) e instruir `git push origin main`.

## Review Focus

1. **Execução em qualquer data futura (> 7 dias após `2026-11-25`):** `test_isolamento_de_falhas_reel_e_canais_fb_tg` passa independentemente do relógio real da máquina (`2026-12-02`, `2027+`, etc.).
2. **Alinhamento de fuso BRT naive entre gravação e leitura:** a referência passada a `storage_db.pauta_ja_publicada` usa exatamente `rss_editorial.agora_brt(agora_utc).replace(tzinfo=None)`, igual a `rss_editorial.py:1328` e `rss_editorial.py:1484`.
3. **Expiração da janela de 7 dias após o período:** consultar com `agora=ref_brt + timedelta(days=8)` retorna `False`, confirmando que o teste não afrouxou a regra de deduplicação.
4. **Zero regressões em outros testes com datas fixas (`2026-11-25`):** a suíte completa (`68/68` testes) passa integralmente.
5. **Isolamento de falhas preservado:** as asserções de falha de rede, falha simulada no Reel, publicação de FB + TG e desativação de X/Threads permanecem intactas.

---

### Task 1: Fixar o relógio de referência em `test_isolamento_de_falhas_reel_e_canais_fb_tg`

**Files:**
- Modify: `tests/test_rss_editorial.py:355-363`

**Interfaces:**
- Consumes:
  - `rss_editorial.agora_brt(agora: datetime | None) -> datetime`
  - `storage_db.pauta_ja_publicada(conn, url: str, tema_normalizado: str | None = None, dias: int = 7, agora: datetime | None = None) -> bool`
- Produces: teste determinístico `TestRSSEditorial.test_isolamento_de_falhas_reel_e_canais_fb_tg` (sem alterar interfaces públicas).

- [ ] **Step 1: Reproduzir a falha atual (RED)**

Run: `python -m unittest tests.test_rss_editorial.TestRSSEditorial.test_isolamento_de_falhas_reel_e_canais_fb_tg -v`
Expected: `FAIL` com `AssertionError: False is not true` na linha 360 (`storage_db.pauta_ja_publicada(...)`).

- [ ] **Step 2: Atualizar a verificação de persistência em `tests/test_rss_editorial.py:360-362`**

Substituir a chamada sem `agora` por:

```python
        ref_brt = rss_editorial.agora_brt(agora_utc).replace(tzinfo=None)
        self.assertTrue(
            storage_db.pauta_ja_publicada(
                self.conn,
                "https://www.adrenaline.com.br/games/dualsense-bateria-update",
                agora=ref_brt,
            )
        )
        self.assertFalse(
            storage_db.pauta_ja_publicada(
                self.conn,
                "https://www.adrenaline.com.br/games/dualsense-bateria-update",
                agora=ref_brt + timedelta(days=8),
            )
        )
```

- [ ] **Step 3: Rodar o teste isolado e confirmar aprovação (GREEN)**

Run: `python -m unittest tests.test_rss_editorial.TestRSSEditorial.test_isolamento_de_falhas_reel_e_canais_fb_tg -v`
Expected: `Ran 1 test` — `OK`.

- [ ] **Step 4: Rodar a suíte completa de testes**

Run: `python -m unittest discover -s tests -v`
Expected: `Ran 68 tests` — `OK` (68/68 passando, 0 falhas).

- [ ] **Step 5: Commit local (sem push remoto)**

```bash
git add tests/test_rss_editorial.py docs/superpowers/plans/2026-12-02-fix-rss-editorial-clock-test.md
git commit -m "test(editorial): fixa relogio de referencia em test_isolamento_de_falhas_reel_e_canais_fb_tg"
```

Informar ao usuário o comando `git push origin main` para execução manual no CMD.
