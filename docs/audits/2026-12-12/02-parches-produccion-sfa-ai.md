# 02 — Parches previos a producción en `sfa_ai`

- **Fecha:** 2026-12-12
- **Alcance:** `src/sfa_ai/sandbox.py`, `src/sfa_ai/adapters.py`, `src/sfa_ai/guardrails.py`, `tests/test_audit_2026_12_12.py`, `README.md`, `claude.md` y `docs/paper/SFA_English_Whitepaper_v1.1.0.docx`.
- **Estado:** SELLADO Y AUDITADO (`challenge-revision`, 2026-12-12).

## Puntos implementados

### P1. Ámbito de módulo unificado en `SubprocessPythonSandbox`
- **Archivo:** `src/sfa_ai/sandbox.py` (`execute_code`, runner `exec` con un único diccionario aislado `{'__builtins__': sb}`).
- **Tests:** `tests/test_audit_2026_12_12.py::test_p01_sandbox_resolves_imports_functions_and_genexps_in_module_scope` y `test_p01_sandbox_keeps_runner_internals_isolated`.
- **Estado:** AUDITADO

### P2. Esquema JSON no estricto para argumentos abiertos en `OpenAICompatiblePlanner`
- **Archivo:** `src/sfa_ai/adapters.py` (`build_request_payload`, `"strict": False` sobre `sfa_agent_plan` con validación estructural local en `_parse_plan`).
- **Tests:** `tests/test_audit_2026_12_12.py::test_p02_responses_json_schema_uses_non_strict_mode_for_open_arguments` y `test_p02_structured_outputs_can_be_disabled_via_config`.
- **Estado:** AUDITADO

### P3. Evaluación sobre identificadores desentrecomillados y compactación `schema.table` en `SqlReadOnlyGuard`
- **Archivo:** `src/sfa_ai/guardrails.py` (`FORBIDDEN_IDENTIFIERS`, `QUALIFIED_DOT_PATTERN`, evaluación de `FORBIDDEN_FUNC_CALLS`, `FORBIDDEN_IDENTIFIERS` y `FUNC_CALL_PATTERN` sobre `unquoted_clean`, sin exención `cte_names` en llamadas a función).
- **Tests:** `tests/test_audit_2026_12_12.py::test_p03_sql_guard_blocks_quoted_functions_with_table_allowlist`, `test_p03_sql_guard_blocks_quoted_system_catalogs_without_table_allowlist`, `test_p03_sql_guard_blocks_spaced_dot_schema_cte_shadow_in_sqlite`, `test_p03_sql_guard_blocks_cte_shadowed_non_allowlisted_function_in_sqlite`, `test_p03_sql_guard_blocks_quoted_set_config_even_when_function_allowlisted` y `test_p03_sql_guard_allows_quoted_keyword_columns_and_pairs_with_sqlite_authorizer`.
- **Estado:** AUDITADO

### P4. Ámbito léxico de CTEs por subconsulta y conteo total de relaciones `FROM`/`JOIN`
- **Archivo:** `src/sfa_ai/guardrails.py` (`_FromScope`, eliminación de `CTE_NAME_PATTERN` global, activación de cada CTE solo tras cerrar su bloque `AS (...)` dentro de su nivel de paréntesis y validación de `relation_count > self._max_tables`).
- **Tests:** `tests/test_audit_2026_12_12.py::test_p04_sql_guard_scopes_ctes_per_subquery_and_counts_cte_joins`.
- **Estado:** AUDITADO

## Revisión zero-trust (`challenge-revision`, 2026-12-12)

