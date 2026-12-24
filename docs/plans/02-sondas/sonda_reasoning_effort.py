"""P10 del plan 02: ¿acepta la API los valores xhigh y max de reasoning.effort?

Hace cuatro llamadas reales y pequeñas a la API con la clave de OPENAI_API_KEY (una de control con
`medium`, una por cada valor en duda y un control negativo con un valor inventado). No escribe la
clave ni la respuesta completa.

    python docs/plans/02-sondas/sonda_reasoning_effort.py

PRED (escrita antes de medir): `medium` devuelve un plan. Para `xhigh` y `max` no hay prediccion
fundada: si la API devuelve un plan, el valor se queda; si devuelve HTTP 400, se retira del tipo.
Si falla tambien `medium`, la sonda no mide nada (clave, red o modelo) y hay que arreglar eso antes.
Control negativo (plan 03, P4): el valor inventado `sfa-no-existe` se rechaza. Si la API lo acepta,
no valida el campo y un «aceptado» de `xhigh` o `max` no prueba nada.
Plan 04, P6: `none` y `minimal`, que la API enumera como admitidos; entran en el tipo si devuelven un plan.
"""
from __future__ import annotations

import os
import sys

from sfa_ai import AgentState
from sfa_ai.adapters import LLMTransportError, build_gpt61_sol_planner

if not os.environ.get("OPENAI_API_KEY"):
    print("sin OPENAI_API_KEY en el entorno: la sonda no se ejecuta")
    sys.exit(2)

for effort in ("medium", "xhigh", "max", "none", "minimal", "sfa-no-existe"):
    planner = build_gpt61_sol_planner(reasoning_effort=effort)  # type: ignore[arg-type]
    try:
        plan = planner.propose("Devuelve un plan de un solo paso con la herramienta noop.", AgentState())
        print(f"reasoning_effort={effort}: aceptado, plan de {len(plan.steps)} pasos")
    except LLMTransportError as exc:
        print(f"reasoning_effort={effort}: rechazado -> {str(exc)[:240]}")
    except Exception as exc:  # respuesta que no se pudo interpretar como plan: la API si acepto el valor
        print(f"reasoning_effort={effort}: la API respondio pero el plan no se pudo leer -> {type(exc).__name__}: {str(exc)[:160]}")
