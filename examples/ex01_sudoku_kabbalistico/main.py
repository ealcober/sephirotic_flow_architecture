from __future__ import annotations

from dataclasses import dataclass

from sfa.atziluth.axioms import SephirotNode
from sfa.briah.contracts import ValidationResult
from sfa.yetzirah.engine import SephiroticEngine, get_daat_context


@dataclass(frozen=True, slots=True)
class SudokuBoard:
    cells: tuple[tuple[int, ...], ...]

    @staticmethod
    def solved_for_demo() -> SudokuBoard:
        row0 = (5, 3, 0, 0, 7, 0, 0, 0, 0)
        row1 = (6, 0, 0, 1, 9, 5, 0, 0, 0)
        row2 = (0, 9, 8, 0, 0, 0, 0, 6, 0)
        row3 = (8, 0, 0, 0, 6, 0, 0, 0, 3)
        row4 = (4, 0, 0, 8, 0, 3, 0, 0, 1)
        row5 = (7, 0, 0, 0, 2, 0, 0, 0, 6)
        row6 = (0, 6, 0, 0, 0, 0, 2, 8, 0)
        row7 = (0, 0, 0, 4, 1, 9, 0, 0, 5)
        row8 = (0, 0, 0, 0, 8, 0, 0, 7, 9)
        return SudokuBoard((row0, row1, row2, row3, row4, row5, row6, row7, row8))

    def set_cell(self, row: int, column: int, value: int) -> SudokuBoard:
        new_row = self.cells[row][:column] + (value,) + self.cells[row][column + 1 :]
        return SudokuBoard(self.cells[:row] + (new_row,) + self.cells[row + 1 :])


@dataclass(frozen=True, slots=True)
class SudokuAssignment:
    row: int
    column: int
    value: int


class SudokuRota:
    """Par inverso ROTA (Hod <-> Yesod) para serializacion reversible del tablero."""
    @property
    def path_id(self) -> int:
        return 11

    @property
    def origin(self) -> SephirotNode:
        return SephirotNode.HOD

    @property
    def target(self) -> SephirotNode:
        return SephirotNode.YESOD

    def forward(self, data: SudokuBoard) -> tuple[tuple[int, ...], ...]:
        return data.cells

    def backward(self, data: tuple[tuple[int, ...], ...]) -> SudokuBoard:
        return SudokuBoard(data)


class SudokuShin:
    """Operador Shin en Daat: resuelve colisiones buscando un candidato valido en la celda objetivo."""
    def assimilate_entropy(
        self,
        candidate: SudokuBoard,
        errors: list[str],
        attempt: int,
    ) -> SudokuBoard:
        ctx = get_daat_context()
        target = ctx.get("last_assignment")
        if not isinstance(target, SudokuAssignment):
            return candidate
        for digit in range(1, 10):
            trial = candidate.set_cell(target.row, target.column, digit)
            if validate_sudoku(trial, candidate).valid:
                return trial
        return candidate


def validate_sudoku(candidate: SudokuBoard, current: SudokuBoard) -> ValidationResult:
    for row in range(9):
        present = [value for value in candidate.cells[row] if value != 0]
        if len(present) != len(set(present)):
            return ValidationResult(False, ("ROW_COLLISION",))
    for column in range(9):
        present = [
            candidate.cells[row][column]
            for row in range(9)
            if candidate.cells[row][column] != 0
        ]
        if len(present) != len(set(present)):
            return ValidationResult(False, ("COLUMN_COLLISION",))
    for block_row in range(0, 9, 3):
        for block_column in range(0, 9, 3):
            present = [
                candidate.cells[row][column]
                for row in range(block_row, block_row + 3)
                for column in range(block_column, block_column + 3)
                if candidate.cells[row][column] != 0
            ]
            if len(present) != len(set(present)):
                return ValidationResult(False, ("REGION_COLLISION",))
    return ValidationResult(True)


class SudokuHod:
    def __init__(self) -> None:
        self._undo: list[SudokuBoard] = []
        self._redo: list[SudokuBoard] = []
        self._rota = SudokuRota()

    def record(self, before: SudokuBoard, after: SudokuBoard) -> None:
        self._undo.append(before)
        self._redo.clear()

    def undo(self, current: SudokuBoard) -> SudokuBoard:
        if not self._undo:
            return current
        previous = self._undo.pop()
        self._redo.append(current)
        return self._rota.backward(self._rota.forward(previous))

    def redo(self, current: SudokuBoard) -> SudokuBoard:
        if not self._redo:
            return current
        following = self._redo.pop()
        self._undo.append(current)
        return following


def jesed_assignment(state: SudokuBoard, intent: SudokuAssignment) -> SudokuBoard:
    try:
        get_daat_context()["last_assignment"] = intent
    except RuntimeError:
        pass
    return state.set_cell(intent.row, intent.column, intent.value)


def run_demo() -> SudokuBoard:
    engine = SephiroticEngine[SudokuBoard, SudokuAssignment](
        initial_state=SudokuBoard.solved_for_demo(),
        jesed_mutate=jesed_assignment,
        guevura_validate=validate_sudoku,
        shin_reconciler=SudokuShin(),
        max_reconciliation_steps=3,
    )
    hod = SudokuHod()
    before = engine.state
    accepted = engine.dispatch(SudokuAssignment(row=0, column=2, value=4))
    if accepted:
        hod.record(before, engine.state)
    print(f"Asignacion aceptada: {accepted}")
    print("Jesed (3) -> Guevura (4) -> Tiferet (5)")
    print(f"Estado (0,2): {engine.state.cells[0][2]}")
    restored = hod.undo(engine.state)
    print(f"Hod Undo ROTA: estado (0,2) = {restored.cells[0][2]}")
    return hod.redo(restored)


if __name__ == "__main__":
    run_demo()