- **Hallazgos remediados en Ronda 1:**
  - **BLOQUEANTE (`H2` -> `P4`):** `CTE_NAME_PATTERN` global permitía fugar un CTE declarado en subconsulta escalar hacia el `FROM` exterior, auto-sombrear tablas físicas en el propio cuerpo no recursivo del CTE y omitir joins de CTEs frente a `max_tables`. Sustituido por `_FromScope` en `_extract_referenced_tables`.
  - **BLOQUEANTE (`H3`):** Dos mutaciones individuales en `SqlReadOnlyGuard.check_plan` (`FORBIDDEN_FUNC_CALLS` y `FUNC_CALL_PATTERN` revertidos a `without_trailing`) sobrevivían por solapamiento entre guardas. Cubiertas con `"printf"` entrecomillado y `test_p03_sql_guard_blocks_quoted_set_config_even_when_function_allowlisted`.
  - **MENOR (`H1`):** Rama inalcanzable `_assert_openai_strict_object_rules` sustituida por `_contains_open_object(fmt["schema"]) is True`.
- **Verificación de mutaciones (canarios):** 8/8 reversiones atómicas de producción (`C1`–`C8`) hacen fallar `tests/test_audit_2026_12_12.py`.

---
## SELLO DE AUDITORÍA (`challenge-revision`)

- **Estado**: SELLADO Y AUDITADO
- **Alcance Verificado**: `P1` a `P4` (100% conformes)
- **Archivos Auditados**: `src/sfa_ai/sandbox.py`, `src/sfa_ai/adapters.py`, `src/sfa_ai/guardrails.py`, `tests/test_audit_2026_12_12.py`, `README.md`, `claude.md`, `docs/paper/SFA_English_Whitepaper_v1.1.0.docx`, `docs/audits/2026-12-12/02-parches-produccion-sfa-ai.md`
- **Símbolos y Conexiones Selladas**:
  - `sandbox.py::SubprocessPythonSandbox.execute_code` -> `sfa_ai/__init__.py`, `test_final_audit.py`, `test_audit_2026_11_25.py`, `test_audit_2026_12_12.py::test_p01_*`
  - `adapters.py::OpenAICompatiblePlanner.build_request_payload` -> `OpenAICompatiblePlanner.propose`, `test_ai_adapters.py`, `test_audit_2026_12_12.py::test_p02_*`
  - `guardrails.py::_FromScope` -> `SqlReadOnlyGuard._extract_referenced_tables`
  - `guardrails.py::SqlReadOnlyGuard.FORBIDDEN_IDENTIFIERS` -> `SqlReadOnlyGuard.check_plan`, `test_audit_2026_12_12.py::test_p03_*`
  - `guardrails.py::SqlReadOnlyGuard.QUALIFIED_DOT_PATTERN` -> `SqlReadOnlyGuard.check_plan`, `test_audit_2026_12_12.py::test_p03_*`
  - `guardrails.py::SqlReadOnlyGuard._extract_referenced_tables` -> `SqlReadOnlyGuard.check_plan`, `test_audit_2026_11_25.py::test_p10_*`, `test_audit_2026_12_12.py::test_p04_*`
- **Verificación Técnica**: Tests [OK] | Linter/Tipos [OK] | Documentación [OK]
- **Restricciones / Invariantes Vigentes**:
  - `SubprocessPythonSandbox` ejecuta el código aprobado en un único diccionario aislado `{'__builtins__': sb}` compartido para `globals` y `locals`, sin exponer símbolos internos del runner.
  - `OpenAICompatiblePlanner` emite `text.format.strict = False` en modo `responses` para admitir diccionarios abiertos en `ToolCall.arguments`, validando el esquema localmente en `_parse_plan`.
  - `SqlReadOnlyGuard` compacta nombres calificados separados por espacios (`schema . table`), evalúa `FORBIDDEN_FUNC_CALLS`, `FORBIDDEN_IDENTIFIERS` y `FUNC_CALL_PATTERN` sobre identificadores desentrecomillados, mantiene palabras clave sintácticas sobre texto sin comillas, acota el ámbito de cada CTE a su nivel de paréntesis tras cerrar `AS (...)` y contabiliza toda relación `FROM`/`JOIN` frente a `max_tables`. En producción exige credenciales `READ ONLY` con `statement_timeout` o `sqlite3.Connection.set_authorizer`.
---
