from concurrent.futures import ThreadPoolExecutor
from sfa.yetzirah.engine import (
    SephiroticEngine,
    SephirotNode,
    ValidationResult,
    ZeroGCBuffer,
    get_daat_context,
)


class ClampReconciler:
    def assimilate_entropy(self, candidate: int, errors: list[str], attempt: int) -> int:
        return min(max(candidate, 0), 100)


def test_ten_sephirot_and_daat_context() -> None:
    assert len(SephirotNode) == 10

    def jesed_with_daat(state: int, delta: int) -> int:
        multiplier = int(str(get_daat_context().get("multiplier", 1)))
        return state + (delta * multiplier)

    engine = SephiroticEngine[int, int](
        initial_state=10,
        jesed_mutate=jesed_with_daat,
        guevura_validate=lambda cand, curr: ValidationResult(
            valid=(0 <= cand <= 100),
            errors=() if 0 <= cand <= 100 else ("OUT_OF_BOUNDS",),
        ),
        shin_reconciler=ClampReconciler(),
    )

    assert engine.dispatch(40, daat_context={"multiplier": 3}) is True
    assert engine.state == 100
    assert engine.undo() is True
    assert engine.state == 10


def test_zero_gc_shared_memory() -> None:
    buf = ZeroGCBuffer(byte_size=1024)
    try:
        tiferet_slice = buf.slice_fractal(level=1, node=SephirotNode.TIFERET, stride=8)
        tiferet_slice[0] = 99
        assert buf.view[(10 + 5) * 8] == 99
    finally:
        buf.close()


def test_engine_history_is_bounded_and_thread_safe() -> None:
    engine = SephiroticEngine[int, int](
        initial_state=0,
        jesed_mutate=lambda state, delta: state + delta,
        guevura_validate=lambda cand, curr: ValidationResult(valid=True),
        max_history=5,
    )

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(engine.dispatch, 1) for _ in range(40)]
        assert all(f.result() for f in futures)

    assert engine.state == 40
    assert len(engine._hod_history) == 5
